"""Stage 7 / Experiment 3: trace candidate dispositions and regime comparisons."""
from collections import Counter, defaultdict
import json

import numpy as np
import pandas as pd

from .common import graph_entries, read_json, save_json, stage_cli, variant_dir, write_table
from .indicators import LAYERS
from .mechanism_audit import full_evidence, read_audit, sensitivity
from .mechanism_contrast import compare
from .noise import noise_scale
from .stage5_exp1_calibration import joint_groups
from .stage6_exp2_forecast_eval import build_target_clock, predictor


DIRECTIONS = {"upward": "upward", "downward": "downward", "same_scale": "intra",
              "bottom_up": "upward", "top_down": "downward", "intra_scale": "intra"}


def audit_edges(semantic, funnel, m1, m2, m3, m4, m5, final):
    hypotheses = m5["correction"]["hypotheses"]
    accepted = {(edge["source"], edge["target"]) for edge in final["edges"]}
    admitted = set(m1["valid_nodes"])
    m2_by_target = {item["target"]: item for item in m2}
    evidence = defaultdict(list)
    for test in m3:
        pair = (test["source"], test["target"])
        correction = hypotheses.get(f"g:{pair[0]}:{pair[1]}", {})
        evidence[pair].append({
            "method": "rnn_granger", "status": test["status"], "reason": test.get("reason"),
            "p": test.get("calibration", {}).get("p_value"), "p_by": correction.get("adjusted_p_value"),
            "delta_mse": test.get("prediction_gain"),
            "calibration_reason": test.get("calibration", {}).get("reason"),
        })
    canonical = {(s, row['target']): record for row in m4
                 for s, record in row.get('canonical_marginals', {}).items()}
    for index, test in enumerate(m4):
        target = test["target"]
        for member, source in enumerate(test["sources"], start=1):
            marginal = canonical.get((source,target),test["tests"].get(f"marginal_{member}", {}))
            correction = hypotheses.get(f"m:{source}:{target}",hypotheses.get(f"p:{index}:marginal_{member}", {}))
            evidence[source, target].append({
                "method": "lagged_mmi_pid", "other_parent": test["sources"][2 - member],
                "status": marginal.get("status", "inconclusive"), "reason": test.get("reason"),
                "p": marginal.get("calibration", {}).get("p_value"), "p_by": correction.get("adjusted_p_value"),
                "p_by_joint": hypotheses.get(f"p:{index}:joint", {}).get("adjusted_p_value"),
                "p_by_synergy": hypotheses.get(f"p:{index}:synergy", {}).get("adjusted_p_value"),
                "delta_bits": marginal.get("gain_bits"), "synergy_bits": test.get("synergy"),
                "calibration_reason": marginal.get("calibration", {}).get("reason"),
            })

    result = []
    for edge in semantic["edges"]:
        source, target = pair = (edge["source"], edge["target"])
        available = evidence.get(pair, [])
        if pair in accepted:
            status, reason = "accepted", "M5 retained calibrated evidence"
        elif not set(pair) <= admitted:
            reasons = []
            for iid in pair:
                failure = m1["invalid_nodes"].get(iid, {}).get("reason")
                if iid not in admitted and not failure:
                    discovery_ids = funnel["splits"]["discovery_runs"]
                    reports = funnel["nodes"][iid]["runs"]
                    failure = next((reports[rid]["error"] for rid in discovery_ids
                                    if reports[rid]["status"] != "success"), "no discovery execution")
                if failure:
                    reasons.append(f"{iid}: {failure}")
            status, reason = "inconclusive", " | ".join(reasons)
        elif any(record.get("p_by") is not None and record.get("status") != "inconclusive" for record in available):
            status, reason = "rejected", "Available calibrated evidence did not pass the M5 lag, gain and multiplicity rules"
        else:
            lag_report = m2_by_target.get(target, {})
            status = "inconclusive"
            reason = next((test["reason"] or test["calibration_reason"] for test in available
                           if test["reason"] or test["calibration_reason"]),
                          lag_report.get("parent_status", {}).get(source, "no eligible routed test"))
        result.append({
            "edge_id": edge["edge_id"], "source": source, "target": target,
            "direction": DIRECTIONS[edge["scale_direction"]], "semantic_rationale": edge.get("semantic_rationale"),
            "semantic_confidence": edge.get("semantic_confidence"), "status": status, "reason": reason,
            "tests": available,
        })
    return result


