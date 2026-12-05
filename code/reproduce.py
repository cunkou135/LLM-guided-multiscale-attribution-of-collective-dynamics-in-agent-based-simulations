"""Run the paper pipeline using the bundled, offline Stage 1 graphs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from nc_suite.common import load_experiment, read_json, save_json
from nc_suite.indicator_policy import prepare
from nc_suite.run_all import run
from stage1_graph_generation.graph import schema_tables

ROOT = Path(__file__).resolve().parent
ASSETS = ("stage1_semantic_graph.json","camp_b_llm_cot_graph.json","camp_b_llm_pairwise_graph.json")


def validate_bundle(experiment):
    bundles = {}
    for model in experiment.models:
        base = ROOT / "frozen_stage1" / model
        data = {file:(base/file).read_bytes() for file in ASSETS}
        graph = json.loads(data[ASSETS[0]])
        ids = {n["node_id"] for n in graph["nodes"]}
        for name in ASSETS[1:]:
            comparison = json.loads(data[name])
            if any({e["source"],e["target"]} - ids for e in comparison["edges"]):
                raise ValueError(f"{model}: Camp B graph references an unknown endpoint")
        if set(graph["macro_node_map"].values()) - ids:
            raise ValueError(f"{model}: unknown target mapping")
        schema = schema_tables(read_json(ROOT/experiment.config[model]["schema_path"]))
        for node in graph["nodes"]:
            if node.get("python_code"):
                prepare(node["python_code"],node,schema)
        bundles[model] = data
    return bundles


def install_bundle(experiment,bundles):
    for model,files in bundles.items():
        target = experiment.directory(model)
        target.mkdir(parents=True,exist_ok=True)
        fingerprint=sha256()
        for name,blob in sorted(files.items()):
            fingerprint.update(name.encode()+b"\x00"+sha256(blob).digest())
            destination=target/name
            if destination.exists() and destination.read_bytes()!=blob:
                raise FileExistsError(f"Frozen artifact conflicts with existing output: {destination}")
            if not destination.exists():
                with destination.open("xb") as stream:
                    stream.write(blob)
        graph=json.loads(files[ASSETS[0]])
        entry={"index":0,"profile":graph.get("profile","frozen"),"repeat_idx":0}
        index={"graphs":[entry],"cache_key":fingerprint.hexdigest()}
        destination=target/"stage1_index.json"
        if destination.exists() and read_json(destination)!=index:
            raise FileExistsError(f"Frozen index conflicts with existing output: {destination}")
        if not destination.exists():
            save_json(destination,index)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true",help="validate embedded Stage 1 graphs and imports")
    parser.add_argument("--skip-existing",action="store_true")
    parser.add_argument("--with-sensitivity",action="store_true",help="also run the four Exp 1 sensitivity tables")
    parser.add_argument("--with-comparators",action="store_true",help="recompute v2 and five Exp 1 comparison methods")
    args=parser.parse_args()
    exp=load_experiment(ROOT/"nc_suite/configs/experiment_config_reproduction.yaml",
                        ROOT/"configs/offline_llm.yaml","full")
    from nc_suite.stage0_simulate import covasim_python
    interpreter=Path(covasim_python(exp.config["covasim"]["covasim_python"]))
    if not interpreter.is_file():
        raise FileNotFoundError(f"Missing Covasim Python: {interpreter}")
    import subprocess
    probe = subprocess.run([str(interpreter),"-B","-c","import importlib.util; print(importlib.util.find_spec('covasim') is not None)"],
                           capture_output=True,text=True,check=True)
    if probe.stdout.strip() != "True":
        raise RuntimeError(f"Covasim is not installed in {interpreter}")
    bundles=validate_bundle(exp)
    if args.check:
        from importlib import import_module

        for module in ("stage0_simulate","stage2_execute_indicators","stage3_causal_mining","stage4_baselines",
                       "stage5_exp1_calibration","stage6_exp2_forecast_eval","stage7_exp3_mechanisms","v3_sensitivity"):
            import_module("nc_suite."+module)
        print(f"Offline bundle validated: {', '.join(bundles)}. No simulation was started.")
        return
    install_bundle(exp,bundles)
    print("Stage 1: loaded frozen Fish 0 and Covasim 0 graphs and Camp B comparisons",flush=True)
    run(exp,stages=(0,2,3,4,5,6,7),skip_existing=args.skip_existing)
    if args.with_sensitivity:
        from nc_suite.v3_sensitivity import run as run_sensitivity
        scratch=exp.output/"sensitivity_work"
        scratch.mkdir(parents=True,exist_ok=True)
        names=("exp1_length_scaling","exp1_seed_scaling","exp1_noise_sweep","exp1_spurious_edge_stress")
        paths=[exp.output/(name+ext) for name in names for ext in (".csv",".json")]
        if not (args.skip_existing and all(p.is_file() for p in paths)):
            from causal_discovery.v3_predictor import cpu_workers
            run_sensitivity(exp,scratch,cpu_workers(exp.config["causal_discovery"]["v3"]["cpu_workers"]))
    if args.with_comparators:
        names=("exp1_recomputed_comparison_trials","exp1_recomputed_comparison")
        paths=[exp.output/(name+ext) for name in names for ext in (".csv",".json")]
        if not (args.skip_existing and all(p.is_file() for p in paths)):
            from reproduce_comparators import run as run_comparators
            run_comparators(exp)


if __name__=="__main__":
    main()
