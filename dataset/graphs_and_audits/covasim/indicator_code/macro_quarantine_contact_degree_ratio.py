import numpy as np
import pandas as pd

def compute_indicator(data, config):
    agent_states = data['agent_states'][['run_id', 'step', 'agent_id', 'quarantined']].copy()
    contacts = data['contacts'][['run_id', 'step', 'agent_id', 'partner_id', 'layer']].copy()

    time_keys = agent_states[['run_id', 'step']].drop_duplicates().sort_values(['run_id', 'step']).reset_index(drop=True)

    agents = agent_states[agent_states['agent_id'].notna()].copy()
    agents['quarantined'] = agents['quarantined'].fillna(False).astype(bool)
    agents = agents.groupby(['run_id', 'step', 'agent_id'], as_index=False)['quarantined'].max()
    agents['quarantined'] = agents['quarantined'].astype(bool)

    edges = contacts[contacts['layer'].isin(['h', 's', 'w', 'c'])].copy()
    edges = edges[edges['agent_id'].notna() & edges['partner_id'].notna()].copy()
    edges = edges[edges['agent_id'] != edges['partner_id']].copy()

    edges['lo'] = edges['agent_id'].where(edges['agent_id'] <= edges['partner_id'], edges['partner_id'])
    edges['hi'] = edges['partner_id'].where(edges['agent_id'] <= edges['partner_id'], edges['agent_id'])
    edges = edges.drop_duplicates(subset=['run_id', 'step', 'layer', 'lo', 'hi'])

    active_keys = agents[['run_id', 'step', 'agent_id']].drop_duplicates()
    edges = edges.merge(active_keys.rename(columns={'agent_id': 'lo'}), on=['run_id', 'step', 'lo'], how='inner')
    edges = edges.merge(active_keys.rename(columns={'agent_id': 'hi'}), on=['run_id', 'step', 'hi'], how='inner')

    left_counts = edges.groupby(['run_id', 'step', 'lo', 'layer']).size().reset_index(name='degree_layer')
    left_counts = left_counts.rename(columns={'lo': 'agent_id'})
    right_counts = edges.groupby(['run_id', 'step', 'hi', 'layer']).size().reset_index(name='degree_layer')
    right_counts = right_counts.rename(columns={'hi': 'agent_id'})

    layer_degrees = pd.concat([left_counts, right_counts], ignore_index=True)
    degree = layer_degrees.groupby(['run_id', 'step', 'agent_id'], as_index=False)['degree_layer'].sum()
    degree = degree.rename(columns={'degree_layer': 'degree'})

    agents_degree = agents.merge(degree, on=['run_id', 'step', 'agent_id'], how='left')
    agents_degree['degree'] = agents_degree['degree'].fillna(0.0)

    q_stats = agents_degree[agents_degree['quarantined']].groupby(['run_id', 'step'], as_index=False)['degree'].mean()
    q_stats = q_stats.rename(columns={'degree': 'mean_q'})
    u_stats = agents_degree[~agents_degree['quarantined']].groupby(['run_id', 'step'], as_index=False)['degree'].mean()
    u_stats = u_stats.rename(columns={'degree': 'mean_u'})

    stats = time_keys.merge(q_stats, on=['run_id', 'step'], how='left')
    stats = stats.merge(u_stats, on=['run_id', 'step'], how='left')

    stats['value'] = (stats['mean_q'] / stats['mean_u']).where(
        (stats['mean_u'] > 0) & stats['mean_q'].notna() & stats['mean_u'].notna(),
        np.nan,
    )

    stats = stats.sort_values(['run_id', 'step']).reset_index(drop=True)
    out = stats[['step', 'value']].copy()
    out = out.rename(columns={'value': 'quarantined_to_unquarantined_contact_ratio'})
    return out