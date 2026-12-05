import pandas as pd
from collections import defaultdict, deque

def compute_indicator(data, config):
    states = data['agent_states'][['run_id', 'step', 'agent_id']].copy()
    contacts = data['contacts'][['run_id', 'step', 'agent_id', 'partner_id', 'layer']].copy()

    states = states.dropna(subset=['run_id', 'step', 'agent_id'])
    contacts = contacts[contacts['layer'] == 'h'].copy()
    contacts = contacts.dropna(subset=['run_id', 'step', 'agent_id', 'partner_id'])

    participants = defaultdict(set)
    for row in states.itertuples(index=False, name=None):
        participants[(row[0], row[1])].add(row[2])

    edges_by_step = defaultdict(set)
    for row in contacts.itertuples(index=False, name=None):
        key = (row[0], row[1])
        if key not in participants:
            continue
        a = row[2]
        b = row[3]
        if (a not in participants[key]) or (b not in participants[key]):
            continue
        if a <= b:
            edge = (a, b)
        else:
            edge = (b, a)
        edges_by_step[key].add(edge)

    rows = []
    for key in edges_by_step:
        edge_set = edges_by_step[key]
        if len(edge_set) == 0:
            continue
        adjacency = defaultdict(set)
        for edge in edge_set:
            a = edge[0]
            b = edge[1]
            adjacency[a].add(b)
            adjacency[b].add(a)
        visited = set()
        for start in adjacency:
            if start in visited:
                continue
            queue = deque([start])
            visited.add(start)
            component = set()
            while len(queue) > 0:
                node = queue.popleft()
                component.add(node)
                for neighbor in adjacency[node]:
                    if neighbor not in visited:
                        visited.add(neighbor)
                        queue.append(neighbor)
            smallest = min(component)
            group_id = 'h:' + pd.Series([smallest]).astype('int64').astype('str').iloc[0]
            rows.append({'run_id': key[0], 'step': key[1], 'group_id': group_id, 'household_size': len(component)})

    if len(rows) == 0:
        return pd.DataFrame(columns=['step', 'group_id', 'household_size'])

    result = pd.DataFrame(rows)
    result['step'] = result['step'].astype('int64')
    result['household_size'] = result['household_size'].astype('int64')
    result = result.sort_values(['run_id', 'step', 'group_id']).reset_index(drop=True)
    result = result[['step', 'group_id', 'household_size']]
    return result
