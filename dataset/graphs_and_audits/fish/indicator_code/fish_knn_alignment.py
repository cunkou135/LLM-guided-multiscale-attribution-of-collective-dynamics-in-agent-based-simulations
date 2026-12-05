from nc_suite.indicators import knn_indices
import math
import numpy as np
import pandas as pd


def compute_indicator(data, config):
    df = data['agent_states'][['run_id', 'step', 'agent_id', 'role', 'x', 'y', 'heading']].copy()
    empty = pd.DataFrame({'step': pd.Series(dtype='int64'), 'agent_id': pd.Series(dtype='int64'), 'value': pd.Series(dtype='float64')})
    if df.empty:
        return empty
    fish = df[df['role'].eq('fish')].copy()
    if fish.empty:
        return empty
    for col in ['step', 'agent_id', 'x', 'y', 'heading']:
        fish[col] = pd.to_numeric(fish[col], errors='coerce')
    k = int(config.get('analysis_knn_k', 8))
    if k < 0:
        k = 0
    fish = fish.sort_values(['run_id', 'step', 'agent_id'], kind='mergesort')
    records = []
    for (run_id, step), group in fish.groupby(['run_id', 'step'], sort=False, dropna=False):
        coords = group[['x', 'y']].to_numpy(dtype=float)
        headings = group['heading'].to_numpy(dtype=float)
        valid = np.isfinite(coords).all(axis=1) & np.isfinite(headings)
        if group['agent_id'].nunique(dropna=False) != len(group):
            raise ValueError('Nonunique fish identifiers in a frame')
        indices, distances = knn_indices(coords[valid], k)
        values = np.full(len(group), np.nan)
        if indices.shape[1]:
            neighbors = headings[valid][indices]
            values[valid] = np.hypot(np.cos(neighbors).mean(axis=1), np.sin(neighbors).mean(axis=1))
        records.append(pd.DataFrame({'step':step, 'agent_id':group['agent_id'], 'value':values}))
    out = pd.concat(records, ignore_index=True)
    out['step'] = pd.to_numeric(out['step'], errors='coerce')
    out['agent_id'] = pd.to_numeric(out['agent_id'], errors='coerce')
    out['value'] = pd.to_numeric(out['value'], errors='coerce')
    out = out.sort_values(['step', 'agent_id'], kind='mergesort').reset_index(drop=True)
    return out[['step', 'agent_id', 'value']]