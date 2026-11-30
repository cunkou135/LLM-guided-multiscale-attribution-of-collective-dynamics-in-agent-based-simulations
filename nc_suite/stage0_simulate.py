"""Stage 0: record native Fish and Covasim trajectories with separated seeds."""
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np

from simulations.common.runner import RunSession
from simulations.common.trajectory_api import _definitions
from .common import read_json, read_yaml, root_path, save_json, stage_cli
from .noise import noise_scale


def write_covasim_schema(path):
    descriptions = {
        "agent_states": "One row per synthetic person and recorded step.",
        "events": "Realized model events, including infection and testing records.",
        "contacts": "Potential contact edges in the native hybrid contact network.",
        "model_states": "Unscaled system counts at each native snapshot.",
    }
    tables = {
        name: {"description": descriptions[name], "fields": {
            field: {"type": str(kind), "description": description}
            for field, (kind, description) in fields.items()
        }}
        for name, fields in _definitions("covasim").items()
    }
    save_json(path, {"description": "Covasim native trajectory schema.", "source": [
        "simulations/common/trajectory_api.py:_definitions",
        "simulations/covasim/adapter.py:CovasimAdapter",
    ], "tables": tables})


def covasim_python(configured):
    if configured not in (None, "auto"):
        return str(root_path(configured))
    override = os.environ.get("NC_SUITE_COVASIM_PYTHON")
    if override:
        return str(root_path(override))
    for candidate in (".covasim-venv/Scripts/python.exe", ".covasim-venv/bin/python"):
        if root_path(candidate).is_file():
            return str(root_path(candidate))
    return sys.executable


def simulate_one(config, output, seed, contrast=False):
    config["seed"] = seed
    runtime_path = os.environ.get("NC_SUITE_COVASIM_SITE_PACKAGES") if config["model"] == "covasim" else None
    fingerprint = hashlib.sha256(json.dumps([config, runtime_path], sort_keys=True).encode()).hexdigest()
    run_root = output / fingerprint[:24]
    config["output"]["directory"] = str(run_root.resolve())
    tables = list(_definitions(config["model"]))
    for manifest in sorted(run_root.glob("*/manifest.json")):
        meta = read_json(manifest)
        if (meta.get("status") == "max_steps" and meta.get("actual_steps") == config["steps"]
                and all((manifest.parent / f"{table}.parquet").is_file() for table in tables)):
            return {"seed": seed, "run_id": meta["run_id"], "directory": str(manifest.parent.resolve()),
                    "contrast": contrast}
    # Only the native child needs the optional compatibility package location.
    previous_path = os.environ.get("PYTHONPATH")
    if runtime_path:
        os.environ["PYTHONPATH"] = str(root_path(runtime_path))
    try:
        session = RunSession(config)
    finally:
        if runtime_path and previous_path is None:
            os.environ.pop("PYTHONPATH", None)
        elif runtime_path:
            os.environ["PYTHONPATH"] = previous_path
    try:
        while not session.closed:
            session.advance()
    finally:
        if not session.closed:
            session.close()
    if session.completed != config["steps"]:
        raise RuntimeError(f"Expected {config['steps']} updates, observed {session.completed}")
    return {"seed": seed, "run_id": session.meta["run_id"], "directory": str(session.out.resolve()),
            "contrast": contrast}


def run(experiment):
    manifest = {}
    scales = {number: noise_scale(experiment.config, number) for number in (2, 3)}
    noise = experiment.config.get("noise", {})
    for model in experiment.models:
        item = experiment.config[model]
        output = experiment.directory(model)
        if model == "covasim" and not root_path(item["schema_path"]).is_file():
            write_covasim_schema(root_path(item["schema_path"]))

        def run_seed(seed, scale, contrast=False):
            config = read_yaml(root_path(item["config_path"]))
            config["steps"] = int(item["steps"])
            config["sampling"]["frequency"] = 1
            config["visualization"]["enabled"] = False
            for key in ("agent_states", "events", "model_states", "contacts"):
                config["logging"][key] = True
            if model == "fish":
                if experiment.mode == "smoke":
                    config["parameters"]["population"]["count"] = item["count"]
                if contrast:
                    config["parameters"]["fish"]["N_p"] = item["regime_contrast"]["no_predator_N_p"]
                if noise.get("abms_dynamical_scaling", False):
                    controls = read_yaml(root_path("configs/fish_controls.yaml"))
                    fish = config["parameters"]["fish"]
                    for name in ("eta_theta", "eta_x", "sigma_f", "sigma_p"):
                        bounds = controls[f"fish.{name}"]
                        fish[name] = min(bounds["max"], max(bounds["min"], fish[name] * scale))
            else:
                config["engine"]["python"] = covasim_python(item["covasim_python"])
                if experiment.mode == "smoke":
                    config["parameters"]["pop_size"] = item["pop_size"]
                interventions = config["parameters"]["interventions"]
                if contrast:
                    interventions.clear()
                jitter_sd = scale * noise.get("covasim_daily_beta_sd", 0.0)
                if noise.get("abms_dynamical_scaling", False) and jitter_sd > 0:
                    rng = np.random.default_rng(np.random.SeedSequence([seed, 703991]))
                    changes = np.clip(1 + jitter_sd * rng.standard_normal(config["steps"]), .2, 3.)
                    interventions.append({"type": "change_beta", "days": list(range(config["steps"])),
                                          "changes": changes.tolist()})
            condition_root = output / "trajectories" / f"noise_{scale:.17g}"
            record = simulate_one(config, condition_root, seed, contrast)
            return {**record, "Noise_Scale": scale}

        contrast = item.get("regime_contrast", {})
        contrast_seeds = contrast.get("seeds", item["discovery_seeds"])
        if contrast.get("enabled") and (not contrast_seeds or len(set(contrast_seeds)) != len(contrast_seeds)
                                       or set(contrast_seeds) & set(item["heldout_test_seeds"])):
            raise ValueError(f"{model}: matched regime seeds must be unique and disjoint from held-out seeds")
        baseline = [run_seed(seed, scales[2]) for seed in item["discovery_seeds"]]
        same_regime = scales[2] == scales[3] and contrast_seeds == item["discovery_seeds"]
        manifest[model] = {
            "discovery_runs": baseline,
            "test_runs": [run_seed(seed, scales[2]) for seed in item["heldout_test_seeds"]],
            "contrast_runs": [run_seed(seed, scales[3], True) for seed in contrast_seeds]
            if contrast.get("enabled") else [],
            "exp3_baseline_runs": [run_seed(seed, scales[3]) for seed in contrast_seeds]
            if contrast.get("enabled") and not same_regime else [],
        }
        save_json(output / "stage0_manifest.json", manifest[model])
    save_json(experiment.output / "stage0_manifest.json", manifest)
    return manifest


if __name__ == "__main__":
    stage_cli(run, __doc__)
