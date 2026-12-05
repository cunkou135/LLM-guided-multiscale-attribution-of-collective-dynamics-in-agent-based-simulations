import pandas as pd
from collections import defaultdict

def compute_indicator(data, config):
    states = data['agent_states'][['run_id', 'step', 'agent_id', 'infectious']].copy()
    contacts = data['contacts'][['run_id', 'step', 'agent_id', 'partner_id', 'layer']].copy()

    states = states.dropna(subset=['run_id', 'step', 'agent_id']).copy()
    contacts = contacts.dropna(subset=['run_id', 'step', 'agent_id', 'partner_id', 'layer']).copy()
    contacts = contacts[contacts['layer'] == 's'].copy()
    contacts = contacts[['run_id', 'step', 'agent_id', 'partner_id']].copy()

    states['infectious'] = states['infectious'].fillna(False).eq(True)
    states = states.drop_duplicates(subset=['run_id', 'step', 'agent_id']).copy()

    agents_by_rs = defaultdict(dict)
    infectious_by_rs_agent = {}
    for rec in states.itertuples(index=False, name=None):
        rid, stp, aid, inf = rec
        agents_by_rs[(rid, stp)][aid] = True
        infectious_by_rs_agent[(rid, stp, aid)] = inf

    edges_by_rs = defaultdict(dict)
    for rec in contacts.itertuples(index=False, name=None):
        rid, stp, aid, pid = rec
        key = (rid, stp)
        if key not in agents_by_rs:
            continue
        present = agents_by_rs[key]
        if aid not in present:
            continue
        if pid not in present:
            continue
        if aid <= pid:
            edge = (aid, pid)
        else:
            edge = (pid, aid)
        edges_by_rs[key][edge] = True

    out_rows = []
    group_counter = 0
    for key in edges_by_rs.keys():
        rid, stp = key
        edges = edges_by_rs[key]
        if len(edges) == 0:
            continue

        parent = {}
        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        def union(a, b):
            ra = find(a)
            rb = find(b)
            if ra != rb:
                parent[rb] = ra

        for edge in edges.keys():
            a, b = edge
            if a not in parent:
                parent[a] = a
            if b not in parent:
                parent[b] = b
            union(a, b)

        comps = defaultdict(list)
        for node in parent.keys():
            comps[find(node)].append(node)

        comp_list = []
        for root in comps.keys():
            nodes = comps[root]
            nodes.sort()
            comp_list.append((nodes[0], nodes))
        comp_list.sort()

        for item in comp_list:
            comp = item[1]
            total = len(comp)
            if total == 0:
                continue
            infected = 0
            for node in comp:
                if infectious_by_rs_agent.get((rid, stp, node), False):
                    infected += 1
            out_rows.append({'step': stp, 'group_id': group_counter, 'active_infectious_fraction': infected / total})
            group_counter += 1

    columns = ['step', 'group_id', 'active_infectious_fraction']
    if len(out_rows) == 0:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame(out_rows, columns=columns)