import pandas as pd

def compute_indicator(data, config):
    state = data['agent_states'][['run_id', 'step', 'agent_id', 'infectious']].copy()
    contacts = data['contacts'][['run_id', 'step', 'agent_id', 'partner_id', 'layer']].copy()

    state = state[state['run_id'].notna() & state['step'].notna() & state['agent_id'].notna()].copy()
    contacts = contacts[contacts['run_id'].notna() & contacts['step'].notna()].copy()
    contacts = contacts[contacts['layer'].isin(['h', 's', 'w', 'c'])].copy()
    contacts = contacts[contacts['agent_id'].notna() & contacts['partner_id'].notna()].copy()

    active_by_step = {}
    infectious_by_step = {}
    for row in state.itertuples(index=False, name=None):
        run_id = row[0]
        step = row[1]
        agent = row[2]
        inf = row[3]
        key = (run_id, step)
        if key not in active_by_step:
            active_by_step[key] = set()
        active_by_step[key].add(agent)
        if key not in infectious_by_step:
            infectious_by_step[key] = {}
        if pd.notna(inf) and inf:
            infectious_by_step[key][agent] = True
        else:
            if agent not in infectious_by_step[key]:
                infectious_by_step[key][agent] = False

    records = []
    if len(contacts) > 0:
        grouped = contacts.groupby(['run_id', 'step'], sort=False)
        for key, group in grouped:
            run_id = key[0]
            step = key[1]
            active = active_by_step.get((run_id, step), set())
            if len(active) == 0:
                continue
            edges = set()
            for row in group.itertuples(index=False, name=None):
                a = row[2]
                b = row[3]
                if a not in active or b not in active:
                    continue
                if a <= b:
                    edges.add((a, b))
                else:
                    edges.add((b, a))
            if len(edges) == 0:
                continue
            adj = {}
            for a, b in edges:
                if a not in adj:
                    adj[a] = set()
                if b not in adj:
                    adj[b] = set()
                adj[a].add(b)
                adj[b].add(a)
            visited = set()
            inf_map = infectious_by_step.get((run_id, step), {})
            for start in adj:
                if start in visited:
                    continue
                comp = []
                stack = [start]
                visited.add(start)
                while len(stack) > 0:
                    node = stack.pop()
                    comp.append(node)
                    for neighbor in adj[node]:
                        if neighbor not in visited:
                            visited.add(neighbor)
                            stack.append(neighbor)
                size = len(comp)
                infected = 0
                for node in comp:
                    if inf_map.get(node, False):
                        infected += 1
                value = infected / size
                group_id = 'all:' + str(min(comp))
                records.append({'run_id': run_id, 'step': step, 'group_id': group_id, 'value': value})

    if len(records) == 0:
        return pd.DataFrame(columns=['step', 'group_id', 'value'])
    out = pd.DataFrame(records)
    out = out.sort_values(['run_id', 'step', 'group_id']).reset_index(drop=True)
    out = out[['step', 'group_id', 'value']].copy()
    return out
