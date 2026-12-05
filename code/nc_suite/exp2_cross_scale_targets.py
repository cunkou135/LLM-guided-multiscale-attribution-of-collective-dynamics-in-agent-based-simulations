"""Evaluate frozen graph forecasts for cross-scale targets without fitting any graph."""
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from .common import overlay, read_json
from .stage6_exp2_forecast_eval import (
    CAMP_A, CAMP_B, CAMP_C, ablation_names, build_target_clock, burst_lookup, graph_spec,
    measure_forecast, paired_errors, predictor, raw_run_series, select_predictions,
    semantic_run_series, training_scales, perturb_series, noise_scale,
)

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "abms_lab/nc_suite/results/step4_v3/full"
ARCHIVE = ROOT / "exp/exp2_forecasting"
OUT = ROOT / "exp/exp2_cross_scale_targets"
MACROS = {"fish": ("global_polarization", "cluster_count", "startled_fraction"),
          "covasim": ("daily_new_infections", "active_infectious_load")}
NEW = {"fish": {"fish_social_startle": "fish_social_startle",
                "spatial_comp_polarization": "spatial_comp_polarization",
                "singleton_comp_fraction": "singleton_comp_fraction"},
       "covasim": {"infectious_exposure": "micro_infectious_contact_exposure"}}
LABELS = {
    "ar": "AR", "proposed": "Proposed", "ablation_upward_only": "Upward only",
    "ablation_no_meso": "No meso", "ablation_no_joint_synergy": "No joint synergy",
    "ablation_no_fdr": "No FDR", "stage1_unfiltered": "Unfiltered", "llm_cot": "LLM-CoT",
    "llm_pairwise": "LLM-pairwise", "stage1_plus_var": "Prior + VAR",
    "stage1_plus_pcmci": "Prior + PCMCI+", "var_granger": "VAR-Granger",
    "pcmci_plus": "PCMCI+", "dynotears": "DYNOTEARS", "clstm": "cLSTM",
}


def frozen_graphs(root, conf, allowed, inputs):
    paths = {"proposed": root/"final_causal_graph.json"}
    paths.update({m: root/"ablations"/f"{m}_graph.json" for m in ablation_names(conf["causal_discovery"])})
    paths.update({m: root/("executable_graph.json" if m == "stage1_unfiltered" else f"camp_b_{m}_graph.json")
                  for m in CAMP_B})
    paths.update({m: root/"baselines"/f"{m}_graph.json" for m in (*CAMP_A, *CAMP_C)})
    result = {}
    for method, path in paths.items():
        inputs.add(path)
        graph = read_json(path)
        if method in CAMP_B:
            graph["edges"] = [edge for edge in graph["edges"]
                              if {edge["source"], edge["target"]} <= allowed]
        result[method] = graph
    return result


def curate_target(shared, points, node, target):
    pieces = []
    for rid, signals in points.items():
        frame = signals[node]
        if frame.shape[1] != 1:
            raise ValueError(f"{node} must provide a scalar outcome: {frame.columns.tolist()}")
        values = frame.iloc[:, 0].rename(target)
        frame = shared.loc[shared.run_id.eq(rid)].copy()
        frame[target] = values.reindex(frame.step).to_numpy()
        pieces.append(frame)
    return pd.concat(pieces)