def graph_summary(graph):
    external = [item for item in graph["edges"] if item["source"] != item["target"]]
    counts = Counter(DIRECTIONS[item["scale_direction"]] for item in external)
    groups = joint_groups(graph)
    pairs = {(item["source"], item["target"]) for item in external}
    return {
        "nodes": len(graph["nodes"]),
        "accepted_external_edges": len(external),
        "direction_counts": {direction: counts[direction] for direction in ("upward", "downward", "intra")},
        "direction_ratios": {direction: counts[direction] / len(external) if external else None
                             for direction in ("upward", "downward", "intra")},
        "synergy_groups": len(groups),
        "joint_member_edge_ratio": sum(any(e["kind"] == "pid_joint" for e in item["evidence"])
                                       for item in external) / len(external) if external else None,
        "relations": [{"source": e["source"], "target": e["target"], "lag": e["weight"],
                       "kind": e["relation_type"]} for e in external],
    }, pairs


def covasim_regime_shift(shared, targets, config, intervention_day):
    train, test = (shared.loc[shared.split.eq(split)] for split in ("discovery_runs", "test_runs"))
    layer_names = [f"layer_{layer}_contacts" for layer in LAYERS]
    signals = {rid: {name: table.set_index("step")[name] for name in layer_names}
               for rid, table in shared.groupby("run_id", sort=False)}
    days = test.set_index(["run_id", "step"]).simulation_day
    specs = [(name, config["semantic_lag"]) for name in layer_names]
    result = {"day": intervention_day, "estimator": "discovery-fitted held-out drop-column ridge",
              "scope": "Predictive contributions at the preset public-health intervention boundary.",
              "targets": {}}
    for target in targets:
        clock = tuple(build_target_clock(table, target, config["ar_lags"]) for table in (train, test))
        full = predictor(clock, signals, specs, [], config)
        reduced = {layer: predictor(clock, signals, [item for item in specs if item[0] != name],
                                    [], config)["forecast"] for layer, name in zip(LAYERS, layer_names)}
        native_day = days.reindex(pd.MultiIndex.from_tuples(full["index"])).to_numpy()
        squared_error = (full["actual"] - full["forecast"]) ** 2
        intervals = {}
        for name, select in (("pre", native_day < intervention_day), ("post", native_day >= intervention_day)):
            intervals[name] = {
                "n": int(select.sum()),
                "full_mse": float(np.mean(squared_error[select])) if select.any() else None,
                "layer_delta_mse": {
                    layer: float(np.mean(((full["actual"] - estimate) ** 2 - squared_error)[select]))
                    if select.any() else None for layer, estimate in reduced.items()
                },
            }
        result["targets"][target] = {
            "windows": intervals,
            "trajectory_fit": [{"run_id": run, "step": step, "simulation_day": int(day),
                                "observed": actual, "forecast": forecast, "ar_forecast": baseline}
                               for (run, step), day, actual, forecast, baseline in
                               zip(full["index"], native_day, full["actual"], full["forecast"], full["ar"])],
        }
    return result


