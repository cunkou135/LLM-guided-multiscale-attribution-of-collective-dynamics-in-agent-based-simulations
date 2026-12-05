"""Continuous, capacity-matched random-feature networks and OOF calibration."""
import hashlib
import math
import os

import numpy as np


def task_seed(seed, *key):
    material = repr((int(seed), *key)).encode()
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "little")


def init_worker():
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    import torch

    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)


def process_pool(workers):
    from concurrent.futures import ProcessPoolExecutor
    import multiprocessing

    for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[key] = "1"
    return ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn"),
                               initializer=init_worker)


def free_memory_gib():
    if os.name == "nt":
        import ctypes
        stat = (ctypes.c_ulonglong * 8)()
        ctypes.cast(stat, ctypes.POINTER(ctypes.c_ulong))[0] = ctypes.sizeof(stat)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return stat[2] / 2**30
    try:
        return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2**30
    except (OSError, ValueError, AttributeError):
        return 6.0


def cpu_workers(requested, per_worker=0.8):
    return max(1, min(int(requested), 8, max(1, (os.cpu_count() or 2) - 1),
                      int((free_memory_gib() - 1.6) / per_worker)))


def ridge_loss_basis(blocks, y, train, *, ridge, device):
    """Train equal-width neural readouts by ridge regression with an unpenalized bias."""
    import torch

    x = torch.as_tensor(np.ascontiguousarray(np.column_stack(blocks)), device=device)
    outcome = torch.as_tensor(np.ascontiguousarray(y), device=device)
    index = torch.as_tensor(np.flatnonzero(train), device=device)
    design, response = x[index], outcome[index]
    mean_x, mean_y = design.mean(0), response.mean(0)
    x_train = design - mean_x
    gram = x_train.T @ x_train
    gram.diagonal().add_(ridge)
    coefficients = torch.linalg.solve(gram, x_train.T @ (response - mean_y))
    return (x @ coefficients + (mean_y - mean_x @ coefficients)).cpu().numpy(), coefficients.cpu().numpy()


def lag_basis_index(history, width):
    lag, dim = history.shape[1:]
    per_lag = min(dim,max(1,width//(2*lag))) if dim>1 else 1
    raw = lag * per_lag
    return per_lag, np.r_[np.arange(raw),np.arange(width-raw)%raw]//per_lag


def main_basis(x, train, width, seed, extra=False):
    """One variable per branch, with direct lag skips and fixed continuous hidden units."""
    flat = x.reshape(len(x), -1)
    mean, scale = flat[train].mean(0), np.maximum(flat[train].std(0), 1e-8)
    z = np.clip((flat - mean) / scale, -12, 12)
    if not extra and width < x.shape[1]:
        raise ValueError("branch_width must cover all configured lags")
    per_lag = lag_basis_index(x,width)[0] if not extra else 0
    raw_width = per_lag*x.shape[1]
    n = width - raw_width
    rng = np.random.default_rng(seed)
    if extra:
        weights = rng.normal(size=(z.shape[1], n)) / np.sqrt(z.shape[1])
        hidden = np.tanh(z @ weights + rng.uniform(-1.5, 1.5, n))
    else:
        if x.shape[2] > per_lag:
            weight = rng.normal(size=(x.shape[2],per_lag))/np.sqrt(x.shape[2])
            linear = (z.reshape(x.shape) @ weight).reshape(len(z),raw_width)
        else:
            linear = z
        positions = np.arange(n)%raw_width
        multipliers = np.resize([1.1, 2.8], n)
        hidden = np.tanh(linear[:, positions] * multipliers)
        return np.ascontiguousarray(np.column_stack((linear,hidden))), z
    return np.ascontiguousarray(hidden), z


def interaction_basis(a, b, width, seed):
    """Continuous product neurons, including all lag pairs for scalar inputs at L=4."""
    pairs = [(i,j) for i in range(a.shape[1]) for j in range(b.shape[1])]
    if len(pairs) > width:
        rng = np.random.default_rng(seed)
        pairs = [pairs[i] for i in sorted(rng.choice(len(pairs), width, replace=False))]
    left, right = np.asarray(pairs).T
    raw = np.tanh(a[:, left]) * np.tanh(b[:, right])
    count = raw.shape[1]
    if count < width:
        raw = np.pad(raw, ((0,0),(0,width-count)))
    return raw, (left,right)


def paired_block_bootstrap(runs, repeats, block, seed, alpha):
    """Equal-run estimand, fixed run strata, and vectorized within-run block sampling."""
    n_runs = len(runs)
    if not n_runs:
        return {"p": None, "reason": "no OOF losses"}
    rng = np.random.default_rng(seed)
    distribution = np.zeros(repeats)
    observed = []
    for axis, values, step in runs:
        if len(values) < max(16, 2*block) or not np.isfinite(values).all():
            return {"p": None, "reason": "insufficient contiguous out-of-fold observations"}
        starts = np.flatnonzero(axis[block-1:] - axis[:len(axis)-block+1] == (block-1)*step)
        if not len(starts):
            return {"p": None, "reason": "no uninterrupted blocks"}
        complete, tail = divmod(len(values), block)
        prefix = np.r_[0., np.cumsum(values)]
        blocks = prefix[starts+block] - prefix[starts]
        block_mean = blocks.mean()
        tail_values = prefix[starts+tail] - prefix[starts]
        tail_mean = tail_values.mean()
        # Bound allocations independently of the duration and number of workers.
        for start in range(0, repeats, 512):
            count = min(512, repeats-start)
            choice = rng.integers(len(starts), size=(count, complete + bool(tail)))
            sums = (blocks[choice[:, :complete]] - block_mean).sum(1)
            if tail:
                sums += tail_values[choice[:, -1]] - tail_mean
            distribution[start:start+count] += sums / (len(values)*n_runs)
        observed.append(float(values.mean()))
    estimate = float(np.mean(observed))
    low, high = np.quantile(distribution + estimate, [alpha/2, 1-alpha/2])
    upper = np.quantile(distribution + estimate, 1-alpha)
    p = (1 + np.count_nonzero(distribution >= estimate)) / (repeats+1)
    below = (1 + np.count_nonzero(distribution <= estimate)) / (repeats+1)
    return {"p": float(p), "p_below_margin":float(below), "gain": estimate, "ci": [float(low),float(high)],
            "upper_one_sided": float(upper), "runs": n_runs, "repeats": repeats,
            "block_length": block}
