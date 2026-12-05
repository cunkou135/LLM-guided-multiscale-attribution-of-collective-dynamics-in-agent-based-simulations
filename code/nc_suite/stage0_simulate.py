"""Stage 0: record native Fish and Covasim trajectories with separated seeds."""
import hashlib
from concurrent.futures import ProcessPoolExecutor
import multiprocessing
import json
import os
import sys
import time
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


class SimulationDeadlineExceeded(TimeoutError):
    """A bounded simulation was finalized before its last requested step."""


def simulate_one(config, output, seed, contrast=False, *, deadline=None):
    config["seed"] = seed
    runtime_path = os.environ.get("NC_SUITE_COVASIM_SITE_PACKAGES") if config["model"] == "covasim" else None
    fingerprint = hashlib.sha256(json.dumps([config, runtime_path], sort_keys=True).encode()).hexdigest()
    run_root = output / fingerprint[:24]
    config["output"]["directory"] = str(run_root.resolve())
    tables = list(_definitions(config["model"], config["model_version"]))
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
            if deadline is not None and time.monotonic() >= deadline:
                session.close("budget_limit")
                raise SimulationDeadlineExceeded(f"Budget reached at step {session.completed} of {config['steps']}")
            session.advance()
    finally:
        if not session.closed:
            session.close()
    if session.completed != config["steps"]:
        raise RuntimeError(f"Expected {config['steps']} updates, observed {session.completed}")
    return {"seed": seed, "run_id": session.meta["run_id"], "directory": str(session.out.resolve()),
            "contrast": contrast}


def _simulate_task(task):
    model,item,output,mode,noise,seed,scale,contrast = task
    config = read_yaml(root_path(item["config_path"]))
    config["steps"] = int(item["steps"])
    config["sampling"]["frequency"] = 1
    config["visualization"]["enabled"] = False
    for key in ("agent_states", "events", "model_states", "contacts"):
        config["logging"][key] = True
    if model == "fish":
        if mode == "smoke":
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
        if mode == "smoke":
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


def run(experiment):
    manifest = {}
    scales = {number: noise_scale(experiment.config, number) for number in (2, 3)}
    noise = experiment.config.get("noise", {})
    for model in experiment.models:
        item = experiment.config[model]
        output = experiment.directory(model)
        if model == "covasim" and not root_path(item["schema_path"]).is_file():
            write_covasim_schema(root_path(item["schema_path"]))

        from causal_discovery.v3_predictor import cpu_workers
        is_v3 = experiment.config.get("causal_discovery",{}).get("protocol_version") == "protocol_v3"
        default = (4 if model=="fish" else 3) if is_v3 else 1
        requested = experiment.config.get("parallel",{}).get("stage0",{}).get(model,default)
        workers = cpu_workers(min(int(requested),4 if model=="fish" else 3),
                              per_worker=1.5 if model=="fish" else 2.0)

        def jobs(seeds,scale,contrast=False):
            return [(model,item,output,experiment.mode,noise,seed,scale,contrast) for seed in seeds]

        contrast = item.get("regime_contrast", {})
        contrast_seeds = contrast.get("seeds", item["discovery_seeds"])
        if contrast.get("enabled") and (not contrast_seeds or len(set(contrast_seeds)) != len(contrast_seeds)
                                       or set(contrast_seeds) & set(item["heldout_test_seeds"])):
            raise ValueError(f"{model}: matched regime seeds must be unique and disjoint from held-out seeds")
        same_regime = scales[2] == scales[3] and contrast_seeds == item["discovery_seeds"]
        splits = {
            "discovery_runs": jobs(item["discovery_seeds"],scales[2]),
            "test_runs": jobs(item["heldout_test_seeds"],scales[2]),
            "contrast_runs": jobs(contrast_seeds,scales[3],True) if contrast.get("enabled") else [],
            "exp3_baseline_runs": jobs(contrast_seeds,scales[3]) if contrast.get("enabled") and not same_regime else [],
        }
        if workers > 1:
            for name in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS"):
                os.environ[name] = "1"
            with ProcessPoolExecutor(max_workers=workers,mp_context=multiprocessing.get_context("spawn")) as pool:
                manifest[model] = {name:list(pool.map(_simulate_task,rows)) for name,rows in splits.items()}
        else:
            manifest[model] = {name:list(map(_simulate_task,rows)) for name,rows in splits.items()}
        save_json(output / "stage0_manifest.json", manifest[model])
    save_json(experiment.output / "stage0_manifest.json", manifest)
    return manifest


if __name__ == "__main__":
    stage_cli(run, __doc__)
