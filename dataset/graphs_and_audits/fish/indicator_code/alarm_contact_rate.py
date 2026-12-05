import numpy as np
import pandas as pd

def compute_indicator(data, config):
    states = data['agent_states'][['run_id', 'step', 'role']].copy()
    contacts = data['contacts'][['run_id', 'step', 'event_type']].copy()

    all_steps = states[['run_id', 'step']].copy().drop_duplicates()

    fish_rows = states.loc[states['role'] == 'fish', ['run_id', 'step']].copy()
    fish_counts = fish_rows.groupby(['run_id', 'step']).size().reset_index(name='N')

    alarm_rows = contacts.loc[contacts['event_type'] == 'alarm_contact', ['run_id', 'step']].copy()
    alarm_counts = alarm_rows.groupby(['run_id', 'step']).size().reset_index(name='C')

    result = all_steps.merge(fish_counts, on=['run_id', 'step'], how='left')
    result = result.merge(alarm_counts, on=['run_id', 'step'], how='left')
    result['N'] = result['N'].fillna(0).astype('int64')
    result['C'] = result['C'].fillna(0).astype('int64')

    result['value'] = np.nan
    valid = result['N'] > 0
    result.loc[valid, 'value'] = (
        result.loc[valid, 'C'].astype(np.float64)
        / result.loc[valid, 'N'].astype(np.float64)
    )

    result = result.sort_values(['run_id', 'step']).reset_index(drop=True)
    return result[['step', 'value']].copy()
