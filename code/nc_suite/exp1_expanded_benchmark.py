"""Run the paired Exp 1 benchmark and render the synthetic validation figure."""

from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from hashlib import sha256
from itertools import product
from multiprocessing import get_context
from pathlib import Path
import json
import math
import os
import sys
import time

for variable in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[variable] = "1"
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd
import psutil
import yaml

from causal_discovery._common import settings
from causal_discovery.protocol_v3 import run as discover
from nc_suite.stage4_baselines import fit_baseline
from nc_suite.stage5_exp1_calibration import benchmark, evaluate, synthetic_graph
from nc_suite.stage5_protocol_v3 import REGIMES


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "exp/exp1_synthetic_expanded"
CACHE = OUT / "checkpoints"
LATENT = OUT / "latent"
METHODS = ("Proposed", "VAR-Granger", "PCMCI+", "DYNOTEARS", "cLSTM", "SURD")
PRIOR_METHODS = ("Proposed", "Unfiltered", "Prior + VAR", "Prior + PCMCI+")
BACKENDS = dict(zip(METHODS[1:], ("var_granger", "pcmci_plus", "dynotears", "clstm", "surd")))
CONFIG_FILE = ROOT / "exp/configs_and_provenance/experiment_config.yaml"
BASE = yaml.safe_load(CONFIG_FILE.read_text(encoding="utf-8"))
CONFIG = settings({**BASE["causal_discovery"], "protocol_version": "protocol_v3",
                   "decision": {**BASE["causal_discovery"]["decision"], "correction": "bh"},
                   "v3": {"backend": "cpu", "cpu_workers": 1}})
OPTIONS = {**BASE["baseline_options"], "alpha": CONFIG["decision"]["alpha"]}
R, T = 8, 640
NOISE = (0., .25, .5, 1., 1.5, 2.)
LENGTHS = (160, 240, 320, 480, 640)
FRACTIONS = (0., .25, .5, .75, 1.)
NOISE_REGIMES = ("nonlinear_lag", "redundancy_confound", "strong_ar_smooth")
LENGTH_REGIMES = ("nonlinear_lag", "xor_synergy", "strong_ar_smooth")
PRIOR_REGIMES = ("nonlinear_lag", "feedback_cycle_constant")
METRICS = ("Individual_Edge_F1", "Precision", "Recall", "SHD", "Lag_MAE", "Synergy_F1",
           "False_Synergy_Rate", "Any_False_Edge_Rate", "Empirical_FDR", "Predicted_Edges",
           "False_Synergy_Groups", "Joint_Only_Edges", "Elapsed_s")
EXPECTED_BACKENDS = {"var_granger": "linear_var_f_test", "pcmci_plus": "tigramite_pcmciplus_parcorr",
                     "dynotears": "smooth_dynamic_notears", "clstm": "component_lstm_group_proximal",
                     "surd": "two_source_specific_information_surd"}


@dataclass(frozen=True)
class Case:
    regime: str
    trial: int
    family: str = "full"
    level: float = 0

    @property
    def key(self):
        return f"{self.regime}__{self.trial:02d}__{self.family}_{self.level:g}"


def make_design():
    main = [(Case(r, i), {}) for r in REGIMES for i in range(60 if r == "pure_null" else 20)]
    noise = [(Case(r, i, "noise", x) if x else Case(r, i), {"Observational_SD": x})
             for r, i, x in product(NOISE_REGIMES, range(10), NOISE)]
    length = [(Case(r, i, "length", t) if t != T else Case(r, i), {})
              for r, i, t in product(LENGTH_REGIMES, range(10), LENGTHS)]
    prior = [(Case(r, i, "prior", x), {})
             for r, i, x in product(PRIOR_REGIMES, range(10), FRACTIONS)]
    return {"exp1_expanded": main, "exp1_obs_noise_sweep": noise,
            "exp1_length_sweep": length, "exp1_spurious_stress": prior}


