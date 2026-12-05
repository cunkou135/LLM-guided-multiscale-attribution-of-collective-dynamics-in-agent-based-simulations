"""Replay the publication few-shot and Covasim alias sensitivity evidence."""
from argparse import ArgumentParser
from itertools import combinations
from pathlib import Path
import json
import sys

import numpy as np
import pandas as pd
import yaml

from archive_paths import read_archive_json

ROOT=Path(__file__).resolve().parents[1]
parser=ArgumentParser(description=__doc__)
parser.add_argument("--archive",type=Path,required=True)
parser.add_argument("--output-dir",type=Path,required=True)
args=parser.parse_args()
archive=args.archive.resolve(strict=True)
TEMP=args.output_dir.resolve()
if TEMP.is_relative_to(archive) or TEMP.exists():
    parser.error("Choose a new output directory outside the archive.")
DATA=archive/"data"
INPUTS=DATA/"inputs"
FROZEN=INPUTS/"abms_lab/nc_suite/results/step4_v3/full"
OUT=DATA/"exp2_cross_scale_targets"
sys.path.insert(0,str(ROOT/"code"))
from causal_discovery.m5_graph import adjust_pvalues
from nc_suite.common import overlay,read_json
from nc_suite.exp2_cross_scale_targets import MACROS, NEW, curate_target, frozen_graphs
from nc_suite.stage6_exp2_forecast_eval import (
    build_target_clock, exact_signed_rank, graph_spec, measure_forecast, predictor,
    perturb_series, raw_run_series, semantic_run_series, training_scales,
)

CONF=overlay(*(yaml.safe_load(p.read_text(encoding="utf8")) for p in (
    INPUTS/"abms_lab/nc_suite/configs/experiment_config.yaml",
    DATA/"configs_and_provenance/experiment_config_step4_v3.yaml")))
CFG=CONF["forecast"]
assert (CFG["ridge_alpha"],CFG["ar_lags"],CFG["horizons"])==(1.0,4,[1,2,4,8])
assert CONF["noise"]["observational_noise_ratio"]==.05
MAIN="daily_new_infections"
ALIAS="meso_all_layer_component_infectious_fraction"
MACRO="active_infectious_load"
LAYERS={f"meso_{network}_infectious_fraction" for network in ("workplace","community","household")}
TARGETS={"covasim": (MAIN, MACRO, "infectious_exposure"),
         "fish": ("fish_social_startle","spatial_comp_polarization","singleton_comp_fraction")}
FROZEN_METHODS={"Proposed":"proposed","No screening":"stage1_unfiltered","LLM-pairwise":"llm_pairwise","AR":"ar"}
BUDGETS={1:8,2:28,8:1}
KEY=["Model","Target","Horizon","Training_Trajectories","Method"]
SEED_KEY=KEY+["Heldout_Seed"]
COMP="Comparator"
DIFF="Delta_RMSE_vs_Proposed"
AGG="Equal-weight mean of per-seed RMSE or NRMSE over all discovery subsets; SD uses ddof=1."
POOL="Per subset: sqrt(sum(seed SSE)/sum(seed rows)) / training outcome SD; average across subsets."
arc=pd.read_csv(OUT/"multi_horizon_forecast.csv").query("Window=='all'").set_index(["Model","Target","Horizon","Method"])
few=pd.read_csv(OUT/"few_shot_summary.csv").set_index(KEY)
frozen_single=pd.read_csv(OUT/"per_seed_metrics.csv").query("Window=='all'").set_index(["Model","Target","Horizon","Method","Seed"])
subsets_log=[]

def remove_sources(spec, deleted):
    parents, products=spec
    return ([key for key in parents if key[0] not in deleted],
            [pair for pair in products if not any(key[0] in deleted for key in pair)])

