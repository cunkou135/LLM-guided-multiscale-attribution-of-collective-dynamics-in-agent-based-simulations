import pandas as pd

def compute_indicator(data, config):
    states = data["agent_states"][["run_id", "step", "agent_id", "role", "fright"]].copy()
    states["step"] = pd.to_numeric(states["step"], errors="coerce")
    states["fright"] = pd.to_numeric(states["fright"], errors="coerce")

    states["_in_action"] = (states["role"] == "fish") & (states["fright"] > 0)
    states["_social"] = states["_in_action"] & (states["fright"] == 2)

    grouped = states.groupby(["run_id", "step"], sort=True, dropna=False)
    action_count = grouped["_in_action"].sum().astype(float)
    social_count = grouped["_social"].sum().astype(float)

    value = social_count / action_count.where(action_count > 0.0)
    result = value.rename("value").reset_index()
    result = result[["step", "value"]].copy()
    result = result.sort_values(["step"], kind="mergesort").reset_index(drop=True)
    result["value"] = pd.to_numeric(result["value"], errors="coerce")
    return result