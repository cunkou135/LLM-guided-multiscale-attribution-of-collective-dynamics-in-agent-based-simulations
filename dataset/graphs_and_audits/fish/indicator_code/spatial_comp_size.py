from nc_suite.indicators import spatial_components_from_coords
import math
import pandas as pd

def compute_indicator(data, config):
    radius_value = config.get('analysis_spatial_link_radius', 1.0)
    link_radius = 1.0 if radius_value is None else float(radius_value)

    df = data['agent_states'][['run_id', 'step', 'agent_id', 'role', 'x', 'y']].copy()
    df = df.loc[df['role'].eq('fish')].copy()

    records = []
    for (run_id, step), group in df.groupby(['run_id', 'step'], sort=False):
        ids = group['agent_id'].to_numpy()
        coords = group[['x', 'y']].to_numpy(dtype=float)
        n = ids.size
        if n == 0:
            continue

        _, labels = spatial_components_from_coords(coords, link_radius)
        comps = {}
        for i, label in enumerate(labels):
            if label not in comps:
                comps[label] = []
            comps[label].append(i)
        for component in comps.values():
            component_id = min(ids[k] for k in component)
            records.append({'run_id': run_id, 'step': step, 'component_id': component_id, 'value': float(len(component))})

    out = pd.DataFrame(records, columns=['run_id', 'step', 'component_id', 'value'])
    if not out.empty:
        out = out.sort_values(['run_id', 'step', 'component_id']).reset_index(drop=True)
    out = out[['step', 'component_id', 'value']]
    return out