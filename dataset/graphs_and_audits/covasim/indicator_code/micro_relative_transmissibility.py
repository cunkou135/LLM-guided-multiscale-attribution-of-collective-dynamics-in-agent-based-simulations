def compute_indicator(data, config):
    df = data["agent_states"][["run_id", "step", "agent_id", "rel_trans"]].copy()
    df = df[df["run_id"].notna() & df["step"].notna() & df["agent_id"].notna()].copy()
    out = df.groupby(["run_id", "step"])["rel_trans"].mean().reset_index()
    out = out.rename(columns={"rel_trans": "value"})
    return out[["step", "value"]]