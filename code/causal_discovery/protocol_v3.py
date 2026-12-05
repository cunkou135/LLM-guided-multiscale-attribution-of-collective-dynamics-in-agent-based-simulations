"""Continuous discovery on frozen candidate hypotheses and held-out discovery runs."""
from collections import OrderedDict, defaultdict
from itertools import combinations
from pathlib import Path
import time

import numpy as np

from ._common import add_observation_noise, save_json, settings, sha256
from .m1_data import adapt_graph
from .m5_graph import adjust_pvalues, validate_final_graph
from .v3_predictor import (cpu_workers, init_worker, interaction_basis, lag_basis_index, main_basis,
                           paired_block_bootstrap, process_pool, ridge_loss_basis, task_seed)


def freeze(data, graph):
    scale = {n["node_id"]: n["scale"] for n in graph["nodes"]}
    edges = sorted({(e["source"], e["target"]) for e in data["valid_edges"]})
    parents = {target: sorted(a for a,b in edges if b == target) for target in data["valid_nodes"]}
    triangles, open_paths = [], []
    edge_set = set(edges)
    for b,c in edges:
        for a in parents[b]:
            if a == c or len({scale[a],scale[b],scale[c]}) < 2:
                continue
            (triangles if (a,c) in edge_set else open_paths).append((a,b,c))
    return {"edges":edges, "pairs":[(a,b,t) for t,ps in parents.items() for a,b in combinations(ps,2)],
            "triangles":sorted(triangles), "open_paths":sorted(open_paths), "self":sorted(parents),
            "parents": parents, "run_ids":data["run_ids"]}


def folds(run_ids):
    if len(run_ids) < 2:
        raise ValueError("protocol_v3 requires at least two independent discovery trajectories")
    return [list(part) for part in np.array_split(np.asarray(run_ids), min(len(run_ids), 8))]


def align_v3_target(data,target,parents):
    """Keep the target's native clock; match missing values separately for each test."""
    import pandas as pd

    result = {"y":{},"parents":{s:{} for s in parents},"steps":{}}
    for rid in data["run_ids"]:
        y = data["series"][target][rid]
        axis = y["steps"]
        result["y"][rid] = y["values"]
        result["steps"][rid] = axis
        for source in parents:
            x = data["series"][source][rid]
            result["parents"][source][rid] = pd.DataFrame(x["values"],index=x["steps"],
                                                          dtype=float).reindex(axis).to_numpy()
    return result


def windows(aligned, lag):
    series = {"@self":aligned["y"], **aligned["parents"]}
    runs = list(aligned["steps"])
    steps = [np.asarray(aligned["steps"][r], dtype=np.int64) for r in runs]
    stride = int(np.gcd.reduce(np.concatenate([np.diff(s) for s in steps])))
    if stride < 1:
        raise ValueError("cannot infer a common observation cadence")
    axes, ids, inputs, outputs = [], [], defaultdict(list), []
    for r, axis in zip(runs,steps):
        end = np.arange(lag,len(axis))
        ix = end[:,None]-np.arange(lag,0,-1)
        good = np.all(axis[end,None]-axis[ix] == stride*np.arange(lag,0,-1),axis=1)
        ix,end = ix[good],end[good]
        axes.append(axis[end])
        ids.extend([r]*len(end))
        for name, inst in series.items():
            v = np.asarray(inst[r], dtype=float)
            if v.ndim == 1:
                v = v[:,None]
            inputs[name].append(v[ix])
            if name == "@self":
                outputs.append(v[end])
    return np.concatenate(axes),np.asarray(ids),{k:np.concatenate(v) for k,v in inputs.items()},np.concatenate(outputs),stride


