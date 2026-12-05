import numpy as np
import pandas as pd

def compute_indicator(data, config):
    events = data['events'][['run_id', 'step', 'partner_id', 'layer']].copy()
    layers = ['h', 's', 'w', 'c']

    base = events[['run_id', 'step']].dropna(subset=['run_id', 'step']).drop_duplicates().copy()
    sourced = events.loc[
        events['partner_id'].notna() & events['layer'].isin(layers),
        ['run_id', 'step', 'layer']
    ].dropna(subset=['run_id', 'step']).copy()

    result = base.copy()
    if sourced.shape[0] > 0:
        counts = sourced.groupby(['run_id', 'step', 'layer']).size().reset_index(name='event_count')
        for layer_name in layers:
            layer_counts = counts.loc[
                counts['layer'] == layer_name,
                ['run_id', 'step', 'event_count']
            ].rename(columns={'event_count': layer_name}).copy()
            result = result.merge(layer_counts, on=['run_id', 'step'], how='left')
            result[layer_name] = result[layer_name].fillna(0.0)
    else:
        for layer_name in layers:
            result[layer_name] = 0.0

    total = result[layers].sum(axis=1).astype(float)
    total_values = total.to_numpy(dtype=float)
    positive = total_values > 0.0

    entropy = np.zeros(result.shape[0], dtype=float)
    for layer_name in layers:
        counts_layer = result[layer_name].to_numpy(dtype=float)
        proportions = np.zeros(result.shape[0], dtype=float)
        proportions[positive] = counts_layer[positive] / total_values[positive]
        keep = proportions > 0.0
        entropy[keep] -= proportions[keep] * np.log(proportions[keep])

    values = np.full(result.shape[0], np.nan, dtype=float)
    values[positive] = entropy[positive] / np.log(4.0)
    result['value'] = values

    result = result.sort_values(['run_id', 'step'], kind='mergesort').reset_index(drop=True)
    return result[['step', 'value']].copy()