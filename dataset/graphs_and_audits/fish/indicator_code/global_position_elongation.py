import numpy as np
import pandas as pd

def compute_indicator(data, config):
    epsilon = float(config.get('analysis_shape_epsilon', 1e-6))

    states = data['agent_states'][['run_id', 'step', 'agent_id', 'role', 'x', 'y']].copy()
    states['x'] = pd.to_numeric(states['x'], errors='coerce')
    states['y'] = pd.to_numeric(states['y'], errors='coerce')

    rows = []
    for (run_id, step), group in states.groupby(['run_id', 'step'], sort=True, dropna=False):
        fish = group.loc[group['role'] == 'fish', ['x', 'y']].copy()
        n = fish.shape[0]

        if n < 3:
            value = np.nan
        else:
            x = fish['x'].to_numpy(dtype=float)
            y = fish['y'].to_numpy(dtype=float)
            if (not np.all(np.isfinite(x))) or (not np.all(np.isfinite(y))):
                value = np.nan
            else:
                xbar = np.mean(x)
                ybar = np.mean(y)
                dx = x - xbar
                dy = y - ybar
                mxx = np.mean(dx * dx)
                myy = np.mean(dy * dy)
                mxy = np.mean(dx * dy)
                trace = mxx + myy
                disc = np.sqrt(max((mxx - myy) * (mxx - myy) + 4.0 * mxy * mxy, 0.0))
                lambda1 = 0.5 * (trace + disc)
                lambda2 = 0.5 * (trace - disc)
                if lambda1 < 0.0:
                    lambda1 = 0.0
                if lambda2 < 0.0:
                    lambda2 = 0.0
                if lambda2 > lambda1:
                    lambda1, lambda2 = lambda2, lambda1
                value = np.sqrt((lambda1 + epsilon) / (lambda2 + epsilon))

        rows.append({'step': step, 'value': value})

    return pd.DataFrame(rows, columns=['step', 'value'])
