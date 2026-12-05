import numpy as np
import pandas as pd

def compute_indicator(data, config):
    states = data['agent_states'][['run_id', 'step', 'agent_id', 'diagnosed', 'date_infectious', 'date_diagnosed']].copy()
    states['step'] = pd.to_numeric(states['step'], errors='coerce')
    states['agent_id'] = pd.to_numeric(states['agent_id'], errors='coerce')
    states['date_infectious'] = pd.to_numeric(states['date_infectious'], errors='coerce')
    states['date_diagnosed'] = pd.to_numeric(states['date_diagnosed'], errors='coerce')
    states['diagnosed'] = states['diagnosed'].fillna(False).astype(bool)
    base = states[['run_id', 'step']].drop_duplicates().copy()
    eligible = states[states['agent_id'].notna() & states['diagnosed'] & states['date_infectious'].notna() & states['date_diagnosed'].notna() & (states['date_diagnosed'] >= states['date_infectious'])].copy()
    eligible = eligible.drop_duplicates(subset=['run_id', 'step', 'agent_id'])
    eligible['delay'] = eligible['date_diagnosed'] - eligible['date_infectious']
    if eligible.shape[0] > 0:
        grouped = eligible.groupby(['run_id', 'step'], as_index=False)['delay'].median()
        grouped = grouped.rename(columns={'delay': 'median_detection_delay_days'})
        result = base.merge(grouped, on=['run_id', 'step'], how='left')
    else:
        result = base.copy()
        result['median_detection_delay_days'] = np.nan
    result = result.sort_values(['step', 'run_id']).reset_index(drop=True)
    result = result[['step', 'median_detection_delay_days']]
    return result