import numpy as np
import pandas as pd

def compute_indicator(data, config):
    events = data["events"][["run_id", "step", "partner_id"]].copy()
    W = int(config.get("growth_lookback_steps", 7))
    events["step"] = pd.to_numeric(events["step"], errors="coerce")
    events = events.dropna(subset=["run_id", "step"]).copy()
    events["step"] = events["step"].astype("int64")
    sourced = events.loc[events["partner_id"].notna(), ["run_id", "step"]].copy()
    counts = sourced.groupby(["run_id", "step"], sort=True).size().reset_index(name="n_t")
    run_bounds = events.groupby("run_id", sort=True).agg(step_min=("step", "min"), step_max=("step", "max")).reset_index()
    pieces = []
    for idx in range(len(run_bounds)):
        run_id_value = run_bounds["run_id"].iloc[idx]
        min_step = int(run_bounds["step_min"].iloc[idx])
        max_step = int(run_bounds["step_max"].iloc[idx])
        step_values = np.arange(min_step, max_step + 1, dtype=np.int64)
        grid = pd.DataFrame({"step": step_values})
        run_counts = counts.loc[counts["run_id"] == run_id_value, ["step", "n_t"]].copy()
        grid = grid.merge(run_counts, on="step", how="left")
        grid["n_t"] = grid["n_t"].fillna(0).astype("int64")
        values = np.full(len(grid), np.nan, dtype=float)
        for i in range(len(grid)):
            t = int(grid["step"].iloc[i])
            if t < W:
                continue
            previous_step = t - W
            if previous_step < min_step:
                continue
            previous = int(grid["n_t"].iloc[i - W])
            if previous == 0:
                continue
            values[i] = (float(grid["n_t"].iloc[i]) - float(previous)) / (float(W) * float(previous))
        grid["value"] = values
        pieces.append(grid[["step", "value"]].copy())
    if len(pieces) > 0:
        result = pd.concat(pieces, ignore_index=True)
    else:
        result = pd.DataFrame({"step": pd.Series(dtype="int64"), "value": pd.Series(dtype="float64")})
    result = result[["step", "value"]].copy()
    result["step"] = result["step"].astype("int64")
    result["value"] = pd.to_numeric(result["value"], errors="coerce")
    return result
