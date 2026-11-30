"""Stage 3: run M1–M5, the regime contrast, and four protocol ablations."""
from copy import deepcopy
from pathlib import Path

import numpy as np

from causal_discovery._common import ROLES, settings
from causal_discovery.m1_data import align_target
from causal_discovery.m3_granger import test_granger
from causal_discovery.m5_graph import integrate_graph
from causal_discovery.pipeline import run_pipeline

from .common import graph_entries, overlay, read_json, save_json, stage_cli, variant_dir

ABLATIONS = ("ablation_no_meso", "ablation_upward_only", "ablation_no_pid", "ablation_no_fdr")


def split_by_seed_order(config, run_ids, *, use_declared=True):
    """Assign roles from manifest seed order instead of random run UUID ordering."""
    cfg = settings(config)
    if not use_declared:
        cfg["split"]["run_roles"] = {}
    if cfg["split"]["run_roles"] or len(run_ids) < len(ROLES):
        return cfg
    fractions = np.array(cfg["split"]["fractions"])
    counts = np.ones(len(ROLES), dtype=int)
    for _ in range(len(run_ids) - len(ROLES)):
        counts[np.argmax(fractions * len(run_ids) - counts)] += 1
    roles = np.repeat(ROLES, counts)
    order = np.random.default_rng(cfg["random_seed"]).permutation(len(run_ids))
    cfg["split"]["run_roles"] = {run_ids[index]: str(role) for index, role in zip(order, roles)}
    return cfg


def subset(graph, *, nodes=None, directions=None, runs=None):
    copy = deepcopy(graph)
    if nodes is not None:
        copy["nodes"] = [node for node in copy["nodes"] if node["node_id"] in nodes]
        copy["edges"] = [edge for edge in copy["edges"] if {edge["source"], edge["target"]} <= nodes]
    if directions is not None:
        copy["edges"] = [edge for edge in copy["edges"] if edge["scale_direction"] in directions]
    if runs is not None:
        copy["run_ids"] = runs
        for node in copy["nodes"]:
            node["execution"] = {run: node["execution"][run] for run in runs}
    return copy


def replay_decision(graph, audit, destination, config):
    keys = {"data": "m1_data", "lags": "m2_lag_results", "granger": "m3_granger_results", "pid": "m4_pid_results"}
    values = {key: read_json(audit / f"{name}.json") for key, name in keys.items()}
    result = integrate_graph(graph, values["data"], values["lags"], values["granger"], values["pid"], config)
    save_json(destination, result["graph"])
    save_json(destination.with_name(destination.stem + "_audit") / "m5_decision_report.json",
              {**result["audit"], "earlier_stage_audit": str(audit)})


def pairwise_ablation(graph, upstream, destination, config):
    """Replay M2 and run the same M3 for every parent, controlling one BY family."""
    config = settings(config)
    audit = destination.with_name(destination.stem + "_audit")
    data = read_json(upstream / "m1_data.json")
    lags = read_json(upstream / "m2_lag_results.json")
    upstream_m3 = {(row["source"], row["target"]): row for row in read_json(upstream / "m3_granger_results.json")}
    granger = []
    slots = {}
    for lag in lags:
        target = lag["target"]
        parents = sorted({edge["source"] for edge in data["valid_edges"] if edge["target"] == target})
        if not parents:
            continue
        for index, source in enumerate(parents):
            slots.setdefault(index, set()).add((source, target))
            record = upstream_m3.get((source, target))
            if record is None:
                if lag["status"] == "invalid_data":
                    record = {"source": source, "target": target, "status": "inconclusive", "reason": lag["reason"]}
                else:
                    aligned = align_target(data, target, parents)
                    selected = lag["parent_lags"].get(source, []) if lag["parent_status"].get(source) == "estimated" else []
                    record = test_granger(
                        aligned["parents"][source], aligned["y"], selected,
                        primary_lag=lag["primary_lags"].get(source) if selected else None,
                        source=source, target=target, steps=aligned["steps"], config=config,
                    )
            granger.append(record)

    # M5 integrates the same correction family on one parent per target per replay.
    # Merge accepted external edges across replays, and retain self-memory once.
    results = []
    for index in sorted(slots) or [None]:
        pairs = slots.get(index, set())
        isolated = {**graph, "edges": [
            item for item in graph["edges"] if (item["source"], item["target"]) in pairs
        ]}
        results.append(integrate_graph(isolated, data, lags, granger, [], config))
    final = results[0]["graph"]
    final["edges"] += [edge for result in results[1:] for edge in result["graph"]["edges"]
                       if edge["source"] != edge["target"]]
    save_json(destination, final)
    save_json(audit / "m3_granger_results.json", granger)
    save_json(audit / "m5_decision_report.json", {
        "correction": results[0]["audit"]["correction"],
        "integration_passes": [result["audit"] for result in results],
        "earlier_stage_audit": str(upstream),
    })


def run_variant(output, config, stability_resamples):
    path = output / "executable_graph.json"
    graph = read_json(path)
    main_config = split_by_seed_order(config, graph["run_ids"])
    result = run_pipeline(path, output / "final_causal_graph.json", main_config)
    audit = Path(result["report"]["audit_directory"])
    contrast = output / "contrast_executable_graph.json"
    if contrast.is_file():
        contrast_config = split_by_seed_order(config, read_json(contrast)["run_ids"], use_declared=False)
        run_pipeline(contrast, output / "contrast_final_causal_graph.json", contrast_config)

    ablations = output / "ablations"
    nodes = {node["node_id"] for node in graph["nodes"] if node["scale"] != "meso"}
    run_pipeline(subset(graph, nodes=nodes), ablations / "ablation_no_meso_graph.json", main_config)
    run_pipeline(subset(graph, directions={"bottom_up"}), ablations / "ablation_upward_only_graph.json", main_config)
    pairwise_ablation(graph, audit, ablations / "ablation_no_pid_graph.json", main_config)
    replay_decision(graph, audit, ablations / "ablation_no_fdr_graph.json",
                    overlay(main_config, {"decision": {"correction": "none"}}))

    stability = []
    if len(graph["run_ids"]) > 1:
        for index, held in enumerate(graph["run_ids"][:stability_resamples]):
            runs = [run for run in graph["run_ids"] if run != held]
            destination = output / "seed_stability" / f"leave_one_out_{index:02d}.json"
            resample_config = split_by_seed_order(config, runs, use_declared=False)
            result = run_pipeline(subset(graph, runs=runs), destination, resample_config)
            stability.append({"left_out": held, **result["report"]})
    save_json(output / "seed_stability_index.json", stability)


def run(experiment):
    config = experiment.config["causal_discovery"]
    count = experiment.config["forecast"]["seed_stability_resamples"]
    for model in experiment.models:
        for entry in graph_entries(experiment, model):
            output = variant_dir(experiment, model, entry["index"])
            run_variant(output, config, count)


if __name__ == "__main__":
    stage_cli(run, __doc__)