def atomic_json(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    tmp.replace(path)


def init_worker():
    import torch

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)


def generate_latent(case, r, t):
    seed0 = int(BASE["synthetic"]["seed"])
    seed = seed0 if case.trial == 0 else int(
        np.random.SeedSequence([seed0, case.trial, 17011]).generate_state(1)[0])
    latent, truth = benchmark(case.regime, {**BASE["synthetic"], "runs": r, "length": t,
                                           "seed": seed}, scale=1., observational_ratio=0.)
    return latent, truth, seed


def latent_path(case):
    return LATENT / f"{case.regime}__{case.trial:02d}.npz"


def prepare_latent(tasks):
    """Generate each clean full-length dataset once before starting the workers."""
    for case in dict.fromkeys(Case(c.regime, c.trial) for c in tasks):
        path = latent_path(case)
        if path.is_file():
            continue
        latent, truth, seed = generate_latent(case, R, T)
        names = list(next(iter(latent.values())))
        values = np.array([[run[name] for name in names] for run in latent.values()])
        temporary = path.with_suffix(".tmp.npz")
        np.savez(temporary, run_ids=list(latent), names=names, values=values, seed=seed,
                 truth_pairs=np.asarray(list(truth), dtype=str).reshape(-1, 2),
                 truth_lags=list(truth.values()))
        temporary.replace(path)


def paired_series(case, pilot=False):
    r, t = (4, 160) if pilot else (R, T)
    if pilot:
        latent, truth, seed = generate_latent(case, r, t)
    else:
        with np.load(latent_path(case), allow_pickle=False) as data:
            names = data["names"].tolist()
            latent = {key: dict(zip(names, run))
                      for key, run in zip(data["run_ids"].tolist(), data["values"])}
            truth = dict(zip(map(tuple, data["truth_pairs"].tolist()), data["truth_lags"].tolist()))
            seed = int(data["seed"])
    if case.family == "length":
        t = int(case.level)
        latent = {key: {name: x[:t] for name, x in run.items()} for key, run in latent.items()}
    if case.family == "noise":
        rng = np.random.default_rng(np.random.SeedSequence([seed, 61729]))
        latent = {key: {name: x + case.level * x.std() * rng.standard_normal(x.size)
                        for name, x in run.items()} for key, run in latent.items()}
    return latent, truth, seed, r, t


def score(method, backend, edges, groups, truth, true_group, elapsed, *, synergy=False):
    joint_only = [e for e in edges if e.get("relation_type") == "joint_only"]
    ordinary = [e for e in edges if e.get("lag") is not None and e["lag"] > 0
                and e.get("relation_type") != "joint_only"]
    stats = evaluate(ordinary, groups, truth, true_group)
    groups_found = {(frozenset(g["sources"]), g["target"]) for g in groups}
    false_groups = groups_found - ({true_group} if true_group else set())
    false_edges = {(e["source"], e["target"]) for e in ordinary} - set(truth)
    stats.pop("Cycle_Recall")
    stats["Individual_Edge_F1"] = stats["Edge_F1"] if truth else None
    if not truth:
        for metric in ("Edge_F1", "Precision", "Recall"):
            stats[metric] = None
    if not synergy:
        stats["Synergy_F1"] = None
    return {"Method": method, "Backend": backend, **stats,
            "Any_False_Edge_Rate": int(bool(false_edges)),
            "False_Synergy_Rate": int(bool(false_groups)) if synergy else None,
            "False_Synergy_Groups": len(false_groups) if synergy else None,
            "Joint_Only_Edges": len({(e["source"], e["target"]) for e in joint_only}),
            "Elapsed_s": elapsed}


