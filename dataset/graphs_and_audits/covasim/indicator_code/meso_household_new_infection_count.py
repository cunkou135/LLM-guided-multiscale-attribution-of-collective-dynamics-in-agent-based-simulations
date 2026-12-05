import pandas as pd

def compute_indicator(data, config):
    agent_states = data['agent_states'][['run_id', 'step', 'agent_id']].copy()
    contacts = data['contacts'][['run_id', 'step', 'agent_id', 'partner_id', 'layer']].copy()
    events = data['events'][['run_id', 'step', 'agent_id', 'partner_id', 'layer']].copy()

    agent_states = agent_states.dropna(subset=['run_id', 'step', 'agent_id'])
    contacts = contacts.dropna(subset=['run_id', 'step', 'agent_id', 'partner_id'])
    events = events.dropna(subset=['run_id', 'step', 'agent_id', 'partner_id'])

    contacts_h = contacts[contacts['layer'].eq('h')].copy()
    events_h = events[events['layer'].eq('h')].copy()

    nodes_by_key = {}
    for row in agent_states[['run_id', 'step', 'agent_id']].itertuples(index=False):
        key = (row[0], row[1])
        if key not in nodes_by_key:
            nodes_by_key[key] = set()
        nodes_by_key[key].add(row[2])

    for row in contacts_h[['run_id', 'step', 'agent_id', 'partner_id']].itertuples(index=False):
        key = (row[0], row[1])
        if key not in nodes_by_key:
            nodes_by_key[key] = set()
        nodes_by_key[key].add(row[2])
        nodes_by_key[key].add(row[3])

    edges_by_key = {}
    for row in contacts_h[['run_id', 'step', 'agent_id', 'partner_id']].itertuples(index=False):
        key = (row[0], row[1])
        if key not in edges_by_key:
            edges_by_key[key] = []
        edges_by_key[key].append((row[2], row[3]))

    events_by_key = {}
    for row in events_h[['run_id', 'step', 'agent_id', 'partner_id']].itertuples(index=False):
        key = (row[0], row[1])
        if key not in events_by_key:
            events_by_key[key] = []
        events_by_key[key].append((row[2], row[3]))

    def find(parent, x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(parent, rank, a, b):
        ra = find(parent, a)
        rb = find(parent, b)
        if ra == rb:
            return
        if rank[ra] < rank[rb]:
            ra, rb = rb, ra
        parent[rb] = ra
        if rank[ra] == rank[rb]:
            rank[ra] += 1

    signature_to_gid = {}
    next_gid = 0
    rows = []
    keys = list(nodes_by_key.keys())
    keys.sort(key=lambda k: (str(k[0]), k[1]))

    for key in keys:
        run_id, step = key
        nodes = nodes_by_key.get(key)
        if nodes is None or len(nodes) == 0:
            continue

        parent = {}
        rank = {}
        for node in nodes:
            parent[node] = node
            rank[node] = 0

        for a, b in edges_by_key.get(key, []):
            if a not in parent:
                parent[a] = a
                rank[a] = 0
            if b not in parent:
                parent[b] = b
                rank[b] = 0
            union(parent, rank, a, b)

        root_to_members = {}
        for node in nodes:
            root = find(parent, node)
            if root not in root_to_members:
                root_to_members[root] = []
            root_to_members[root].append(node)

        components = []
        for members in root_to_members.values():
            members_sorted = sorted(members)
            components.append(members_sorted)
        components.sort(key=lambda members: members[0])

        node_to_comp = {}
        component_gids = []
        component_counts = [0] * len(components)
        for idx, members in enumerate(components):
            signature = (run_id, tuple(members))
            gid = signature_to_gid.get(signature)
            if gid is None:
                gid = next_gid
                signature_to_gid[signature] = gid
                next_gid += 1
            component_gids.append(gid)
            for node in members:
                node_to_comp[node] = idx

        for a, b in events_by_key.get(key, []):
            ia = node_to_comp.get(a)
            ib = node_to_comp.get(b)
            if ia is not None and ib is not None and ia == ib:
                component_counts[ia] += 1

        for idx, gid in enumerate(component_gids):
            rows.append((step, gid, component_counts[idx]))

    result = pd.DataFrame(rows, columns=['step', 'group_id', 'value'])
    if result.empty:
        return pd.DataFrame(columns=['step', 'group_id', 'value'])
    result['step'] = result['step'].astype('int64')
    result['group_id'] = result['group_id'].astype('int64')
    result['value'] = result['value'].astype('int64')
    return result