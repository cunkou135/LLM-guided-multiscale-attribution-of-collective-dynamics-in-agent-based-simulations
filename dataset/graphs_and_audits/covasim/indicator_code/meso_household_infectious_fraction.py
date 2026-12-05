import pandas as pd

def compute_indicator(data, config):
    states = data['agent_states'][['run_id', 'step', 'agent_id', 'infectious']].copy()
    contacts = data['contacts'][['run_id', 'step', 'agent_id', 'partner_id', 'layer']].copy()

    states = states.dropna(subset=['run_id', 'step', 'agent_id'])
    states['agent_id'] = states['agent_id'].astype('int64')
    states['infectious'] = states['infectious'].fillna(False).astype('bool')
    states = states.drop_duplicates(subset=['run_id', 'step', 'agent_id'])

    contacts = contacts[contacts['layer'].eq('h').fillna(False)].copy()
    contacts = contacts.dropna(subset=['run_id', 'agent_id', 'partner_id'])
    contacts['agent_id'] = contacts['agent_id'].astype('int64')
    contacts['partner_id'] = contacts['partner_id'].astype('int64')
    contacts = contacts.drop_duplicates(subset=['run_id', 'agent_id', 'partner_id'])

    out_rows = []
    if states.empty:
        return pd.DataFrame(columns=['step', 'group_id', 'active_infectious_fraction'])

    for (run_id, step), state_group in states.groupby(['run_id', 'step'], sort=False):
        infectious_by_agent = {}
        adjacency = {}
        for row in state_group.itertuples(index=False, name=None):
            agent = row[2]
            infectious_by_agent[agent] = row[3]
            adjacency[agent] = []

        run_contacts = contacts[contacts['run_id'].eq(run_id)]
        for row in run_contacts.itertuples(index=False, name=None):
            a = row[2]
            b = row[3]
            if a in adjacency and b in adjacency and a != b:
                adjacency[a].append(b)
                adjacency[b].append(a)

        seen = {}
        for start in adjacency.keys():
            if start in seen:
                continue
            stack = [start]
            seen[start] = True
            component = []
            component_size = 0
            while stack:
                node = stack.pop()
                component.append(node)
                component_size = component_size + 1
                for neighbor in adjacency[node]:
                    if neighbor not in seen:
                        seen[neighbor] = True
                        stack.append(neighbor)
            if component_size > 0:
                infectious_count = 0
                for node in component:
                    if infectious_by_agent[node]:
                        infectious_count = infectious_count + 1
                value = infectious_count / component_size
                component_min = component[0]
                for node in component:
                    if node < component_min:
                        component_min = node
                group_id = f'{run_id}|{component_min}'
                out_rows.append({'step': step, 'group_id': group_id, 'active_infectious_fraction': value})

    return pd.DataFrame(out_rows, columns=['step', 'group_id', 'active_infectious_fraction'])