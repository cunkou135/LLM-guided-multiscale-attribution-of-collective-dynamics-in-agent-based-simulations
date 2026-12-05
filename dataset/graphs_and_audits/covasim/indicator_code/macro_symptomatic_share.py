import numpy as np
import pandas as pd

def compute_indicator(data, config):
    states = data["model_states"][["run_id", "step", "agent_id", "infectious", "symptomatic"]].copy()
    states["step"] = pd.to_numeric(states["step"], errors="coerce")
    states["infectious"] = pd.to_numeric(states["infectious"], errors="coerce")
    states["symptomatic"] = pd.to_numeric(states["symptomatic"], errors="coerce")

    keys = states[["run_id", "step"]].drop_duplicates()
    system = states[states["agent_id"].isna()][["run_id", "step", "infectious", "symptomatic"]].copy()

    out = keys.merge(system, on=["run_id", "step"], how="left")
    out["symptomatic_share"] = np.nan

    valid = out["infectious"].gt(0) & out["infectious"].notna() & out["symptomatic"].notna()
    out.loc[valid, "symptomatic_share"] = (
        out.loc[valid, "symptomatic"].astype(float) /
        out.loc[valid, "infectious"].astype(float)
    )

    out = out.sort_values(["run_id", "step"]).reset_index(drop=True)
    out = out[["step", "symptomatic_share"]].copy()
    out["symptomatic_share"] = pd.to_numeric(out["symptomatic_share"], errors="coerce")
    return out