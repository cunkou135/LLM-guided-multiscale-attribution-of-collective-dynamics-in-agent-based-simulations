import math
import numpy as np
import pandas as pd

def compute_indicator(data, config):
    states = data["agent_states"][["run_id", "step", "agent_id", "role", "x", "y", "heading"]].copy()
    if states.empty:
        return pd.DataFrame({"step": pd.Series(dtype="int64"), "value": pd.Series(dtype="float64")})

    states["agent_id"] = pd.to_numeric(states["agent_id"], errors="coerce")
    states["x"] = pd.to_numeric(states["x"], errors="coerce")
    states["y"] = pd.to_numeric(states["y"], errors="coerce")
    states["heading"] = pd.to_numeric(states["heading"], errors="coerce")

    records = []
    for (run_id, step), group in states.groupby(["run_id", "step"], sort=True):
        sharks = []
        fish = []
        for row in group.itertuples(index=False, name=None):
            role = row[3]
            sid = row[2]
            x = row[4]
            y = row[5]
            heading = row[6]
            if role == "shark":
                if sid is None or x is None or y is None:
                    continue
                if not (math.isfinite(sid) and math.isfinite(x) and math.isfinite(y)):
                    continue
                sharks.append((sid, x, y))
            elif role == "fish":
                if x is None or y is None or heading is None:
                    continue
                if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(heading)):
                    continue
                fish.append((x, y, heading))

        if len(sharks) == 0 or len(fish) == 0:
            records.append({"step": step, "value": np.nan})
            continue

        alignments = []
        for fx, fy, fh in fish:
            best_sid = None
            best_d2 = np.inf
            best_sx = 0.0
            best_sy = 0.0
            for sid, sx, sy in sharks:
                dx = fx - sx
                dy = fy - sy
                d2 = dx * dx + dy * dy
                if best_sid is None or d2 < best_d2 or (d2 == best_d2 and sid < best_sid):
                    best_sid = sid
                    best_d2 = d2
                    best_sx = sx
                    best_sy = sy
            if best_sid is None:
                continue
            vx = fx - best_sx
            vy = fy - best_sy
            if vx == 0.0 and vy == 0.0:
                continue
            alpha = math.atan2(vy, vx)
            a = math.cos(fh - alpha)
            if math.isfinite(a):
                alignments.append(a)

        if len(alignments) == 0:
            value = np.nan
        else:
            value = float(sum(alignments) / len(alignments))
        records.append({"step": step, "value": value})

    result = pd.DataFrame(records, columns=["step", "value"])
    result["value"] = pd.to_numeric(result["value"], errors="coerce")
    return result