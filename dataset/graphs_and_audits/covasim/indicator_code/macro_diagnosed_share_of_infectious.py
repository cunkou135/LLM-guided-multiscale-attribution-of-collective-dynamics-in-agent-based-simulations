import numpy as np
import pandas as pd

def compute_indicator(data, config):
    df = data["agent_states"][["run_id", "step", "agent_id", "infectious", "diagnosed"]].copy()
    df = df[df["step"].notna()].copy()
    df["_eligible"] = df["agent_id"].notna().astype("int64")
    df["_infectious_true"] = df["infectious"].eq(True).fillna(False).astype("int64") * df["_eligible"]
    df["_diagnosed_true"] = df["diagnosed"].eq(True).fillna(False).astype("int64")
    df["_infectious_diagnosed"] = df["_infectious_true"] * df["_diagnosed_true"]
    counts = df.groupby(["run_id", "step"], dropna=False, sort=True)[["_infectious_true", "_infectious_diagnosed"]].sum().reset_index()
    counts = counts.rename(columns={"_infectious_true": "_infectious_count", "_infectious_diagnosed": "_diagnosed_infectious_count"})
    denom = counts["_infectious_count"].to_numpy(dtype="float64")
    num = counts["_diagnosed_infectious_count"].to_numpy(dtype="float64")
    values = np.full(denom.shape, np.nan, dtype="float64")
    mask = denom > 0
    values[mask] = num[mask] / denom[mask]
    counts["diagnosed_share_of_infectious"] = values
    result = counts[["step", "diagnosed_share_of_infectious"]].copy()
    result = result.reset_index(drop=True)
    return result