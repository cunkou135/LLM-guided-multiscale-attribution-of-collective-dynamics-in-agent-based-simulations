import pandas as pd

def compute_indicator(data, config):
    states = data["agent_states"][["run_id", "step", "agent_id", "diagnosed"]].copy()
    states = states.dropna(subset=["run_id", "step", "agent_id"])
    states["diagnosed_indicator"] = states["diagnosed"].fillna(False).eq(True).astype("int64")
    states = states.sort_values(["run_id", "step", "agent_id"])
    out = states[["step", "agent_id", "diagnosed_indicator"]].copy()
    out["step"] = out["step"].astype("int64")
    out["agent_id"] = out["agent_id"].astype("int64")
    out = out.reset_index(drop=True)
    return out
