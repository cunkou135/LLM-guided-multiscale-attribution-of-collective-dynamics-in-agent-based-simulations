"""Stage 6 / Experiment 2: compare frozen structures on untouched test seeds."""
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

from .common import graph_entries, read_json, save_json, stage_cli, variant_dir, write_table
from .stage3_causal_mining import ABLATIONS
from .stage4_baselines import as_frame, raw_run_series, semantic_run_series
from .stage5_exp1_calibration import joint_groups

CAMP_A = ("var_granger", "pcmci_plus", "dynotears", "clstm")
CAMP_B = ("llm_pairwise", "llm_cot", "stage1_unfiltered")
CAMP_C = ("stage1_plus_var", "stage1_plus_pcmci")
SCORES = ("Test_NRMSE", "Test_MAE", "Test_R2", "Predictive_Gain_over_AR", "Edge_Count",
          "Gain_per_Edge", "Jaccard_Stability", "Cross_Seed_Jaccard", "Cross_LLM_Jaccard")


def build_target_clock(shared, target, history):
    result = {}
    for rid, group in shared.groupby("run_id", sort=False):
        values = group.set_index("step").sort_index()[target]
        frame = pd.DataFrame({"y": values})
        for lag in range(1, history + 1):
            frame[f"ar{lag}"] = values.reindex(values.index - lag).to_numpy()
        result[rid] = frame.dropna()
    return result


def declared_features(signals, node):
    for run in signals.values():
        if node in run:
            return tuple(as_frame(run[node]).columns)
    return ()


def make_features(steps, run_signals, parents, groups):
    sources = {}
    for (node, lag), columns in parents.items():
        frame = (as_frame(run_signals[node]) if node in run_signals else
                 pd.DataFrame(columns=columns, dtype=float))
        frame = frame.reindex(index=steps - lag, columns=columns)
        sources[node, lag] = frame.to_numpy(dtype=float)
    features = list(sources.values())
    for pair in groups:
        left, right = (sources[key] for key in pair)
        features.append((left[:, :, None] * right[:, None, :]).reshape(len(steps), -1))
    return np.column_stack(features) if features else np.empty((len(steps), 0))


def row_stack(clock, signals, parents, groups):
    predictors, outcomes, index = [], [], []
    for rid, block in clock.items():
        numeric = block.drop(columns="y").to_numpy(dtype=float)
        features = make_features(block.index, signals.get(rid, {}), parents, groups)
        predictors.append(np.column_stack((numeric, features)))
        outcomes.append(block.y.to_numpy(dtype=float))
        index.extend((rid, int(step)) for step in block.index)
    return np.concatenate(predictors), np.concatenate(outcomes), index


def ridge(train, y_train, test, alpha):
    numerator = np.where(np.isfinite(train), train, 0).sum(axis=0)
    count = np.isfinite(train).sum(axis=0)
    center = np.divide(numerator, count, out=np.zeros_like(numerator), where=count > 0)
    train = np.where(np.isfinite(train), train, center)
    test = np.where(np.isfinite(test), test, center)
    spread = train.std(axis=0)
    spread[spread < 1e-12] = 1.
    train = (train - center) / spread
    test = (test - center) / spread
    coefficients = np.linalg.solve(train.T @ train + alpha * np.eye(train.shape[1]),
                                   train.T @ (y_train - y_train.mean()))
    return test @ coefficients + y_train.mean()


