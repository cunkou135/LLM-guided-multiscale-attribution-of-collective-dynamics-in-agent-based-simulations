from nc_suite.indicators import spatial_spacing_cv
import numpy as np
import pandas as pd
from collections import deque
from math import sqrt

def compute_indicator(data, config):
    states = data['agent_states'][['run_id', 'step', 'agent_id', 'role', 'x', 'y']].copy()
    states['x'] = pd.to_numeric(states['x'], errors='coerce')
    states['y'] = pd.to_numeric(states['y'], errors='coerce')
    states['step'] = pd.to_numeric(states['step'], errors='coerce')
    states = states[states['role'].eq('fish').fillna(False)].copy()
    states = states.dropna(subset=['run_id', 'step', 'x', 'y']).copy()
    states = states[np.isfinite(states['x']) & np.isfinite(states['y'])].copy()
    radius = config.get('analysis_spatial_link_radius', 1.0)
    records = []
    for (run_id, step), group in states.groupby(['run_id', 'step'], sort=True):
        group = group.sort_values(['agent_id', 'x', 'y'], na_position='last').copy()
        coords = group[['x', 'y']].to_numpy()
        for component, value in enumerate(spatial_spacing_cv(coords, radius)):
            records.append((run_id, step, component, value))
    result = pd.DataFrame(records, columns=['run_id', 'step', 'component_id', 'value'])
    if result.shape[0] > 0:
        result = result.sort_values(['run_id', 'step', 'component_id']).reset_index(drop=True)
    result = result.drop(columns=['run_id'])
    return result