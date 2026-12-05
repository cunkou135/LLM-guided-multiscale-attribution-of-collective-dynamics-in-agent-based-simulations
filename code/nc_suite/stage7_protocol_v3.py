"""Render OOF evidence and frozen triangle decisions without reading held-out runs."""
from collections import Counter
import json

from .common import graph_entries,read_json,save_json,variant_dir,write_table
from .noise import noise_scale


def run(experiment):
    all_funnels, all_evidence, all_paths, sensitivity, excluded = [], [], [], [], []
    alpha = experiment.config["causal_discovery"]["decision"]["alpha"]
    for model in experiment.models:
        directory = experiment.directory(model)
        model_funnels,model_paths,model_excluded = [],[],[]
        for entry in graph_entries(experiment,model):
            output=variant_dir(experiment,model,entry["index"])
            metadata={"model":model,"profile":entry["profile"],"repeat":entry["repeat_idx"],
                      "Noise_Scale":noise_scale(experiment.config,2),"protocol":"protocol_v3"}
            semantic=read_json(output/"stage1_semantic_graph.json")
            runnable=read_json(output/"executable_graph.json")
            funnel=read_json(output/"execution_funnel.json")
            final=read_json(output/"final_causal_graph.json")
            audit=output/"final_causal_graph_audit"
            m1=read_json(audit/"m1_data.json")
            evidence=read_json(audit/"v3_evidence.json")
            tests={(r["source"],r["target"]):r for r in evidence["edges"]}
            executable_nodes={n["node_id"] for n in runnable["nodes"]}
            admitted=set(m1["valid_nodes"])
            edges={(e["source"],e["target"]) for e in final["edges"] if e["source"]!=e["target"]}
            dispositions=[]
            for edge in semantic["edges"]:
                a,b=edge["source"],edge["target"]
                row=tests.get((a,b),{})
                if not {a,b}<=executable_nodes:
                    status="stage2_endpoint_unavailable"
                elif not {a,b}<=admitted:
                    status="m1_endpoint_not_admitted"
                elif (a,b) in edges:
                    status="accepted"
                elif row.get("p") is None:
                    status="inconclusive"
                else:
                    status="not_supported"
                dispositions.append({**metadata,**edge,**row,"status":status,"family":"single"})
            save_json(output/"exp3_candidate_dispositions.json",dispositions)
            all_evidence.extend(dispositions)
            all_evidence.extend({**metadata,**g,"family":"self"} for g in evidence["self_memory"])
            all_evidence.extend({**metadata,**g,"family":"group"} for g in evidence["joint_groups"])
            path_rows=[{**metadata,**r,"family":"path"} for r in evidence["paths"]]
            all_paths.extend(path_rows)
            model_paths.extend(path_rows)
            all_evidence.extend(path_rows)
            save_json(output/"exp3_exploratory_open_paths.json",evidence["exploratory_open_paths"])
            statuses=Counter(v["status"] for v in dispositions)
            path_status=Counter(v["status"] for v in path_rows)
            scales=Counter(n["scale"] for n in semantic["nodes"])
            directions=Counter(e["scale_direction"] for e in semantic["edges"])
            exclusions=Counter(v.get("error_type","m1") for v in m1["invalid_nodes"].values())
            exclusions["stage2_endpoint_unavailable"]=len(semantic["nodes"])-len(executable_nodes)
            row={**metadata,"candidate_edges":len(semantic["edges"]),
                 "phenomena":len(semantic.get("phenomena",[])),
                 **{f"nodes_{s}":scales[s] for s in ("micro","meso","macro")},
                 "candidate_edges_upward":directions["upward"]+directions["bottom_up"],
                 "candidate_edges_downward":directions["downward"]+directions["top_down"],
                 "candidate_edges_intra":directions["intra"]+directions["intra_scale"],
                 "removed_reasons":json.dumps(dict(exclusions),ensure_ascii=False,sort_keys=True),
                 "macro_target_candidate_indegree":json.dumps(
                     {k:sum(e["target"]==v for e in semantic["edges"])
                      for k,v in semantic.get("macro_node_map",{}).items()},sort_keys=True),
                 "code_valid":sum(n["code_valid"] for n in funnel["nodes"].values()),
                 "executed_ok":len(executable_nodes),"m1_admitted":len(admitted),
                 "tested_single_edges":len(tests),"accepted_external_edges":len(edges),
                 "accepted_self_memory":sum(e["source"]==e["target"] for e in final["edges"]),
                 "accepted_individual":len(edges),"rejected":statuses["not_supported"],
                 "accepted_joint_synergy":sum(g["synergistic_interaction"] for g in final["joint_groups"]),
                 "joint_predictive_groups":len(final["joint_groups"]),
                 "synergistic_groups":sum(g["synergistic_interaction"] for g in final["joint_groups"]),
                 **{k:statuses[k] for k in ("inconclusive","not_supported")},
                 "frozen_triangles":len(path_rows),"direct_plus_mediated":path_status["direct_plus_mediated"],
                 "mediated_compatible":path_status["mediated_compatible"]}
            model_funnels.append(row)
            model_excluded.extend(v for v in dispositions if v["status"]=="not_supported")
            families={"single":list(tests.values()),"self":evidence["self_memory"],
                      "group":[g[k] for g in evidence["joint_groups"] for k in ("joint","synergy")],
                      "path":[v for r in evidence["paths"] for v in (r,r["below_margin"])]}
            for family,rows in families.items():
                for method,key in (("BH","q_bh"),("BY","q_by"),("uncorrected","p")):
                    sensitivity.append({**metadata,"family":family,"method":method,"alpha":alpha,
                        "family_size":len(rows),"evaluated":sum(r.get("p") is not None for r in rows),
                        "accepted":sum(r.get(key) is not None and r[key]<=alpha for r in rows)})
        all_funnels.extend(model_funnels)
        excluded.extend(model_excluded)
        write_table(directory,"exp3_evidence_funnel",model_funnels)
        write_table(directory,"exp3_cross_scale_paths",model_paths)
        save_json(directory/"exp3_falsified_hypotheses.json",model_excluded)
        slug="fish_regime" if model=="fish" else "covasim_policy"
        for dest in (directory,experiment.output):
            write_table(dest,f"exp3_{slug}_contrast",[])
            if model=="covasim":
                save_json(dest/"exp3_covasim_intervention_shift.json",
                          {"status":"not_run","reason":"Frozen design disables regime contrast; held-out runs are reserved for Exp 2."})
    save_json(experiment.output/"exp3_falsified_hypotheses.json",excluded)
    write_table(experiment.output,"exp3_evidence_funnel",all_funnels)
    write_table(experiment.output,"exp3_cross_scale_paths",all_paths)
    write_table(experiment.output,"exp3_sensitivity",sensitivity)
    write_table(experiment.output,"exp3_all_candidate_evidence",all_evidence)
