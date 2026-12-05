"""Stage 4: time-series discovery on raw summaries and on semantic candidates."""
from pathlib import Path

import numpy as np
import pandas as pd

from .baseline_estimators import ESTIMATORS
from .common import graph_entries, read_json, save_json, stage_cli, variant_dir
from .noise import noise_scale, perturb_series, training_scales


def raw_run_series(shared, targets, split):
    columns = [column for column in shared if column.startswith("raw_")] + list(targets)
    return {
        rid: {column: run.set_index("step")[column].sort_index() for column in columns}
        for rid, run in shared.loc[shared.split.eq(split)].groupby("run_id", sort=False)
    }


def semantic_run_series(output, run_ids, funnel=None):
    funnel = funnel or read_json(output / "execution_funnel.json")
    result = {}
    for rid in run_ids:
        signals = {}
        for iid, item in funnel["nodes"].items():
            report = item["runs"].get(rid, {})
            if report.get("status") == "success" and not report.get("retrospective_only"):
                points = pd.read_parquet(Path(report["analysis_file"])).set_index("step").sort_index()
                signals[iid] = points
        result[rid] = signals
    return result


def as_frame(values):
    if isinstance(values, (pd.Series, pd.DataFrame)):
        return values.to_frame() if isinstance(values, pd.Series) else values
    return pd.DataFrame(np.asarray(values))


def aligned_series(series):
    common = sorted(set.intersection(*(set(run) for run in series.values())))
    matrices, features = {}, None
    for rid, run in series.items():
        frames = []
        for name in common:
            frame = as_frame(run[name]).copy()
            frame.columns = pd.MultiIndex.from_product([[name], frame.columns])
            frames.append(frame)
        if not frames:
            return {}, []
        together = pd.concat(frames, axis=1).sort_index()
        if not len(together):
            continue
        together = together.reindex(range(int(together.index.min()), int(together.index.max()) + 1))
        if features is None:
            features = together.columns
        matrices[rid] = together.reindex(columns=features).to_numpy(dtype=float)
    if not matrices:
        return {}, []
    pooled = np.concatenate(list(matrices.values()))
    variance = np.nanstd(pooled, axis=0)
    present = np.isfinite(variance) & (variance > 1e-12)
    clean = pooled[:, present]
    mean = np.nanmean(clean, axis=0)
    deviation = np.nanstd(clean, axis=0)
    matrices = {rid: (matrix[:, present] - mean) / deviation for rid, matrix in matrices.items()}
    return matrices, [name for name, _ in features[present]]


def fit_baseline(method, series, max_lag, candidate_mask=None, options=None):
    if method not in ESTIMATORS:
        raise ValueError(f"Unknown time-series baseline {method}")
    options = {"alpha": .05, "neural_epochs": 120, "structure_iterations": 180, "seed": 313,
               **(options or {})}
    if not series:
        return {"edges": [], "backend": method, "joint": [], "atoms": []}
    matrices, names = aligned_series(series)
    if not names:
        return {"edges": [], "backend": method, "joint": [], "atoms": []}
    allowed = np.array([[a == b or candidate_mask is None or (a, b) in candidate_mask for b in names]
                        for a in names], dtype=bool)
    estimates, details = ESTIMATORS[method](matrices, max_lag, allowed, options)
    best = {}
    for source, target, lag, weight, kind in estimates:
        a, b = names[source], names[target]
        if a == b:
            continue
        key = (a, b, lag, kind)
        if key not in best or weight > best[key]["weight"]:
            best[key] = {"source": a, "target": b, "lag": int(lag), "weight": float(weight), "relation_type": kind}
    for field in ("atoms", "joint"):
        converted = []
        for group in details.get(field, []):
            sources = [names[index] for index in group["sources"]]
            target = names[group["target"]]
            if len(set([*sources, target])) == 3:
                converted.append({**group, "sources": sources, "target": target})
        details[field] = converted
    return {"edges": list(best.values()), **details}


def run_ts_baseline(method_name, series_dict_by_run, max_lag, candidate_mask=None):
    result = fit_baseline(method_name, series_dict_by_run, max_lag, candidate_mask)
    return [(item["source"], item["target"], item["lag"], item["weight"], item["relation_type"])
            for item in result["edges"]]


def run(experiment):
    config = experiment.config
    lag = config["causal_discovery"]["rnn"]["max_lag"]
    options = {"alpha": config["causal_discovery"]["decision"]["alpha"], **config["baseline_options"]}
    enabled = config["baselines"]
    scale = noise_scale(config, 2)
    multiplier = scale * config.get("noise", {}).get("observational_noise_ratio", 0)
    for model in experiment.models:
        output = experiment.directory(model)
        shared = pd.read_parquet(output / "stage2_shared_series.parquet", filters=[("split","==","discovery_runs")])
        seeds = shared.drop_duplicates("run_id").set_index("run_id").seed.to_dict()
        raw = raw_run_series(shared, config[model]["macro_targets"], "discovery_runs")
        raw = perturb_series(raw, training_scales(raw, raw), seeds, multiplier)
        for method in ESTIMATORS:
            if method in enabled:
                save_json(output / "baselines" / f"{method}_graph.json",
                          {**fit_baseline(method, raw, lag, options=options), "Noise_Scale": scale})
        for entry in graph_entries(experiment, model):
            variant = variant_dir(experiment, model, entry["index"])
            graph = read_json(variant / "executable_graph.json")
            funnel = read_json(variant / "execution_funnel.json")
            data = semantic_run_series(variant, graph["run_ids"], funnel)
            allowed = {node["node_id"] for node in graph["nodes"]}
            data = {rid: {node: points for node, points in values.items() if node in allowed}
                    for rid, values in data.items()}
            data = perturb_series(data, training_scales(data, graph["run_ids"]), seeds, multiplier)
            candidate_mask = {(edge["source"], edge["target"]) for edge in graph["edges"]}
            for method, base in (("stage1_plus_var", "var_granger"), ("stage1_plus_pcmci", "pcmci_plus")):
                if method in enabled:
                    save_json(variant / "baselines" / f"{method}_graph.json",
                              {**fit_baseline(base, data, lag, candidate_mask, options), "Noise_Scale": scale})


if __name__ == "__main__":
    stage_cli(run, __doc__)
