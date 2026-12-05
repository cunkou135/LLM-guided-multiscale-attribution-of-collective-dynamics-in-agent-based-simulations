import numpy as np
import pandas as pd

def compute_indicator(data, config):
    states = data['agent_states'][['run_id', 'step', 'agent_id', 'role', 'x', 'y']].copy()
    states['x'] = pd.to_numeric(states['x'], errors='coerce')
    states['y'] = pd.to_numeric(states['y'], errors='coerce')
    fish = states.loc[states['role'] == 'fish', ['run_id', 'step', 'agent_id', 'x', 'y']].copy()
    sharks = states.loc[states['role'] == 'shark', ['run_id', 'step', 'agent_id', 'x', 'y']].copy()
    sharks = sharks.rename(columns={'agent_id': 'shark_id', 'x': 'shark_x', 'y': 'shark_y'})
    fish = fish.drop_duplicates(['run_id', 'step', 'agent_id'], keep='first')
    pairs = fish.merge(sharks, on=['run_id', 'step'], how='left')
    pairs['dist'] = np.sqrt((pairs['x'] - pairs['shark_x']) ** 2 + (pairs['y'] - pairs['shark_y']) ** 2)
    valid = pairs.dropna(subset=['dist', 'shark_id']).copy()
    if valid.empty:
        nearest = valid[['run_id', 'step', 'agent_id', 'dist']].copy()
    else:
        nearest = valid.sort_values(['run_id', 'step', 'agent_id', 'dist', 'shark_id'], ascending=[True, True, True, True, True], kind='mergesort').drop_duplicates(['run_id', 'step', 'agent_id'], keep='first')[['run_id', 'step', 'agent_id', 'dist']].copy()
    result = fish[['run_id', 'step', 'agent_id']].merge(nearest, on=['run_id', 'step', 'agent_id'], how='left')
    result = result.rename(columns={'dist': 'value'})
    result = result.sort_values(['run_id', 'step', 'agent_id'], kind='mergesort').reset_index(drop=True)
    return result[['agent_id', 'step', 'value']].copy()