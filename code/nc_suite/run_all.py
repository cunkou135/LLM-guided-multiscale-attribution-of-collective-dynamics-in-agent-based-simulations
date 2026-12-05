"""Run the Nature Communications experiment suite, stages 0 through 7."""
import hashlib
import importlib
import json
import time
from pathlib import Path

from .common import cli_parser, from_args, graph_entries, read_json, save_json, variant_dir

STAGES = (
    "stage0_simulate", "stage1_semantic_graph", "stage2_execute_indicators",
    "stage3_causal_mining", "stage4_baselines", "stage5_exp1_calibration",
    "stage6_exp2_forecast_eval", "stage7_exp3_mechanisms",
)
TABLE_STAGES = {
    5: ("exp1_calibration_metrics", "exp1_length_scaling", "exp1_seed_scaling", "exp1_noise_sweep",
        "exp1_spurious_edge_stress"),
    6: ("exp2_forecasting_comparison", "exp2_multi_horizon_forecast", "exp2_paired_seed_errors", "exp2_noise_sweep"),
    7: ("exp3_evidence_funnel", "exp3_sensitivity", "exp3_all_candidate_evidence"),
}


def configurations(experiment, stage):
    values = {"mode": experiment.mode, "models": experiment.models, "experiment": experiment.config}
    if stage in (2, 3, 4, 6, 7):
        values["frozen_graphs"] = [
            [read_json(experiment.directory(model) / "stage1_index.json").get("cache_key"),
             [entry["index"] for entry in graph_entries(experiment, model)]]
            for model in experiment.models
        ]
    if experiment.config["causal_discovery"].get("protocol_version") == "protocol_v3":
        from causal_discovery._common import sha256
        root = Path(__file__).resolve().parent
        modules = [root/STAGES[stage]]
        if stage in (3,5,6,7):
            modules.extend(root.parent/"causal_discovery"/n for n in ("protocol_v3.py","v3_predictor.py","m1_data.py","_common.py"))
        if stage in (5,7):
            modules.append(root/f"stage{stage}_protocol_v3.py")
        values["code"] = {p.name:sha256(p if p.suffix else p.with_suffix(".py")) for p in modules}
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode("utf-8")).hexdigest()


def expected(experiment, stage):
    v3 = experiment.config["causal_discovery"].get("protocol_version") == "protocol_v3"
    if stage == 5 and v3:
        return [experiment.output / file for file in ("exp1_v3_validation.csv","exp1_v3_validation.json",
                 "exp1_v3_trials.csv","exp1_v3_trials.json","exp1_v3_timing.json")]
    if stage in TABLE_STAGES:
        paths = [experiment.output / f"{name}{ext}" for name in TABLE_STAGES[stage] for ext in (".csv", ".json")]
        if stage == 6:
            paths.append(experiment.output / "exp2_heldout_curves.parquet")
        if stage == 7:
            extras = ["exp3_falsified_hypotheses.json"]
            if v3:
                extras += ["exp3_cross_scale_paths.csv","exp3_cross_scale_paths.json"]
            if "fish" in experiment.models:
                extras.append("exp3_fish_regime_contrast.json")
                extras.append("exp3_fish_regime_contrast.csv")
            if "covasim" in experiment.models:
                extras.append("exp3_covasim_intervention_shift.json")
                extras.extend(("exp3_covasim_policy_contrast.csv", "exp3_covasim_policy_contrast.json"))
            paths += [experiment.output / file for file in extras]
        return paths
    files = {0: "stage0_manifest.json", 1: "stage1_index.json",
             2: "execution_funnel.json", 3: "final_causal_graph.json"}
    if stage == 3 and v3:
        from .stage3_causal_mining import V3_ABLATIONS
        return [
            variant_dir(experiment,model,entry["index"])/file
            for model in experiment.models for entry in graph_entries(experiment,model)
            for file in ("final_causal_graph.json","seed_stability_index.json",
                         "final_causal_graph_audit/v3_evidence.json",
                         *(f"ablations/{name}_graph.json" for name in V3_ABLATIONS))
        ]
    if stage in (2, 3):
        return [variant_dir(experiment, model, entry["index"]) / files[stage]
                for model in experiment.models for entry in graph_entries(experiment, model)]
    if stage in files:
        return [experiment.directory(model) / files[stage] for model in experiment.models]
    baseline_paths = [experiment.directory(model) / "baselines" / f"{method}_graph.json"
            for model in experiment.models for method in experiment.config["baselines"]
            if method in {"var_granger", "pcmci_plus", "dynotears", "clstm", "surd"}]

    if stage == 4 and v3:
        baseline_paths += [variant_dir(experiment,model,entry["index"])/"baselines"/f"{method}_graph.json"
          for model in experiment.models for entry in graph_entries(experiment,model)
          for method in experiment.config["baselines"] if method in {"stage1_plus_var","stage1_plus_pcmci"}]
    return baseline_paths


