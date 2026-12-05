import pandas as pd

def compute_indicator(data, config):
    agents = data['agent_states'][['run_id', 'step', 'agent_id']].copy()
    contacts = data['contacts'][['run_id', 'step', 'agent_id', 'partner_id', 'layer']].copy()

    agents = agents[agents['agent_id'].notna()].copy()
    agents = agents.drop_duplicates(subset=['run_id', 'step', 'agent_id']).reset_index(drop=True)

    result = agents.copy()
    result['community_contact_degree'] = 0.0

    edges = contacts[contacts['layer'] == 'c'].copy()
    edges = edges[edges['agent_id'].notna() & edges['partner_id'].notna()].copy()

    if not edges.empty and not agents.empty:
        edges = edges.merge(agents, on=['run_id', 'step', 'agent_id'], how='inner')
        agents_partner = agents.rename(columns={'agent_id': 'partner_id'})
        edges = edges.merge(agents_partner, on=['run_id', 'step', 'partner_id'], how='inner')
        if not edges.empty:
            left = edges['agent_id']
            right = edges['partner_id']
            edges = edges.assign(
                pair_a=left.where(left <= right, right),
                pair_b=left.where(left > right, right)
            )
            edges = edges[edges['pair_a'] != edges['pair_b']].copy()
            edges = edges.drop_duplicates(subset=['run_id', 'step', 'pair_a', 'pair_b'])

            if not edges.empty:
                neighbors_a = edges[['run_id', 'step', 'pair_a', 'pair_b']].rename(
                    columns={'pair_a': 'agent_id', 'pair_b': 'neighbor_id'}
                )
                neighbors_b = edges[['run_id', 'step', 'pair_b', 'pair_a']].rename(
                    columns={'pair_b': 'agent_id', 'pair_a': 'neighbor_id'}
                )
                neighbors = pd.concat([neighbors_a, neighbors_b], ignore_index=True)
                neighbors = neighbors.drop_duplicates(
                    subset=['run_id', 'step', 'agent_id', 'neighbor_id']
                )
                counts = neighbors.groupby(
                    ['run_id', 'step', 'agent_id'], dropna=False
                ).size().reset_index(name='degree_count')
                result = result.merge(counts, on=['run_id', 'step', 'agent_id'], how='left')
                result['community_contact_degree'] = result['degree_count'].fillna(0.0)
                result = result.drop(columns=['degree_count'])

    result = result.sort_values(['run_id', 'step', 'agent_id']).reset_index(drop=True)
    return result[['step', 'agent_id', 'community_contact_degree']].copy()