def execute(task):
    case, pilot = task
    runs, truth, seed, r, t = paired_series(case, pilot)
    cand = synthetic_graph(runs, case.regime)
    true_group = (frozenset({"A", "B"}), "Z") if case.regime == "xor_synergy" else None
    mask = None
    allowed_false = None
    if case.family == "prior":
        # The existing backends all exclude a constant node. Use that same universe for the unfiltered graph.
        active = {name for name, x in next(iter(runs.values())).items() if np.ptp(x) > 1e-12}
        universe = {(e["source"], e["target"]) for e in cand["edges"]
                    if e["source"] in active and e["target"] in active}
        false = sorted(universe - set(truth))
        rng = np.random.default_rng(np.random.SeedSequence([seed, 90943]))
        perm = rng.permutation(len(false))
        allowed_false = math.floor(case.level * len(false) + .5)
        mask = set(truth) | {false[i] for i in perm[:allowed_false]}
        cand["edges"] = [e for e in cand["edges"] if (e["source"], e["target"]) in mask]
    detail = OUT / ("pilot" if pilot else "proposed_audits") / case.key / "final.json"
    start = time.perf_counter()
    result = discover(cand, detail, CONFIG)
    if result["report"]["status"] != "completed":
        raise RuntimeError(f"Discovery did not complete for {case.key}")
    frozen = json.loads((detail.parent / "final_audit/v3_evidence.json").read_text(encoding="utf-8"))
    # Final graph edges can acquire conditional-only evidence. The benchmark scores first-layer edges.
    edges = [{**edge, "lag": edge["primary_lag"], "weight": edge["relative_gain"]}
             for edge in frozen["edges"] if edge["accepted"]]
    interactions = [g for g in result["graph"]["joint_groups"] if g["synergistic_interaction"]]
    rows = [score("Proposed", "protocol_v3", edges, interactions, truth, true_group,
                  time.perf_counter() - start, synergy=True)]
    if mask is not None:
        # Candidate-only graphs carry edge membership without fitted lag estimates.
        raw = [{"source": a, "target": b, "lag": 1, "weight": 1.} for a, b in sorted(mask)]
        row = score("Unfiltered", "unfiltered_candidate_graph", raw, [], truth, true_group, 0.)
        row["Lag_MAE"] = None
        rows.append(row)
        compare = (("Prior + VAR", "var_granger"), ("Prior + PCMCI+", "pcmci_plus"))
    else:
        compare = BACKENDS.items()
    for label, method in compare:
        start = time.perf_counter()
        base = fit_baseline(method, runs, CONFIG["rnn"]["max_lag"], mask, OPTIONS)
        if base["backend"] != EXPECTED_BACKENDS[method]:
            raise RuntimeError(f"{label} returned {base['backend']} instead of {EXPECTED_BACKENDS[method]}")
        rows.append(score(label, base["backend"], base["edges"], base.get("joint", []), truth,
                          true_group, time.perf_counter() - start, synergy=method == "surd"))
    meta = {"Regime": case.regime, "Trial": case.trial, "Seed": seed, "R": r, "T": t,
            "Observational_SD": case.level if case.family == "noise" else 0.,
            "Spurious_Ratio": case.level if mask is not None else None,
            "Candidate_False_Edges": allowed_false,
            "Available_False_Candidates": len(false) if mask is not None else None}
    output = [{**meta, **row} for row in rows]
    if not pilot:
        atomic_json(CACHE / (case.key + ".json"), output)
    return case, output


def verify_case(case, rows):
    expected = PRIOR_METHODS if case.family == "prior" else METHODS
    if tuple(row["Method"] for row in rows) != expected:
        raise ValueError(f"Incomplete methods in checkpoint {case.key}")
    for row in rows:
        if (row["Regime"], row["Trial"]) != (case.regime, case.trial):
            raise ValueError(f"Checkpoint identity differs for {case.key}")
        for metric in ("SHD", "Empirical_FDR", "Predicted_Edges", "Any_False_Edge_Rate", "Elapsed_s"):
            if not math.isfinite(row[metric]):
                raise ValueError(f"Non-finite {metric} in {case.key}")
        if (row["Individual_Edge_F1"] is None) != (case.regime == "pure_null"):
            raise ValueError(f"Unexpected edge F1 in {case.key}")


