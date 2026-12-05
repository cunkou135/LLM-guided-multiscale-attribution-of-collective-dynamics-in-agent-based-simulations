import numpy as np
import pandas as pd

def compute_indicator(data, config):
    states = data['model_states'][['run_id', 'step', 'agent_id', 'infectious', 'severe', 'critical']].copy()
    grid = states[['run_id', 'step']].drop_duplicates().copy()
    system = states.loc[states['agent_id'].isna()].copy()
    system = system.drop_duplicates(subset=['run_id', 'step'], keep='first').copy()
    system['infectious_num'] = pd.to_numeric(system['infectious'], errors='coerce').astype('float64')
    system['severe_num'] = pd.to_numeric(system['severe'], errors='coerce').astype('float64')
    system['critical_num'] = pd.to_numeric(system['critical'], errors='coerce').astype('float64')
    system['value'] = np.nan
    valid = system['infectious_num'] > 0
    system.loc[valid, 'value'] = (system.loc[valid, 'severe_num'] + system.loc[valid, 'critical_num']) / system.loc[valid, 'infectious_num']
    values = system[['run_id', 'step', 'value']].copy()
    merged = grid.merge(values, on=['run_id', 'step'], how='left', sort=False)
    result = merged[['step', 'value']].copy()
    result['severe_critical_share'] = result['value']
    return result[['step', 'value', 'severe_critical_share']]
