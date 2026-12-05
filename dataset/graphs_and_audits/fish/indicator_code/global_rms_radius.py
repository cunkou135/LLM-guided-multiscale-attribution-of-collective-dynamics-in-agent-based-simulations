import numpy as np
import pandas as pd


def compute_indicator(data, config):
    states = data["agent_states"][["run_id", "step", "agent_id", "role", "x", "y"]].copy()
    all_steps = states[["run_id", "step"]].drop_duplicates().copy()
    fish = states.loc[states["role"] == "fish", ["run_id", "step", "x", "y"]].copy()

    fish["valid"] = np.isfinite(fish["x"].to_numpy(dtype=float)) & np.isfinite(fish["y"].to_numpy(dtype=float))
    counts = fish.groupby(["run_id", "step"]).size().reset_index(name="n")

    valid_fish = fish.loc[fish["valid"], ["run_id", "step", "x", "y"]].copy()
    valid_counts = valid_fish.groupby(["run_id", "step"]).size().reset_index(name="n_valid")
    centroids = valid_fish.groupby(["run_id", "step"])[["x", "y"]].mean().reset_index().rename(columns={"x": "xbar", "y": "ybar"})

    valid_fish = valid_fish.merge(centroids, on=["run_id", "step"], how="left")
    valid_fish["d2"] = (valid_fish["x"] - valid_fish["xbar"]) ** 2 + (valid_fish["y"] - valid_fish["ybar"]) ** 2
    sums = valid_fish.groupby(["run_id", "step"])["d2"].sum().reset_index(name="sum_d2")

    agg = counts.merge(sums, on=["run_id", "step"], how="left").merge(valid_counts, on=["run_id", "step"], how="left")
    agg["value"] = np.sqrt(agg["sum_d2"] / agg["n"].astype(float))
    invalid = agg["n_valid"].fillna(0).astype(float) < agg["n"].astype(float)
    agg.loc[invalid, "value"] = np.nan

    result = all_steps.merge(agg[["run_id", "step", "value"]], on=["run_id", "step"], how="left")
    result = result.sort_values(["run_id", "step"]).reset_index(drop=True)
    output = result[["step", "value"]].copy()
    output["value"] = output["value"].astype(float)
    return output