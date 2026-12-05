"""Stage 6 / Experiment 2: compare frozen structures on untouched test seeds."""
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from scipy.stats import rankdata

from causal_discovery.m5_graph import adjust_pvalues
from .common import graph_entries, read_json, save_json, stage_cli, variant_dir, write_table
from .noise import noise_scale, perturb_series, training_scales
from .stage3_causal_mining import ablation_names
from .stage4_baselines import as_frame, raw_run_series, semantic_run_series
from .stage5_exp1_calibration import joint_groups

CAMP_A = ("var_granger", "pcmci_plus", "dynotears", "clstm")
CAMP_B = ("llm_pairwise", "llm_cot", "stage1_unfiltered")
CAMP_C = ("stage1_plus_var", "stage1_plus_pcmci")
SCORES = ("Test_NRMSE", "Test_MAE", "Test_R2", "Predictive_Gain_over_AR", "Edge_Count",
          "Gain_per_Edge", "Jaccard_Stability", "Cross_Seed_Jaccard", "Cross_LLM_Jaccard")
CURVE_SCHEMA = pa.schema([
    *[(name, pa.string()) for name in ("Model", "Target", "Method", "Profile", "Scope", "Backend",
                                     "Candidate_Coverage", "run_id")],
    *[(name, pa.int64()) for name in ("Horizon", "Repeat", "seed", "origin_step", "step")],
    *[(name, pa.float64()) for name in ("Noise_Scale", "Fit_Noise_Scale", "Cross_Seed_Jaccard",
                                      "Jaccard_Stability", "observed", "forecast", "ar_forecast")],
    ("in_burst_regime", pa.bool_()),
])


def build_target_clock(shared, target, history, horizon=1, *, predictors=None, outcomes=None):
    result = {}
    for rid, group in shared.groupby("run_id", sort=False):
        values = group.set_index("step").sort_index()[target]
        past = predictors.get(rid, {}).get(target, values) if predictors is not None else values
        response = outcomes.get(rid, {}).get(target, values) if outcomes is not None else values
        origins = values.index
        frame = pd.DataFrame({"y": response.reindex(origins + horizon).to_numpy()}, index=origins)
        for offset in range(history):
            steps = origins - offset
            assert (steps <= origins).all(), "AR features must be observable at forecast origin"
            frame[f"ar{offset + 1}"] = past.reindex(steps).to_numpy()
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
        feature_steps = steps - (lag - 1)
        assert (feature_steps <= steps).all(), "Causal features must be observable at forecast origin"
        frame = frame.reindex(index=feature_steps, columns=columns)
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


def predictor(clock_by_role, signals, specs, joints, config, *, horizon=1):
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
            "ar": ar, "index": [(rid, origin + horizon) for rid, origin in test_index],
            "origins": [origin for _, origin in test_index], "parents": list(parents), "joints": groups}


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


def select_predictions(result, selection):
    return {**result, **{key: result[key][selection] for key in ("actual", "forecast", "ar")}}


def graph_spec(graph, target, config):
    if graph.get("weight_semantics") == "primary_lag_in_simulation_steps":
        lag = lambda edge: edge["weight"]
    else:
        lag = lambda edge: edge.get("lag", config["semantic_lag"])
    parents = [(edge["source"], lag(edge)) for edge in graph["edges"]
               if edge["target"] == target and edge["source"] != target and lag(edge) > 0]
    if graph.get("protocol_version") == "protocol_v3":
        parents.extend((source,lag) for g in joint_groups(graph,include_joint_predictive=True)
                       if g["target"]==target for source,lag in zip(g["sources"],g["lags"]))
        parents = list(dict.fromkeys(parents))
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


