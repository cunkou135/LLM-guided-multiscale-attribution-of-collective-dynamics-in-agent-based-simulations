"""Fixed benchmarks and deterministic offline semantic indicators."""
import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree


FISH_METRICS = ("global_polarization", "startled_fraction", "cluster_count")
COVASIM_METRICS = ("daily_new_infections", "active_infectious_load")
LAYERS = ("h", "s", "w", "c")
DEFINITIONS = {
    "global_polarization": "Magnitude of the mean unit heading vector of all fish.",
    "startled_fraction": "Fraction of fish whose recorded action fright is positive.",
    "cluster_count": "Count of position-graph components at the configured Fish R_s radius.",
    "fish_speed": "Per fish Euclidean magnitude of the recorded planar velocity.",
    "fish_turn": "Per fish signed heading cosine at the observation step.",
    "component_cohesion": "Mean resultant heading length within each R_s spatial component.",
    "component_size": "Number of fish in each R_s spatial component.",
    "daily_new_infections": "System count of native infection events with a source, by step.",
    "active_infectious_load": "System count of people flagged infectious in the native snapshot.",
    "tested_status": "Per person cumulative native tested indicator.",
    "quarantined_status": "Per person native quarantine indicator.",
}
DEFINITIONS.update({
    f"layer_{layer}_contacts": f"Mean unique endpoint degree of the recorded {layer} network after excluding quarantined endpoints."
    for layer in LAYERS
})


def connected_components_from_edges(node_count, edges):
    """Return component count and labels for indexed undirected edges, including isolates."""
    pairs = np.asarray(edges, dtype=np.int64).reshape(-1, 2)
    adjacency = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])),
                           shape=(node_count, node_count)).tocsr()
    return connected_components(adjacency, directed=False)


def spatial_components_from_coords(xy, radius, metric="hypot", breadth_first=False):
    """Inclusive 2-D Euclidean radius graph; invalid positions remain singleton vertices."""
    xy = np.asarray(xy, dtype=float).reshape(-1, 2)
    valid = np.flatnonzero(np.isfinite(xy).all(axis=1))
    edges = np.empty((0, 2), dtype=np.int64)
    if len(valid) and radius >= 0:
        pairs = cKDTree(xy[valid]).query_pairs(np.nextafter(float(radius), np.inf), output_type="ndarray")
        edges = valid[pairs]
        delta = xy[edges[:, 0]] - xy[edges[:, 1]]
        squared = delta[:, 0] ** 2 + delta[:, 1] ** 2
        if metric == "squared":
            within = squared <= radius * radius
        elif metric == "sqrt":
            within = np.sqrt(squared) <= radius
        else:
            within = np.hypot(delta[:, 0], delta[:, 1]) <= radius
        edges = edges[within]
    if breadth_first:
        # Reproduce the frozen ascending-neighbour BFS summation order for shape moments.
        from collections import deque
        adjacency = [[] for _ in xy]
        for i, j in edges:
            adjacency[i].append(j)
            adjacency[j].append(i)
        seen = np.zeros(len(xy), dtype=bool)
        groups = []
        for start in range(len(xy)):
            if seen[start]:
                continue
            queue = deque([start])
            seen[start] = True
            group = []
            while queue:
                index = queue.popleft()
                group.append(index)
                for neighbor in sorted(adjacency[index]):
                    if not seen[neighbor]:
                        seen[neighbor] = True
                        queue.append(neighbor)
            groups.append(group)
        return groups
    return connected_components_from_edges(len(xy), edges)


def knn_indices(xy, k):
    """Exact finite 2-D neighbours sorted by distance then input index, excluding the query row."""
    xy = np.asarray(xy, dtype=float).reshape(-1, 2)
    if not np.isfinite(xy).all():
        raise ValueError("knn_indices requires finite coordinates")
    n = len(xy)
    k = min(max(int(k), 0), max(n - 1, 0))
    if k == 0:
        return np.empty((n, 0), dtype=int), np.empty((n, 0))
    tree = cKDTree(xy)
    _, ids = tree.query(xy, k=min(k + 2, n))
    delta = xy[ids] - xy[:, None, :]
    distance = np.hypot(delta[:, :, 0], delta[:, :, 1])
    distance[ids == np.arange(n)[:, None]] = np.inf
    order = np.lexsort((ids, distance), axis=1)
    indices = np.take_along_axis(ids, order, axis=1)
    sorted_dist = np.take_along_axis(distance, order, axis=1)
    # The tree may truncate an equal-distance shell. Resolve it using the full shell.
    if ids.shape[1] < n:
        for i in np.flatnonzero(sorted_dist[:, k-1] == sorted_dist[:, k]):
            shell = np.asarray(tree.query_ball_point(xy[i], np.nextafter(sorted_dist[i, k-1], np.inf)))
            shell = shell[shell != i]
            diff = xy[shell] - xy[i]
            dist = np.hypot(diff[:, 0], diff[:, 1])
            tie_order = np.lexsort((shell, dist))[:k]
            indices[i, :k] = shell[tie_order]
            sorted_dist[i, :k] = dist[tie_order]
    return indices[:, :k], sorted_dist[:, :k]