def summarize_subset(result, index, ar_reference, label, meta, subset):
    actual=result["actual"]
    errs=(actual-result["forecast"])**2
    ar_errs=(actual-result["ar"])**2
    np.testing.assert_allclose(result["ar"],ar_reference["forecast"],rtol=0,atol=1e-12)
    assert result["index"]==ar_reference["index"]
    np.testing.assert_array_equal(actual,ar_reference["actual"])
    assert result["train_scale"]==ar_reference["train_scale"] and result["train_scale"]>0
    summary=measure_forecast(result)
    if meta["Training_Trajectories"]==8 and label in FROZEN_METHODS|{"No meso (frozen)":"ablation_no_meso"}:
        method=(FROZEN_METHODS|{"No meso (frozen)":"ablation_no_meso"})[label]
        key=(meta["Model"],meta["Target"],meta["Horizon"],method)
        frozen=arc.loc[key]
        np.testing.assert_allclose(
            [summary[x] for x in ("Test_NRMSE","Predictive_Gain_over_AR","Edge_Count","Heldout_Observations")],
            [frozen[x] for x in ("Test_NRMSE","Predictive_Gain_over_AR","Edge_Count","Heldout_Observations")],
            rtol=0,atol=1e-12,err_msg=str(key))
    rows=[]
    for seed in range(301,309):
        select=index==seed
        n=int(select.sum())
        assert n>0
        sse=float(errs[select].sum())
        ar_sse=float(ar_errs[select].sum())
        rmse=np.sqrt(sse/n)
        nrmse=rmse/result["train_scale"]
        if meta["Training_Trajectories"]==8 and label in FROZEN_METHODS|{"No meso (frozen)":"ablation_no_meso"}:
            np.testing.assert_allclose(nrmse,frozen_single.loc[(*key,seed),"Test_NRMSE"],rtol=0,atol=1e-12)
        rows.append({**meta,"Method":label,"Heldout_Seed":seed,"Training_Subset":subset,
                     "Observed_Rows":n,"Test_SSE":sse,"AR_SSE":ar_sse,"Train_Outcome_SD":result["train_scale"],
                     "Test_RMSE":rmse,"Test_NRMSE":nrmse})
    subsets_log.append({**meta,"Method":label,"Training_Subset":subset,**summary})
    return rows

def run_model(model):
    root=FROZEN/model
    shared=pd.read_parquet(root/"stage2_shared_series.parquet")
    binds=read_json(root/"stage1_semantic_graph.json")["macro_node_map"]|NEW[model]
    parts=[shared[shared.split.eq(split)] for split in ("discovery_runs","test_runs")]
    seed_of=shared.drop_duplicates("run_id").set_index("run_id").seed.to_dict()
    train_ids,test_ids=(sorted(p.run_id.unique(),key=seed_of.get) for p in parts)
    assert [seed_of[rid] for rid in train_ids]==list(range(201,209))
    assert [seed_of[rid] for rid in test_ids]==list(range(301,309))
    allowed={n["node_id"] for n in read_json(root/"executable_graph.json")["nodes"]}
    funnel=read_archive_json(root/"execution_funnel.json",INPUTS)
    clean=semantic_run_series(root,[*train_ids,*test_ids],funnel)
    clean={rid:{n:x for n,x in run.items() if n in allowed} for rid,run in clean.items()}
    raw={rid:run for split in ("discovery_runs","test_runs")
         for rid,run in raw_run_series(shared,MACROS[model],split).items()}
    sem=perturb_series(clean,training_scales(clean,train_ids),seed_of,.05)
    noisy=perturb_series(raw,training_scales(raw,train_ids),seed_of,.05)
    graphs=frozen_graphs(root,CONF,allowed,set())
    for target in TARGETS[model]:
        node=binds[target]
        macro=target in MACROS[model]
        target_shared=shared if macro else curate_target(shared,clean,node,target)
        history=noisy if macro else {rid:{target:run[node].iloc[:,0]} for rid,run in sem.items()}
        specs={label:(([],[]) if name=="ar" else graph_spec(graphs[name],node,CFG))
               for label,name in FROZEN_METHODS.items()}
        if target==MAIN:
            proposed=specs["Proposed"]
            specs["Proposed_keep_macro_only"]=remove_sources(proposed,{ALIAS})
            specs["Proposed_keep_cross_layer_only"]=remove_sources(proposed,{MACRO})
            specs["No_meso_genuine_only"]=remove_sources(specs["Proposed_keep_macro_only"],LAYERS)
            specs["No meso (frozen)"]=graph_spec(graphs["ablation_no_meso"],node,CFG)
            for baseline in ("No screening","LLM-pairwise"):
                original=specs[baseline]
                assert {ALIAS,MACRO} <= {n for n,_ in original[0]}
                specs[baseline+"_dedup"]=remove_sources(original,{ALIAS})
            a,b=specs["No_meso_genuine_only"],specs["No meso (frozen)"]
            exact_specs=set(a[0])==set(b[0]) and {tuple(sorted(p)) for p in a[1]}=={tuple(sorted(p)) for p in b[1]}
            print("No meso lag and product specifications strictly identical:",exact_specs,flush=True)
            print("No meso differences:",sorted(set(a[0])-set(b[0])),sorted(set(b[0])-set(a[0])),a[1],b[1],flush=True)
        for h in (CFG["horizons"] if target==MAIN else (4,)):
            clocks=tuple(build_target_clock(target_shared[target_shared.split.eq(split)],target,
                                           CFG["ar_lags"],h,predictors=history)
                         for split in ("discovery_runs","test_runs"))
            for budget in (BUDGETS if h==4 else (8,)):
                for subset in combinations(train_ids,budget):
                    train_clock={rid:block for rid,block in clocks[0].items() if rid in subset}
                    assert set(train_clock)==set(subset)
                    fit_clocks=(train_clock,clocks[1])
                    ar=predictor(fit_clocks,sem,*specs["AR"],CFG,horizon=h)
                    index=np.asarray([seed_of[rid] for rid,_ in ar["index"]])
                    meta={"Model":model,"Target":target,"Horizon":h,"Training_Trajectories":budget}
                    for label,spec in specs.items():
                        result=ar if label=="AR" else predictor(fit_clocks,sem,*spec,CFG,horizon=h)
                        if target==MAIN:
                            parent_count=len({n for n,_ in result["parents"]})
                            expected={"Proposed":8,"Proposed_keep_macro_only":7,
                                      "Proposed_keep_cross_layer_only":7,"No_meso_genuine_only":4,"No meso (frozen)":4}
                            if label in expected:
                                assert parent_count==expected[label],(label,result["parents"])
                            if label.endswith("_dedup"):
                                assert parent_count==len({n for n,_ in specs[label.removesuffix("_dedup")][0]})-1
                        yield from summarize_subset(result,index,ar,label,meta,
                                                    "+".join(str(seed_of[rid]) for rid in subset))
        print("Replayed",model,target,flush=True)

