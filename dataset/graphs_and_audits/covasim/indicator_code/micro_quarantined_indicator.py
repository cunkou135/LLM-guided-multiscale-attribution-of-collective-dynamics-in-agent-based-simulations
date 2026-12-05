import pandas as pd

def compute_indicator(data, config):
    df = data["agent_states"][["run_id", "step", "agent_id", "quarantined"]].copy()
    df = df.dropna(subset=["run_id", "step", "agent_id"])
    df["step"] = df["step"].astype("int64")
    df["agent_id"] = df["agent_id"].astype("int64")
    quarantined = df["quarantined"].fillna(False).astype(bool)
    df["value"] = quarantined.astype("int64")
    out = df[["run_id", "step", "agent_id", "value"]].copy()
    return out.reset_index(drop=True)