def run(experiment):
    if experiment.config["causal_discovery"].get("protocol_version") == "protocol_v3":
        from .stage7_protocol_v3 import run as report
        return report(experiment)
    all_funnels, rejected, sensitivity_rows, evidence_rows = [], [], [], []
    for model in experiment.models:
        model_dir = experiment.directory(model)
        model_rows, contrasts, contrast_rows = [], [], []
        shared = pd.read_parquet(model_dir / "stage2_shared_series.parquet")
        for entry in graph_entries(experiment, model):
            output = variant_dir(experiment, model, entry["index"])
            semantic = read_json(output / "stage1_semantic_graph.json")
            funnel = read_json(output / "execution_funnel.json")
            final = read_json(output / "final_causal_graph.json")
            executable = read_json(output / "executable_graph.json")
            m1, m2, m3, m4, m5, routes, settings = read_audit(output)
            metadata = {"model": model, "profile": entry["profile"], "repeat": entry["repeat_idx"]}
            contrast_meta = {**metadata, "Noise_Scale": noise_scale(experiment.config, 3)}
            metadata["Noise_Scale"] = noise_scale(experiment.config, 2)
            audited = audit_edges(semantic, funnel, m1, m2, m3, m4, m5, final)
            save_json(output / "exp3_candidate_dispositions.json", audited)
            evidence_rows.extend(full_evidence(audited, m2, m3, m4, m5, routes, final,
                                               {**metadata, "regime": "discovery"}))
            for graph_name, regime in (
                ("final_causal_graph", "discovery"),
                ("exp3_baseline_final_causal_graph", "matched_baseline"),
                ("contrast_final_causal_graph", "matched_contrast"),
            ):
                if regime == "discovery":
                    suite = (m1, m2, m3, m4, m5, routes, settings)
                    graph_result, graph_input = final, executable
                else:
                    graph_path = output / graph_name.replace("final_causal_graph", "executable_graph")
                    if not graph_path.is_file():
                        continue
                    suite = read_audit(output, graph_name)
                    graph_result = read_json(output / f"{graph_name}.json")
                    graph_input = read_json(graph_path)
                data, lags, granger, pid, decision, routing, options = suite
                labels = {**(metadata if regime == "discovery" else contrast_meta), "regime": regime}
                if regime != "discovery":
                    split = "exp3_baseline_runs" if regime == "matched_baseline" else "contrast_runs"
                    regime_funnel = {**funnel, "splits": {**funnel["splits"],
                                     "discovery_runs": funnel["splits"][split]}}
                    dispositions = audit_edges(
                        semantic, regime_funnel, data, lags, granger, pid, decision, graph_result)
                    evidence_rows.extend(full_evidence(
                        dispositions, lags, granger, pid, decision, routing, graph_result, labels))
                sensitivity_rows.extend(sensitivity(
                    graph_input, data, lags, granger, pid, options, experiment.config.get("sensitivity", {}), labels))
            statuses = Counter(item["status"] for item in audited)
            directions = Counter(item["direction"] for item in audited)
            scales = Counter(node["scale"] for node in semantic["nodes"])
            removed = Counter(report.get("error_type", "unknown") for report in m1["invalid_nodes"].values())
            executable_nodes = {item["node_id"] for item in executable["nodes"]}
            for node, detail in funnel["nodes"].items():
                if node not in executable_nodes:
                    failures = [detail["runs"][rid] for rid in funnel["splits"]["discovery_runs"]
                                if detail["runs"][rid]["status"] != "success"]
                    reason = failures[0].get("error_type") if failures else "not_executable"
                    removed[reason] += 1
            row = {
                **metadata,
                "phenomena": len(semantic["phenomena"]),
                **{f"nodes_{scale}": scales[scale] for scale in ("micro", "meso", "macro")},
                "code_valid": sum(node["code_valid"] for node in funnel["nodes"].values()),
                "executed_ok": len(executable_nodes), "m1_admitted": len(m1["valid_nodes"]),
                "removed_reasons": json.dumps(dict(removed), ensure_ascii=False, sort_keys=True),
                **{f"candidate_edges_{key}": directions[key] for key in ("upward", "downward", "intra")},
                "accepted_self_memory": sum(edge["relation_type"] == "self_memory" for edge in final["edges"]),
                "accepted_individual": sum(edge["relation_type"] == "individual_predictive" for edge in final["edges"]),
                "accepted_joint_synergy": len(joint_groups(final)), "accepted_external_edges": statuses["accepted"],
                "inconclusive": statuses["inconclusive"], "rejected": statuses["rejected"],
                "macro_target_candidate_indegree": json.dumps({
                    metric: sum(edge["target"] == node for edge in semantic["edges"])
                    for metric, node in semantic["macro_node_map"].items()
                }, sort_keys=True),
            }
            model_rows.append(row)
            ruled_out = sorted((item for item in audited if item["status"] == "rejected"),
                               key=lambda item: (item["semantic_confidence"] is None,
                                                 -(item["semantic_confidence"] or 0), item["edge_id"]))[:10]
            rejected.extend({"model": model, **entry, **item} for item in ruled_out)
            details, rows = compare(model, output, semantic, m1, final, shared, contrast_meta,
                                    graph_summary, experiment.config[model])
            if details is not None:
                contrasts.append(details)
                contrast_rows.extend(rows)
        all_funnels.extend(model_rows)
        write_table(model_dir, "exp3_evidence_funnel", model_rows)
        save_json(model_dir / "exp3_falsified_hypotheses.json", [item for item in rejected if item["model"] == model])
        slug = "fish_regime" if model == "fish" else "covasim_policy"
        for directory in (experiment.output, model_dir):
            write_table(directory, f"exp3_{slug}_contrast", contrast_rows)
            save_json(directory / f"exp3_{slug}_contrast.json", contrasts)
        if model == "covasim":
            shift = covasim_regime_shift(shared, experiment.config[model]["macro_targets"],
                                         experiment.config["forecast"], experiment.config[model]["intervention_day"])
            shift["Noise_Scale"] = noise_scale(experiment.config, 2)
            for directory in (experiment.output, model_dir):
                save_json(directory / "exp3_covasim_intervention_shift.json", shift)
    save_json(experiment.output / "exp3_falsified_hypotheses.json", rejected)
    write_table(experiment.output, "exp3_evidence_funnel", all_funnels)
    write_table(experiment.output, "exp3_sensitivity", sensitivity_rows)
    write_table(experiment.output, "exp3_all_candidate_evidence", evidence_rows)


if __name__ == "__main__":
    stage_cli(run, __doc__)