def merge_rows(rows, *, cross_llm=None):
    first = rows[0]
    result = {key: first[key] for key in ("Model", "Target", "Method", "Horizon", "Window", "Noise_Scale")}
    result.update(Scope="summary", Profile=None, Repeat=None, Replicate_Count=len(rows),
                  Backend=first.get("Backend"), Heldout_Observations=first["Heldout_Observations"])
    coverages = sorted({row["Candidate_Coverage"] for row in rows if row.get("Candidate_Coverage")})
    result["Candidate_Coverage"] = " | ".join(coverages) if coverages else None
    for name in SCORES:
        values = [row[name] for row in rows if row.get(name) is not None]
        result[name] = float(np.mean(values)) if values else None
        result[f"{name}_Std"] = float(np.std(values, ddof=1)) if len(values) > 1 else None
    if cross_llm is not None:
        result["Cross_LLM_Jaccard"] = cross_llm
        result["Jaccard_Stability"] = cross_llm
    return result


def exact_signed_rank(differences):
    values = np.asarray(differences, dtype=float)
    values = values[np.isfinite(values) & (values != 0)]
    if not len(values):
        return 1.0, 0
    # Twice the midranks are integers, including ties. Count all sign assignments exactly.
    ranks = (2 * rankdata(np.abs(values), method="average")).astype(int)
    distribution = [1] + [0] * int(ranks.sum())
    extent = 0
    for rank in ranks:
        for score in range(extent, -1, -1):
            distribution[score + rank] += distribution[score]
        extent += int(rank)
    tail = min(int(ranks[values > 0].sum()), int(ranks[values < 0].sum()))
    return min(1., 2 * sum(distribution[:tail + 1]) / (2 ** len(values))), len(values)


def burst_lookup(model, train, test, intervention_day):
    if model == "fish":
        change = "polarization_change"
        train = train.assign(**{change: train.groupby("run_id").global_polarization.diff().abs()})
        panel = test.assign(**{change: test.groupby("run_id").global_polarization.diff().abs()})
        selected = panel.startled_fraction.gt(train.startled_fraction.quantile(.75))
        selected |= panel[change].gt(train[change].quantile(.75))
    else:
        selected = test.simulation_day.ge(intervention_day - 5) & test.active_infectious_load.gt(0)
    return set(zip(test.loc[selected, "run_id"], test.loc[selected, "step"]))


def paired_errors(rows):
    grouping = ("Model", "Target", "Horizon", "Window", "Profile", "Repeat", "Noise_Scale")
    results = []
    formatted = {}
    for row in rows:
        formatted.setdefault(tuple(row[k] for k in grouping), {}).setdefault(row["Method"], {})[row["Seed"]] = row
    for key, methods in formatted.items():
        proposed = methods.get("proposed", {})
        tests, items = {}, []
        for method, seeds in methods.items():
            if method == "proposed":
                continue
            per_seed = []
            for seed in sorted(proposed.keys() & seeds.keys()):
                a, b = proposed[seed]["Test_NRMSE"], seeds[seed]["Test_NRMSE"]
                if a is not None and b is not None:
                    per_seed.append({"Seed": seed, "Test_NRMSE": b, "Proposed_NRMSE": a, "delta_nrmse": b - a})
            if not per_seed:
                continue
            p, n = exact_signed_rank([row["delta_nrmse"] for row in per_seed])
            tests[method] = {"p_value": p, "p_value_valid": True}
            items.extend({**dict(zip(grouping, key)), "Method": method, **row,
                          "Wilcoxon_p_two_sided": p, "Paired_Seeds": len(per_seed), "Nonzero_Differences": n}
                         for row in per_seed)
        adjusted = adjust_pvalues(tests, method="by")["hypotheses"]
        for row in items:
            row["Wilcoxon_p_by_within_target"] = adjusted[row["Method"]]["adjusted_p_value"]
        results.extend(items)
    return results


def write_curves(writer, metadata, result, seeds, burst):
    rows = [{**metadata, "run_id": rid, "seed": seeds[rid], "origin_step": origin,
             "step": step, "observed": y, "forecast": prediction, "ar_forecast": ar, "in_burst_regime": in_burst}
            for (rid, step), origin, y, prediction, ar, in_burst in zip(
                result["index"], result["origins"], result["actual"], result["forecast"], result["ar"], burst,
                strict=True)]
    writer.write_table(pa.Table.from_pylist(rows, schema=CURVE_SCHEMA))


