from nc_suite.indicators import nearest_fish_distances
import numpy as np
import pandas as pd


def compute_indicator(data, config):
    fish = data['agent_states'][['run_id', 'step', 'agent_id', 'role', 'x', 'y']].copy()
    fish = fish.loc[fish['role'] == 'fish'].copy()
    fish['x'] = pd.to_numeric(fish['x'], errors='coerce')
    fish['y'] = pd.to_numeric(fish['y'], errors='coerce')
    blocks = []
    for (run_id, step), group in fish.groupby(['run_id', 'step'], sort=False):
        coordinates = group[['x', 'y']].to_numpy(dtype=float)
        ids = group['agent_id'].to_numpy()
        blocks.append(pd.DataFrame({'step': step, 'agent_id': ids,
                                    'value': nearest_fish_distances(coordinates, ids)}))
    out = pd.concat(blocks, ignore_index=True) if blocks else pd.DataFrame(columns=['step', 'agent_id', 'value'])
    out['value'] = pd.to_numeric(out['value'], errors='coerce')
    return out