def predictor(clock_by_role, signals, specs, joints, config):
    train_clock, test_clock = clock_by_role
    train_signals = {rid: signals.get(rid, {}) for rid in train_clock}
    parents = {}
    for node, lag in sorted(set(specs)):
        features = declared_features(train_signals, node)
        if features:
            parents[node, lag] = features
    groups = sorted(set(tuple(sorted(pair)) for pair in joints if all(key in parents for key in pair)))
    x_train, y_train, _ = row_stack(train_clock, signals, parents, groups)
    x_test, y_test, test_index = row_stack(test_clock, signals, parents, groups)
    if not len(y_train) or not len(y_test):
        raise ValueError("Forecast requires at least one discovery and held-out target row")
    prediction = ridge(x_train, y_train, x_test, config["ridge_alpha"])
    ar_width = config["ar_lags"]
    ar = ridge(x_train[:, :ar_width], y_train, x_test[:, :ar_width], config["ridge_alpha"])
    return {"train_scale": float(y_train.std()), "actual": y_test, "forecast": prediction,
            "ar": ar, "index": test_index, "parents": list(parents), "joints": groups}


def measure_forecast(result):
    actual, prediction, baseline = (result[key] for key in ("actual", "forecast", "ar"))
    errors = actual - prediction
    square_error = float(np.mean(errors ** 2))
    baseline_error = float(np.mean((actual - baseline) ** 2))
    scale, spread = result["train_scale"], float(np.var(actual))
    gain = 1 - square_error / baseline_error if baseline_error > 1e-15 else None
    count = len({node for node, _ in result["parents"]})
    return {
        "Test_NRMSE": np.sqrt(square_error) / scale if scale > 1e-12 else None,
        "Test_MAE": float(np.mean(np.abs(errors))),
        "Test_R2": 1 - square_error / spread if spread > 1e-15 else None,
        "Predictive_Gain_over_AR": gain,
        "Edge_Count": count,
        "Gain_per_Edge": gain / count if count and gain is not None else None,
        "Heldout_Observations": len(actual),
    }


def graph_spec(graph, target, config):
    if graph.get("weight_semantics") == "primary_lag_in_simulation_steps":
        lag = lambda edge: edge["weight"]
    else:
        lag = lambda edge: edge.get("lag", config["semantic_lag"])
    parents = [(edge["source"], lag(edge)) for edge in graph["edges"]
               if edge["target"] == target and edge["source"] != target and lag(edge) > 0]
    interactions = [tuple(zip(group["sources"], group["lags"])) for group in joint_groups(graph)
                    if group["target"] == target and min(group["lags"]) > 0]
    return parents, interactions


def jaccard_mean(sets):
    values = [len(a & b) / len(a | b) for a, b in combinations(sets, 2) if a | b]
    return float(np.mean(values)) if values else None


def identity(node):
    return " ".join(node.casefold().replace("_", " ").replace("-", " ").split())


def parent_identity(graph, target, config):
    return {identity(node) for node, _ in graph_spec(graph, target, config)[0]}


def score(model, target, method, graph, node, clock, signals, config, entry=None, **stability):
    parents, joints = graph_spec(graph, node, config)
    measured = predictor(clock, signals, parents, joints, config)
    return {
        "Model": model, "Target": target, "Method": method, "Scope": "replicate" if entry else "summary",
        "Profile": entry["profile"] if entry else None, "Repeat": entry["repeat_idx"] if entry else None,
        "Backend": graph.get("backend"),
        **measure_forecast(measured), **stability,
    }, measured


def merge_rows(rows, *, cross_llm=None):
    first = rows[0]
    result = {key: first[key] for key in ("Model", "Target", "Method")}
    result.update(Scope="summary", Profile=None, Repeat=None, Replicate_Count=len(rows),
                  Backend=first.get("Backend"), Heldout_Observations=first["Heldout_Observations"])
    for name in SCORES:
        values = [row[name] for row in rows if row.get(name) is not None]
        result[name] = float(np.mean(values)) if values else None
        result[f"{name}_Std"] = float(np.std(values, ddof=1)) if len(values) > 1 else None
    if cross_llm is not None:
        result["Cross_LLM_Jaccard"] = cross_llm
        result["Jaccard_Stability"] = cross_llm
    return result


