def compute_indicator(data, config):
    agent_states = data["agent_states"][["run_id", "step", "agent_id", "age"]].copy()
    agent_states = agent_states[agent_states["agent_id"].notna() & agent_states["age"].notna()].copy()
    agent_states["value"] = agent_states["age"].astype("float64")
    result = agent_states[["run_id", "agent_id", "step", "value"]].copy()
    result = result.sort_values(["run_id", "step", "agent_id"]).reset_index(drop=True)
    result = result[["agent_id", "step", "value"]].copy()
    return result