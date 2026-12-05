import pandas as pd
from collections import defaultdict

def compute_indicator(data, config):
    agent_states = data['agent_states'][['run_id', 'step', 'agent_id', 'infectious']].copy()
    contacts = data['contacts'][['run_id', 'step', 'agent_id', 'partner_id', 'layer']].copy()

    agent_states = agent_states.dropna(subset=['run_id', 'step', 'agent_id']).copy()
    contacts = contacts.dropna(subset=['run_id', 'step', 'agent_id', 'partner_id', 'layer']).copy()
    agent_states['infectious'] = agent_states['infectious'].fillna(False).astype(bool)
    contacts = contacts[contacts['layer'].eq('w')].copy()
    contacts = contacts[contacts['agent_id'].ne(contacts['partner_id'])].copy()

    if not contacts.empty:
        contacts['u'] = contacts[['agent_id', 'partner_id']].min(axis=1)
        contacts['v'] = contacts[['agent_id', 'partner_id']].max(axis=1)
    else:
        contacts['u'] = contacts['agent_id']
        contacts['v'] = contacts['partner_id']
    edges = contacts[['run_id', 'step', 'u', 'v']].drop_duplicates().copy()

    agent_keys = agent_states[['run_id', 'step', 'agent_id']].drop_duplicates().copy()
    edges = edges.merge(
        agent_keys.rename(columns={'agent_id': 'u'}),
        on=['run_id', 'step', 'u'],
        how='inner'
    )
    edges = edges.merge(
        agent_keys.rename(columns={'agent_id': 'v'}),
        on=['run_id', 'step', 'v'],
        how='inner'
    )
    edges = edges[['run_id', 'step', 'u', 'v']].drop_duplicates().copy()

    agent_inf = agent_states[['run_id', 'step', 'agent_id', 'infectious']].drop_duplicates(
        subset=['run_id', 'step', 'agent_id'], keep='first'
    ).copy()

    rows = []
    group_counter = 0
    if not edges.empty:
        run_steps = edges[['run_id', 'step']].drop_duplicates().sort_values(['run_id', 'step']).copy()
        for run_id, step in run_steps[['run_id', 'step']].itertuples(index=False, name=None):
            edge_subset = edges[(edges['run_id'] == run_id) & (edges['step'] == step)]
            inf_rows = agent_inf[(agent_inf['run_id'] == run_id) & (agent_inf['step'] == step)]
            inf_map = {}
            for a_id, a_inf in inf_rows[['agent_id', 'infectious']].itertuples(index=False, name=None):
                inf_map[a_id] = bool(a_inf)

            adjacency = defaultdict(set)
            for u, v in edge_subset[['u', 'v']].itertuples(index=False, name=None):
                adjacency[u].add(v)
                adjacency[v].add(u)

            visited = set()
            for start in sorted(adjacency.keys()):
                if start in visited:
                    continue
                stack = [start]
                visited.add(start)
                component = []
                while stack:
                    node = stack.pop()
                    component.append(node)
                    for neighbor in adjacency[node]:
                        if neighbor not in visited:
                            visited.add(neighbor)
                            stack.append(neighbor)
                if len(component) == 0:
                    continue
                infected_count = 0
                for node in component:
                    if inf_map.get(node, False):
                        infected_count += 1
                value = float(infected_count) / float(len(component))
                rows.append((step, group_counter, value))
                group_counter += 1

    if len(rows) == 0:
        return pd.DataFrame(columns=['step', 'group_id', 'active_infectious_fraction'])
    out = pd.DataFrame(rows, columns=['step', 'group_id', 'active_infectious_fraction'])
    return out[['step', 'group_id', 'active_infectious_fraction']].copy()