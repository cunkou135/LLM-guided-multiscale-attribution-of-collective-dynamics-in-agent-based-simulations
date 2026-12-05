from nc_suite.indicators import spatial_components_from_coords
import numpy as np
import pandas as pd
from math import exp, log

def compute_indicator(data, config):
    df = data["agent_states"][["run_id", "step", "agent_id", "role", "x", "y"]].copy()
    radius = float(config.get("analysis_spatial_link_radius", 1.0))
    radius_sq = radius * radius
    rows = []
    for (run_id, step), group in df.groupby(["run_id", "step"], sort=True):
        fish = group.loc[group["role"] == "fish"].copy()
        n = len(fish)
        if n == 0:
            value = np.nan
        else:
            xy = fish[["x", "y"]].to_numpy(dtype=float)
            n = xy.shape[0]
            _, labels = spatial_components_from_coords(xy, abs(radius), 'squared')
            counts = {}
            for label in labels:
                counts[label] = counts.get(label, 0) + 1

            h = 0.0
            for c in counts.values():
                p = float(c) / float(n)
                if p > 0.0:
                    h -= p * log(p)
            value = float(exp(h))
        rows.append({"step": step, "value": value})

    out = pd.DataFrame(rows, columns=["step", "value"])
    if not out.empty:
        out["step"] = out["step"].astype("int64")
        out["value"] = out["value"].astype("float64")
    return out