def stage1_gate(experiment, approve):
    from .stage1_viewer import run as viewer

    indexes = {model: read_json(experiment.directory(model) / "stage1_index.json")
               for model in experiment.models}
    fingerprints = {model: index["cache_key"] for model, index in indexes.items()}
    defaults = {model: [entry["index"] for entry in index["graphs"]] for model, index in indexes.items()}
    path = experiment.output / "stage1_gate.json"
    state = read_json(path) if path.is_file() else {}
    frozen = state.get("graph_fingerprints", {})
    if any(frozen.get(model) != key for model, key in fingerprints.items()):
        state = {"approved": False, "selected_variants": defaults, "graph_fingerprints": fingerprints}
    state["notes"] = "Inspect stage1_viewer.html, optionally edit selected_variants, then re-run with --approve-stage1"
    for model, available in defaults.items():
        selected = state["selected_variants"].setdefault(model, available)
        if (not isinstance(selected, list) or not selected or any(type(i) is not int for i in selected)
                or not set(selected) <= set(available) or len(set(selected)) != len(selected)):
            raise ValueError(f"Invalid stage1_gate.json selection for {model}: choose from {available}")
    viewer(experiment)
    if approve:
        state["approved"] = True
    save_json(path, state)
    if not state["approved"]:
        print("Stage 1 inspection pending. Resume after inspection:", flush=True)
        print(f'python -m nc_suite.run_all --mode full --llm-config "{experiment.llm_path}" --approve-stage1',
              flush=True)
    return state["approved"]


def run(experiment, stages=tuple(range(8)), skip_existing=False, approve_stage1=False):
    if "reuse_inputs" in experiment.config:
        if set(stages) & {0,1,2}:
            raise ValueError("The frozen-input configuration only runs Stages 3–7")
        if set(stages) & {3,4,6,7}:
            from .reuse_v3 import prepare
            prepare(experiment)
    gate_required = experiment.mode == "full" and experiment.config.get("require_stage1_approval", False)
    if 1 in stages:
        print(f"Stage 1: {STAGES[1]}", flush=True)
        importlib.import_module(f"nc_suite.{STAGES[1]}").run(experiment)
        if not gate_required:
            from .stage1_viewer import run as viewer
            viewer(experiment)
    if gate_required and set(stages) & {1, 2, 3, 4, 6, 7}:
        if not stage1_gate(experiment, approve_stage1):
            return
    for stage in stages:
        if stage == 1:
            continue
        name = STAGES[stage]
        marker = experiment.output / ".completed" / f"{stage}.json"
        key = configurations(experiment, stage)
        artifacts = expected(experiment, stage)
        if (skip_existing and marker.is_file() and read_json(marker).get("key") == key
                and all(path.is_file() and path.stat().st_size for path in artifacts)):
            print(f"Stage {stage}: {name} (existing)", flush=True)
            continue
        print(f"Stage {stage}: {name}", flush=True)
        started = time.monotonic()
        importlib.import_module(f"nc_suite.{name}").run(experiment)
        if any(not path.is_file() or not path.stat().st_size for path in artifacts):
            missing = [str(path) for path in artifacts if not path.is_file() or not path.stat().st_size]
            raise RuntimeError(f"Stage {stage} did not produce {missing}")
        save_json(marker, {"key": key, "stage": stage})
        print(f"Stage {stage} completed in {time.monotonic() - started:.1f}s", flush=True)
    for stage, names in TABLE_STAGES.items():
        if stage in stages:
            if stage == 5 and experiment.config["causal_discovery"].get("protocol_version") == "protocol_v3":
                names = ("exp1_v3_validation","exp1_v3_trials")
            for name in names:
                print(f"{name}: {(experiment.output / (name + '.csv')).resolve()}", flush=True)


def main():
    parser = cli_parser(__doc__, orchestrator=True)
    parser.add_argument("--stages", default="0,1,2,3,4,5,6,7")
    parser.add_argument("--approve-stage1", action="store_true", help="Approve the frozen Stage 1 graph selection")
    args = parser.parse_args()
    try:
        stages = sorted(set(int(part) for part in args.stages.split(",")))
    except ValueError:
        parser.error("--stages must be comma-separated integers from 0 to 7")
    if not stages or any(stage not in range(len(STAGES)) for stage in stages):
        parser.error("--stages must be comma-separated integers from 0 to 7")
    run(from_args(args), stages, args.skip_existing, args.approve_stage1)


if __name__ == "__main__":
    main()
