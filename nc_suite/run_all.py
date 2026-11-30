"""Run the Nature Communications experiment suite, stages 0 through 7."""
import hashlib
import importlib
import json
import time

from .common import cli_parser, from_args, read_json, save_json

STAGES = (
    "stage0_simulate", "stage1_semantic_graph", "stage2_execute_indicators",
    "stage3_causal_mining", "stage4_baselines", "stage5_exp1_calibration",
    "stage6_exp2_forecast_eval", "stage7_exp3_mechanisms",
)
TABLE_STAGES = {
    5: "exp1_calibration_metrics", 6: "exp2_forecasting_comparison", 7: "exp3_evidence_funnel",
}


def configurations(experiment, stage):
    # Do not persist LLM configuration contents or any detected API key.
    values = {"mode": experiment.mode, "models": experiment.models, "experiment": experiment.config}
    if stage >= 1 and experiment.mode == "full" and experiment.llm_path.is_file():
        stat = experiment.llm_path.stat()
        values["llm_configuration"] = [str(experiment.llm_path.resolve()), stat.st_mtime_ns, stat.st_size]
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode("utf-8")).hexdigest()


def expected(experiment, stage):
    if stage in TABLE_STAGES:
        name = TABLE_STAGES[stage]
        paths = [experiment.output / f"{name}{ext}" for ext in (".csv", ".json")]
        if stage == 7:
            extras = ["exp3_falsified_hypotheses.json"]
            if "fish" in experiment.models:
                extras.append("exp3_fish_regime_contrast.json")
            if "covasim" in experiment.models:
                extras.append("exp3_covasim_intervention_shift.json")
            paths += [experiment.output / file for file in extras]
        return paths
    files = {0: "stage0_manifest.json", 1: "stage1_index.json",
             2: "execution_funnel.json", 3: "final_causal_graph.json"}
    if stage in files:
        return [experiment.directory(model) / files[stage] for model in experiment.models]
    return [experiment.directory(model) / "baselines" / f"{method}_graph.json"
            for model in experiment.models for method in experiment.config["baselines"]
            if method in {"var_granger", "pcmci_plus", "dynotears", "clstm", "surd"}]


def run(experiment, stages=tuple(range(8)), skip_existing=False):
    for stage in stages:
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
    for stage, name in TABLE_STAGES.items():
        path = experiment.output / f"{name}.csv"
        if stage in stages or path.is_file():
            print(f"{name}: {path.resolve()}", flush=True)


def main():
    parser = cli_parser(__doc__, orchestrator=True)
    parser.add_argument("--stages", default="0,1,2,3,4,5,6,7")
    args = parser.parse_args()
    try:
        stages = sorted(set(int(part) for part in args.stages.split(",")))
    except ValueError:
        parser.error("--stages must be comma-separated integers from 0 to 7")
    if not stages or any(stage not in range(len(STAGES)) for stage in stages):
        parser.error("--stages must be comma-separated integers from 0 to 7")
    run(from_args(args), stages, args.skip_existing)


if __name__ == "__main__":
    main()
