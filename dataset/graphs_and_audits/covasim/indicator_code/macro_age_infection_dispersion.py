import numpy as np
import pandas as pd
import math


def compute_indicator(data, config):
    df = data['agent_states'][['run_id', 'step', 'agent_id', 'age', 'exposed', 'infectious', 'symptomatic', 'severe', 'critical', 'recovered', 'dead']].copy()

    edges = config.get('age_band_edges', [0, 18, 65])
    if edges is None:
        edges = [0, 18, 65]
    edges = [float(e) for e in edges]
    n_edges = len(edges)

    if df.empty:
        return pd.DataFrame({'step': pd.Series(dtype='int64'), 'value': pd.Series(dtype='float64')})

    all_groups = df[['run_id', 'step']].drop_duplicates().copy()

    valid = df['agent_id'].notna() & df['age'].notna()
    v = df.loc[valid, ['run_id', 'step', 'age', 'exposed', 'infectious', 'symptomatic', 'severe', 'critical', 'recovered', 'dead']].copy()

    if not v.empty:
        ever = (
            v['exposed'].fillna(False).astype(bool) |
            v['infectious'].fillna(False).astype(bool) |
            v['symptomatic'].fillna(False).astype(bool) |
            v['severe'].fillna(False).astype(bool) |
            v['critical'].fillna(False).astype(bool) |
            v['recovered'].fillna(False).astype(bool) |
            v['dead'].fillna(False).astype(bool)
        )
        v['ever_infected'] = ever.astype(int)
    else:
        v['ever_infected'] = pd.Series(dtype='int64')

    def _band(age_value):
        if n_edges == 0:
            return -1
        if age_value < edges[0]:
            return -1
        if n_edges == 1:
            return 0
        for j in range(n_edges - 1):
            if edges[j] <= age_value < edges[j + 1]:
                return j
        if age_value >= edges[-1]:
            return n_edges - 1
        return -1

    if not v.empty:
        v['age_band'] = [_band(a) for a in v['age'].to_numpy()]
        v = v[v['age_band'] >= 0].copy()

    value_map = {}
    if not v.empty:
        for group_key, g in v.groupby(['run_id', 'step'], sort=False):
            band_counts = {}
            band_infected = {}
            for band_value, infected_value in g[['age_band', 'ever_infected']].itertuples(index=False, name=None):
                band_counts[band_value] = band_counts.get(band_value, 0) + 1
                band_infected[band_value] = band_infected.get(band_value, 0) + int(infected_value)
            rates = []
            for band_value, count_value in band_counts.items():
                if count_value > 0:
                    rates.append(float(band_infected[band_value]) / float(count_value))
            b_count = len(rates)
            if b_count >= 2:
                mean_r = sum(rates) / float(b_count)
                if mean_r != 0.0:
                    variance = sum((r - mean_r) ** 2 for r in rates) / float(b_count)
                    value_map[group_key] = math.sqrt(variance) / mean_r
                else:
                    value_map[group_key] = np.nan
            else:
                value_map[group_key] = np.nan

    steps = []
    values = []
    for run_id_value, step_value in all_groups[['run_id', 'step']].itertuples(index=False, name=None):
        steps.append(step_value)
        values.append(value_map.get((run_id_value, step_value), np.nan))

    result = pd.DataFrame({'step': steps, 'value': values})
    return result