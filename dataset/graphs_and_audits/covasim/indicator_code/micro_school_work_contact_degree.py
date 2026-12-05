import pandas as pd

def compute_indicator(data, config):
    agents = data['agent_states'][['run_id', 'step', 'agent_id']].copy()
    contacts = data['contacts'][['run_id', 'step', 'agent_id', 'partner_id', 'layer']].copy()

    agents = agents[agents['run_id'].notna() & agents['step'].notna() & agents['agent_id'].notna()].copy()
    agents = agents.drop_duplicates(subset=['run_id', 'step', 'agent_id']).copy()

    contacts = contacts[contacts['run_id'].notna() & contacts['step'].notna()].copy()
    contacts = contacts[contacts['agent_id'].notna() & contacts['partner_id'].notna()].copy()
    contacts = contacts[contacts['layer'].isin(['s', 'w'])].copy()
    contacts = contacts[contacts['agent_id'] != contacts['partner_id']].copy()

    if agents.empty or contacts.empty:
        out = agents.sort_values(['run_id', 'step', 'agent_id']).reset_index(drop=True)
        out = out[['step', 'agent_id']].copy()
        out['value'] = 0.0
        return out

    contacts['u'] = contacts['agent_id'].where(
        contacts['agent_id'] <= contacts['partner_id'],
        contacts['partner_id']
    )
    contacts['v'] = contacts['partner_id'].where(
        contacts['agent_id'] <= contacts['partner_id'],
        contacts['agent_id']
    )
    pairs = contacts[['run_id', 'step', 'u', 'v']].drop_duplicates().copy()

    agent_keys = agents[['run_id', 'step', 'agent_id']].copy()
    pairs = pairs.merge(
        agent_keys.rename(columns={'agent_id': 'u'}),
        on=['run_id', 'step', 'u'],
        how='inner'
    ).copy()
    pairs = pairs.merge(
        agent_keys.rename(columns={'agent_id': 'v'}),
        on=['run_id', 'step', 'v'],
        how='inner'
    ).copy()

    if pairs.empty:
        out = agents.sort_values(['run_id', 'step', 'agent_id']).reset_index(drop=True)
        out = out[['step', 'agent_id']].copy()
        out['value'] = 0.0
        return out

    left = pairs[['run_id', 'step', 'u', 'v']].rename(
        columns={'u': 'agent_id', 'v': 'partner_id'}
    ).copy()
    right = pairs[['run_id', 'step', 'v', 'u']].rename(
        columns={'v': 'agent_id', 'u': 'partner_id'}
    ).copy()
    adjacency = pd.concat([left, right], ignore_index=True)
    adjacency = adjacency.drop_duplicates(
        subset=['run_id', 'step', 'agent_id', 'partner_id']
    ).copy()

    degree = adjacency.groupby(['run_id', 'step', 'agent_id']).size().reset_index(name='value')
    out = agents.merge(degree, on=['run_id', 'step', 'agent_id'], how='left')
    out['value'] = out['value'].fillna(0).astype('float64')
    out = out.sort_values(['run_id', 'step', 'agent_id']).reset_index(drop=True)
    out = out[['step', 'agent_id', 'value']].copy()
    return out