def nearest_fish_distances(xy, ids):
    """Nearest finite position with a different agent identifier, in input row order."""
    xy = np.asarray(xy, dtype=float)
    ids = np.asarray(ids)
    result = np.full(len(xy), np.nan)
    valid = np.flatnonzero(np.isfinite(xy).all(axis=1))
    if len(valid) < 2:
        return result
    coordinates = xy[valid]
    keys = ids[valid]
    tree = cKDTree(coordinates)
    _, neighbor = tree.query(coordinates, k=2)
    # Index 0 is not reliably self when coordinates coincide.
    nearest = np.where(neighbor[:, 0] == np.arange(len(valid)), neighbor[:, 1], neighbor[:, 0])
    delta = coordinates - coordinates[nearest]
    distances = np.sqrt(delta[:, 0] ** 2 + delta[:, 1] ** 2)
    bad = keys == keys[nearest]
    # Fall back only for rows whose closest candidate repeats the same identifier.
    for idx in np.flatnonzero(bad):
        difference = coordinates[keys != keys[idx]] - coordinates[idx]
        distances[idx] = (np.min(np.sqrt(difference[:, 0] ** 2 + difference[:, 1] ** 2))
                          if len(difference) else np.nan)
    # A missing ID can match its own row under the frozen NaN comparison.
    distances[np.asarray(pd.isna(keys))] = 0
    result[valid] = distances
    return result


def alarm_components(group):
    """Label nonnull endpoints in the frozen first-appearance order."""
    pairs = group[["agent_id", "partner_id"]].dropna().to_numpy()
    codes, vertices = pd.factorize(pairs.ravel(), sort=False)
    count, labels = connected_components_from_edges(len(vertices), codes.reshape(-1, 2))
    return count, labels, vertices


def alarm_contact_degrees(contacts):
    """Count outgoing alarm records on each run's recorded step × agent grid."""
    contacts = contacts.dropna(subset=["run_id", "step", "agent_id"])
    blocks = []
    for _, group in contacts.groupby("run_id", sort=False):
        agents = pd.Index(group.agent_id.unique()).sort_values()
        steps = pd.Index(group.step.unique()).sort_values()
        alarm = group.loc[group.event_type.eq("alarm_contact").fillna(False)]
        matrix = np.zeros((len(steps), len(agents)), dtype=np.int64)
        np.add.at(matrix, (steps.get_indexer(alarm.step), agents.get_indexer(alarm.agent_id)), 1)
        blocks.append(pd.DataFrame({"step": np.repeat(steps, len(agents)),
                                    "agent_id": np.tile(agents, len(steps)), "value": matrix.ravel()}))
    if not blocks:
        return pd.DataFrame(columns=["step", "agent_id", "value"])
    return pd.concat(blocks, ignore_index=True).sort_values(["step", "agent_id"]).reset_index(drop=True)


def spatial_spacing_cv(coordinates, radius):
    """Population CV of each component's within-component nearest distances."""
    count, labels = spatial_components_from_coords(coordinates, radius, "sqrt")
    output = np.full(count, np.nan)
    sizes = np.bincount(labels, minlength=count)
    order = np.argsort(labels, kind="stable")
    ends = np.cumsum(sizes)
    for label in np.flatnonzero(sizes > 1):
        member = order[ends[label] - sizes[label]:ends[label]]
        distance = nearest_fish_distances(coordinates[member], member)
        mean = sum(distance) / len(distance)
        if mean != 0:
            output[label] = np.sqrt(sum((distance - mean) ** 2) / len(distance)) / mean
    return output


def spatial_pair_counts(agent_ids, labels, previous):
    """Count current component sizes and same-previous-component unordered pairs."""
    size = np.bincount(labels)
    numerator = np.zeros(len(size), dtype=np.int64)
    if previous is not None:
        pairs = pd.DataFrame({"current": labels, "previous": pd.Index(agent_ids).map(previous)})
        counts = pairs.groupby(["current", "previous"], sort=False).size()
        contributions = counts * (counts - 1) // 2
        summed = contributions.groupby(level=0).sum()
        numerator[summed.index.to_numpy(dtype=int)] = summed.to_numpy()
    return size, numerator


