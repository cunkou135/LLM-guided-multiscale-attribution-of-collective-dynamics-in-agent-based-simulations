"""Stage 5 / Experiment 1: structural calibration on four known dynamics."""
from itertools import combinations, permutations
import math

import networkx as nx
import numpy as np

from causal_discovery.pipeline import run_pipeline

from .baseline_estimators import ESTIMATORS
from .common import edge_record, read_json, save_json, stage_cli, write_table
from .stage4_baselines import fit_baseline


def benchmark(regime, budget):
    size, count, seed = budget["length"], budget["runs"], budget["seed"]
    flip = budget["xor_flip_probability"]
    truth = {
        "nonlinear_lag": {("X", "Y"): 2, ("Y", "Z"): 3},
        "xor_synergy": {("A", "Z"): 2, ("B", "Z"): 3},
        "redundancy_confound": {("C", "A"): 1, ("C", "B"): 1, ("A", "Y"): 2, ("B", "Y"): 2},
        "feedback_cycle_constant": {("X", "Y"): 1, ("Y", "X"): 2},
    }[regime]
    runs = {}
    for index in range(count):
        rng = np.random.default_rng(np.random.SeedSequence([seed, index]))
        n = size + 100
        a, b, c, noise = rng.normal(size=(4, n))
        if regime == "nonlinear_lag":
            x, y, z = a, np.zeros(n), np.zeros(n)
            for t in range(3, n):
                y[t] = .5 * y[t - 1] + 1.8 * np.sin(x[t - 2]) + .15 * b[t]
                z[t] = .3 * z[t - 1] + np.tanh(1.8 * y[t - 3]) + .15 * c[t]
            values = {"X": x, "Y": y, "Z": z, "Noise": noise}
        elif regime == "xor_synergy":
            a, b = rng.integers(0, 2, size=(2, n))
            z = np.zeros(n)
            z[3:] = a[1:-2] ^ b[:-3] ^ (rng.random(n - 3) < flip)
            values = {"A": a, "B": b, "Z": z, "Noise": noise}
        elif regime == "redundancy_confound":
            a[1:] = c[:-1] + .10 * a[1:]
            b[1:] = c[:-1] + .10 * b[1:]
            y = np.zeros(n)
            y[2:] = np.tanh(a[:-2] + b[:-2]) + .12 * noise[2:]
            values = {"A": a, "B": b, "C": c, "Y": y}
        else:
            x, y = np.zeros(n), np.zeros(n)
            for t in range(2, n):
                x[t] = .25 * x[t - 1] + .85 * np.tanh(1.6 * y[t - 2]) + .3 * a[t]
                y[t] = .25 * y[t - 1] + .85 * np.tanh(1.6 * x[t - 1]) + .3 * b[t]
            values = {"X": x, "Y": y, "Noise": noise, "Constant": np.ones(n)}
        runs[f"seed_{seed + index}"] = {key: value[100:] for key, value in values.items()}
    return runs, truth


def synthetic_graph(runs, regime):
    names = list(next(iter(runs.values())))
    scales = {key: ("macro" if key in {"Y", "Z"} else "micro") for key in names}
    return {
        "schema_version": "2.0", "synthetic": True, "run_ids": list(runs),
        "evidence_status": "synthetic_calibration_candidates",
        "nodes": [{"node_id": name, "indicator_id": name, "name": name, "scale": scales[name],
                   "phenomenon_id": regime, "mathematical_definition": f"Recorded scalar {name}.",
                   "units": "synthetic units"} for name in names],
        "edges": [edge_record(a, b, scales, semantic_rationale="Balanced candidate set independent of truth.")
                  for a, b in permutations(names, 2)],
        "demo_series": {name: {rid: {"values": values[name], "features": ["value"]}
                               for rid, values in runs.items()} for name in names},
    }


def joint_groups(graph):
    groups = {}
    for edge in graph["edges"]:
        for evidence in edge.get("evidence", []):
            if evidence["kind"] == "pid_joint":
                group = evidence["joint_group_id"]
                groups[group] = {"sources": evidence["joint_sources"], "target": edge["target"],
                                 "lags": [evidence["primary_lags"][a] for a in evidence["joint_sources"]]}
    return list(groups.values())


