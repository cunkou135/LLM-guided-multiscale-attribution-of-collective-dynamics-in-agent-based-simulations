from nc_suite.indicators import spatial_components_from_coords, spatial_pair_counts
import numpy as np
import pandas as pd

def compute_indicator(data, config):
    radius = float(config.get('analysis_spatial_link_radius', 1.0))
    radius_sq = radius * radius
    states = data['agent_states'][['run_id', 'step', 'agent_id', 'role', 'x', 'y']].copy()
    states['step'] = pd.to_numeric(states['step'], errors='coerce')
    states['x'] = pd.to_numeric(states['x'], errors='coerce')
    states['y'] = pd.to_numeric(states['y'], errors='coerce')
    states = states.loc[states['role'].eq('fish')].copy()
    states = states.dropna(subset=['run_id', 'step', 'agent_id', 'x', 'y']).copy()
    states = states.loc[np.isfinite(states['x'].to_numpy(dtype=float)) & np.isfinite(states['y'].to_numpy(dtype=float))].copy()
    states = states.drop_duplicates(subset=['run_id', 'step', 'agent_id'], keep='last').copy()

    rows = []
    next_component_id = 0
    for _, run_df in states.groupby('run_id', sort=True):
        previous_step = None
        previous = None
        for step, frame in run_df.groupby('step', sort=True):
            frame = frame.sort_values('agent_id')
            ids = frame['agent_id'].to_numpy()
            _, labels = spatial_components_from_coords(frame[['x','y']].to_numpy(dtype=float),
                                                         abs(radius), 'squared')
            if step > 0 and previous_step == step - 1:
                sizes, counts = spatial_pair_counts(ids, labels, previous)
                for label in np.flatnonzero(sizes >= 2):
                    count = int(sizes[label])
                    rows.append({'step': step, 'component_id': next_component_id,
                                 'value': int(counts[label]) / (count * (count - 1) // 2)})
                    next_component_id += 1
            previous = dict(zip(ids, labels))
            previous_step = step
    result = pd.DataFrame(rows, columns=['step', 'component_id', 'value'])
    result['step'] = pd.to_numeric(result['step'], errors='coerce')
    result['component_id'] = pd.to_numeric(result['component_id'], errors='coerce').astype('int64')
    result['value'] = pd.to_numeric(result['value'], errors='coerce')
    return result