def q_family(frame,grouping,name,count):
    frame[name]=np.nan
    for _,part in frame.groupby(grouping,sort=False):
        assert len(part)==count
        tests={i:{"p_value":p,"p_value_valid":True} for i,p in part.p_Wilcoxon_two_sided.items()}
        adjusted=adjust_pvalues(tests,method="by")["hypotheses"]
        frame.loc[part.index,name]=pd.Series({i:q["adjusted_p_value"] for i,q in adjusted.items()})
    assert frame[name].notna().all()

def differences(frame):
    shared_key=SEED_KEY[:-2]+["Heldout_Seed"]
    base=frame[frame.Method.eq("Proposed")][shared_key+["Test_RMSE_Mean","Test_NRMSE_Mean"]]
    base=base.rename(columns={"Test_RMSE_Mean":"Proposed_Test_RMSE_Mean",
                              "Test_NRMSE_Mean":"Proposed_Test_NRMSE_Mean"})
    frame=frame.merge(base,on=shared_key,validate="many_to_one")
    frame[DIFF]=frame.Test_RMSE_Mean-frame.Proposed_Test_RMSE_Mean
    frame["Delta_NRMSE_vs_Proposed"]=frame.Test_NRMSE_Mean-frame.Proposed_Test_NRMSE_Mean
    return frame

def compare_seeds(group):
    assert sorted(group.Heldout_Seed)==list(range(301,309))
    dif=group[DIFF].to_numpy()
    p,n=exact_signed_rank(dif)
    return {"Mean_Delta_RMSE_vs_Proposed":dif.mean(),"Median_Delta_RMSE_vs_Proposed":np.median(dif),
            "Mean_Delta_Seed_NRMSE_vs_Proposed":group.Delta_NRMSE_vs_Proposed.mean(),
            "Proposed_Wins":int((dif>0).sum()),"Ties":int((dif==0).sum()),"Heldout_Seeds":len(dif),
            "Nonzero_Differences":n,"p_Wilcoxon_two_sided":p}