def evaluate(edges, joints, truth, true_joint):
    selected = {}
    for edge in edges:
        pair = (edge["source"], edge["target"])
        if pair[0] == pair[1]:
            continue
        if pair not in selected or edge["weight"] > selected[pair]["weight"]:
            selected[pair] = edge
    found, actual = set(selected), set(truth)
    matches = found & actual
    extra, missing = found - actual, actual - found
    reversed_count = sum((b, a) in extra for a, b in missing)
    added, missed = len(extra) - reversed_count, len(missing) - reversed_count
    precision = len(matches) / max(len(found), 1)
    recall = len(matches) / max(len(actual), 1)
    actual_graph = nx.DiGraph(list(actual))
    cycles = list(nx.simple_cycles(actual_graph))
    recovered_cycles = sum(all((cycle[index - 1], node) in found for index, node in enumerate(cycle))
                           for cycle in cycles)
    predicted_joints = {(frozenset(group["sources"]), group["target"]) for group in joints}
    known_joints = {true_joint} if true_joint else set()
    return {
        "Edge_F1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
        "Precision": precision, "Recall": recall, "SHD": added + missed + reversed_count,
        "Added": added, "Missed": missed, "Reversed": reversed_count,
        "Cycle_Recall": recovered_cycles / len(cycles) if cycles else None,
        "Lag_MAE": float(np.mean([abs(int(selected[pair]["lag"]) - truth[pair]) for pair in matches]))
        if matches else None,
        "Synergy_F1": (2 * len(predicted_joints & known_joints) / (len(predicted_joints) + len(known_joints)))
        if predicted_joints or known_joints else None,
        "Empirical_FDR": len(extra) / max(len(found), 1), "Predicted_Edges": len(found),
    }


def information_atoms(rows, regime):
    focus = {"xor_synergy": ({"A", "B"}, "Z"), "redundancy_confound": ({"A", "B"}, "Y")}.get(regime)
    if focus:
        matched = next((row for row in rows if set(row["sources"]) == focus[0] and row["target"] == focus[1]), None)
        if matched and matched.get("S_bits") is not None:
            return {"R_bits": matched["R_bits"], "U_bits": matched["U_a_bits"] + matched["U_b_bits"],
                    "S_bits": matched["S_bits"]}
    return {"R_bits": None, "U_bits": None, "S_bits": None}


def run(experiment):
    config = experiment.config
    budget = config["synthetic"]
    lag = config["causal_discovery"]["rnn"]["max_lag"]
    options = {"alpha": config["causal_discovery"]["decision"]["alpha"], **config["baseline_options"]}
    output = experiment.output / "exp1_synthetic"
    rows = []
    for regime in ("nonlinear_lag", "xor_synergy", "redundancy_confound", "feedback_cycle_constant"):
        runs, truth = benchmark(regime, budget)
        destination = output / regime
        joint = (frozenset({"A", "B"}), "Z") if regime == "xor_synergy" else None
        probability = budget["xor_flip_probability"]
        synergy = 1 + sum(p * math.log2(p) for p in (probability, 1 - probability) if p > 0)
        save_json(destination / "ground_truth.json", {
            "external_edges": [{"source": a, "target": b, "lag": delay} for (a, b), delay in truth.items()],
            "joint": [{"sources": sorted(joint[0]), "target": joint[1], "lags": [2, 3],
                       "noiseless_bits": 1, "population_bits_with_noise": synergy}] if joint else [],
            "design": budget,
        })
        graph = synthetic_graph(runs, regime)
        save_json(destination / "synthetic_series.json", graph)
        result = run_pipeline(destination / "synthetic_series.json", destination / "final_causal_graph.json",
                              config["causal_discovery"])
        final = result["graph"]
        metrics = evaluate([{**edge, "lag": edge["weight"]} for edge in final["edges"]],
                           joint_groups(final), truth, joint)
        pid_rows = read_json(destination / "final_causal_graph_audit/m4_pid_results.json")
        atoms = [{"sources": row["sources"], "target": row["target"], "R_bits": row.get("redundancy"),
                  "U_a_bits": row["unique"][row["sources"][0]], "U_b_bits": row["unique"][row["sources"][1]],
                  "S_bits": row.get("synergy")} for row in pid_rows if row.get("unique")]
        rows.append({"Regime": regime, "Method": "proposed", "Backend": "M1–M5", **metrics,
                     **information_atoms(atoms, regime)})
        for method in ESTIMATORS:
            if method not in config["baselines"]:
                continue
            result = fit_baseline(method, runs, lag, options=options)
            save_json(destination / f"{method}_graph.json", result)
            metrics = evaluate(result["edges"], result.get("joint", []), truth, joint)
            rows.append({"Regime": regime, "Method": method, "Backend": result["backend"], **metrics,
                         **information_atoms(result.get("atoms", []), regime)})
    write_table(experiment.output, "exp1_calibration_metrics", rows)


if __name__ == "__main__":
    stage_cli(run, __doc__)
