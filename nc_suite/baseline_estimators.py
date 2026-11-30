"""Run-separated time-series baseline estimators."""
from itertools import combinations, product

import numpy as np
from scipy.linalg import expm
from scipy.optimize import minimize
from scipy.stats import chi2, f as f_dist, t as t_dist

from causal_discovery.m5_graph import adjust_pvalues


def lagged_arrays(runs, max_lag):
    lagged, present, labels = [], [], []
    offsets = np.arange(max_lag, -1, -1)
    for run_id, values in runs.items():
        indices = np.arange(max_lag, len(values))[:, None] - offsets
        windows = values[indices]
        finite = np.isfinite(windows).all(axis=(1, 2))
        windows = windows[finite]
        lagged.append(windows[:, :max_lag, :][:, ::-1, :])
        present.append(windows[:, -1, :])
        labels.extend([run_id] * len(windows))
    return np.concatenate(lagged), np.concatenate(present), np.asarray(labels)


def by_mask(p_values, alpha=.05):
    records = {key: {"p_value": float(value), "p_value_valid": True} for key, value in p_values.items()}
    report = adjust_pvalues(records, method="by", alpha=alpha)
    return {key for key, item in report["hypotheses"].items() if item["accepted"]}


def var_granger(runs, lag, allowed, options):
    history, present, _ = lagged_arrays(runs, lag)
    if not len(present):
        return [], {}
    n_vars = present.shape[1]
    p_values, coefficients = {}, {}
    for target in range(n_vars):
        sources = [source for source in range(n_vars) if allowed[source, target]]
        cols = [(step, source) for source in sources for step in range(lag)]
        if not cols:
            continue
        x = np.column_stack([np.ones(len(present)), *[history[:, step, source] for step, source in cols]])
        y = present[:, target]
        coefficients_full, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
        rss_full = np.square(y - x @ coefficients_full).sum()
        denominator_df = len(y) - rank
        if denominator_df <= 0:
            continue
        for source in sources:
            if source == target:
                continue
            dropped = [index for index, (_, parent) in enumerate(cols, start=1) if parent == source]
            reduced = np.delete(x, dropped, axis=1)
            guess, _, rank_reduced, _ = np.linalg.lstsq(reduced, y, rcond=None)
            rss_reduced = np.square(y - reduced @ guess).sum()
            numerator_df = rank - rank_reduced
            if numerator_df <= 0:
                continue
            effect = max(0.0, rss_reduced - rss_full)
            f_value = effect / numerator_df / max(float(rss_full) / denominator_df, 1e-15)
            key = f"{source}:{target}"
            p_values[key] = f_dist.sf(f_value, numerator_df, denominator_df)
            weights = np.abs(coefficients_full[dropped])
            coefficients[key] = (source, target, int(np.argmax(weights) + 1), float(weights.max()), "directed")
    accepted = by_mask(p_values, options["alpha"])
    return [edge for key, edge in coefficients.items() if key in accepted], {"backend": "linear_var_f_test"}


def partial_corr(x, y, condition):
    base = np.column_stack((np.ones(len(x)), condition))
    residual_x = x - base @ np.linalg.lstsq(base, x, rcond=None)[0]
    residual_y = y - base @ np.linalg.lstsq(base, y, rcond=None)[0]
    denominator = np.linalg.norm(residual_x) * np.linalg.norm(residual_y)
    df = len(x) - np.linalg.matrix_rank(base) - 1
    if denominator < 1e-14 or df <= 0:
        return 0.0, 1.0
    correlation = float(np.clip(residual_x @ residual_y / denominator, -.9999999, .9999999))
    statistic = abs(correlation) * np.sqrt(df / (1 - correlation**2))
    return correlation, float(2 * t_dist.sf(statistic, df))