def export_results(design, records):
    outputs = {}
    for name, conditions in design.items():
        rows = []
        for case, labels in conditions:
            verify_case(case, records[case])
            rows.extend({**row, **labels} for row in records[case])
        frame = pd.DataFrame(rows)
        dimensions = ["Regime", "Method", "Backend", "R", "T", "Observational_SD"]
        if name.endswith("spurious_stress"):
            dimensions += ["Spurious_Ratio", "Candidate_False_Edges", "Available_False_Candidates"]
        grouped = frame.groupby(dimensions, sort=False, dropna=False)
        stats = grouped[list(METRICS)].agg(["mean", "std", "count"])
        stats.columns = [f"{metric}_{stat}" for metric, stat in stats.columns]
        stats["Trials"] = grouped.size()
        stats = stats.reset_index()
        if name == "exp1_expanded":
            trial_name, summary_name = f"{name}_trials.csv", f"{name}_summary.csv"
        else:
            trial_name, summary_name = f"{name}.csv", f"{name}_summary.csv"
        for df, filename in ((frame, trial_name), (stats, summary_name)):
            dest = OUT / filename
            temp = dest.with_suffix(".tmp")
            df.to_csv(temp, index=False, na_rep="NA", float_format="%.10g")
            temp.replace(dest)
        outputs[name] = {"trial_rows": len(frame), "summary_rows": len(stats)}
    return outputs


def hardware():
    import torch

    p = psutil.Process()
    affinity = len(p.cpu_affinity()) if hasattr(p, "cpu_affinity") else psutil.cpu_count()
    mem = psutil.virtual_memory()
    data = {"physical_cores": psutil.cpu_count(logical=False), "logical_cores": psutil.cpu_count(),
            "available_logical_cores": affinity, "total_ram_GiB": round(mem.total / 2**30, 2),
            "available_ram_GiB": round(mem.available / 2**30, 2), "torch": torch.__version__,
            "torch_cuda": torch.version.cuda, "cuda_available": torch.cuda.is_available(),
            "gpu": [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())]}
    print(json.dumps(data), flush=True)
    return data


