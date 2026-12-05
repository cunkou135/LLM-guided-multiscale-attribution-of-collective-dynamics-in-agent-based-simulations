import pandas as pd

def compute_indicator(data, config):
    states = data['agent_states'][['run_id', 'step', 'agent_id']].copy()
    states = states.loc[states['run_id'].notna() & states['step'].notna() & states['agent_id'].notna()].copy()
    states = states[['run_id', 'step', 'agent_id']].drop_duplicates().copy()

    events = data['events'][['run_id', 'step', 'agent_id', 'partner_id']].copy()
    events = events.loc[events['run_id'].notna() & events['step'].notna() & events['agent_id'].notna() & events['partner_id'].notna()].copy()
    events = events[['run_id', 'step', 'agent_id']].drop_duplicates().copy()
    events['value'] = 1.0

    result = states.merge(events, on=['run_id', 'step', 'agent_id'], how='left')
    result['value'] = result['value'].fillna(0.0).astype(float)
    result = result[['agent_id', 'step', 'value']].copy()
    return result