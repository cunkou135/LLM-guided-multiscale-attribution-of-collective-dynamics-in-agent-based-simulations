import numpy as np
import pandas as pd

def compute_indicator(data, config):
    states = data["agent_states"][["run_id", "step", "agent_id", "role", "fright", "remaining"]].copy()
    all_groups = states[["run_id", "step"]].drop_duplicates().copy()
    startled_mask = (states["role"] == "fish") & (states["fright"] > 0)
    startled = states.loc[startled_mask, ["run_id", "step", "remaining"]].copy()
    if startled.empty:
        result = all_groups.copy()
        result["value"] = np.nan
    else:
        n_startled = startled.groupby(["run_id", "step"], sort=False).size().rename("n_startled")
        n_nonmissing = startled.groupby(["run_id", "step"], sort=False)["remaining"].count().rename("n_nonmissing")
        mean_remaining = startled.groupby(["run_id", "step"], sort=False)["remaining"].mean().rename("mean_remaining")
        stats = pd.concat([n_startled, n_nonmissing, mean_remaining], axis=1).reset_index()
        stats["value"] = stats["mean_remaining"]
        stats.loc[stats["n_startled"] != stats["n_nonmissing"], "value"] = np.nan
        result = all_groups.merge(
            stats[["run_id", "step", "value"]],
            on=["run_id", "step"],
            how="left"
        )
    result = result.sort_values(["run_id", "step"]).reset_index(drop=True)
    result = result[["step", "value"]]
    return result
