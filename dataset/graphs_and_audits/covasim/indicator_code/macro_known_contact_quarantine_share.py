import numpy as np
import pandas as pd


def compute_indicator(data, config):
    states = data["agent_states"][["run_id", "step", "agent_id", "known_contact", "quarantined"]].copy()
    states = states.dropna(subset=["run_id", "step"]).copy()

    if states.shape[0] == 0:
        return pd.DataFrame({
            "step": pd.Series(dtype="int64"),
            "value": pd.Series(dtype="float64")
        })

    base = states[["run_id", "step"]].drop_duplicates().copy()
    valid = states[states["agent_id"].notna()].copy()

    if valid.shape[0] > 0:
        valid["_known_contact"] = valid["known_contact"].fillna(False).astype(bool)
        valid["_known_contact_quarantined"] = (
            valid["_known_contact"] & valid["quarantined"].fillna(False).astype(bool)
        )
        counts = valid.groupby(["run_id", "step"], sort=False)[
            ["_known_contact", "_known_contact_quarantined"]
        ].sum().reset_index()
        out = base.merge(counts, on=["run_id", "step"], how="left")
    else:
        out = base.copy()
        out["_known_contact"] = 0
        out["_known_contact_quarantined"] = 0

    out["_known_contact"] = out["_known_contact"].fillna(0).astype("float64")
    out["_known_contact_quarantined"] = out["_known_contact_quarantined"].fillna(0).astype("float64")

    denominator = out["_known_contact"]
    numerator = out["_known_contact_quarantined"]
    out["value"] = numerator / denominator.where(denominator > 0.0, np.nan)

    result = out[["step", "value"]].sort_values("step").reset_index(drop=True)
    return result