def evaluate(model, conf, inputs):
    root = FROZEN/model
    source_paths = [root/name for name in ("stage2_shared_series.parquet", "stage0_manifest.json",
                                         "stage1_semantic_graph.json", "execution_funnel.json")]
    inputs.update(source_paths)
    shared = pd.read_parquet(source_paths[0])
    manifest, semantic, funnel = [read_json(file) for file in source_paths[1:]]
    split = tuple(shared.loc[shared.split.eq(label)].run_id.unique().tolist()
                  for label in ("discovery_runs", "test_runs"))
    seeds = shared.drop_duplicates("run_id").set_index("run_id").seed.to_dict()
    for label, run_ids, expected in zip(("discovery_runs", "test_runs"), split, (range(201, 209), range(301, 309))):
        assert {seeds[r] for r in run_ids} == set(expected)
        assert set(run_ids) == {r["run_id"] for r in manifest[label]}
    assert set(split[0]).isdisjoint(split[1])
    allowed = {n["node_id"] for n in read_json(root/"executable_graph.json")["nodes"]}
    paths = (Path(r["analysis_file"]) for n in funnel["nodes"].values() for rid, r in n["runs"].items()
             if rid in seeds and r.get("status") == "success" and not r.get("retrospective_only"))
    inputs.update(paths)
    clean = semantic_run_series(root, [*split[0], *split[1]], funnel)
    clean = {rid: {node: frame for node, frame in run.items() if node in allowed} for rid, run in clean.items()}
    raw = {rid: run for label in ("discovery_runs", "test_runs")
           for rid, run in raw_run_series(shared, MACROS[model], label).items()}
    noise = conf["noise"]
    multiplier = noise_scale(conf, 2) * noise["observational_noise_ratio"]
    raw_noise = perturb_series(raw, training_scales(raw, split[0]), seeds, multiplier)
    sem_noise = perturb_series(clean, training_scales(clean, split[0]), seeds, multiplier)
    graphs = frozen_graphs(root, conf, allowed, inputs)
    train, test = (shared.loc[shared.split.eq(label)] for label in ("discovery_runs", "test_runs"))
    burst = burst_lookup(model, train, test, conf[model].get("intervention_day", 20))
    config = conf["forecast"]
    assert (config["ridge_alpha"], config["ar_lags"], config["horizons"]) == (1.0, 4, [1, 2, 4, 8])
    assert multiplier == .05 and not noise.get("noisy_eval_target")
    summary, seed_rows, curves, coverage, parent_rows = [], [], [], [], []
    for target, node in {**semantic["macro_node_map"], **NEW[model]}.items():
        macro = target in MACROS[model]
        target_shared = shared if macro else curate_target(shared, clean, node, target)
        history = raw_noise if macro else {rid: {target: run[node].iloc[:, 0]} for rid, run in sem_noise.items()}
        method_specs = {"ar": ([], [])}
        for method, graph in graphs.items():
            supported = macro or method not in CAMP_A
            coverage.append({"Model": model, "Target": target, "Node": node, "Method": method,
                             "Status": ("frozen shared series" if method in CAMP_A else "frozen semantic series")
                             if supported else "not evaluated: target absent from frozen shared series"})
            if supported:
                method_specs[method] = graph_spec(graph, target if method in CAMP_A else node, config)
        for h in config["horizons"]:
            clock = tuple(build_target_clock(target_shared.loc[target_shared.split.eq(label)], target,
                                             config["ar_lags"], h, predictors=history)
                          for label in ("discovery_runs", "test_runs"))
            reference = None
            for method, specs in method_specs.items():
                signal = raw_noise if method in CAMP_A else sem_noise
                result = predictor(clock, signal, *specs, config, horizon=h)
                if reference is None:
                    reference = result
                assert result["index"] == reference["index"]
                np.testing.assert_allclose(result["ar"], reference["ar"], rtol=1e-10,
                                           atol=1e-10*result["train_scale"], err_msg=f"{model}/{target}/{h}/{method}")
                index = result["index"]
                meta = dict(Model=model, Target=target, Method=method, Horizon=h, Noise_Scale=1.0)
                selector = np.asarray([point in burst for point in index])
                run_ids, steps = zip(*index)
                run_ids = np.asarray(run_ids)
                if h == 1:
                    for source, lag in result["parents"]:
                        parent_rows.append({**meta, "Source": source, "Lag": lag})
                for window, pick in (("all", np.ones(len(index), dtype=bool)), ("burst_regime", selector)):
                    if not pick.any():
                        continue
                    metadata = {**meta, "Window": window}
                    summary.append({**metadata, **measure_forecast(select_predictions(result, pick))})
                    for rid in split[1]:
                        sel = pick & (run_ids == rid)
                        if sel.any():
                            seed_rows.append({**metadata, "Profile": "deepseek", "Repeat": 0, "Seed": seeds[rid],
                                              **measure_forecast(select_predictions(result, sel))})
                grab = run_ids == next(rid for rid in split[1] if seeds[rid] == 301)
                curves.append(pd.DataFrame({**meta, "seed": 301, "run_id": run_ids[grab],
                                            "origin_step": np.array(result["origins"])[grab],
                                            "step": np.array(steps)[grab], "observed": result["actual"][grab],
                                            "forecast": result["forecast"][grab], "ar_forecast": result["ar"][grab],
                                            "in_burst_regime": selector[grab], "train_scale": result["train_scale"]}))
    return summary, seed_rows, curves, coverage, parent_rows


