import numpy as np
import pandas as pd

def compute_indicator(data, config):
    source = data["agent_states"][["run_id", "step", "agent_id", "role", "x", "y"]].copy()
    source["step"] = pd.to_numeric(source["step"], errors="coerce")
    source["x"] = pd.to_numeric(source["x"], errors="coerce")
    source["y"] = pd.to_numeric(source["y"], errors="coerce")

    results = []
    for (run_id, step), group_all in source.groupby(["run_id", "step"], sort=True, dropna=False):
        group_fish = group_all[group_all["role"] == "fish"]
        n_fish = group_fish.shape[0]
        if n_fish < 3:
            value = np.nan
        else:
            coords = group_fish[["x", "y"]].to_numpy(dtype=float)
            if not np.all(np.isfinite(coords)):
                value = np.nan
            else:
                dx = coords[:, None, 0] - coords[None, :, 0]
                dy = coords[:, None, 1] - coords[None, :, 1]
                dist = np.sqrt(dx * dx + dy * dy)
                np.fill_diagonal(dist, np.inf)
                nearest = np.min(dist, axis=1)
                dbar = float(np.mean(nearest))
                if dbar == 0.0:
                    value = np.nan
                else:
                    sd = float(np.sqrt(np.mean((nearest - dbar) ** 2)))
                    value = sd / dbar
        results.append((step, value))

    out = pd.DataFrame(results, columns=["step", "value"])
    out["value"] = out["value"].astype(float)
    return out