def engine_identity():
    paths = (CONFIG_FILE, ROOT / "code/nc_suite/stage5_exp1_calibration.py",
             ROOT / "code/nc_suite/baseline_estimators.py", ROOT / "code/causal_discovery/protocol_v3.py",
             ROOT / "code/causal_discovery/v3_predictor.py")
    return {"implementation": 2, "sources": {str(p.relative_to(ROOT)): sha256(p.read_bytes()).hexdigest()
                                             for p in paths},
            "budget": [R, T], "config": CONFIG, "options": OPTIONS,
            "grid": [REGIMES, NOISE, LENGTHS, FRACTIONS, NOISE_REGIMES, LENGTH_REGIMES, PRIOR_REGIMES]}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--no-plot", action="store_true")
    parser.add_argument("--plot-only", action="store_true")
    args = parser.parse_args()
    if args.plot_only:
        draw_figure()
        return
    OUT.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(exist_ok=True)
    LATENT.mkdir(exist_ok=True)
    meta_path = OUT / "run_manifest.json"
    identity = engine_identity()
    previous = json.loads(meta_path.read_text()) if meta_path.exists() else None
    if previous:
        if not args.resume:
            parser.error("An existing run is present; use --resume")
        if previous["identity"] != json.loads(json.dumps(identity)):
            parser.error("Benchmark configuration changed; existing checkpoints cannot be reused")
    started = time.monotonic()
    host = hardware()
    design = make_design()
    tasks = list(dict.fromkeys(case for conditions in design.values() for case, _ in conditions))
    records = {}
    for case in tasks:
        check = CACHE / (case.key + ".json")
        if check.exists():
            rows = json.loads(check.read_text(encoding="utf-8"))
            verify_case(case, rows)
            records[case] = rows
    pending = [case for case in tasks if case not in records]
    if not pending and previous and "files" in previous:
        print(f"Validated {len(records)} completed checkpoints.", flush=True)
        if not args.no_plot:
            draw_figure()
        return
    context = get_context("spawn")
    if previous and "pilot" in previous:
        pilot = previous["pilot"]
    else:
        with ProcessPoolExecutor(1, mp_context=context, initializer=init_worker) as probe:
            stamp = time.monotonic()
            _, rows = probe.submit(execute, (Case("nonlinear_lag", 0), True)).result()
        pilot = {"wall_s": round(time.monotonic() - stamp, 2), "R": 4, "T": 160,
                 "method_s": {row["Method"]: round(row["Elapsed_s"], 3) for row in rows}}
        print(f"Pilot {pilot}", flush=True)
    # Small independent fits keep CPU scheduling local, including the existing CPU cLSTM implementation.
    available = psutil.virtual_memory().available / 2**30
    cores = min(host["physical_cores"], host["available_logical_cores"])
    workers = max(1, min(cores - 1, math.floor((available - 1.) / .65)))
    metadata = {"identity": identity, "hardware": host, "pilot": pilot, "workers": workers,
                "backend": "cpu", "unique_tasks": len(tasks), "reused_checkpoints": len(records)}
    atomic_json(meta_path, metadata)
    prepare_latent(pending)
    print(f"CPU workers={workers}, threads=1, pending={len(pending)}, cached={len(records)}", flush=True)
    with ProcessPoolExecutor(workers, mp_context=context, initializer=init_worker) as pool:
        queued = {pool.submit(execute, (case, False)): case for case in pending}
        run_started = time.monotonic()
        for completed, future in enumerate(as_completed(queued), 1):
            try:
                case, rows = future.result()
            except Exception as error:
                raise RuntimeError(f"Case {queued[future].key} failed") from error
            verify_case(case, rows)
            records[case] = rows
            elapsed = time.monotonic() - run_started
            if completed == 1 or completed % 10 == 0 or completed == len(pending):
                eta = elapsed * (len(pending) - completed) / completed
                print(f"{len(records)}/{len(tasks)} {case.key} elapsed={elapsed:.0f}s ETA={eta:.0f}s",
                      flush=True)
    metadata["files"] = export_results(design, records)
    metadata["elapsed_s"] = round(time.monotonic() - started, 2)
    atomic_json(meta_path, metadata)
    print(json.dumps(metadata["files"]), flush=True)
    if not args.no_plot:
        draw_figure()


