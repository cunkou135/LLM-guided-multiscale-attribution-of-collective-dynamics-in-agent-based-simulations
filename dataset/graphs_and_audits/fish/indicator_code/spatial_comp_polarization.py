from nc_suite.indicators import spatial_components_from_coords
import numpy as np
import pandas as pd


def compute_indicator(data, config):
    df = data['agent_states'][['run_id', 'step', 'agent_id', 'role', 'x', 'y', 'heading']].copy()
    out_cols = ['step', 'component_id', 'value']
    if df.empty:
        return pd.DataFrame(columns=out_cols)
    df = df[df['role'] == 'fish'].copy()
    df = df.dropna(subset=['run_id', 'step', 'agent_id']).copy()
    if df.empty:
        return pd.DataFrame(columns=out_cols)
    radius = float(config.get('analysis_spatial_link_radius', 1.0))
    radius_sq = radius * radius
    rows = []
    for (run_id, step), grp in df.groupby(['run_id', 'step'], sort=False):
        agent_ids = grp['agent_id'].to_numpy()
        x = pd.to_numeric(grp['x'], errors='coerce').to_numpy(dtype=float)
        y = pd.to_numeric(grp['y'], errors='coerce').to_numpy(dtype=float)
        heading = pd.to_numeric(grp['heading'], errors='coerce').to_numpy(dtype=float)
        n = len(agent_ids)
        _, labels = spatial_components_from_coords(np.column_stack((x,y)), abs(radius), 'squared')
        comps = {}
        for i, label in enumerate(labels):
            if label not in comps:
                comps[label] = []
            comps[label].append(i)
        for r, idxs in comps.items():
            comp_id = min(agent_ids[idxs])
            n_c = len(idxs)
            if n_c < 2:
                value = np.nan
            else:
                hvals = heading[idxs]
                if np.any(~np.isfinite(hvals)):
                    value = np.nan
                else:
                    csum = np.sum(np.cos(hvals))
                    ssum = np.sum(np.sin(hvals))
                    p = np.sqrt((csum / n_c) ** 2 + (ssum / n_c) ** 2)
                    p = float(p)
                    if p < 0.0:
                        p = 0.0
                    if p > 1.0:
                        p = 1.0
                    value = p
            rows.append({'step': step, 'component_id': comp_id, 'value': value})
    out = pd.DataFrame(rows, columns=out_cols)
    if out.empty:
        return pd.DataFrame(columns=out_cols)
    out = out.sort_values(['step', 'component_id']).reset_index(drop=True)
    out['value'] = out['value'].astype(float)
    return out
