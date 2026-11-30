"""Summaries for matched simulator regimes on a common set of eligible edges."""
from .common import read_json, read_yaml, root_path
from .indicators import LAYERS


def layer_counts(semantic, graph, eligible):
    layers = {}
    for node in semantic["nodes"]:
        node_id = node["node_id"]
        inferred = [layer for layer in LAYERS if node_id == f"layer_{layer}_contacts"]
        layers[node_id] = set(node.get("contact_layers", inferred))
    accepted = {(edge["source"], edge["target"]) for edge in graph["edges"]} & eligible
    results = {}
    for layer in LAYERS:
        candidates = {pair for pair in eligible if any(layer in layers.get(node, ()) for node in pair)}
        results[layer] = {
            "shared_candidates": len(candidates), "accepted": len(candidates & accepted),
            "retention": len(candidates & accepted) / len(candidates) if candidates else None,
        }
    return results


def epidemiology(shared, split):
    rows = shared.loc[shared.split.eq(split)]
    return [{"seed": int(seed), "peak_active_infectious_load": float(part.active_infectious_load.max()),
             "cumulative_infections": float(part.daily_new_infections.sum())}
            for seed, part in rows.groupby("seed", sort=True)]


def compare(model, output, semantic, main_m1, main_final, shared, metadata, summarize, config):
    if not (output / "contrast_executable_graph.json").is_file():
        return None, []
    contrast_graph = read_json(output / "contrast_final_causal_graph.json")
    contrast_m1 = read_json(output / "contrast_final_causal_graph_audit" / "m1_data.json")
    if (output / "exp3_baseline_executable_graph.json").is_file():
        main_final = read_json(output / "exp3_baseline_final_causal_graph.json")
        main_m1 = read_json(output / "exp3_baseline_final_causal_graph_audit" / "m1_data.json")
        split = "exp3_baseline_runs"
    else:
        split = "discovery_runs"
    shared_nodes = set(main_m1["valid_nodes"]) & set(contrast_m1["valid_nodes"])
    main_candidates, contrast_candidates = [
        {(edge["source"], edge["target"]) for edge in m1["valid_edges"]} for m1 in (main_m1, contrast_m1)
    ]
    eligible = {
        (source, target) for source, target in main_candidates & contrast_candidates
        if source != target and {source, target} <= shared_nodes
    }
    names = ("predation", "free_schooling") if model == "fish" else ("baseline_ttq_day20", "unmitigated")
    seeds = sorted(int(seed) for seed in shared.loc[shared.split.eq("contrast_runs"), "seed"].unique())
    details = {**metadata, "shared_testable_nodes": len(shared_nodes), "shared_candidate_edges": len(eligible),
               "shared_node_ids": sorted(shared_nodes), "shared_candidate_pairs": sorted(eligible),
               "matched_seeds": seeds}
    accepted = []
    rows = []
    for name, graph, m1, group in zip(names, (main_final, contrast_graph), (main_m1, contrast_m1),
                                      (split, "contrast_runs")):
        summary, pairs = summarize(graph)
        common = {**graph, "edges": [edge for edge in graph["edges"]
                                     if (edge["source"], edge["target"]) in eligible]}
        common_stats, _ = summarize(common)
        report = {**summary, "m1_admitted_nodes": len(m1["valid_nodes"]),
                  "shared_accepted_edges": len(pairs & eligible),
                  "shared_direction_counts": common_stats["direction_counts"],
                  "shared_direction_ratios": common_stats["direction_ratios"]}
        row = {
            **metadata, "regime": name, "matched_seed_count": len(seeds), "m1_admitted_nodes": len(m1["valid_nodes"]),
            "shared_testable_nodes": len(shared_nodes), "shared_candidate_edges": len(eligible),
            "accepted_external_edges": summary["accepted_external_edges"],
            "shared_accepted_edges": report["shared_accepted_edges"], "synergy_groups": summary["synergy_groups"],
        }
        row.update({f"{key}_ratio": val for key, val in summary["direction_ratios"].items()})
        row.update({f"shared_{key}_ratio": val for key, val in common_stats["direction_ratios"].items()})
        if model == "covasim":
            report["contact_layers"] = layer_counts(semantic, graph, eligible)
            report["seed_outcomes"] = epidemiology(shared, group)
            for layer, values in report["contact_layers"].items():
                row.update({f"layer_{layer}_{key}": val for key, val in values.items()})
            for metric in ("peak_active_infectious_load", "cumulative_infections"):
                vals = [record[metric] for record in report["seed_outcomes"]]
                row[metric + "_mean"] = sum(vals) / len(vals) if vals else None
            row["intervention_day"] = config["intervention_day"] if name == names[0] else None
        else:
            row["predators"] = read_yaml(root_path(config["config_path"]))["parameters"]["fish"]["N_p"] if name == names[0] else (
                config["regime_contrast"]["no_predator_N_p"])
        details[name] = report
        rows.append(row)
        accepted.append(pairs & eligible)
    left, right = accepted
    union = left | right
    details["shared_pair_jaccard"] = len(left & right) / len(union) if union else None
    details[f"{names[0]}_only"] = sorted(left - right)
    details[f"{names[1]}_only"] = sorted(right - left)
    return details, rows
