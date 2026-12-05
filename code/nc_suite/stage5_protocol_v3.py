"""Paired, reproducible comparison with the frozen seven-regime v2 stress suite."""
from contextlib import nullcontext
from pathlib import Path
import time

import numpy as np
import pandas as pd

from causal_discovery._common import settings
from causal_discovery.protocol_v3 import run as discover
from causal_discovery.v3_predictor import cpu_workers,process_pool
from .common import ROOT, read_json, save_json, write_table
from .stage5_exp1_calibration import benchmark, evaluate, synthetic_graph

REGIMES = ("nonlinear_lag","xor_synergy","redundancy_confound","feedback_cycle_constant",
           "pure_null","strong_ar_smooth","high_collinear_parents")


def one_case(task):
    regime, trial, budget, cfg, directory = task
    seed = budget["seed"] if trial == 0 else int(
        np.random.SeedSequence([budget["seed"],trial,17011]).generate_state(1)[0])
    series,truth = benchmark(regime,{**budget,"seed":seed})
    out = directory/regime/f"trial_{trial}"/"final.json"
    result = discover(synthetic_graph(series,regime),out,cfg)
    graph = result["graph"]
    true_joint = (frozenset({"A","B"}),"Z") if regime=="xor_synergy" else None
    groups = graph["joint_groups"]
    interactions = [g for g in groups if g["synergistic_interaction"]]
    edges = [{**e,"lag":e["weight"]} for e in graph["edges"]]
    metric = evaluate(edges,interactions,truth,true_joint)
    accepted = {(frozenset(g["sources"]),g["target"]) for g in interactions}
    false = accepted - ({true_joint} if true_joint else set())
    false_groups = len(false)
    if not metric["Predicted_Edges"] and not truth:
        metric["Edge_F1"] = None
    row = {"Regime":regime,"Trial":trial,"Seed":seed,"R":budget["runs"],"T":budget["length"],
           **metric,"False_Synergy_Rate":int(bool(false)),"False_Synergy_Groups":false_groups,
           "Any_External_Edge":int(metric["Predicted_Edges"]>0),
           "Predictive_Groups":len(groups),"Synergistic_Groups":len(interactions),
           "Elapsed_s":result["report"]["elapsed_seconds"]}
    save_json(out.parent/"metrics.json",row)
    return row


def archive_individual_metrics(budget, archive):
    """Score v2 individual edges with the same rule used for v3 group-only evidence."""
    metrics = []
    for regime in REGIMES:
        for trial in range(budget["n_trials"]):
            seed = budget["seed"] if trial == 0 else int(
                np.random.SeedSequence([budget["seed"],trial,17011]).generate_state(1)[0])
            _,truth = benchmark(regime,{**budget,"seed":seed})
            folder = archive/"stress"/regime/f"trial_{trial}"
            final = read_json(folder/"final.json")
            audit = read_json(folder/"final_audit"/"pipeline_report.json")
            edges = [{**e,"lag":e["weight"]} for e in final["edges"]
                     if e["source"]!=e["target"] and e["relation_type"]=="individual_predictive"]
            card = evaluate(edges,[],truth,None)
            metrics.append({"Regime":regime,"Individual_Edge_F1":card["Edge_F1"] if truth or edges else None,
                 "Individual_Recall":card["Recall"],"Any_External_Edge":int(bool(edges)),
                 "Individual_FDR":card["Empirical_FDR"],"Elapsed_s":audit["elapsed_seconds"]})
    return pd.DataFrame(metrics).groupby("Regime").mean(numeric_only=True)


def run(experiment):
    started = time.perf_counter()
    cfg = settings(experiment.config["causal_discovery"])
    budget = experiment.config["synthetic"]
    workers = cpu_workers(cfg["v3"]["cpu_workers"]) if cfg["v3"]["backend"]=="cpu" else 1
    cfg["v3"]["cpu_workers"] = 1  # Parallelize whole trials and avoid nested pools.
    tasks = [(regime,trial,budget,cfg,experiment.output/"exp1_v3_trials") for regime in REGIMES
             for trial in range(budget["n_trials"])]
    with (process_pool(workers) if workers>1 else nullcontext(None)) as pool:
        rows = []
        for row in (pool.map(one_case,tasks) if pool else map(one_case,tasks)):
            rows.append(row)
            print(f"Exp 1 v3 {row['Regime']} trial {row['Trial']}: {row['Elapsed_s']:.2f}s",flush=True)
    frame = pd.DataFrame(rows)
    write_table(experiment.output,"exp1_v3_trials",rows)
    means = frame.drop(columns=["Trial","Seed"]).groupby("Regime").mean(numeric_only=True).reset_index()
    means.insert(1,"Method","protocol_v3")
    means=means.assign(Individual_Edge_F1=means.Edge_F1,Individual_Recall=means.Recall,
                       Individual_FDR=means.Empirical_FDR)
    baseline = ROOT/"nc_suite/results/protocol_v2_checks/exp1_v2_validation.csv"
    if baseline.is_file() and (budget["runs"],budget["length"],budget["n_trials"],budget["seed"]) == (8,640,5,701):
        prior = pd.read_csv(baseline).replace({"Method":{"proposed":"protocol_v2"}})
        # Archived comparator rows use exactly the same generated data and trial seeds.
        comparison = archive_individual_metrics(budget,baseline.parent)
        prior = prior.merge(comparison,how="left",left_on="Regime",right_index=True)
        extra = list(comparison.columns)
        prior.loc[prior.Method!="protocol_v2",extra] = np.nan
        means = pd.concat([means,prior],ignore_index=True)
    write_table(experiment.output,"exp1_v3_validation",means.astype(object).where(pd.notnull(means),None).to_dict("records"))
    save_json(experiment.output/"exp1_v3_timing.json",{"elapsed_seconds":time.perf_counter()-started,
        "trials":len(rows),"backend":cfg["v3"]["backend"],"workers":workers})
