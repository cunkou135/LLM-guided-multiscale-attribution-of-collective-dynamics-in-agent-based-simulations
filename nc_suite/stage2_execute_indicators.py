"""Stage 2: execute projections and export matched native comparison series."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd

from simulations.common.trajectory_api import Trajectory
from stage1_graph_generation.graph import schema_tables

from .common import ROOT, edge_record, graph_entries, read_json, read_yaml, root_path, save_json, stage_cli, variant_dir
from .indicator_policy import prepare
from .indicators import LAYERS, measure, specification
from .noise import noise_scale
from .stage1_semantic_graph import LAYER_STATE


def execute_node(node, records, schema, output, options):
    iid = node["node_id"]
    try:
        if not options["allow_auto_execute"]:
            raise ValueError("Automatic indicator execution is disabled in the experiment configuration")
        if not node.get("python_code"):
            raise ValueError(node.get("failure_reason", "No implementation"))
        prepare(node["python_code"], node, schema_tables(schema))
    except (ValueError, SyntaxError, TypeError) as error:
        failure = {"status": "failed", "error_type": type(error).__name__, "error": str(error)}
        return iid, {"code_valid": False, "runs": {r["run_id"]: failure for r in records}}

    work = output / "execution" / iid
    request = work / "request.json"
    save_json(request, {"node": node, "runs": records, "schema": schema, "output": str(output.resolve())})
    for record in records:
        (work / f'{record["run_id"]}.json').unlink(missing_ok=True)
    keep = {"SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA",
            "APPDATA", "PROGRAMDATA", "CONDA_PREFIX", "VIRTUAL_ENV", "PYTHONPATH", "LD_LIBRARY_PATH"}
    env = {key: value for key, value in os.environ.items() if key.upper() in keep}
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", PYTHONUTF8="1",
               PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1")
    error = None
    try:
        with (work / "stderr.log").open("wb") as stderr:
            proc = subprocess.run([sys.executable, "-m", "nc_suite.indicator_worker", str(request.resolve())],
                                  cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=stderr,
                                  timeout=options["timeout_seconds"], check=False)
        if proc.returncode:
            error = (work / "stderr.log").read_text(encoding="utf-8", errors="replace")[-1600:]
    except subprocess.TimeoutExpired:
        error = "Indicator timeout"
    except OSError as exc:
        error = str(exc)
    reports = {}
    for record in records:
        rid = record["run_id"]
        report_path = work / f"{rid}.json"
        reports[rid] = read_json(report_path) if report_path.is_file() else {
            "status": "failed", "error_type": "subprocess_failure", "error": error or "Missing worker result",
        }
    return iid, {"code_valid": True, "runs": reports}


def executable_graph(graph, reports, records, noise):
    runs = [item["run_id"] for item in records]
    nodes = []
    for raw in graph["nodes"]:
        iid = raw["node_id"]
        execution = {rid: reports[iid]["runs"][rid] for rid in runs}
        if not all(report["status"] == "success" for report in execution.values()):
            continue
        node = {key: deepcopy(value) for key, value in raw.items() if key != "python_code"}
        node.update(indicator_id=iid, execution=execution)
        nodes.append(node)
    scales = {node["node_id"]: node["scale"] for node in nodes}
    edges = []
    for raw in graph["edges"]:
        a, b = raw["source"], raw["target"]
        if a in scales and b in scales:
            edges.append({**edge_record(a, b, scales), **raw,
                          "scale_direction": edge_record(a, b, scales)["scale_direction"]})
    return {"schema_version": "2.0", "run_ids": runs, "nodes": nodes, "edges": edges,
            "observation_noise": {"multiplier": noise, "seeds": {r["run_id"]: r["seed"] for r in records}},
            "evidence_status": "executable_semantic_candidates"}


def raw_columns(trajectory, model, steps):
    if model == "fish":
        fields = ["x", "y", "heading", "vx", "vy", "fright", "remaining"]
        state = trajectory.read("agent_states", columns=["step", "role", *fields])
        states = state.loc[state.role.eq("fish")].groupby("step")
        events = trajectory.read("events", columns=["step", "role"])
        events = events.loc[events.role.eq("fish")]
    else:
        fields = ["exposed", "symptomatic", "tested", "diagnosed", "quarantined", "recovered"]
        state = trajectory.read("agent_states", columns=["step", *fields])
        states = state.groupby("step")
        events = trajectory.read("events", columns=["step"])
    # Frozen small raw summary dictionary, independent of any graph or held-out values.
    means = states[fields].mean().reindex(steps)
    deviations = states[fields[:2]].std(ddof=0).reindex(steps)
    counts = events.groupby("step").size().reindex(steps, fill_value=0).rename("raw_event_count")
    return means.add_prefix("raw_mean_").join(deviations.add_prefix("raw_sd_")).join(counts)


def shared_series(model, records, targets):
    results = []
    for split, members in records.items():
        for record in members:
            path = Path(record["directory"])
            trajectory = Trajectory(path)
            state = trajectory.read("model_states", columns=["step"] + (["simulation_day"] if model == "covasim" else []))
            steps = pd.Index(sorted(state.step.unique()), name="step")
            parameters = read_yaml(path / "resolved_config.yaml")["parameters"]
            config = {"steps": steps.to_list(), **parameters.get("fish", {})}
            raw = raw_columns(trajectory, model, steps)
            extras = [f"layer_{layer}_contacts" for layer in LAYERS] if model == "covasim" else []
            layer_states = trajectory.read("agent_states", columns=LAYER_STATE) if extras else None
            for name in [*targets, *extras]:
                table, columns = specification(name)
                source = trajectory.read(table, columns=columns)
                raw[name] = measure(name, source, config, layer_states).set_index("step").value
            if model == "covasim":
                raw["simulation_day"] = state.set_index("step").simulation_day
            raw.insert(0, "seed", record["seed"])
            raw.insert(0, "Noise_Scale", record.get("Noise_Scale", 1.0))
            raw.insert(0, "split", split)
            raw.insert(0, "run_id", record["run_id"])
            results.append(raw.reset_index())
    return pd.concat(results, ignore_index=True)


def run(experiment):
    for model in experiment.models:
        model_dir = experiment.directory(model)
        item = experiment.config[model]
        records = read_json(model_dir / "stage0_manifest.json")
        all_runs = list({record["run_id"]: record for members in records.values() for record in members}.values())
        save_path = model_dir / "stage2_shared_series.parquet"
        shared = shared_series(model, records, item["macro_targets"])
        shared.to_parquet(save_path, index=False)
        schema = read_json(root_path(item["schema_path"]))
        options = experiment.config["stage2_execution"]
        ratio = experiment.config.get("noise", {}).get("observational_noise_ratio", 0)
        for entry in graph_entries(experiment, model):
            output = variant_dir(experiment, model, entry["index"])
            graph = read_json(output / "stage1_semantic_graph.json")
            with ThreadPoolExecutor(max_workers=options.get("workers", 3)) as pool:
                reports = dict(pool.map(lambda node: execute_node(node, all_runs, schema, output, options),
                                        graph["nodes"]))
            funnel = {"nodes": reports, "splits": {key: [r["run_id"] for r in split] for key, split in records.items()}}
            save_json(output / "execution_funnel.json", funnel)
            save_json(output / "executable_graph.json", executable_graph(
                graph, reports, records["discovery_runs"], ratio * noise_scale(experiment.config, 2)))
            for name, bucket in (("contrast", "contrast_runs"), ("exp3_baseline", "exp3_baseline_runs")):
                destination = output / f"{name}_executable_graph.json"
                if records.get(bucket):
                    save_json(destination, executable_graph(
                        graph, reports, records[bucket], ratio * noise_scale(experiment.config, 3)))
                else:
                    destination.unlink(missing_ok=True)


if __name__ == "__main__":
    stage_cli(run, __doc__)
