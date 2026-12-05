"""Stage 5 / Experiment 1: structural calibration on four known dynamics."""
from itertools import permutations
import math

import networkx as nx
import numpy as np

from causal_discovery.pipeline import run_pipeline

from .baseline_estimators import ESTIMATORS
from .common import edge_record, read_json, save_json, stage_cli, write_table
from .noise import noise_scale
from .stage4_baselines import fit_baseline


def benchmark(regime, budget, scale=1.0, observational_ratio=0.0):
    size, count, seed = budget["length"], budget["runs"], budget["seed"]
    flip = min(.45, budget["xor_flip_probability"] * scale)
    truth = {
        "pure_null": {},
        "strong_ar_smooth": {("X","Y"): 2},
        "high_collinear_parents": {(src,"Y"): 2 for src in ("A","B","C")},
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
        if regime == "pure_null":
            values = {}
            for name, innovations in zip(("A","B","C","Y"), (a,b,c,noise)):
                series = innovations.copy()
                for t in range(1,n):
                    series[t] += 0.65*series[t-1]
                values[name] = series
        elif regime == "strong_ar_smooth":
            y = np.zeros(n)
            for t in range(2,n):
                y[t] = 0.995*y[t-1] + 0.12*a[t-2] + 0.03*scale*b[t]
            values = {"X":a,"Y":y,"Noise":c}
        elif regime == "high_collinear_parents":
            # Independent contemporaneous common driver; no lagged edges among sources.
            shared = rng.normal(size=n)
            a,b,c = [shared + 0.15*innovation for innovation in (a,b,c)]
            y = noise*0.12*scale
            y[2:] += np.tanh((a[:-2]+b[:-2]+c[:-2])/3)
            values = {"A":a,"B":b,"C":c,"Y":y}
        elif regime == "nonlinear_lag":
            x, y, z = a, np.zeros(n), np.zeros(n)
            for t in range(3, n):
                y[t] = .5 * y[t - 1] + 1.8 * np.sin(x[t - 2]) + .15 * scale * b[t]
                z[t] = .3 * z[t - 1] + np.tanh(1.8 * y[t - 3]) + .15 * scale * c[t]
            values = {"X": x, "Y": y, "Z": z, "Noise": noise}
        elif regime == "xor_synergy":
            a, b = rng.integers(0, 2, size=(2, n))
            z = np.zeros(n)
            z[3:] = a[1:-2] ^ b[:-3] ^ (rng.random(n - 3) < flip)
            values = {"A": a, "B": b, "Z": z, "Noise": noise}
        elif regime == "redundancy_confound":
            a[1:] = c[:-1] + .10 * scale * a[1:]
            b[1:] = c[:-1] + .10 * scale * b[1:]
            y = np.zeros(n)
            y[2:] = np.tanh(a[:-2] + b[:-2]) + .12 * scale * noise[2:]
            values = {"A": a, "B": b, "C": c, "Y": y}
        else:
            x, y = np.zeros(n), np.zeros(n)
            for t in range(2, n):
                x[t] = .25 * x[t - 1] + .85 * np.tanh(1.6 * y[t - 2]) + .3 * scale * a[t]
                y[t] = .25 * y[t - 1] + .85 * np.tanh(1.6 * x[t - 1]) + .3 * scale * b[t]
            values = {"X": x, "Y": y, "Noise": noise, "Constant": np.ones(n)}
        runs[f"seed_{seed + index}"] = {
            key: value[100:] + scale * observational_ratio * value[100:].std() * rng.standard_normal(size)
            if observational_ratio else value[100:] for key, value in values.items()
        }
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


def joint_groups(graph, *, include_joint_predictive=False):
    if graph.get("protocol_version") == "protocol_v3":
        return [g for g in graph.get("joint_groups",[]) if include_joint_predictive or g["synergistic_interaction"]]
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


REGIMES = ("nonlinear_lag", "xor_synergy", "redundancy_confound", "feedback_cycle_constant")


def summarize(rows, group_keys):
    groups = {}
    for row in rows:
        groups.setdefault(tuple(row[key] for key in group_keys), []).append(row)
    summaries = []
    values = ("Edge_F1", "Precision", "Recall", "SHD", "Added", "Missed", "Reversed", "Cycle_Recall",
              "Lag_MAE", "Synergy_F1", "Empirical_FDR", "Predicted_Edges", "R_bits", "U_bits", "S_bits")
    for key, items in groups.items():
        row = {**dict(zip(group_keys, key)), "Scope": "summary", "Trials": len(items),
               "Backend": items[0]["Backend"], "Theoretical_Synergy_Bits": items[0]["Theoretical_Synergy_Bits"]}
        for field in values:
            measured = [item[field] for item in items if item.get(field) is not None]
            row[field] = float(np.mean(measured)) if measured else None
            row[f"{field}_Mean"] = row[field]
            row[f"{field}_Std"] = float(np.std(measured, ddof=1)) if len(measured) > 1 else None
            row[f"{field}_N"] = len(measured)
        summaries.append(row)
    return rows + summaries


def run(experiment):
    if experiment.config["causal_discovery"].get("protocol_version") == "protocol_v3":
        from .stage5_protocol_v3 import run as validate
        return validate(experiment)
    config = experiment.config
    budget = config["synthetic"]
    base_scale = noise_scale(config, 1)
    lag = config["causal_discovery"]["rnn"]["max_lag"]
    options = {"alpha": config["causal_discovery"]["decision"]["alpha"], **config["baseline_options"]}
    ratio = (config.get("noise", {}).get("observational_noise_ratio", 0.0)
             if budget.get("observational_noise", False) else 0.0)
    output = experiment.output / "exp1_synthetic"
    methods = [method for method in ESTIMATORS if method in config["baselines"]]
    memo = {}

    def evaluate_case(regime, run_count, length, scale, trial=0, false_ratio=None):
        key = (regime, run_count, length, scale, trial, false_ratio)
        if key in memo:
            return memo[key]
        seed = budget["seed"] if trial == 0 else int(
            np.random.SeedSequence([budget["seed"], trial, 17011]).generate_state(1)[0])
        design = {**budget, "seed": seed, "length": length, "runs": run_count}
        runs, truth = benchmark(regime, design, scale, ratio)
        destination = output / regime / f"r{run_count}_t{length}_trial{trial}_noise{scale:.17g}"
        if false_ratio is not None:
            destination = destination / f"spurious_{false_ratio:.4g}"
        joint = (frozenset({"A", "B"}), "Z") if regime == "xor_synergy" else None
        probability = min(.45, budget["xor_flip_probability"] * scale)
        synergy = 1 + sum(p * math.log2(p) for p in (probability, 1 - probability) if p > 0)
        graph = synthetic_graph(runs, regime)
        metadata = {"Regime": regime, "Runs": run_count, "Length": length, "Trial": trial,
                    "Trial_Seed": seed, "Noise_Scale": scale, "Scope": "replicate",
                    "Theoretical_Synergy_Bits": synergy if joint else None}
        if false_ratio is not None:
            truth_pairs = set(truth)
            false_edges = [e for e in graph["edges"] if (e["source"], e["target"]) not in truth_pairs]
            rng = np.random.default_rng(np.random.SeedSequence([seed, 90943]))
            chosen = set(rng.permutation(len(false_edges))[:math.floor(false_ratio * len(false_edges) + .5)])
            graph["edges"] = [e for e in graph["edges"] if (e["source"], e["target"]) in truth_pairs]
            graph["edges"] += [e for i, e in enumerate(false_edges) if i in chosen]
            metadata.update(Spurious_Ratio=false_ratio, Candidate_False_Edges=len(chosen),
                            Available_False_Candidates=len(false_edges))
        save_json(destination / "ground_truth.json", {
            "external_edges": [{"source": a, "target": b, "lag": delay} for (a, b), delay in truth.items()],
            "joint": [{"sources": sorted(joint[0]), "target": joint[1], "lags": [2, 3],
                       "noiseless_bits": 1, "population_bits_with_noise": synergy}] if joint else [],
            "design": {**design, "Noise_Scale": scale, "observational_noise_ratio": ratio},
        })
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
        rows = [{**metadata, "Method": "proposed", "Backend": "M1–M5", **metrics,
                 **information_atoms(atoms, regime), "M3_Tests": result["report"]["granger_tests"],
                 "M4_Pairs": result["report"]["pid_pairs"]}]
        alternatives = methods if false_ratio is None else ("stage1_unfiltered", "stage1_plus_var")
        for method in alternatives:
            if method == "stage1_unfiltered":
                result = {"edges": [{**e, "lag": 1, "weight": 1.0} for e in graph["edges"]],
                          "backend": "unfiltered_candidate_graph"}
            elif method == "stage1_plus_var":
                mask = {(e["source"], e["target"]) for e in graph["edges"]}
                result = fit_baseline("var_granger", runs, lag, mask, options)
            else:
                result = fit_baseline(method, runs, lag, options=options)
            save_json(destination / f"{method}_graph.json", result)
            metrics = evaluate(result["edges"], result.get("joint", []), truth, joint)
            rows.append({**metadata, "Method": method, "Backend": result["backend"], **metrics,
                         **information_atoms(result.get("atoms", []), regime)})
        if false_ratio is not None:
            for row in rows:
                row["True_Recall"] = row["Recall"]
        memo[key] = rows
        print(f"  Exp 1 {regime}: R={run_count}, T={length}, trial={trial}, noise={scale}, spurious={false_ratio}",
              flush=True)
        return rows

    count, length = budget["runs"], budget["length"]
    rows = [row for regime in REGIMES for trial in range(budget.get("n_trials", 1))
            for row in evaluate_case(regime, count, length, base_scale, trial)]
    write_table(experiment.output, "exp1_calibration_metrics",
                summarize(rows, ("Regime", "Method", "Runs", "Length", "Noise_Scale")))
    sweeps = {
        "exp1_length_scaling": [(count, size, base_scale) for size in budget.get("lengths", [length])],
        "exp1_seed_scaling": [(size, length, base_scale) for size in budget.get("run_counts", [count])],
        "exp1_noise_sweep": [(count, length, scale) for scale in config.get("noise", {}).get("sweep_scales", [base_scale])],
    }
    for name, points in sweeps.items():
        write_table(experiment.output, name, [row for regime in REGIMES
                                             for point in points for row in evaluate_case(regime, *point)])
    write_table(experiment.output, "exp1_spurious_edge_stress", [
        row for regime in ("nonlinear_lag", "feedback_cycle_constant")
        for injection in budget.get("spurious_ratios", [0.0, .5])
        for row in evaluate_case(regime, count, length, base_scale, false_ratio=injection)])


if __name__ == "__main__":
    stage_cli(run, __doc__)