def main():
    inputs = set(ARCHIVE.glob("*"))
    cfg = ROOT/"exp/configs_and_provenance/experiment_config_step4_v3.yaml"
    base = ROOT/"abms_lab/nc_suite/configs/experiment_config.yaml"
    inputs.update((cfg, base))
    conf = overlay(*(yaml.safe_load(path.read_text(encoding="utf8")) for path in (base, cfg)))
    results = [evaluate(model, conf, inputs) for model in MACROS]
    summaries, seeds, curves, coverage, parents = [[r for block in part for r in block] for part in zip(*results)]
    summary = pd.DataFrame(summaries)
    archive = pd.read_csv(ARCHIVE/"exp2_multi_horizon_forecast.csv")
    keys = ["Model", "Target", "Method", "Horizon", "Window"]
    cols = ["Test_NRMSE", "Predictive_Gain_over_AR", "Edge_Count", "Heldout_Observations"]
    archive = archive[archive.Scope.eq("summary")].set_index(keys).sort_index()
    replay = summary.set_index(keys).loc[archive.index]
    np.testing.assert_allclose(replay[cols], archive[cols], atol=2e-12, rtol=2e-12)
    primary = pd.DataFrame(paired_errors([r for r in seeds if r["Method"] != "ar"]))
    with_ar = pd.DataFrame(paired_errors(seeds))
    old = pd.read_csv(ARCHIVE/"exp2_paired_seed_errors.csv")
    seed_keys = keys + ["Seed"]
    old = old.set_index(seed_keys).sort_index()
    primary_index = primary.set_index(seed_keys).loc[old.index]
    checks = ["Test_NRMSE", "Proposed_NRMSE", "Wilcoxon_p_two_sided", "Wilcoxon_p_by_within_target"]
    np.testing.assert_allclose(primary_index[checks], old[checks], atol=2e-12, rtol=2e-12)
    with_ar = with_ar.rename(columns={"Wilcoxon_p_by_within_target": "Wilcoxon_q_BY_including_AR"})
    paired = with_ar.merge(primary[seed_keys + ["Wilcoxon_p_by_within_target"]], on=seed_keys, how="left")
    paired["Paired_inference"] = np.where(paired.Paired_Seeds.eq(8), "eight seeds", "fewer seeds in window")

    OUT.mkdir(parents=True, exist_ok=True)
    summary.to_csv(OUT/"multi_horizon_forecast.csv", index=False)
    summary[summary.Horizon.eq(1)].to_csv(OUT/"single_step_forecast.csv", index=False)
    pd.DataFrame(seeds).to_csv(OUT/"per_seed_metrics.csv", index=False)
    paired.to_csv(OUT/"paired_seed_errors.csv", index=False)
    pd.concat(curves, ignore_index=True).to_parquet(OUT/"heldout_seed301.parquet", index=False)
    pd.DataFrame(coverage).to_csv(OUT/"method_coverage.csv", index=False)
    pd.DataFrame(parents).to_csv(OUT/"forecast_parents.csv", index=False)
    hashes = [{"file": str(path.relative_to(ROOT)), "sha256": sha256(path.read_bytes()).hexdigest()}
              for path in sorted(inputs) if path.is_file()]
    pd.DataFrame(hashes).to_csv(OUT/"input_sha256.csv", index=False)
    one = summary[summary.Horizon.eq(1) & summary.Window.eq("all") & ~summary.Target.isin(
        ("cluster_count", "global_polarization"))].copy()
    one["Gain percent"] = 100*one.Predictive_Gain_over_AR
    for target, values in one.groupby("Target", sort=False):
        q = paired[paired.Target.eq(target) & paired.Horizon.eq(1) & paired.Window.eq("all")].drop_duplicates("Method")
        q = q.set_index("Method").Wilcoxon_p_by_within_target.combine_first(q.set_index("Method").Wilcoxon_q_BY_including_AR)
        table = values.set_index("Method").reindex(LABELS)
        table["BY q"] = q
        print("\n"+target+"\n"+table[["Test_NRMSE", "Gain percent", "Edge_Count", "BY q"]]
              .rename(index=LABELS).to_string(float_format=lambda x: f"{x:.4f}", na_rep="N/A"))
    print(f"\nReproduced {len(archive)} frozen macro summaries and {len(old)} frozen seed comparisons.")


if __name__ == "__main__":
    main()
