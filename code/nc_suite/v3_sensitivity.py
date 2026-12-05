"""Run the original Exp 1 sensitivity grids with protocol_v3 discovery."""
import argparse
from itertools import product
import math
from pathlib import Path
import tempfile
import time

import numpy as np

from causal_discovery._common import settings
from causal_discovery.protocol_v3 import run as discover
from causal_discovery.v3_predictor import cpu_workers, process_pool
from .baseline_estimators import ESTIMATORS
from .common import from_args, cli_parser, save_json, write_table, read_json
from .noise import noise_scale
from .stage4_baselines import fit_baseline
from .stage5_exp1_calibration import REGIMES, benchmark, evaluate, information_atoms, joint_groups, synthetic_graph


def one_case(task):
    (regime, count, length, scale, injection), config, scratch = task
    budget = {**config["synthetic"], "runs":count, "length":length}
    seed = budget["seed"]
    causal = settings(config["causal_discovery"])
    causal["v3"]["cpu_workers"] = 1
    lag = causal["rnn"]["max_lag"]
    options = {"alpha":causal["decision"]["alpha"], **config["baseline_options"]}
    ratio = config["noise"]["observational_noise_ratio"] if budget.get("observational_noise") else 0.0
    runs, truth = benchmark(regime, budget, scale, ratio)
    graph = synthetic_graph(runs, regime)
    joint = (frozenset({"A","B"}),"Z") if regime=="xor_synergy" else None
    prob = min(.45,budget["xor_flip_probability"]*scale)
    bits = 1 + sum(p*math.log2(p) for p in (prob,1-prob) if p>0) if joint else None
    meta = {"Regime":regime,"Runs":count,"Length":length,"Trial":0,"Trial_Seed":seed,
            "Noise_Scale":scale,"Scope":"replicate","Theoretical_Synergy_Bits":bits}
    if injection is not None:
        true_edges = [e for e in graph["edges"] if (e["source"],e["target"]) in truth]
        false_edges = [e for e in graph["edges"] if (e["source"],e["target"]) not in truth]
        n = math.floor(injection * len(false_edges) + .5)
        order = np.random.default_rng(np.random.SeedSequence([seed,90943])).permutation(len(false_edges))
        graph["edges"] = true_edges + [e for i,e in enumerate(false_edges) if i in set(order[:n])]
        meta.update(Spurious_Ratio=injection,Candidate_False_Edges=n,Available_False_Candidates=len(false_edges))
        comparators = ("stage1_unfiltered","stage1_plus_var")
    else:
        comparators = tuple(m for m in ESTIMATORS if m in config["baselines"])
    destination = scratch/f"{regime}-r{count}-t{length}-noise{scale}-false{injection}"
    checkpoint = destination/"rows.json"
    if checkpoint.is_file():
        return read_json(checkpoint)
    result = discover(graph,destination/"final.json",causal)
    final = result["graph"]
    synergistic = joint_groups(final)
    predictions = [{**e,"lag":e["weight"]} for e in final["edges"]]
    methods = [("proposed", "protocol_v3", predictions, synergistic, None)]
    for method in comparators:
        if method=="stage1_unfiltered":
            base = {"edges":[{**e,"lag":1,"weight":1.0} for e in graph["edges"]],
                    "backend":"unfiltered_candidate_graph"}
        elif method=="stage1_plus_var":
            mask={(e["source"],e["target"]) for e in graph["edges"]}
            base = fit_baseline("var_granger",runs,lag,mask,options)
        else:
            base = fit_baseline(method,runs,lag,options=options)
        methods.append((method,base["backend"],base["edges"],base.get("joint",[]),base.get("atoms",[])))
    rows=[]
    for name,backend,edges,groups,atoms in methods:
        scores=evaluate(edges,groups,truth,joint)
        if name not in ("proposed","surd"):
            scores["Synergy_F1"]=None
        false_count=len({(frozenset(g["sources"]),g["target"]) for g in groups}-({joint} if joint else set()))
        rows.append({**meta,"Method":name,"Backend":backend,**scores,
                     "False_Synergy_Groups":false_count if name in ("proposed","surd") else None,
                     **information_atoms(atoms or [],regime)})
        if injection is not None:
            rows[-1]["True_Recall"]=scores["Recall"]
    save_json(checkpoint,rows)
    return rows


def run(experiment, scratch, workers=6):
    if experiment.config["causal_discovery"]["protocol_version"]!="protocol_v3":
        raise ValueError("This entry point requires protocol_v3")
    config=experiment.config
    budget = config["synthetic"]
    count,length,scale = budget["runs"],budget["length"],noise_scale(config,1)
    grids = {
        "exp1_length_scaling":[(r,count,t,scale,None) for r,t in product(REGIMES,budget["lengths"])],
        "exp1_seed_scaling":[(r,n,length,scale,None) for r,n in product(REGIMES,budget["run_counts"])],
        "exp1_noise_sweep":[(r,count,length,s,None) for r,s in product(REGIMES,config["noise"]["sweep_scales"])],
        "exp1_spurious_edge_stress":[(r,count,length,scale,s) for r,s in
            product(("nonlinear_lag","feedback_cycle_constant"),budget["spurious_ratios"])],
    }
    outputs = [experiment.output/(name+ext) for name in grids for ext in (".csv",".json")]
    if any(path.exists() for path in outputs):
        raise FileExistsError("Sensitivity outputs already exist. Existing formal files will not be replaced.")
    actual=cpu_workers(workers)
    if actual != workers:
        raise RuntimeError(f"Requested {workers} workers, safe limit at launch was {actual}.")
    start=time.perf_counter()
    memo,timing={},{}
    with process_pool(actual) as pool:
        for name, cases in grids.items():
            began=time.perf_counter()
            new_cases=[c for c in cases if c not in memo]
            values=pool.map(one_case,[(c,config,scratch) for c in new_cases])
            for c,value in zip(new_cases,values):
                memo[c]=value
            rows=[r for c in cases for r in memo[c]]
            with tempfile.TemporaryDirectory(dir=scratch) as tmp:
                write_table(Path(tmp),name,rows)
                for ext in (".csv",".json"):
                    payload=(Path(tmp)/(name+ext)).read_bytes()
                    with (experiment.output/(name+ext)).open("xb") as output:
                        output.write(payload)
            timing[name]={"wall_seconds":time.perf_counter()-began,"rows":len(rows),
                          "cases":len(cases),"reused_cases":len(cases)-len(new_cases)}
            print(name,timing[name],flush=True)
    save_json(scratch/"timing.json",{"tables":timing,"total_seconds":time.perf_counter()-start,
                                    "cpu_workers":actual,"unique_cases":len(memo)})


def main():
    parser = cli_parser(__doc__)
    parser.add_argument("--scratch",type=Path,required=True)
    parser.add_argument("--workers",type=int,default=6)
    args=parser.parse_args()
    scratch=args.scratch.resolve()
    scratch.mkdir(parents=True,exist_ok=True)
    run(from_args(args),scratch,args.workers)


if __name__=="__main__":
    main()