def local_alignment_dispersion(xy, headings, ids, k):
    """Within-frame population SD of the resultant lengths of each row's neighbors."""
    if len(xy) < 2 or k <= 0:
        return np.nan
    ids = np.where(np.isfinite(ids), ids, np.arange(len(ids)))
    priority = np.argsort(ids, kind="stable")
    neighbors, distance = knn_indices(xy[priority], k)
    cosine = np.cos(headings[priority])[neighbors].mean(axis=1)
    sine = np.sin(headings[priority])[neighbors].mean(axis=1)
    resultant = np.sqrt(cosine * cosine + sine * sine)[np.isfinite(distance).all(axis=1)]
    return float(resultant.std()) if len(resultant) >= 2 else np.nan


def fish_components(frame, radius):
    coords = frame[["x", "y"]].to_numpy(dtype=float)
    pairs = cKDTree(coords).query_pairs(radius, output_type="ndarray")
    return connected_components_from_edges(len(coords), pairs)


def measure(metric, frame, config, states=None):
    if metric in (*FISH_METRICS, "fish_speed", "fish_turn", "component_cohesion", "component_size"):
        fish = frame.loc[frame.role == "fish"].copy()
        if metric in ("fish_speed", "fish_turn"):
            value = (np.hypot(fish.vx, fish.vy) if metric == "fish_speed" else np.cos(fish.heading))
            return fish[["step", "agent_id"]].assign(value=value)
        if metric == "startled_fraction":
            return fish.assign(value=fish.fright.gt(0)).groupby("step").value.mean().reset_index()
        if metric == "global_polarization":
            vectors = fish.assign(c=np.cos(fish.heading), s=np.sin(fish.heading)).groupby("step")[["c", "s"]].mean()
            return np.hypot(vectors.c, vectors.s).rename("value").reset_index()
        rows = []
        for step, snapshot in fish.groupby("step"):
            count, labels = fish_components(snapshot, float(config["R_s"]))
            if metric == "cluster_count":
                rows.append({"step": step, "value": count})
                continue
            groups = snapshot.assign(group_id=labels).groupby("group_id")
            for group_id, group in groups:
                value = len(group) if metric == "component_size" else np.hypot(
                    np.cos(group.heading).mean(), np.sin(group.heading).mean())
                rows.append({"step": step, "group_id": group_id, "value": value})
        return pd.DataFrame(rows)
    if metric == "daily_new_infections":
        observed = frame.loc[(frame.event_type == "infection") & frame.partner_id.notna()]
        steps = pd.Index(config["steps"], name="step")
        return observed.groupby("step").size().reindex(steps, fill_value=0).rename("value").reset_index()
    if metric == "active_infectious_load":
        return frame[["step", "infectious"]].rename(columns={"infectious": "value"})
    if metric in ("tested_status", "quarantined_status"):
        return frame[["step", "agent_id", metric.removesuffix("_status")]].rename(
            columns={metric.removesuffix("_status"): "value"})
    if metric in tuple(f"layer_{layer}_contacts" for layer in LAYERS):
        layer = metric.split("_")[1]
        edges = frame.loc[frame.layer == layer, ["step", "agent_id", "partner_id"]].dropna()
        if states is not None:
            quarantined = states.loc[states.quarantined, ["step", "agent_id"]].drop_duplicates()
            for endpoint in ("agent_id", "partner_id"):
                reference = quarantined.rename(columns={"agent_id": endpoint})
                joined = edges.merge(reference, on=["step", endpoint], how="left", indicator=True)
                edges = joined.loc[joined["_merge"].eq("left_only")].drop(columns="_merge")
        links = edges.assign(low=np.minimum(edges.agent_id, edges.partner_id),
                             high=np.maximum(edges.agent_id, edges.partner_id))
        links = links[["step", "low", "high"]].drop_duplicates()
        endpoints = pd.concat([links[["step", "low"]].rename(columns={"low": "id"}),
                               links[["step", "high"]].rename(columns={"high": "id"})])
        people = endpoints.drop_duplicates().groupby("step").size()
        return (2 * links.groupby("step").size() / people).reindex(
            pd.Index(config["steps"], name="step"), fill_value=0).rename("value").reset_index().assign(group_id=layer)
    raise ValueError(f"Unknown fixed indicator {metric}")


def specification(metric):
    fish_fields = {
        "global_polarization": ["heading"], "startled_fraction": ["fright"],
        "cluster_count": ["x", "y"], "fish_speed": ["agent_id", "vx", "vy"],
        "fish_turn": ["agent_id", "heading"], "component_size": ["x", "y"],
        "component_cohesion": ["x", "y", "heading"],
    }
    if metric in fish_fields:
        return "agent_states", ["step", "role", *fish_fields[metric]]
    if metric == "daily_new_infections":
        return "events", ["step", "event_type", "partner_id"]
    if metric == "active_infectious_load":
        return "model_states", ["step", "infectious"]
    if metric in ("tested_status", "quarantined_status"):
        return "agent_states", ["step", "agent_id", metric.removesuffix("_status")]
    return "contacts", ["step", "agent_id", "partner_id", "layer"]