class TargetOOF:
    """Only cache models with identical rows, conditioning, and fold scaling."""
    def __init__(self, target, aligned, run_ids, noise, cfg, device):
        self.target,self.noise,self.cfg,self.device = target,noise,cfg,device
        self.lag = cfg["rnn"]["max_lag"]
        self.width = cfg["v3"]["branch_width"]
        self.seed = cfg["random_seed"]
        self.axis,self.runs,self.x,self.y,self.stride = windows(aligned,self.lag)
        self.run_ids,self.folds = run_ids,folds(run_ids)
        self.valid_y = np.isfinite(self.y).all(1)
        self.valid = {s:np.isfinite(v).all((1,2)) for s,v in self.x.items()}
        self.cache = {}
        self.basis_cache = OrderedDict()

    def match(self, sources, history=True):
        valid = self.valid_y.copy()
        for source in (("@self",*sources) if history else sources):
            valid &= self.valid[source]
        return valid

    def _seed(self,*args):
        return task_seed(self.seed,self.target,*args)

    def _noised(self, values, train, source, history):
        if not self.noise.get("multiplier"):
            return values
        # Draws are tied to the original timestamp, including repeated appearances in windows.
        import pandas as pd

        tensor = values if history else values[:,None,:]
        factor = self.noise["multiplier"]
        sd = tensor[train].reshape(-1,tensor.shape[-1]).std(0)
        out = tensor.copy()
        for rid in self.run_ids:
            ix = np.flatnonzero(self.runs == rid)
            if not len(ix):
                continue
            times = self.axis[ix,None] - (self.stride*np.arange(self.lag,0,-1) if history else 0)
            times = np.broadcast_to(times,(len(ix),tensor.shape[1]))
            axis = np.unique(times)
            draws = add_observation_noise(pd.DataFrame(0.,index=axis,columns=range(len(sd))),
                         {str(j):v for j,v in enumerate(sd)},factor,self.noise["seeds"][rid],source)
            indices = np.searchsorted(axis,times)
            out[ix] += draws.to_numpy()[indices]
        return out if history else out[:,0,:]

    def fit(self, valid, sources=(), kind="main", history=True, diagnostic=None):
        sources = tuple(sorted(sources))
        key = (valid.tobytes(),sources,kind,history,diagnostic)
        if key in self.cache:
            return self.cache[key]
        predictions = np.full(len(self.y),np.nan)
        lag_loss = np.full((len(self.y),self.lag),np.nan) if diagnostic else None
        width = self.width
        multiple = self.cfg["v3"]["interaction_width"]
        names = (("@self",*sources) if history else sources)
        for index, held in enumerate(self.folds):
            train = valid & ~np.isin(self.runs,held)
            test = valid & ~train
            if train.sum() < self.cfg["v3"]["min_train_windows"] or not test.any():
                continue
            basis_key = (valid.tobytes(),index)
            if basis_key in self.basis_cache:
                self.basis_cache.move_to_end(basis_key)
            else:
                if len(self.basis_cache) >= 2*len(self.folds):
                    self.basis_cache.popitem(last=False)
                y = self._noised(self.y,train,self.target,False)
                mu,sd = y[train].mean(0), np.maximum(y[train].std(0),1e-8)
                self.basis_cache[basis_key] = ((y-mu)/sd,{})
            y,cache = self.basis_cache[basis_key]
            blocks, standardized = [], {}
            for name in names:
                if name not in cache:
                    noisy = self._noised(self.x[name],train,self.target if name=="@self" else name,True)
                    cache[name] = main_basis(noisy,train,width,self._seed(index,name))
                block, standardized[name] = cache[name]
                blocks.append(np.nan_to_num(block))
            blocks += [np.zeros((len(y),width)) for _ in range(3-len(blocks))]
            extra_block = np.zeros((len(y),multiple))
            if kind == "interaction":
                extra_block, interaction_indices = interaction_basis(*(standardized[s] for s in sources),multiple,
                                                self._seed(index,sources,"interactions"))
            elif kind == "additive":
                pieces = [multiple//len(names) + int(i < multiple%len(names)) for i in range(len(names))]
                extra_block = np.column_stack([
                    main_basis(standardized[n].reshape(self.x[n].shape),train,w,self._seed(index,n,"additive"),extra=True)[0]
                    for n,w in zip(names,pieces)])
            blocks.append(np.nan_to_num(extra_block))
            pred, coefficients = ridge_loss_basis(blocks, y, train, ridge=self.cfg["v3"]["ridge"],device=self.device)
            predictions[test] = np.mean((pred[test]-y[test])**2,axis=1)
            if diagnostic in names:
                src = names.index(diagnostic)
                slot_coeff = coefficients[src*width:(src+1)*width]
                block = blocks[src]
                _, indices = lag_basis_index(self.x[diagnostic],width)
                for tau in range(1,self.lag+1):
                    retain = indices == self.lag-tau
                    contribution = block[:,retain] @ slot_coeff[retain]
                    if kind == "interaction" and diagnostic in sources:
                        indexes = interaction_indices[sources.index(diagnostic)]
                        selected = indexes//self.x[diagnostic].shape[2] == self.lag-tau
                        contribution += extra_block[:,:len(indexes)][:,selected] @ coefficients[3*width:3*width+len(indexes)][selected]
                    lag_loss[test,tau-1] = np.mean((pred[test]-contribution[test]-y[test])**2,axis=1)
        value = (predictions, lag_loss) if diagnostic else predictions
        self.cache[key] = value
        return value

    def compare(self, valid, restricted, complete, key, margin=None):
        if margin is None:
            margin = self.cfg["granger"]["min_relative_gain"]
        c = self.cfg["calibration"]
        if not np.all(np.isfinite(restricted[valid]) & np.isfinite(complete[valid])):
            return {"p":None,"reason":"a discovery fold had inadequate training windows"}
        mean = lambda scores: float(np.mean([scores[valid & (self.runs==r)].mean() for r in self.run_ids]))
        if not all(np.any(valid & (self.runs==r)) for r in self.run_ids):
            return {"p":None,"reason":"a discovery trajectory has no paired OOF windows"}
        r,f = mean(restricted),mean(complete)
        if r < self.cfg["granger"]["min_restricted_loss"]:
            return {"p":None,"reason":"restricted loss below numerical floor","restricted_loss":r}
        delta = (1-margin)*restricted-complete
        test = paired_block_bootstrap([(self.axis[ix],delta[ix],self.stride)
                      for rid in self.run_ids if (ix := np.flatnonzero(valid & (self.runs==rid))).size],
                      c["bootstrap_repeats"],c["block_length"],self._seed("bootstrap",key),c["alpha"])
        return {**test,"restricted_loss":r,"complete_loss":f,"relative_gain":(r-f)/r,"margin":margin}

    def dominant_lag(self, full):
        values,mask=full
        gains=np.mean([np.nanmean((mask-values[:,None])[self.runs==r],axis=0)
                       for r in self.run_ids],axis=0)
        return int(np.nanargmax(gains)+1)*self.stride

    def single(self, source, diagnostic=False):
        valid = self.match((source,))
        full = self.fit(valid,(source,),diagnostic=source if diagnostic else None)
        if diagnostic:
            return self.dominant_lag(full)
        return self.compare(valid,self.fit(valid),full,("edge",source))

    def group(self, sources):
        valid = self.match(sources)
        pair = self.fit(valid,sources,"interaction")
        references = [("baseline",self.fit(valid)), *[(s,self.fit(valid,(s,))) for s in sources],
                      ("additive", self.fit(valid,sources,"additive"))]
        metrics = {label:self.compare(valid,loss,pair,("group",sources,label),margin=0.) for label,loss in references}
        values = [metrics[label].get("p") for label in ("baseline",*sources)]
        p_joint = max(values) if all(p is not None for p in values) else None
        p_add = metrics["additive"].get("p")
        return {"joint":{"p":p_joint}, "synergy":{"p":max(p_joint,p_add)
                 if p_joint is not None and p_add is not None else None}, "contrasts":metrics,
                 "lags":[self.stride*i for i in range(1,self.lag+1)]}


def target_engine(task):
    target, aligned, run_ids, noise, cfg, device = task
    return TargetOOF(target,aligned,run_ids,noise,cfg,device)


def score_target(task):
    target,aligned,run_ids,noise,cfg,device = task
    engine = target_engine(task)
    sources = sorted(aligned["parents"])
    valid = engine.match(())
    memory = engine.compare(valid,engine.fit(valid,history=False),engine.fit(valid),"self")
    return target,{"self":memory,"edges":{s:engine.single(s) for s in sources},
             "pairs":[{"sources":list(pair),"target":target,**engine.group(pair)}
                      for pair in combinations(sources,2)],"stride":engine.stride}


def follow_target(payload):
    task,sources,triangles,groups,memory = payload
    engine = target_engine(task)
    primary = {source:engine.single(source,diagnostic=True) for source in sources}
    if memory:
        primary["@self"] = engine.dominant_lag(engine.fit(engine.match(()),diagnostic="@self"))
    group_lags={}
    for pair in groups:
        valid=engine.match(pair)
        group_lags[tuple(pair)] = [engine.dominant_lag(engine.fit(valid,pair,"interaction",diagnostic=s))
                                   for s in pair]
    paths = {}
    for a,b,c in triangles:
        valid = engine.match((a,b))
        alternative = engine.fit(valid,(a,b),"interaction",diagnostic=a)
        row=engine.compare(valid,engine.fit(valid,(b,)),alternative[0],("path",a,b,c))
        if row.get("p") is not None:
            row["primary_lag"]=engine.dominant_lag(alternative)
        paths[a,b,c] = row
    return primary,paths,group_lags


def correct(rows,alpha):
    # Keep the frozen family's full cardinality, including infeasible hypotheses.
    items = {str(i):{"p_value":r["p"] if r.get("p") is not None else 1.0,"p_value_valid":True}
             for i,r in enumerate(rows)}
    tables = {method:adjust_pvalues(items,method=method,alpha=alpha)["hypotheses"]
              for method in ("bh","by")}
    for i,row in enumerate(rows):
        for method in tables:
            row["q_"+method] = tables[method][str(i)]["adjusted_p_value"] if row.get("p") is not None else None
        row["accepted"] = row["q_bh"] is not None and row["q_bh"] <= alpha


def build_graph(graph,data,edge_rows,self_rows,groups,paths,alpha,filter_method="bh"):
    def accepted(row):
        return row.get("accepted",False) if filter_method=="bh" else row.get("p") is not None and row["p"] <= alpha
    originals = {(e["source"],e["target"]):e for e in data["valid_edges"]}
    kept = set(data["valid_nodes"])
    nodes = [{**n,"indicator_id":n["node_id"]} for n in graph["nodes"] if n["node_id"] in kept]
    edges = []
    for row in [*edge_rows,*self_rows]:
        if not accepted(row):
            continue
        a,b = row["source"],row["target"]
        own = a==b
        lag = row.get("primary_lag",row["lags"][0])
        method = "oof_self_memory" if own else "oof_granger"
        edges.append({**originals.get((a,b),{"edge_id":"self_memory__"+a,"scale_direction":"intra_scale"}),
         "source":a,"target":b,"weight":lag,"lags":row["lags"],"method":method,"status":"accepted",
         "relation_type":"self_memory" if own else "individual_predictive",
         "evidence":[{"kind":"self_memory" if own else "granger","method":method,"status":"accepted",
                      "calibration":row,"adjusted_p_value":row.get("q_bh") if filter_method=="bh" else row.get("p")} ]})
    by_edge = {(e["source"],e["target"]):e for e in edges}
    for row in paths:
        if row["status"]!="direct_plus_mediated":
            continue
        a,c = row["source"],row["target"]
        pair = a,c
        mechanism = {"kind":"granger","method":"oof_granger","status":"accepted",
                     "conditional_on":row["mediator"],"calibration":row,"adjusted_p_value":row.get("q_bh")}
        if pair in by_edge:
            by_edge[pair]["evidence"].append(mechanism)
        else:
            edge = {**originals[pair],"weight":row["primary_lag"],"lags":row["lags"],
                    "method":"oof_granger","relation_type":"individual_predictive",
                    "status":"accepted","evidence":[mechanism]}
            edges.append(edge)
            by_edge[pair]=edge
    group_output = []
    for row in groups:
        if accepted(row["joint"]):
            group_output.append({"target":row["target"],"sources":row["sources"],
                  "lags":row["primary_lags"],"joint_predictive":True,
                  "synergistic_interaction":accepted(row["synergy"]),"evidence":row})
    return {"schema_version":"causal-discovery/1.0","protocol_version":"protocol_v3",
            "source_graph":data.get("source_graph") or "in_memory_graph",
            "weight_semantics":"primary_lag_in_simulation_steps","nodes":nodes,"edges":edges,
            "run_ids":data["run_ids"],"joint_groups":group_output,"cross_scale_paths":paths,
            "evidence_scope":"OOF prediction; group evidence is separate from directed edges"}


def run(graph,output,config,pool=None,observation_cache=None,input_base_dir=None):
    from contextlib import nullcontext

    cfg = settings(config)
    if cfg["protocol_version"] != "protocol_v3":
        raise ValueError("Expected protocol_v3")
    started = time.perf_counter()
    output = Path(output).resolve()
    audit = output.with_name(output.stem+"_audit")
    path = Path(graph).resolve() if isinstance(graph,(str,Path)) else None
    if path == output:
        raise ValueError("Input graph is read-only")
    from ._common import read_json
    original = read_json(path) if path else graph
    fingerprint = sha256(path) if path else None
    data = adapt_graph(path or original,cfg,base_dir=input_base_dir,observation_cache=observation_cache)
    lists = freeze(data,original)
    save_json(audit/"m1_data.json",{k:v for k,v in data.items() if k!="series"})
    save_json(audit/"frozen_hypotheses.json",lists)
    save_json(audit/"parameters.json",cfg)
    device = cfg["v3"]["backend"]
    workers = cpu_workers(cfg["v3"]["cpu_workers"]) if device=="cpu" else 1
    owned = process_pool(workers) if pool is None and workers>1 else nullcontext(pool)
    if pool is None and workers==1:
        init_worker()
    work = {t:(t,align_v3_target(data,t,ps),data["run_ids"],
               original.get("observation_noise",{}),cfg,device) for t,ps in lists["parents"].items()}
    alpha=cfg["decision"]["alpha"]
    with owned as executor:
        submit = executor.map if executor else map
        results = dict(submit(score_target,work.values()))
        edges=[]; memory=[]; groups=[]
        for t,score in results.items():
            lags = [score["stride"]*i for i in range(1,cfg["rnn"]["max_lag"]+1)]
            memory.append({"source":t,"target":t,"lags":lags,**score["self"]})
            edges.extend({"source":s,"target":t,"lags":lags,**row} for s,row in score["edges"].items())
            groups.extend(score["pairs"])
        correct(edges,alpha)
        correct(memory,alpha)
        correct([v[k] for v in groups for k in ("joint","synergy")],alpha)
        accepted={(v["source"],v["target"]) for v in edges if v["accepted"]}
        candidate={(v["source"],v["target"]):v for v in edges}
        raw_accepted={(v["source"],v["target"]) for v in edges
                      if v.get("p") is not None and v["p"]<=alpha}
        paths=[]; paths_uncorrected=[]; jobs=[]
        for target,task in work.items():
            filtered=[(a,b,c) for a,b,c in lists["triangles"]
                      if c==target and (a,b) in raw_accepted and (b,c) in raw_accepted]
            singles={a for a,b in accepted if b==target}
            singles.update(v["source"] for v in edges if v["target"]==target and v.get("p") is not None and v["p"]<=alpha)
            singles.update(s for g in groups if g["target"]==target and g["joint"].get("p") is not None
                           and g["joint"]["p"]<=alpha for s in g["sources"])
            for a,b,c in filtered:
                singles.add(a)
            group_jobs=[g["sources"] for g in groups if g["target"]==target and
                        g["joint"].get("p") is not None and g["joint"]["p"]<=alpha]
            self_row=next(v for v in memory if v["target"]==target)
            self_pass=self_row.get("p") is not None and self_row["p"]<=alpha
            if singles or filtered or group_jobs or self_pass:
                jobs.append((task,sorted(singles),filtered,group_jobs,self_pass))
        raw_paths={}
        lag_votes={}
        group_votes={}
        for job,(primary,scored,group_lags) in zip(jobs,submit(follow_target,jobs)):
            target=job[0][0]
            lag_votes.update({(source,target):lag for source,lag in primary.items()})
            raw_paths.update(scored)
            group_votes.update({(pair,target):value for pair,value in group_lags.items()})
        for row in edges:
            key=(row["source"],row["target"])
            if key in lag_votes:
                row["primary_lag"]=lag_votes[key]
        for row in memory:
            if ("@self",row["target"]) in lag_votes:
                row["primary_lag"] = lag_votes["@self",row["target"]]
        for g in groups:
            g["primary_lags"]=group_votes.get((tuple(g["sources"]),g["target"]),[])
        for a,b,c in lists["triangles"]:
            row={"source":a,"mediator":b,"target":c,"status":"upstream_not_supported","p":None}
            if (a,b,c) in raw_paths:
                chain_lag=lag_votes[a,b]+lag_votes[b,c]
                row.update(chain_lags=[lag_votes[a,b],lag_votes[b,c]],chain_elapsed_lag=chain_lag)
                if chain_lag > max(candidate[a,c]["lags"]):
                    row["status"]="chain_outside_history"
                else:
                    row.update(raw_paths[a,b,c],status="inconclusive",
                               lags=candidate[a,c]["lags"],
                               below_margin={"p":raw_paths[a,b,c].get("p_below_margin")})
            paths_uncorrected.append(dict(row))
            if (a,b) not in accepted or (b,c) not in accepted:
                row={"source":a,"mediator":b,"target":c,"status":"upstream_not_supported","p":None}
            paths.append(row)
        for row in paths:
            row.setdefault("below_margin",{"p":None})
        correct([v for row in paths for v in (row,row["below_margin"])],alpha)
        for eligible_paths,selected,fdr in ((paths,accepted,True),(paths_uncorrected,raw_accepted,False)):
            for row in eligible_paths:
                supported = row["accepted"] if fdr else row.get("p") is not None and row["p"]<=alpha
                if supported:
                    row["status"]="direct_plus_mediated"
                elif (row["status"]=="inconclusive" and row.get("upper_one_sided",1)<0
                      and (row["source"],row["target"]) in selected
                      and (row["below_margin"]["accepted"] if fdr else
                           row["below_margin"]["p"] is not None and row["below_margin"]["p"]<=alpha)):
                    row["status"]="mediated_compatible"
        exploratory=[(a,b,c) for a,b,c in lists["open_paths"] if (a,b) in accepted and (b,c) in accepted]
        final=build_graph(original,data,edges,memory,groups,paths,alpha)
        no_fdr=build_graph(original,data,edges,memory,groups,paths_uncorrected,alpha,filter_method="none")
    validate_final_graph(final)
    if path and sha256(path)!=fingerprint:
        raise ValueError("Frozen input graph changed during discovery")
    save_json(audit/"v3_evidence.json",{"edges":edges,"joint_groups":groups,"paths":paths,"self_memory":memory,
        "exploratory_open_paths":exploratory,"folds":folds(data["run_ids"]),
        "inference":"conditional on fixed cross-fitted predictors; uncertainty within runs",
        "families":{"single":len(edges),"groups":2*len(groups),"paths":2*len(paths),"self":len(memory)}})
    save_json(audit/"v3_no_fdr_graph.json",no_fdr)
    save_json(output,final)
    report={"status":"completed" if final["nodes"] else "no_analyzable_nodes","output":str(output),
            "audit_directory":str(audit),"elapsed_seconds":time.perf_counter()-started,"new_llm_calls":0,
            "backend":device,"cpu_workers":workers,"external_tests":len(edges),"pair_tests":len(groups),
            "path_tests":len(paths),"accepted_edges":len(final["edges"]),"valid_nodes":len(final["nodes"])}
    save_json(audit/"pipeline_report.json",report)
    return {"graph":final,"report":report}