def subset_json(group):
    cols=["Training_Subset","Observed_Rows","Test_SSE","Train_Outcome_SD"]
    return json.dumps(group[cols].to_dict("records"),separators=(",",":"))

runs=pd.DataFrame([r for model in TARGETS for r in run_model(model)])
summaries=pd.DataFrame(subsets_log)
g=runs.groupby(SEED_KEY,sort=False)
seed=g.agg(Test_RMSE_Mean=("Test_RMSE","mean"),Test_NRMSE_Mean=("Test_NRMSE","mean"),
           Test_RMSE_Subset_SD=("Test_RMSE","std"),Training_Subsets=("Training_Subset","nunique"),
           Heldout_Rows_per_Subset=("Observed_Rows","first")).reset_index()
assert all(seed.Training_Trajectories.map(BUDGETS)==seed.Training_Subsets)
seed=differences(seed)
pooled=runs.groupby(KEY+["Training_Subset"],sort=False).agg(sse=("Test_SSE","sum"),
         ar_sse=("AR_SSE","sum"),rows=("Observed_Rows","sum"),scale=("Train_Outcome_SD","first")).reset_index()
pooled["Test_NRMSE"]=(pooled.sse/pooled.rows)**.5/pooled.scale
pooled["MSE_Gain_vs_AR_Pct"]=100*(1-pooled.sse/pooled.ar_sse)
checks=pooled.groupby(KEY,sort=False).agg(Pooled_Test_NRMSE_Across_Seeds_Mean=("Test_NRMSE","mean"),
           Pooled_Test_NRMSE_Subset_SD=("Test_NRMSE","std"),MSE_Gain_vs_AR_Pct=("MSE_Gain_vs_AR_Pct","mean"))
pool9=checks.reset_index().query("Horizon==4").set_index(KEY)
pool9=pool9[pool9.index.get_level_values("Method").isin(FROZEN_METHODS)]
assert len(pool9)==72
archived=few.loc[pool9.index]
err=(pool9.Pooled_Test_NRMSE_Across_Seeds_Mean-archived.Test_NRMSE_Mean).abs()
assert err.max()<1e-12
np.testing.assert_allclose(pool9.Pooled_Test_NRMSE_Subset_SD,archived.Test_NRMSE_SD,atol=1e-12,rtol=0,equal_nan=True)
print("Fig. 9 reconstructed pooled NRMSE maximum error:",format(err.max(),".17g"),flush=True)
part9=seed[seed.Horizon.eq(4)&seed.Method.isin(FROZEN_METHODS)].copy()
assert len(part9)==576
details=runs[runs.Horizon.eq(4)&runs.Method.isin(FROZEN_METHODS)].groupby(SEED_KEY,sort=False)
records=[dict(zip(SEED_KEY,keys),Subset_Scoring_JSON=subset_json(group)) for keys,group in details]
part9=part9.merge(pd.DataFrame(records),on=SEED_KEY,validate="one_to_one")
part9=part9.merge(pool9[["Pooled_Test_NRMSE_Across_Seeds_Mean"]],left_on=KEY,right_index=True,validate="many_to_one")
part9["Aggregation_Rule"]=AGG
part9["Frozen_Figure_Pooling_Rule"]=POOL
part9["Max_Abs_Diff_vs_Frozen_Pooled_NRMSE"]=part9.set_index(KEY).index.map(err)
paired9=pd.DataFrame([{**dict(zip(KEY,keys)),**compare_seeds(group)}
                     for keys,group in part9[part9.Method.ne("Proposed")].groupby(KEY,sort=False)])
assert len(paired9)==54
q_family(paired9,KEY[:-1],"q_BY_within_target_budget_3",3)
q_family(paired9,["Horizon","Training_Trajectories"],"q_BY_across_6targets_budget_18",18)
paired9=paired9.rename(columns={"Method":COMP})
paired9["Statistic"]="Comparator minus Proposed; per-seed RMSE averaged across all discovery subsets before testing."
print("Social startle tests:\n"+paired9.query("Target=='fish_social_startle' and Training_Trajectories==1").to_string(index=False),flush=True)

summary_dedup=checks.reset_index().query("Target==@MAIN").copy()
counts=summaries[summaries.Target.eq(MAIN)].groupby(KEY).agg(
    External_Parents=("Edge_Count","first"),Train_Subsets=("Training_Subset","nunique"))
