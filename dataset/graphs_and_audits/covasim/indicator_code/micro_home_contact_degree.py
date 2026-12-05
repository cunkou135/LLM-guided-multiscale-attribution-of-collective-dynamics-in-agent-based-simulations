import pandas as pd

def compute_indicator(data, config):
    agents = data['agent_states'][['run_id', 'step', 'agent_id']].copy()
    contacts = data['contacts'][['run_id', 'step', 'agent_id', 'partner_id', 'layer']].copy()

    agents = agents.dropna(subset=['run_id', 'step', 'agent_id'])
    agents['step'] = agents['step'].astype('int64')
    agents['agent_id'] = agents['agent_id'].astype('int64')
    agents = agents.drop_duplicates(subset=['run_id', 'step', 'agent_id']).copy()

    contacts = contacts[contacts['layer'] == 'h'].copy()
    contacts = contacts.dropna(subset=['run_id', 'step', 'agent_id', 'partner_id']).copy()
    contacts['step'] = contacts['step'].astype('int64')
    contacts['agent_id'] = contacts['agent_id'].astype('int64')
    contacts['partner_id'] = contacts['partner_id'].astype('int64')

    if len(contacts) > 0:
        contacts['_u'] = contacts[['agent_id', 'partner_id']].min(axis=1)
        contacts['_v'] = contacts[['agent_id', 'partner_id']].max(axis=1)
        contacts = contacts[contacts['_u'] != contacts['_v']].copy()
        edges = contacts[['run_id', 'step', '_u', '_v']].drop_duplicates().copy()
    else:
        edges = contacts[['run_id', 'step', 'agent_id', 'partner_id']].copy()
        edges = edges.rename(columns={'agent_id': '_u', 'partner_id': '_v'})
        edges = edges.drop_duplicates().copy()

    agents_u = agents.rename(columns={'agent_id': '_u'})
    edges_u = edges.merge(agents_u, on=['run_id', 'step', '_u'], how='inner')
    agents_v = agents.rename(columns={'agent_id': '_v'})
    valid_edges = edges_u.merge(agents_v, on=['run_id', 'step', '_v'], how='inner')

    if len(valid_edges) > 0:
        inc_u = valid_edges[['run_id', 'step', '_u']].rename(columns={'_u': 'agent_id'})
        inc_v = valid_edges[['run_id', 'step', '_v']].rename(columns={'_v': 'agent_id'})
        incidence = pd.concat([inc_u, inc_v], ignore_index=True)
        degrees = incidence.groupby(['run_id', 'step', 'agent_id']).size().reset_index(name='value')
        result = agents.merge(degrees, on=['run_id', 'step', 'agent_id'], how='left')
        result['value'] = result['value'].fillna(0)
    else:
        result = agents.copy()
        result['value'] = 0

    result['value'] = pd.to_numeric(result['value'], errors='coerce').fillna(0).astype('float64')
    result['home_contact_degree'] = result['value']
    result = result.sort_values(['step', 'agent_id', 'run_id']).reset_index(drop=True)
    output = result[['step', 'agent_id', 'home_contact_degree', 'value']].copy()
    return output