def run(experiment):
    config = experiment.config["forecast"]
    enabled = experiment.config["baselines"]
    results = []
    for model in experiment.models:
        output = experiment.directory(model)
        shared = pd.read_parquet(output / "stage2_shared_series.parquet")
        targets = experiment.config[model]["macro_targets"]
        train, test = (shared.loc[shared.split.eq(split)] for split in ("discovery_runs", "test_runs"))
        split_ids = [table.run_id.unique().tolist() for table in (train, test)]
        raw_data = {**raw_run_series(shared, targets, "discovery_runs"), **raw_run_series(shared, targets, "test_runs")}
        variants = []
        for entry in graph_entries(experiment, model):
            path = variant_dir(experiment, model, entry["index"])
            semantic = read_json(path / "stage1_semantic_graph.json")
            executable = read_json(path / "executable_graph.json")
            allowed = {node["node_id"] for node in executable["nodes"]}
            data = semantic_run_series(path, [*split_ids[0], *split_ids[1]])
            data = {rid: {node: vals for node, vals in item.items() if node in allowed} for rid, item in data.items()}
            fitted = {"proposed": read_json(path / "final_causal_graph.json")}
            fitted.update({name: read_json(path / "ablations" / f"{name}_graph.json") for name in ABLATIONS})
            for method in CAMP_B:
                if method in enabled:
                    fitted[method] = (executable if method == "stage1_unfiltered" else
                                      read_json(path / f"camp_b_{method}_graph.json"))
                    fitted[method] = {**fitted[method], "edges": [
                        edge for edge in fitted[method]["edges"] if {edge["source"], edge["target"]} <= allowed
                    ]}
            for method in CAMP_C:
                if method in enabled:
                    fitted[method] = read_json(path / "baselines" / f"{method}_graph.json")
            stability = [read_json(Path(item["output"])) for item in read_json(path / "seed_stability_index.json")
                         if item["status"] == "completed"]
            variants.append((entry, semantic["macro_node_map"], fitted, data, stability, bool(semantic.get("imported_from"))))

        for target in targets:
            clock = tuple(build_target_clock(table, target, config["ar_lags"]) for table in (train, test))
            for method in CAMP_A:
                if method not in enabled:
                    continue
                graph = read_json(output / "baselines" / f"{method}_graph.json")
                result, _ = score(model, target, method, graph, target, clock, raw_data, config)
                results.append(result)
            method_rows, profile_sets = {}, {}
            for entry, bindings, methods, data, stability, imported in variants:
                node = bindings[target]
                for method, graph in methods.items():
                    seed_jaccard = jaccard_mean([parent_identity(item, node, config) for item in stability]) if method == "proposed" else None
                    result, measured = score(model, target, method, graph, node, clock, data, config, entry,
                                             Cross_Seed_Jaccard=seed_jaccard, Jaccard_Stability=seed_jaccard)
                    method_rows.setdefault(method, []).append(result)
                    if method == "proposed":
                        if not imported:
                            profile_sets.setdefault(entry["profile"], []).append(parent_identity(graph, node, config))
                        path = variant_dir(experiment, model, entry["index"])
                        save_json(path / "forecast_parents" / f"{target}.json", {
                            "target_node": node, "parents": measured["parents"], "interactions": measured["joints"],
                            "discovery_runs": split_ids[0], "heldout_runs": split_ids[1],
                        })
            for method, rows in method_rows.items():
                cross = None
                if method == "proposed" and len(profile_sets) > 1:
                    scores = [len(a & b) / len(a | b) for left, right in combinations(profile_sets.values(), 2)
                              for a in left for b in right if a | b]
                    cross = float(np.mean(scores)) if scores else None
                results.append(merge_rows(rows, cross_llm=cross))
                if len(rows) > 1:
                    results.extend(rows)
        write_table(output, "exp2_forecasting_comparison", [row for row in results if row["Model"] == model])
    write_table(experiment.output, "exp2_forecasting_comparison", results)


if __name__ == "__main__":
    stage_cli(run, __doc__)