def binned_cmi(x, y, condition):
    def encode(values):
        levels, mapped = np.unique(values, return_inverse=True)
        return mapped if len(levels) <= 2 else (values > np.median(values)).astype(int)

    x, y = encode(x), encode(y)
    conditioning = np.column_stack([encode(column) for column in condition.T]) if condition.size else np.zeros((len(x), 1))
    _, strata = np.unique(conditioning, axis=0, return_inverse=True)
    statistic, df = 0., 0
    for code in np.unique(strata):
        selected = strata == code
        counts = np.bincount(2 * x[selected] + y[selected], minlength=4).reshape(2, 2)
        row, column = counts.sum(axis=1), counts.sum(axis=0)
        df += (np.count_nonzero(row) - 1) * (np.count_nonzero(column) - 1)
        expected = row[:, None] * column[None, :] / counts.sum()
        present = counts > 0
        statistic += 2 * np.sum(counts[present] * np.log(counts[present] / expected[present]))
    return float(statistic / (2 * len(x) * np.log(2))), float(chi2.sf(statistic, df)) if df else 1.


def contemporaneous_skeleton(history, present, allowed, parents, test, alpha):
    import networkx as nx

    dim = present.shape[1]
    neighbors = nx.Graph()
    neighbors.add_nodes_from(range(dim))
    neighbors.add_edges_from((a, b) for a, b in combinations(range(dim), 2) if allowed[a, b] and allowed[b, a])
    separated, weights = {}, {}
    for depth in range(3):
        snapshot = neighbors.copy()
        for a, b in snapshot.edges:
            candidates = sorted((set(snapshot[a]) | set(snapshot[b])) - {a, b})
            historical = [history[:, d - 1, s] for s, d in sorted(set(parents[a]) | set(parents[b]))]
            for subset in combinations(candidates, depth):
                controls = [*historical, *(present[:, node] for node in subset)]
                condition = np.column_stack(controls) if controls else np.empty((len(present), 0))
                effect, p = test(present[:, a], present[:, b], condition)
                weights[frozenset({a, b})] = abs(effect)
                if p > alpha:
                    separated[frozenset({a, b})] = set(subset)
                    neighbors.remove_edge(a, b)
                    break
    oriented = nx.DiGraph()
    oriented.add_nodes_from(range(dim))
    colliders = set()
    for middle in neighbors:
        for a, b in combinations(neighbors[middle], 2):
            key = frozenset({a, b})
            if key in separated and middle not in separated[key]:
                colliders.update(((a, middle), (b, middle)))
    for a, b in sorted(colliders):
        if (b, a) not in colliders and not nx.has_path(oriented, b, a):
            oriented.add_edge(a, b)
    while True:
        additions = []
        for a, b in neighbors.edges:
            if oriented.has_edge(a, b) or oriented.has_edge(b, a):
                continue
            suggested = []
            for source, target in ((a, b), (b, a)):
                if (any(not neighbors.has_edge(other, target) for other in oriented.predecessors(source))
                        or nx.has_path(oriented, source, target)):
                    suggested.append((source, target))
            if len(suggested) == 1:
                additions.append(suggested[0])
        before = len(oriented.edges)
        for a, b in additions:
            if not nx.has_path(oriented, b, a):
                oriented.add_edge(a, b)
        if len(oriented.edges) == before:
            break
    edges = [(a, b, 0, weights[frozenset({a, b})], "directed") for a, b in oriented.edges]
    return edges, len(neighbors.edges) - len(oriented.edges)


def pcmci_fallback(runs, lag, allowed, options):
    history, present, _ = lagged_arrays(runs, 2 * lag)
    if not len(present):
        return [], {"backend": "pc1_mci_parcorr_fallback"}
    dimension = present.shape[1]
    tests, raw = {}, {}
    ci = options.get("pcmci_ci", "parcorr")
    test = binned_cmi if ci == "binned_cmi" else partial_corr
    parents = {}
    for target in range(dimension):
        available = [(source, delay) for source, delay in product(range(dimension), range(1, lag + 1))
                     if allowed[source, target]]
        values = {key: test(history[:, key[1] - 1, key[0]], present[:, target],
                            np.empty((len(present), 0))) for key in available}
        pool = sorted(available, key=lambda pair: -abs(values[pair][0]))
        # PC1-style stable pruning over the strongest lagged parents.
        for depth in (0, 1, 2):
            selected = []
            for pair in pool:
                others = [condition for condition in pool if condition != pair][:depth]
                if len(others) < depth:
                    selected.append(pair)
                    continue
                condition = np.column_stack([history[:, d - 1, s] for s, d in others]) if others else np.empty((len(present), 0))
                _, p = test(history[:, pair[1] - 1, pair[0]], present[:, target], condition)
                if p <= .20:
                    selected.append(pair)
            pool = selected
        parents[target] = pool[:8]
    for source, target, delay in product(range(dimension), range(dimension), range(1, lag + 1)):
        if source == target or not allowed[source, target]:
            continue
        conditions = set(parents[target]) - {(source, delay)}
        conditions.update((s, d + delay) for s, d in parents[source])
        condition = (np.column_stack([history[:, d - 1, s] for s, d in sorted(conditions)])
                     if conditions else np.empty((len(present), 0)))
        coefficient, p = test(history[:, delay - 1, source], present[:, target], condition)
        key = f"{source}:{target}:{delay}"
        tests[key] = p
        raw[key] = (source, target, delay, abs(coefficient), "directed")
    accepted = by_mask(tests, options["alpha"])
    synchronous, unoriented = contemporaneous_skeleton(history, present, allowed, parents, test, options["alpha"])
    return [edge for key, edge in raw.items() if key in accepted] + synchronous, {
        "backend": f"pc1_mci_{ci}_fallback",
        "unoriented_contemporaneous_pairs": unoriented,
    }