def draw_figure():
    """Render a quantitative grid from the completed benchmark tables."""
    sys.path.insert(0, str(ROOT / "figures/elsevier_style/code"))
    from build_final_figures import C, axes_style, line_key, plt, save
    from matplotlib.colors import LinearSegmentedColormap, to_rgb, to_rgba

    colours = dict(zip(METHODS, ("blue", "teal", "orange", "red", "grey", "ink")))
    shapes = dict(zip(METHODS, ("o", "s", "^", "D", "v", "P")))
    order = ("nonlinear_lag", "xor_synergy", "redundancy_confound", "feedback_cycle_constant",
             "strong_ar_smooth", "high_collinear_parents", "pure_null")
    labels = ("Nonlinear lag", "XOR synergy (synergy F1)", "Redundancy confound", "Lagged feedback",
              "Strong autoregression", "Collinear parents", "Pure null (60 trials)")
    main = pd.read_csv(OUT / "exp1_expanded_trials.csv")
    noise = pd.read_csv(OUT / "exp1_obs_noise_sweep.csv")
    length = pd.read_csv(OUT / "exp1_length_sweep.csv")
    fig = plt.figure(figsize=(7.20, 6.40))

    def heading(letter, title, y, letter_x=.023):
        fig.text(letter_x, y, letter, fontsize=12, va="top")
        fig.text(letter_x + .034, y, title, fontsize=10.6, va="top")

    heading("a", "Recovery across seven regimes", .980)
    fig.text(.963, .980, "20 trials per regime unless indicated", fontsize=8.5, ha="right", va="top")
    fig.text(.057, .942, "Mean directed lagged-edge F1; XOR shows strict synergy F1; pure null shows zero-false-edge fraction",
             fontsize=8.6, va="top")
    recovery = main.groupby(["Regime", "Method"]).Individual_Edge_F1.mean().unstack()
    recovery.loc["xor_synergy"] = main[main.Regime.eq("xor_synergy")].groupby("Method").Synergy_F1.mean()
    null = main[main.Regime.eq("pure_null")].groupby("Method").Any_False_Edge_Rate.mean()
    recovery.loc["pure_null"] = 1 - null
    heat = recovery.loc[list(order), list(METHODS)].to_numpy()
    assert np.isfinite(np.delete(heat, 1, axis=0)).all()
    assert np.isfinite(heat[1]).tolist() == [True, False, False, False, False, True]
    ax = fig.add_axes((.225, .654, .673, .224))
    cmap = LinearSegmentedColormap.from_list("edge_recovery", ("#F2F6FA", "#7BA5C2", C["blue"]))
    cmap.set_bad("#E8EBEF")
    tiles = ax.pcolormesh(heat, cmap=cmap, vmin=0, vmax=1, linewidth=2, edgecolors=C["paper"])
    ax.set(xlim=(0, 6), ylim=(7, 0))
    ax.set_xticks(np.arange(6) + .5, METHODS)
    ax.set_yticks(np.arange(7) + .5, labels)
    ax.tick_params(axis="both", length=0, pad=4.5, labelsize=8.5)
    ax.xaxis.tick_top()
    ax.get_xticklabels()[0].set_color(C["blue"])
    ax.spines[:].set_visible(False)

    def luminance(rgb):
        rgb = np.asarray(rgb)
        linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
        return linear @ np.array([.2126, .7152, .0722])

    ink = luminance(to_rgb(C["ink"]))
    for row, col in np.ndindex(heat.shape):
        mean = heat[row, col]
        if np.isfinite(mean):
            fill = luminance(cmap(mean)[:3])
            colour = C["paper"] if 1.05 / (fill + .05) > (fill + .05) / (ink + .05) else C["ink"]
            label = f"{mean:.2f}"
        else:
            colour, label = C["grey"], "—"
        ax.text(col+.5, row+.5, label, ha="center", va="center", fontsize=9.5, color=colour)
    scale = fig.colorbar(tiles, cax=fig.add_axes((.913, .665, .011, .202)), ticks=(0, .5, 1))
    scale.outline.set_visible(False)
    scale.ax.tick_params(width=1.0, length=2.5, pad=2.5, labelsize=8)
    scale.set_label("Score (0–1)", fontsize=8.5, labelpad=3)

    heading("b", "False discoveries", .618)
    null_ax = fig.add_axes((.087, .382, .465, .169))
    synergy_ax = fig.add_axes((.604, .382, .364, .169), sharey=null_ax)
    null_ax.set(xlim=(-.56, 5.56), ylim=(0, 1.05), ylabel="Rate")
    null_ax.set_xticks(range(6), ("Proposed", "VAR", "PCMCI+", "DYNOTEARS", "cLSTM", "SURD"))
    synergy_ax.set(xlim=(-.51, 1.51))
    synergy_ax.set_xticks((0, 1), ("Collinear parents", "Redundancy confound"))
    for bars, title in ((null_ax, "Pure null edge FDR (60 trials)"),
                        (synergy_ax, "False synergy rate (20 trials)")):
        bars.set_title(title, fontsize=9.4, pad=5, loc="left")
        bars.set_yticks((0, .5, 1), ("0.0", "0.5", "1.0"))
        axes_style(bars)
        bars.spines["bottom"].set_position(("outward", 2))
        bars.tick_params(axis="x", length=0, pad=3.5, labelsize=8)
    null_ax.tick_params(axis="x", labelsize=7.35)
    synergy_ax.tick_params(axis="y", labelleft=False)
    def rate_bar(bars, method, rate, x, width):
        colour = C[colours[method]]
        bars.bar(x, rate, width=width, color=colour, zorder=2)
        bars.hlines(rate, x-width/2, x+width/2, colors=colour, lw=1.6, zorder=3, clip_on=False)

    purity = main[main.Regime.eq("pure_null")].groupby("Method").Empirical_FDR
    for i, method in enumerate(METHODS):
        trials = purity.get_group(method)
        assert len(trials) == 60 and trials.notna().all()
        rate_bar(null_ax, method, trials.mean(), i, .64)
    for i, regime in enumerate(("high_collinear_parents", "redundancy_confound")):
        rates = main[main.Regime.eq(regime)].groupby("Method").False_Synergy_Rate
        for method, offset in (("Proposed", -.164), ("SURD", .164)):
            trials = rates.get_group(method)
            assert len(trials) == 20 and trials.notna().all()
            rate_bar(synergy_ax, method, trials.mean(), i + offset, .295)
    fig.text(.786, .346, "Only Proposed and SURD test strict synergy",
             fontsize=8.2, ha="center", va="top")

    handles = [line_key(colours[m], m, marker=shapes[m], lw=1.8, markersize=3.6) for m in METHODS]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(.52, .013), ncol=6,
               fontsize=8.5, handlelength=1.33, handletextpad=.40, columnspacing=1.08, borderaxespad=0)

    def curve(ax, source, xcol, method):
        # Average the chosen regimes within each paired trial before computing across-trial SD.
        values = source[source.Method.eq(method)].groupby([xcol, "Trial"]).Individual_Edge_F1.mean()
        mean = values.groupby(level=0).mean()
        sd = values.groupby(level=0).std()
        if mean.empty:
            return
        assert np.isfinite(mean).all() and np.isfinite(sd).all()
        x = mean.index.to_numpy(dtype=float)
        colour = C[colours[method]]
        ax.fill_between(x, (mean - sd).clip(0, 1), (mean + sd).clip(0, 1),
                        color=to_rgba(colour, .095), linewidth=0)
        ax.plot(x, mean, color=colour, marker=shapes[method], markersize=3.3,
                lw=2.15 if method == "Proposed" else 1.45, zorder=4 if method == "Proposed" else 3)

    heading("c", "Recovery under observation noise and shorter series", .298)
    fig.text(.968, .297, "10 trials; shading ±1 SD", ha="right", va="top", fontsize=8.5)
    stress = (fig.add_axes((.087, .105, .404, .132)), fig.add_axes((.564, .105, .404, .132)))
    noise_edges = noise[noise.Regime.isin(("nonlinear_lag", "redundancy_confound"))]
    length_edges = length[~length.Regime.eq("xor_synergy")]
    for ax, frame, xcol, ticks, xlabel, title in (
            (stress[0], noise_edges, "Observational_SD", NOISE, "Observation noise (× SD)", "Nonlinear lag & redundancy"),
            (stress[1], length_edges, "T", LENGTHS, "Sequence length", "Nonlinear lag & strong AR")):
        ax.set_title(title, fontsize=8.5, pad=3)
        for method in METHODS[::-1]:
            curve(ax, frame, xcol, method)
        ax.set(ylim=(-.035, 1.035), xlabel=xlabel)
        ax.set_xticks(ticks, [f"{x:g}" for x in ticks])
        ax.set_yticks((0, .5, 1))
        axes_style(ax)
    stress[0].set_ylabel("Edge F1")
    stress[1].tick_params(axis="y", labelleft=False)

    save(fig, "fig5_synthetic_validation")


if __name__ == "__main__":
    main()
