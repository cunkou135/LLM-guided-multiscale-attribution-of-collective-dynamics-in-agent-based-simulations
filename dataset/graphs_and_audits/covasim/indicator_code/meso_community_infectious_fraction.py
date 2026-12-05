import pandas as pd
from collections import defaultdict, deque


def compute_indicator(data, config):
    states = data['agent_states'][['run_id', 'step', 'agent_id', 'infectious']].copy()
    contacts = data['contacts'][['run_id', 'step', 'agent_id', 'partner_id', 'layer']].copy()

    states = states.dropna(subset=['run_id', 'step', 'agent_id']).copy()
    states['infectious'] = states['infectious'].fillna(False).astype(bool)
    states['agent_id'] = states['agent_id'].astype('int64')
    states['step'] = states['step'].astype('int64')
    states = states.drop_duplicates(subset=['run_id', 'step', 'agent_id'], keep='first').copy()

    contacts = contacts[contacts['layer'].eq('c')].copy()
    contacts = contacts.dropna(subset=['run_id', 'step', 'agent_id', 'partner_id']).copy()
    contacts['agent_id'] = contacts['agent_id'].astype('int64')
    contacts['partner_id'] = contacts['partner_id'].astype('int64')
    contacts['step'] = contacts['step'].astype('int64')

    state_lookup = {}
    for (rid, stp), g in states.groupby(['run_id', 'step'], sort=False):
        state_lookup[(rid, stp)] = dict(zip(g['agent_id'].to_list(), g['infectious'].to_list()))

    edges_by_key = {}
    for (rid, stp), g in contacts.groupby(['run_id', 'step'], sort=False):
        key = (rid, stp)
        agent_inf = state_lookup.get(key)
        if agent_inf is None:
            continue
        edge_dict = {}
        for a, b in zip(g['agent_id'].to_list(), g['partner_id'].to_list()):
            if (a in agent_inf) and (b in agent_inf):
                if a <= b:
                    edge_dict[(a, b)] = True
                else:
                    edge_dict[(b, a)] = True
        if edge_dict:
            edges_by_key[key] = edge_dict

    rows = []
    for (rid, stp), edge_dict in edges_by_key.items():
        adjacency = defaultdict(dict)
        vertices = {}
        for a, b in edge_dict.keys():
            vertices[a] = True
            vertices[b] = True
            adjacency[a][b] = True
            adjacency[b][a] = True

        agent_inf = state_lookup[(rid, stp)]
        visited = {}
        component_index = 0
        for start in vertices.keys():
            if start in visited:
                continue
            queue = deque()
            queue.append(start)
            visited[start] = True
            component = []
            while queue:
                x = queue.popleft()
                component.append(x)
                for y in adjacency[x].keys():
                    if y not in visited:
                        visited[y] = True
                        queue.append(y)
            component_index += 1
            numerator = 0
            for agent in component:
                if bool(agent_inf[agent]):
                    numerator += 1
            denominator = len(component)
            if denominator > 0:
                fraction = float(numerator) / float(denominator)
                group_id = str(rid) + '|' + str(stp) + '|' + str(component_index)
                rows.append((stp, group_id, fraction))

    out = pd.DataFrame(rows, columns=['step', 'group_id', 'active_infectious_fraction'])
    if out.empty:
        return out
    out = out.sort_values(['step', 'group_id']).reset_index(drop=True)
    return out