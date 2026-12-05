import pandas as pd
from math import sqrt

def compute_indicator(data, config):
    states = data['agent_states'][['run_id', 'step', 'agent_id', 'infectious']].copy()
    contacts = data['contacts'][['run_id', 'step', 'agent_id', 'partner_id', 'layer']].copy()

    state_keys = states[['run_id', 'step']].drop_duplicates().sort_values(['run_id', 'step']).reset_index(drop=True)

    state_groups = {}
    for rec in states.itertuples(index=False):
        key = (rec[0], rec[1])
        if key not in state_groups:
            state_groups[key] = [set(), {}]
        aid = rec[2]
        if pd.notna(aid):
            state_groups[key][0].add(aid)
            inf = rec[3]
            is_inf = False
            if pd.notna(inf):
                is_inf = bool(inf)
            if aid in state_groups[key][1]:
                state_groups[key][1][aid] = state_groups[key][1][aid] or is_inf
            else:
                state_groups[key][1][aid] = is_inf

    edges_by_key = {}
    for rec in contacts.itertuples(index=False):
        if rec[4] != 'c':
            continue
        u = rec[2]
        v = rec[3]
        if pd.isna(u) or pd.isna(v):
            continue
        key = (rec[0], rec[1])
        if key not in edges_by_key:
            edges_by_key[key] = set()
        if u <= v:
            edges_by_key[key].add((u, v))
        else:
            edges_by_key[key].add((v, u))

    result_rows = []
    for rec in state_keys.itertuples(index=False):
        key = (rec[0], rec[1])
        if key in state_groups:
            agent_set = state_groups[key][0]
            infection_map = state_groups[key][1]
        else:
            agent_set = set()
            infection_map = {}

        if key in edges_by_key:
            all_edges = edges_by_key[key]
        else:
            all_edges = set()

        edge_set = set()
        for edge in all_edges:
            u = edge[0]
            v = edge[1]
            if u in agent_set and v in agent_set:
                edge_set.add(edge)

        if len(edge_set) == 0:
            result_rows.append((rec[1], float('nan')))
            continue

        adjacency = {}
        for edge in edge_set:
            u = edge[0]
            v = edge[1]
            if u not in adjacency:
                adjacency[u] = []
            if v not in adjacency:
                adjacency[v] = []
            if u != v:
                adjacency[u].append(v)
                adjacency[v].append(u)

        component_prevalences = []
        visited = set()
        for start in adjacency.keys():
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
            component_size = len(component)
            infected_count = 0
            for node in component:
                if node in infection_map and infection_map[node]:
                    infected_count += 1
            component_prevalences.append(infected_count / component_size)

        component_count = len(component_prevalences)
        if component_count < 2:
            value = float('nan')
        else:
            total = 0.0
            for prevalence in component_prevalences:
                total += prevalence
            mean_prevalence = total / component_count
            if mean_prevalence == 0.0:
                value = float('nan')
            else:
                squared_total = 0.0
                for prevalence in component_prevalences:
                    diff = prevalence - mean_prevalence
                    squared_total += diff * diff
                sd = sqrt(squared_total / component_count)
                value = sd / mean_prevalence
        result_rows.append((rec[1], value))

    if len(result_rows) == 0:
        return pd.DataFrame({'step': pd.Series([], dtype='int64'), 'value': pd.Series([], dtype='float64')})

    result = pd.DataFrame(result_rows, columns=['step', 'value'])
    return result[['step', 'value']]