summary_dedup=summary_dedup.merge(counts,left_on=KEY,right_index=True,validate="one_to_one")
summary_dedup=summary_dedup.rename(columns={"Pooled_Test_NRMSE_Across_Seeds_Mean":"Test_NRMSE",
                                          "Pooled_Test_NRMSE_Subset_SD":"Test_NRMSE_Subset_SD"})
base=summary_dedup[summary_dedup.Method.eq("Proposed")].set_index(KEY[:-1]).Test_NRMSE
summary_dedup["Delta_Test_NRMSE_vs_Proposed"]=summary_dedup.Test_NRMSE-summary_dedup.set_index(KEY[:-1]).index.map(base)
assert (summary_dedup.Train_Subsets==summary_dedup.Training_Trajectories.map(BUDGETS)).all()
summary_dedup["One_Step_Gain_Pct_Per_External_Parent"]=np.where(
    summary_dedup.Horizon.eq(1)&summary_dedup.External_Parents.gt(0),
    summary_dedup.MSE_Gain_vs_AR_Pct/summary_dedup.External_Parents.replace(0,np.nan),np.nan)
daily=seed[seed.Target.eq(MAIN)].copy()
summary_dedup=summary_dedup.merge(pd.DataFrame([{**dict(zip(KEY,keys)),**compare_seeds(group)}
                                               for keys,group in daily.groupby(KEY,sort=False)]),
                                 on=KEY,validate="one_to_one")
daily["Aggregation_Rule"]=AGG
nm=daily[daily.Method.isin(["No_meso_genuine_only","No meso (frozen)"])].pivot(
    index=SEED_KEY[:-2]+["Heldout_Seed"],columns="Method",values="Test_NRMSE_Mean")
nm_diff=(nm.iloc[:,0]-nm.iloc[:,1]).abs().max()
print("No meso max absolute per-seed NRMSE difference:",format(nm_diff,".17g"))
print(summary_dedup[["Method","Horizon","Training_Trajectories","External_Parents","Test_NRMSE","MSE_Gain_vs_AR_Pct",
                     "Delta_Test_NRMSE_vs_Proposed","p_Wilcoxon_two_sided","One_Step_Gain_Pct_Per_External_Parent"]].to_string(index=False,float_format=lambda x:f"{x:.9f}"))
seed_key=KEY[:-1]+["Heldout_Seed"]
macro=daily[daily.Method.eq("Proposed_keep_macro_only")].set_index(seed_key).Test_NRMSE_Mean
daily["Delta_NRMSE_vs_Macro_Only"]=daily.Test_NRMSE_Mean-daily.set_index(seed_key).index.map(macro)
paired=daily.groupby(KEY,sort=False).agg(
    p_Wilcoxon_two_sided_NRMSE=("Delta_NRMSE_vs_Proposed",lambda x:exact_signed_rank(x.to_numpy())[0]),
    p_Wilcoxon_two_sided_NRMSE_vs_Macro_Only=("Delta_NRMSE_vs_Macro_Only",lambda x:exact_signed_rank(x.to_numpy())[0]))
summary_dedup=summary_dedup.rename(columns={"p_Wilcoxon_two_sided":"p_Wilcoxon_two_sided_RMSE"})
summary_dedup=summary_dedup.merge(paired,left_on=KEY,right_index=True,validate="one_to_one")
baseline=summary_dedup[summary_dedup.Method.eq("Proposed_keep_macro_only")].set_index(KEY[:-1]).Test_NRMSE
summary_dedup["Delta_Test_NRMSE_vs_Macro_Only"]=summary_dedup.Test_NRMSE-summary_dedup.set_index(KEY[:-1]).index.map(baseline)
TEMP.mkdir(parents=True,exist_ok=False)
for name,frame in [("covasim_alias_dedup_daily_new_infections.csv",summary_dedup),
                   ("covasim_alias_dedup_per_seed.csv",daily),
                   ("few_shot_seed_errors.csv",part9),
                   ("few_shot_seed_paired_tests.csv",paired9)]:
    with (TEMP/name).open("x",encoding="utf8",newline="") as out:
        frame.to_csv(out,index=False,na_rep="NA",float_format="%.17g")
    print(name,len(frame),flush=True)
