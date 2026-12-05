from nc_suite.indicators import spatial_components_from_coords
import numpy as np
import pandas as pd


def compute_indicator(data, config):
    radius_value = config.get('analysis_spatial_link_radius', 1.0)
    if radius_value is None:
        radius = 1.0
    else:
        radius = float(radius_value)
    source = data['agent_states'][['run_id', 'step', 'agent_id', 'role', 'x', 'y']].copy()
    records = []
    for (_run_id, step), group in source.groupby(['run_id', 'step'], sort=True):
        fish = group.loc[group['role'].eq('fish'), ['agent_id', 'x', 'y']].copy()
        fish['x'] = pd.to_numeric(fish['x'], errors='coerce')
        fish['y'] = pd.to_numeric(fish['y'], errors='coerce')
        fish = fish.loc[fish['x'].notna() & fish['y'].notna()].copy()
        if fish.empty:
            continue
        fish_x_all = fish['x'].to_numpy(dtype=float)
        fish_y_all = fish['y'].to_numpy(dtype=float)
        fish_mask = np.isfinite(fish_x_all) & np.isfinite(fish_y_all)
        fish = fish.loc[fish_mask].copy()
        if fish.empty:
            continue
        fish = fish.sort_values(['agent_id'], kind='mergesort').reset_index(drop=True)
        fish_x = fish['x'].to_numpy(dtype=float)
        fish_y = fish['y'].to_numpy(dtype=float)
        n = fish.shape[0]
        _, labels = spatial_components_from_coords(np.column_stack((fish_x,fish_y)), radius)
        comps = {}
        for i, label in enumerate(labels):
            if label not in comps:
                comps[label] = []
            comps[label].append(i)
        comp_keys = []
        for root in comps:
            idx_list = comps[root]
            comp_keys.append((min(idx_list), root))
        comp_keys.sort()
        sharks = group.loc[group['role'].eq('shark'), ['agent_id', 'x', 'y']].copy()
        sharks['x'] = pd.to_numeric(sharks['x'], errors='coerce')
        sharks['y'] = pd.to_numeric(sharks['y'], errors='coerce')
        sharks = sharks.loc[sharks['x'].notna() & sharks['y'].notna()].copy()
        if not sharks.empty:
            shark_x_all = sharks['x'].to_numpy(dtype=float)
            shark_y_all = sharks['y'].to_numpy(dtype=float)
            shark_mask = np.isfinite(shark_x_all) & np.isfinite(shark_y_all)
            sharks = sharks.loc[shark_mask].copy()
        if not sharks.empty:
            sharks = sharks.sort_values(['agent_id'], kind='mergesort').reset_index(drop=True)
            shark_x = sharks['x'].to_numpy(dtype=float)
            shark_y = sharks['y'].to_numpy(dtype=float)
            shark_count = sharks.shape[0]
        else:
            shark_x = np.zeros(0)
            shark_y = np.zeros(0)
            shark_count = 0
        for comp_id in range(len(comp_keys)):
            root = comp_keys[comp_id][1]
            idx_list = comps[root]
            sum_x = 0.0
            sum_y = 0.0
            for idx in idx_list:
                sum_x = sum_x + float(fish_x[idx])
                sum_y = sum_y + float(fish_y[idx])
            count = float(len(idx_list))
            centroid_x = sum_x / count
            centroid_y = sum_y / count
            value = np.nan
            if shark_count > 0:
                best_distance = np.inf
                for k in range(shark_count):
                    dx = centroid_x - float(shark_x[k])
                    dy = centroid_y - float(shark_y[k])
                    distance = np.sqrt(dx * dx + dy * dy)
                    if distance < best_distance:
                        best_distance = float(distance)
                value = best_distance
            records.append({'step': step, 'component_id': comp_id, 'value': value})
    if len(records) == 0:
        return pd.DataFrame({
            'step': pd.Series([], dtype='int64'),
            'component_id': pd.Series([], dtype='int64'),
            'value': pd.Series([], dtype='float64')
        })
    out = pd.DataFrame(records)
    out['step'] = out['step'].astype('int64')
    out['component_id'] = out['component_id'].astype('int64')
    out['value'] = pd.to_numeric(out['value'], errors='coerce')
    out = out[['step', 'component_id', 'value']]
    out = out.sort_values(['step', 'component_id'], kind='mergesort').reset_index(drop=True)
    return out