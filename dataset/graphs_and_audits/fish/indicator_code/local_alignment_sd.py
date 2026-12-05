from nc_suite.indicators import local_alignment_dispersion
import numpy as np
import pandas as pd
from math import sqrt, cos, sin

def compute_indicator(data, config):
    if config is None:
        k = 8
    else:
        k = config.get('analysis_knn_k', 8)
    try:
        k = int(k)
    except Exception:
        k = 8
    if k < 0:
        k = 0

    df = data['agent_states'][['run_id', 'step', 'agent_id', 'role', 'x', 'y', 'heading']].copy()

    if df.empty:
        return pd.DataFrame({
            'step': pd.Series(dtype='int64'),
            'value': pd.Series(dtype='float64')
        })

    df['step'] = pd.to_numeric(df['step'], errors='coerce')
    df['agent_id'] = pd.to_numeric(df['agent_id'], errors='coerce')
    df['x'] = pd.to_numeric(df['x'], errors='coerce')
    df['y'] = pd.to_numeric(df['y'], errors='coerce')
    df['heading'] = pd.to_numeric(df['heading'], errors='coerce')
    df = df[df['step'].notna()].copy()

    results = []

    for (run_id, step), group in df.groupby(['run_id', 'step'], sort=False):
        fish = group[group['role'] == 'fish'].copy()
        fish = fish[fish['x'].notna() & fish['y'].notna() & fish['heading'].notna()].copy()

        if fish.shape[0] > 0:
            xs = fish['x'].to_numpy(dtype=float)
            ys = fish['y'].to_numpy(dtype=float)
            hs = fish['heading'].to_numpy(dtype=float)
            ids = fish['agent_id'].to_numpy(dtype=float)
            finite_mask = np.isfinite(xs) & np.isfinite(ys) & np.isfinite(hs)
            xs = xs[finite_mask]
            ys = ys[finite_mask]
            hs = hs[finite_mask]
            ids = ids[finite_mask]
        else:
            xs = np.array([], dtype=float)
            ys = np.array([], dtype=float)
            hs = np.array([], dtype=float)
            ids = np.array([], dtype=float)

        value = local_alignment_dispersion(np.column_stack((xs, ys)), hs, ids, k)

        results.append({'step': step, 'value': value})

    if len(results) == 0:
        return pd.DataFrame({
            'step': pd.Series(dtype='int64'),
            'value': pd.Series(dtype='float64')
        })

    out = pd.DataFrame(results, columns=['step', 'value'])
    return out[['step', 'value']]
