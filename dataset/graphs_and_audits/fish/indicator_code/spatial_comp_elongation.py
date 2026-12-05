from nc_suite.indicators import spatial_components_from_coords
import numpy as np
import pandas as pd
from math import sqrt

def compute_indicator(data, config):
    df = data['agent_states'][['run_id', 'step', 'agent_id', 'role', 'x', 'y']].copy()
    link_radius = float(config.get('analysis_spatial_link_radius', 1.0))
    eps = float(config.get('analysis_shape_epsilon', 1e-6))

    df = df[df['role'] == 'fish'].copy()
    df = df[df['run_id'].notna() & df['step'].notna() & df['agent_id'].notna() & df['x'].notna() & df['y'].notna()].copy()
    df = df.sort_values(['run_id', 'step', 'agent_id']).copy()

    empty = pd.DataFrame(columns=['step', 'component_id', 'value'])
    if len(df) == 0:
        return empty

    records = []
    for (run_id, step), group in df.groupby(['run_id', 'step'], sort=True):
        xs = group['x'].to_list()
        ys = group['y'].to_list()
        n = len(xs)
        if n == 0:
            continue
        comps = spatial_components_from_coords(np.column_stack((xs,ys)), link_radius, 'squared', True)
        comp_id = 0
        for comp in comps:
            nc = len(comp)
            if nc < 3:
                val = np.nan
            else:
                mean_x = 0.0
                mean_y = 0.0
                for k in comp:
                    mean_x += float(xs[k])
                    mean_y += float(ys[k])
                mean_x /= nc
                mean_y /= nc
                mxx = 0.0
                myy = 0.0
                mxy = 0.0
                for k in comp:
                    dx = float(xs[k]) - mean_x
                    dy = float(ys[k]) - mean_y
                    mxx += dx * dx
                    myy += dy * dy
                    mxy += dx * dy
                mxx /= nc
                myy /= nc
                mxy /= nc
                trace = mxx + myy
                diff = mxx - myy
                d2 = diff * diff + 4.0 * mxy * mxy
                if d2 < 0.0:
                    d2 = 0.0
                disc = sqrt(d2)
                lam1 = 0.5 * (trace + disc)
                lam2 = 0.5 * (trace - disc)
                if lam2 < 0.0:
                    lam2 = 0.0
                if lam1 < 0.0:
                    lam1 = 0.0
                if lam1 < lam2:
                    tmp = lam1
                    lam1 = lam2
                    lam2 = tmp
                val = sqrt((lam1 + eps) / (lam2 + eps))
            records.append({'step': step, 'component_id': comp_id, 'value': val})
            comp_id += 1
    if len(records) == 0:
        return empty
    return pd.DataFrame(records, columns=['step', 'component_id', 'value'])
