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
