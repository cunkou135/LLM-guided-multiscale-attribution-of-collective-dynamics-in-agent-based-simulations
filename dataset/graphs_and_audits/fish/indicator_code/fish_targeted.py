import pandas as pd

def compute_indicator(data, config):
    states = data['agent_states'][['run_id', 'step', 'agent_id', 'role', 'target_id']].copy()

    fish = states.loc[states['role'] == 'fish', ['run_id', 'step', 'agent_id']].copy()
    fish = fish.dropna(subset=['run_id', 'step', 'agent_id'])
    fish = fish.drop_duplicates(subset=['run_id', 'step', 'agent_id'])
    fish['_agent_key'] = fish['agent_id'].astype('float64')

    sharks = states.loc[states['role'] == 'shark', ['run_id', 'step', 'target_id']].copy()
    sharks = sharks.dropna(subset=['run_id', 'step', 'target_id'])
    sharks = sharks.loc[sharks['target_id'] != -1, ['run_id', 'step', 'target_id']]
    sharks['_agent_key'] = sharks['target_id'].astype('float64')

    targets = sharks[['run_id', 'step', '_agent_key']].drop_duplicates()
    targets = targets.assign(_targeted=1.0)

    out = fish.merge(targets, on=['run_id', 'step', '_agent_key'], how='left', sort=False)
    out['value'] = out['_targeted'].fillna(0.0).astype(float)
    out = out.sort_values(['run_id', 'step', 'agent_id']).reset_index(drop=True)
    out = out[['agent_id', 'step', 'value']].copy()
    return out