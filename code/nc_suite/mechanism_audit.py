"""Re-estimate PID on the original alignment and export the decision evidence."""
from collections import defaultdict

from causal_discovery._common import supported_parent_lags
from causal_discovery.m1_data import align_target
from causal_discovery.m4_pid import lagged_mmi_pid, marginal_score
from causal_discovery._common import settings
from causal_discovery.m5_graph import integrate_graph

from .common import overlay, read_json
from .stage5_exp1_calibration import joint_groups


def read_audit(output, graph_name="final_causal_graph"):
    audit = output / f"{graph_name}_audit"
    return tuple(read_json(audit / f"{name}.json") for name in (
        "m1_data", "m2_lag_results", "m3_granger_results", "m4_pid_results",
        "m5_decision_report", "routing", "parameters",
    ))


def recalibrate_pid(m1, m2, records, config):
    config = settings(config)
    parents_by_target = defaultdict(set)
    for edge in m1["valid_edges"]:
        parents_by_target[edge["target"]].add(edge["source"])
    lag_by_target = {row["target"]: row for row in m2}
    aligned_by_target = {}
    result = []
    for record in records:
        a, b = record["sources"]
        target = record["target"]
        lag = lag_by_target[target]
        parents = sorted(parents_by_target[target])
        selected = supported_parent_lags(lag, parents)
        if target not in aligned_by_target:
            aligned_by_target[target] = align_target(m1, target, parents)
        aligned = aligned_by_target[target]
        result.append(lagged_mmi_pid(
            aligned["parents"][a], aligned["parents"][b], aligned["y"],
            {source: selected[source][0] for source in (a, b)}, sources=(a, b), target=target,
            primary_lags=lag.get("primary_lags", {}), steps=aligned["steps"], config=config, pair_marginals=False,
        ))
        if record.get("canonical_marginals"):
            result[-1]["canonical_marginals"] = {
                s:marginal_score(aligned["parents"][s], aligned["y"], selected[s][0], s, target, aligned["steps"],config)
                for s in record["canonical_marginals"]}
    return result


def sensitivity(graph, m1, m2, m3, m4, config, grid, metadata):
    base_alpha, base_bins = config["decision"]["alpha"], config["pid"]["bins"]
    for variable, values in (("decision_alpha", grid.get("alpha", [base_alpha])),
                             ("pid_bins", grid.get("bins", [base_bins])), ("correction", ["bh"])):
        for value in values:
            alpha, bins = (value, base_bins) if variable == "decision_alpha" else (base_alpha, value if variable == "pid_bins" else base_bins)
            correction = value if variable == "correction" else "by"
            records = m4 if bins == base_bins else recalibrate_pid(
                m1, m2, m4, overlay(config, {"pid": {"bins": bins}}))
            decision = overlay(config, {"decision": {"alpha": alpha, "correction": correction}, "pid": {"bins": bins}})
            final = integrate_graph(graph, m1, m2, m3, records, decision)["graph"]
            calibrated = sum(all(record["tests"].get(test, {}).get("calibration", {}).get("p_value_valid") is True
                                 for test in ("joint", "synergy")) for record in records)
            yield {
                **metadata, "scope": "sensitivity_only", "correction": correction, "varied": variable, "decision_alpha": alpha, "pid_bins": bins,
                "upstream_calibration_alpha": config["calibration"]["alpha"],
                "upstream_calibration_note": "M3 and M4 status decisions use their original calibration threshold.",
                "evaluated_pid_pairs": len(records), "calibrated_pairs": calibrated,
                "calibrated_pair_fraction": calibrated / len(records) if records else None,
                "accepted_external_edges": sum(edge["source"] != edge["target"] for edge in final["edges"]),
                "accepted_synergy_groups": len(joint_groups(final)),
            }


def full_evidence(audited, m2, m3, m4, m5, routes, final, metadata):
    by_target = {record["target"]: record for record in m2}
    route_by_target = {record["target"]: record["method"] for record in routes}
    granger = {(record["source"], record["target"]): record for record in m3}
    for edge in audited:
        source, target = edge["source"], edge["target"]
        tests = edge["tests"] or [{}]
        for test in tests:
            yield {
                **metadata, "row_type": "candidate_edge", "edge_id": edge["edge_id"], "source": source,
                "other_source": test.get("other_parent"), "target": target, "direction": edge["direction"],
                "route_method": route_by_target.get(target, "self_history_only").replace("self_history_only", "self_memory_only"),
                "primary_lag": by_target.get(target, {}).get("primary_lags", {}).get(source),
                "m2_status": by_target.get(target, {}).get("parent_status", {}).get(source),
                "test": "marginal" if test else None, "status": edge["status"], "reason": edge["reason"],
                "p_value": test.get("p", granger.get((source, target), {}).get("p_value")),
                "p_by": test.get("p_by"), "prediction_gain": test.get("delta_mse"),
                "gain_bits": test.get("delta_bits"), "test_status": test.get("status"),
            }
    hypotheses = m5["correction"]["hypotheses"]
    for index, record in enumerate(m4):
        a, b = record["sources"]
        target = record["target"]
        unique, primary = record.get("unique", {}), record.get("primary_lags", {})
        for name, test in (record["tests"] or {"pair": {}}).items():
            correction = hypotheses.get(f"p:{index}:{name}", {})
            yield {
                **metadata, "row_type": "pid_pair", "source": a, "other_source": b, "target": target,
                "route_method": "m4_pid", "primary_lag": primary.get(a), "other_primary_lag": primary.get(b),
                "R_bits": record.get("redundancy"), "U1_bits": unique.get(a), "U2_bits": unique.get(b),
                "S_bits": record.get("synergy"), "test": name, "gain_bits": test.get("gain_bits"),
                "p_value": test.get("calibration", {}).get("p_value"), "p_by": correction.get("adjusted_p_value"),
                "status": test.get("status", record["status"]),
                "reason": record.get("reason") or test.get("calibration", {}).get("reason"),
            }
    for edge in final["edges"]:
        if edge["source"] == edge["target"]:
            yield {
                **metadata, "row_type": "self_memory", "edge_id": edge.get("edge_id"),
                "source": edge["source"], "target": edge["target"], "route_method": "self_memory_only",
                "primary_lag": edge["weight"], "status": "accepted",
            }
