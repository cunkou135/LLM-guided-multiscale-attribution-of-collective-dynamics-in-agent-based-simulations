import numpy as np
import pandas as pd

def compute_indicator(data, config):
    df = data["agent_states"][["run_id", "step", "agent_id", "role", "fright"]].copy()
    fish_mask = df["role"].eq("fish").fillna(False)
    fish = df.loc[fish_mask].copy()
    missing = fish["fright"].isna()
    value = fish["fright"].fillna(0).eq(1).astype(float)
    value = value.where(~missing, np.nan)
    fish["value"] = value
    out = fish[["run_id", "agent_id", "step", "value"]].copy()
    out = out.sort_values(["run_id", "step", "agent_id"]).reset_index(drop=True)
    return out
