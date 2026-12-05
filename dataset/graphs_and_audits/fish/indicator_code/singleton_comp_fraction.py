from nc_suite.indicators import spatial_components_from_coords
import numpy as np
import pandas as pd


def compute_indicator(data, config):
    radius = config.get("analysis_spatial_link_radius", 1.0)
    if radius is None:
        radius = 1.0
    radius = float(radius)
    radius_sq = radius * radius

    states = data["agent_states"][["run_id", "step", "agent_id", "role", "x", "y"]].copy()
    if states.empty:
        return pd.DataFrame({"step": pd.Series(dtype="int64"), "value": pd.Series(dtype="float64")})

    states = states.sort_values(["run_id", "step", "agent_id"]).copy()
    rows = []

    for (run_id, step), group in states.groupby(["run_id", "step"], sort=True):
        fish = group.loc[group["role"] == "fish"].copy()
        n_fish = int(fish.shape[0])
        if n_fish == 0:
            value = np.nan
        else:
            coords = fish[["x", "y"]].to_numpy(dtype=float)
            _, labels = spatial_components_from_coords(coords, abs(radius), 'squared')
            comps = {}
            for i, label in enumerate(labels):
                if label not in comps:
                    comps[label] = []
                comps[label].append(i)
            sizes = {label:len(members) for label,members in comps.items()}
            singleton_count = 0
            for size in sizes.values():
                if size == 1:
                    singleton_count = singleton_count + 1

            value = float(singleton_count) / float(n_fish)

        rows.append({"run_id": run_id, "step": step, "value": value})

    result = pd.DataFrame(rows, columns=["run_id", "step", "value"])
    return result[["step", "value"]].copy()