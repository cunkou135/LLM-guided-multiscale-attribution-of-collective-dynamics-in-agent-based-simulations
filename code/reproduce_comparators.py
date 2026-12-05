"""Recompute the archived seven-regime comparison rows from the original generators."""
from pathlib import Path

import numpy as np
import pandas as pd

from causal_discovery.pipeline import run_pipeline
from causal_discovery.v3_predictor import cpu_workers,process_pool
from nc_suite.baseline_estimators import ESTIMATORS
from nc_suite.common import read_yaml,write_table
from nc_suite.stage4_baselines import fit_baseline
from nc_suite.stage5_exp1_calibration import benchmark,evaluate,joint_groups,synthetic_graph
from nc_suite.stage5_protocol_v3 import REGIMES


def compare_case(spec):
    regime,trial,configuration,dest=spec
    budget=configuration["synthetic"]
    seed=budget["seed"] if trial==0 else int(
        np.random.SeedSequence([budget["seed"],trial,17011]).generate_state(1)[0])
    runs,truth=benchmark(regime,{**budget,"seed":seed})
    expected=(frozenset({"A","B"}),"Z") if regime=="xor_synergy" else None
    causal=configuration["causal_discovery"]
    output=dest/regime/f"trial_{trial}"/"final.json"
    legacy=run_pipeline(synthetic_graph(runs,regime),output,causal)["graph"]
    directed=[{**e,"lag":e["weight"]} for e in legacy["edges"] if e["relation_type"]=="individual_predictive"]
    found=[{**e,"lag":e["weight"]} for e in legacy["edges"]]
    base=evaluate(found,joint_groups(legacy),truth,expected)
    strict=evaluate(directed,[],truth,None)
    rows=[{"Regime":regime,"Trial":trial,"Method":"protocol_v2",**base,
           "Individual_Edge_F1":strict["Edge_F1"] if truth or directed else None,
           "Individual_Recall":strict["Recall"],"Individual_FDR":strict["Empirical_FDR"]}]
    options={"alpha":causal["decision"]["alpha"],**configuration["baseline_options"]}
    for method in ESTIMATORS:
        if method not in configuration["baselines"]:
            continue
        graph=fit_baseline(method,runs,causal["rnn"]["max_lag"],options=options)
        metrics=evaluate(graph["edges"],graph.get("joint",[]),truth,expected)
        if method!="surd":metrics["Synergy_F1"]=None
        rows.append({"Regime":regime,"Trial":trial,"Method":method,**metrics})
    return rows


def run(experiment):
    root=Path(__file__).resolve().parent
    configuration=read_yaml(root/"nc_suite/configs/experiment_config.yaml")
    budget=configuration["synthetic"]
    tasks=[(r,i,configuration,experiment.output/"exp1_legacy_recomputed")
           for r in REGIMES for i in range(budget["n_trials"])]
    with process_pool(cpu_workers(experiment.config["causal_discovery"]["v3"]["cpu_workers"])) as pool:
        records=[row for result in pool.map(compare_case,tasks) for row in result]
    write_table(experiment.output,"exp1_recomputed_comparison_trials",records)
    mean=pd.DataFrame(records).drop(columns="Trial").groupby(["Regime","Method"]).mean(numeric_only=True).reset_index()
    proposed=pd.read_csv(experiment.output/"exp1_v3_validation.csv")
    final=pd.concat([proposed.loc[proposed.Method.eq("protocol_v3")],mean],ignore_index=True)
    write_table(experiment.output,"exp1_recomputed_comparison",final.astype(object).where(pd.notnull(final),None).to_dict("records"))