def pcmci_plus(runs, lag, allowed, options):
    if options.get("pcmci_ci") == "binned_cmi":
        return pcmci_fallback(runs, lag, allowed, options)
    try:
        from tigramite import data_processing
        from tigramite.independence_tests.parcorr import ParCorr
        from tigramite.pcmci import PCMCI
    except ImportError:
        return pcmci_fallback(runs, lag, allowed, options)
    runs = {index: np.where(np.isfinite(values), values, 1e30)
            for index, values in enumerate(runs.values()) if len(values) > 2 * lag + 2}
    if not runs:
        return [], {"backend": "tigramite_pcmciplus_parcorr"}
    dimension = next(iter(runs.values())).shape[1]
    if dimension < 2:
        return [], {"backend": "tigramite_pcmciplus_parcorr"}
    frame = data_processing.DataFrame(runs, analysis_mode="multiple", missing_flag=1e30)
    model = PCMCI(dataframe=frame, cond_ind_test=ParCorr(significance="analytic"), verbosity=0)
    # For Camp A, permit discovery and orientation of instantaneous links.
    links = {}
    for target in range(dimension):
        links[target] = {(source, -delay): "-?>" for source in range(dimension)
                         for delay in range(1, lag + 1) if allowed[source, target]}
        links[target].update({(source, 0): "o?o" for source in range(dimension) if source != target
                              and allowed[source, target] and allowed[target, source]})
    result = model.run_pcmciplus(tau_min=0, tau_max=lag, pc_alpha=options["alpha"],
                                 link_assumptions=links, max_conds_dim=3, max_combinations=1)
    graph, values = result["graph"], result["val_matrix"]
    edges = [(a, b, d, float(abs(values[a, b, d])), "directed")
             for a, b, d in product(range(dimension), range(dimension), range(lag + 1))
             if a != b and allowed[a, b] and graph[a, b, d] == "-->" and np.isfinite(values[a, b, d])]
    return edges, {"backend": "tigramite_pcmciplus_parcorr",
                   "unoriented_contemporaneous_pairs": int(np.count_nonzero(graph[:, :, 0] == "o-o") // 2)}


def dynotears(runs, lag, allowed, options):
    history, current, _ = lagged_arrays(runs, lag)
    n, dim = current.shape
    if n < 3:
        return [], {"backend": "smooth_dynamic_notears"}
    design = np.column_stack([current, history.reshape(n, lag * dim)])
    mask = allowed.copy()
    np.fill_diagonal(mask, False)
    permitted = np.vstack([mask, *([allowed] * lag)]).ravel()
    shape = (dim * (lag + 1), dim)
    size = int(np.prod(shape))
    bounds = [(0, None) if free else (0, 0) for free in permitted] * 2
    weights = np.zeros(size * 2)
    regularization = options.get("structure_penalty", .035)
    gram = design.T @ design / n
    cross = design.T @ current / n
    variance = .5 * np.square(current).sum() / n
    rho, dual, previous_h = 1., 0., np.inf

    def objective(packed):
        matrix = (packed[:size] - packed[size:]).reshape(shape)
        w = matrix[:dim]
        exponential = expm(w ** 2)
        h = np.trace(exponential) - dim
        gradient = gram @ matrix - cross
        error = .5 * np.sum(matrix * (gradient - cross)) + variance
        gradient[:dim] += (dual + rho * h) * (2 * w * exponential.T)
        total = error + regularization * packed.sum() + dual * h + .5 * rho * h**2
        return total, np.concatenate([gradient.ravel() + regularization, -gradient.ravel() + regularization])

    for _ in range(8):
        fitted = minimize(objective, weights, method="L-BFGS-B", jac=True, bounds=bounds,
                          options={"maxiter": options["structure_iterations"], "ftol": 1e-9})
        weights = fitted.x
        matrix = (weights[:size] - weights[size:]).reshape(shape)
        h = float(np.trace(expm(matrix[:dim] ** 2)) - dim)
        if h <= 1e-8:
            break
        if h > .25 * previous_h:
            rho *= 10
        dual += rho * h
        previous_h = h

    import networkx as nx

    cutoff = options.get("structure_threshold", .10)
    dag = nx.DiGraph()
    dag.add_nodes_from(range(dim))
    edges = []
    for weight, a, b in sorted(((abs(matrix[a, b]), a, b) for a, b in product(range(dim), repeat=2)),
                               reverse=True):
        if weight >= cutoff and a != b and not nx.has_path(dag, b, a):
            dag.add_edge(a, b)
            edges.append((a, b, 0, float(weight), "directed"))
    for delay, a, b in product(range(1, lag + 1), range(dim), range(dim)):
        weight = abs(matrix[delay * dim + a, b])
        if a != b and weight >= cutoff and allowed[a, b]:
            edges.append((a, b, delay, float(weight), "directed"))
    return edges, {"backend": "smooth_dynamic_notears", "acyclicity_before_threshold": h}


def clstm(runs, lag, allowed, options):
    import torch
    from torch import nn

    torch.set_num_threads(1)
    history, present, ids = lagged_arrays(runs, lag)
    if len(present) < 12:
        return [], {"backend": "component_lstm_group_proximal"}
    dimension = present.shape[1]
    ordered_runs = list(runs)
    if len(ordered_runs) >= 3 and np.count_nonzero(ids == ordered_runs[-1]) >= 4:
        hold = ids == ordered_runs[-1]
        train = ~hold
    else:
        train = np.arange(len(history)) < int(len(history) * .75)
        hold = np.arange(len(history)) >= int(len(history) * .75) + lag
    if not hold.any() or not train.any():
        return [], {"backend": "component_lstm_group_proximal"}
    x = torch.as_tensor(history[:, ::-1, :].copy(), dtype=torch.float32)
    y = torch.as_tensor(present.copy(), dtype=torch.float32)
    train, hold = torch.from_numpy(train), torch.from_numpy(hold)
    penalty = options.get("neural_group_penalty", .04)
    edges = []
    for target in range(dimension):
        torch.manual_seed(options["seed"] + target)
        generator = torch.Generator().manual_seed(options["seed"] + target)
        mask = torch.from_numpy(allowed[:, target].astype(np.float32))
        masked = x * mask
        lstm = nn.LSTM(dimension, 8, batch_first=True)
        readout = nn.Linear(8, 1)
        optimizer = torch.optim.Adam([*lstm.parameters(), *readout.parameters()], lr=.015)

        def predict(values):
            return readout(lstm(values)[0][:, -1, :]).squeeze(1)

        training, response = masked[train], y[train, target]
        for _ in range(options["neural_epochs"]):
            for indices in torch.randperm(len(training), generator=generator).split(256):
                optimizer.zero_grad()
                torch.mean((predict(training[indices]) - response[indices])**2).backward()
                optimizer.step()
                with torch.no_grad():
                    weights = lstm.weight_ih_l0
                    norm = torch.linalg.vector_norm(weights, dim=0)
                    weights.mul_(torch.clamp(1 - .015 * penalty / norm.clamp_min(1e-12), min=0) * mask)
        with torch.no_grad():
            evaluation, observed = masked[hold], y[hold, target]
            error = float(torch.mean((predict(evaluation) - observed) ** 2))
            norms = torch.linalg.vector_norm(lstm.weight_ih_l0, dim=0)
            for source in range(dimension):
                if source == target or not allowed[source, target] or norms[source] <= 1e-6:
                    continue
                ablated = evaluation.clone()
                ablated[:, :, source] = 0
                gain = float(torch.mean((predict(ablated) - observed) ** 2)) - error
                if gain <= options.get("neural_gain_threshold", .005):
                    continue
                gains = []
                for delay in range(1, lag + 1):
                    masked_lag = evaluation.clone()
                    masked_lag[:, -delay, source] = 0
                    gains.append(float(torch.mean((predict(masked_lag) - observed) ** 2)) - error)
                edges.append((source, target, int(np.argmax(gains) + 1), gain, "directed"))
    return edges, {"backend": "component_lstm_group_proximal"}


def specific_information(y, x):
    n_x, n_y = int(x.max()) + 1, int(y.max()) + 1
    joint = np.bincount(y * n_x + x, minlength=n_y * n_x).reshape(n_y, n_x) / len(y)
    py, px = joint.sum(axis=1), joint.sum(axis=0)
    expected = py[:, None] * px[None, :]
    log_ratio = np.zeros_like(joint, dtype=float)
    occupied = joint > 0
    log_ratio[occupied] = np.log2(joint[occupied] / expected[occupied])
    return py, np.divide((joint * log_ratio).sum(axis=1), py, out=np.zeros_like(py), where=py > 0)


def two_source_atoms(y, a, b):
    py, i_a = specific_information(y, a)
    _, i_b = specific_information(y, b)
    _, joint = specific_information(y, a * (int(b.max()) + 1) + b)
    lower, upper = np.minimum(i_a, i_b), np.maximum(i_a, i_b)
    return {
        "R_bits": float(py @ lower), "U_a_bits": float(py @ (i_a - lower)),
        "U_b_bits": float(py @ (i_b - lower)), "S_bits": float(py @ np.maximum(joint - upper, 0)),
    }


def surd(runs, lag, allowed, options):
    # Use the two-source restriction of SURD on every admissible source pair and lag pair.
    history, current, _ = lagged_arrays(runs, lag)
    if not len(current):
        return [], {"backend": "two_source_specific_information_surd", "atoms": [], "joint": []}
    bins = options.get("information_bins", 2)
    dimension = current.shape[1]
    thresholds = []
    for column in current.T:
        levels = np.unique(column)
        cuts = ((levels[:-1] + levels[1:]) / 2 if len(levels) <= bins else
                np.unique(np.quantile(column, np.arange(1, bins) / bins)))
        thresholds.append(cuts)
    y = np.column_stack([np.searchsorted(thresholds[i], current[:, i], side="right") for i in range(dimension)])
    x = np.stack([np.column_stack([np.searchsorted(thresholds[i], history[:, d, i], side="right")
                                   for i in range(dimension)]) for d in range(lag)])
    cutoff = options.get("information_threshold_bits", .035)
    atoms, joint_groups, edges = [], [], []
    for target in range(dimension):
        candidates = [source for source in range(dimension) if source != target and allowed[source, target]]
        for source in candidates:
            scores = []
            for delay in range(lag):
                weight, info = specific_information(y[:, target], x[delay, :, source])
                scores.append(float(weight @ info))
            best = int(np.argmax(scores))
            if scores[best] >= cutoff:
                edges.append((source, target, best + 1, scores[best], "directed"))
        for a, b in combinations(candidates, 2):
            scored = [(d_a, d_b, two_source_atoms(y[:, target], x[d_a, :, a], x[d_b, :, b]))
                      for d_a, d_b in product(range(lag), repeat=2)]
            d_a, d_b, values = max(scored, key=lambda record: record[2]["S_bits"])
            evidence = {"sources": [a, b], "target": target, "lags": [d_a + 1, d_b + 1], **values}
            atoms.append(evidence)
            if values["S_bits"] >= cutoff:
                joint_groups.append(evidence)
                edges.extend([(a, target, d_a + 1, values["S_bits"], "joint_only"),
                              (b, target, d_b + 1, values["S_bits"], "joint_only")])
    return edges, {"backend": "two_source_specific_information_surd", "atoms": atoms, "joint": joint_groups,
                   "selection": "fixed information threshold; lag pairs chosen by maximal synergy"}


ESTIMATORS = {
    "var_granger": var_granger, "pcmci_plus": pcmci_plus, "dynotears": dynotears,
    "clstm": clstm, "surd": surd,
}
