"""Configuration, artifact I/O and the common CLI for the eight stages."""
import argparse
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
import math

import yaml

from causal_discovery._common import read_json, save_json

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "nc_suite/configs/experiment_config.yaml"
DEFAULT_LLM_CONFIG = ROOT / "nc_suite/configs/llm_api.yaml"
SCALES = {"micro": 0, "meso": 1, "macro": 2}


def root_path(path):
    path = Path(path)
    return path if path.is_absolute() else ROOT / path


def read_yaml(path):
    with Path(path).open(encoding="utf-8-sig") as stream:
        data = yaml.safe_load(stream)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a YAML mapping")
    return data


def overlay(base, changes):
    result = deepcopy(base)
    for key, value in changes.items():
        result[key] = (
            overlay(result[key], value)
            if isinstance(value, dict) and isinstance(result.get(key), dict)
            else deepcopy(value)
        )
    return result


@dataclass(frozen=True)
class Experiment:
    config: dict
    mode: str
    models: tuple
    output: Path
    llm_path: Path

    def directory(self, model):
        return self.output / model


def load_experiment(path, llm_path, mode, models=None, noise_scale=None):
    config = read_yaml(path)
    base = config.pop("base_experiment", None)
    if base is not None:
        config = overlay(read_yaml(root_path(base)), config)
    if mode == "smoke":
        config = overlay(config, config["smoke_overrides"])
    noise = config.setdefault("noise", {})
    if noise_scale is not None:
        noise["overall_scale"] = noise_scale
    for key in ("overall_scale", "exp1_scale", "exp2_scale", "exp3_scale",
                "observational_noise_ratio", "covasim_daily_beta_sd"):
        value = noise.get(key)
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value) or value < 0):
            raise ValueError(f"noise.{key} must be a finite nonnegative number")
    if any(type(value) not in (int, float) or not math.isfinite(value) or value < 0
           for value in noise.get("sweep_scales", [])):
        raise ValueError("noise.sweep_scales must contain finite nonnegative numbers")
    models = tuple(models or config["models"])
    if not models or set(models) - {"fish", "covasim"} or len(set(models)) != len(models):
        raise ValueError("Select fish and/or covasim once each")
    for model in models:
        item = config[model]
        discovery, test = item["discovery_seeds"], item["heldout_test_seeds"]
        if not discovery or not test or len(set(discovery + test)) != len(discovery + test):
            raise ValueError(f"{model}: discovery/test seeds must be nonempty, unique and disjoint")
        if model == "fish" and read_yaml(root_path(item["config_path"]))["model_version"] == "fish-3.1":
            validate_capture_inputs(item)
    return Experiment(config, mode, models, root_path(config["results_dir"]) / mode, Path(llm_path))


def validate_capture_inputs(item):
    import hashlib
    from scenarios.protocol import load_scenario

    source = root_path(item["scenario_path"])
    expected = load_scenario("SCENARIO-FISH-001", version="2.0")["scenario_sha256"]
    if hashlib.sha256(source.read_bytes()).hexdigest() != expected:
        raise ValueError("fish-3.1 Stage 1 must use the pinned Fish 2.0 scenario")
    schema = read_json(root_path(item["schema_path"]))["tables"]
    expected_fields = {
        "agent_states": {"handling_steps_left"},
        "events": {"captured_fish_id", "capture_distance"},
        "model_states": {"captured_this_step", "captured_total"},
    }
    if any(not names <= schema.get(table, {}).get("fields", {}).keys()
           for table, names in expected_fields.items()):
        raise ValueError("fish-3.1 Stage 1 must use the capture and cooldown log schema")


def cli_parser(description, *, orchestrator=False):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--llm-config", type=Path, default=DEFAULT_LLM_CONFIG)
    parser.add_argument("--mode", choices=("smoke", "full"), default="full")
    parser.add_argument("--models", help="Comma-separated subset of models configured in YAML")
    parser.add_argument("--noise-scale", type=float, help="Set noise.overall_scale; per-experiment overrides still apply")
    if orchestrator:
        parser.add_argument("--skip-existing", action="store_true")
    return parser


def from_args(args):
    models = [part.strip() for part in args.models.split(",")] if args.models else None
    return load_experiment(args.config, args.llm_config, args.mode, models, args.noise_scale)


def stage_cli(run, description):
    args = cli_parser(description).parse_args()
    experiment = from_args(args)
    run(experiment)


def edge_record(source, target, scales, **metadata):
    difference = SCALES[scales[target]] - SCALES[scales[source]]
    direction = "bottom_up" if difference > 0 else "top_down" if difference < 0 else "intra_scale"
    return {
        "edge_id": f"{source}->{target}", "source": source, "target": target,
        "scale_direction": direction, "relation_type": "semantic_candidate", **metadata,
    }


def write_table(output, name, rows):
    import pandas as pd

    output.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(output / f"{name}.csv", index=False)
    save_json(output / f"{name}.json", rows)


def graph_entries(experiment, model):
    entries = read_json(experiment.directory(model) / "stage1_index.json")["graphs"]
    gate_file = experiment.output / "stage1_gate.json"
    if experiment.config.get("require_stage1_approval") and gate_file.is_file():
        gate = read_json(gate_file)
        if gate.get("approved"):
            chosen = gate["selected_variants"].get(model, [entry["index"] for entry in entries])
            return [entry for entry in entries if entry["index"] in chosen]
    return entries


def variant_dir(experiment, model, index):
    root = experiment.directory(model)
    return root if index == 0 else root / "llm_repeats" / f"graph_{index:03d}"