def evaluate(experiment, curve_writer):
    config = experiment.config["forecast"]
    enabled = experiment.config["baselines"]
    results, robustness, seed_rows = [], [], []
    noise = experiment.config.get("noise", {})
    scale = noise_scale(experiment.config, 2)
    ratio = noise.get("observational_noise_ratio", 0)
    horizons = tuple(config.get("horizons", [1]))
    if not horizons or 1 not in horizons or any(type(h) is not int or h < 1 for h in horizons):
        raise ValueError("Forecast horizons must include 1 and use positive integer steps")
    for model in experiment.models:
        output = experiment.directory(model)
        shared = pd.read_parquet(output / "stage2_shared_series.parquet")
        targets = experiment.config[model]["macro_targets"]
        train, test = (shared.loc[shared.split.eq(split)] for split in ("discovery_runs", "test_runs"))
        split_ids = [table.run_id.unique().tolist() for table in (train, test)]
        seeds = shared.drop_duplicates("run_id").set_index("run_id").seed.to_dict()
        burst = burst_lookup(model, train, test, experiment.config[model].get("intervention_day", 20))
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
            fitted.update({name: read_json(path / "ablations" / f"{name}_graph.json") for name in ablation_names(experiment.config["causal_discovery"])})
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
            coverage = {n["node_id"]: n.get("candidate_coverage") for n in semantic["nodes"]}
            variants.append((entry, semantic["macro_node_map"], fitted, data, stability, bool(semantic.get("imported_from")), coverage))

        common = {method: read_json(output / "baselines" / f"{method}_graph.json")
                  for method in CAMP_A if method in enabled}
        raw_sd = training_scales(raw_data, split_ids[0])
        semantic_sd = {entry["index"]: training_scales(data, split_ids[0])
                       for entry, _, _, data, _, _, _ in variants}
        base_raw = perturb_series(raw_data, raw_sd, seeds, scale * ratio)
        base_semantic = {entry["index"]: perturb_series(data, semantic_sd[entry["index"]], seeds, scale * ratio)
                         for entry, _, _, data, _, _, _ in variants}

        def observed(data, fitted_sd, base, evaluation_scale):
            if evaluation_scale == scale:
                return base
            held = {rid: data[rid] for rid in split_ids[1]}
            return {**base, **perturb_series(held, fitted_sd, seeds, evaluation_scale * ratio)}

        scales = [scale, *[s for s in noise.get("sweep_scales", []) if s != scale]]
        scales = list(dict.fromkeys(scales))
        raw_sweep = {value: observed(raw_data, raw_sd, base_raw, value) for value in scales}
        semantic_sweep = {}
        for entry, _, _, data, _, _, _ in variants:
            index = entry["index"]
            semantic_sweep[index] = {value: observed(data, semantic_sd[index], base_semantic[index], value)
                                     for value in scales}
        for target in targets:
            profile_sets = {}
            for entry, bindings, methods, _, _, imported, _ in variants:
                if not imported:
                    profile_sets.setdefault(entry["profile"], []).append(
                        parent_identity(methods["proposed"], bindings[target], config))
            cross_scores = [len(a & b) / len(a | b) for left, right in combinations(profile_sets.values(), 2)
                            for a in left for b in right if a | b]
            cross = float(np.mean(cross_scores)) if cross_scores else None
            for evaluation_scale in scales:
                raw = raw_sweep[evaluation_scale]
                active = evaluation_scale == scale
                for horizon in horizons:
                    clock = (
                        build_target_clock(train, target, config["ar_lags"], horizon, predictors=base_raw),
                        build_target_clock(test, target, config["ar_lags"], horizon, predictors=raw,
                                           outcomes=raw if noise.get("noisy_eval_target") else None),
                    )
                    raw_results = {method: predictor(clock, raw, *graph_spec(graph, target, config), config, horizon=horizon)
                                   for method, graph in common.items()}
                    grouped = {}
                    for entry, bindings, methods, _, stability, _, coverage in variants:
                        idx = entry["index"]
                        signals = semantic_sweep[idx][evaluation_scale]
                        node = bindings[target]
                        seed_jaccard = jaccard_mean([parent_identity(g, node, config) for g in stability])
                        measured = {method: predictor(clock, signals, *graph_spec(graph, node, config),
                                                      config, horizon=horizon) for method, graph in methods.items()}
                        all_measured = {**raw_results, **measured}
                        for method, result in all_measured.items():
                            meta = {"Model": model, "Target": target, "Method": method, "Horizon": horizon,
                                    "Noise_Scale": evaluation_scale, "Fit_Noise_Scale": scale,
                                    "Profile": entry["profile"], "Repeat": entry["repeat_idx"], "Scope": "replicate",
                                    "Backend": (common.get(method) or methods.get(method, {})).get("backend"),
                                    "Candidate_Coverage": coverage.get(node) if method not in common else None,
                                    "Cross_Seed_Jaccard": seed_jaccard if method == "proposed" else None,
                                    "Jaccard_Stability": seed_jaccard if method == "proposed" else None}
                            index = result["index"]
                            burst_rows = np.asarray([pair in burst for pair in index], dtype=bool)
                            for label, part in (("all", np.ones(len(index), dtype=bool)), ("burst_regime", burst_rows)):
                                if not part.any():
                                    continue
                                meta_window = {**meta, "Window": label}
                                if method not in common or idx == variants[0][0]["index"]:
                                    grouped.setdefault((method, label), []).append(
                                        {**meta_window, **measure_forecast(select_predictions(result, part))})
                                if active:
                                    run_values = np.asarray([rid for rid, _ in index])
                                    for rid in split_ids[1]:
                                        select = (run_values == rid) & part
                                        if select.any():
                                            seed_rows.append({**meta_window, "Seed": seeds[rid],
                                                **measure_forecast(select_predictions(result, select))})
                            if active and (method not in common or idx == variants[0][0]["index"]):
                                write_curves(curve_writer, meta, result, seeds, burst_rows)
                            if active and horizon == 1 and method == "proposed":
                                save_json(variant_dir(experiment, model, idx) / "forecast_parents" / f"{target}.json", {
                                    "target_node": node, "parents": result["parents"], "interactions": result["joints"],
                                    "discovery_runs": split_ids[0], "heldout_runs": split_ids[1],
                                })
                    for (method, _), rows in grouped.items():
                        summary = merge_rows(rows, cross_llm=cross if method == "proposed" else None)
                        robustness.append({**summary, "Fit_Noise_Scale": scale,
                                           "Sweep_Kind": "heldout_observation_noise_on_frozen_graph"})
                        if active:
                            results.append(summary)
                            if len(rows) > 1:
                                results.extend(rows)
        write_table(output, "exp2_forecasting_comparison",
                    [row for row in results if row["Model"] == model and row["Horizon"] == 1])
    write_table(experiment.output, "exp2_forecasting_comparison", [row for row in results if row["Horizon"] == 1])
    write_table(experiment.output, "exp2_multi_horizon_forecast", results)
    paired = paired_errors(seed_rows)
    write_table(experiment.output, "exp2_paired_seed_errors", paired)
    write_table(experiment.output, "exp2_noise_sweep", robustness)


def run(experiment):
    destination = experiment.output / "exp2_heldout_curves.parquet"
    partial = destination.with_suffix(".partial.parquet")
    try:
        with pq.ParquetWriter(partial, CURVE_SCHEMA, compression="zstd") as writer:
            evaluate(experiment, writer)
        partial.replace(destination)
    finally:
        partial.unlink(missing_ok=True)


if __name__ == "__main__":
    stage_cli(run, __doc__)
