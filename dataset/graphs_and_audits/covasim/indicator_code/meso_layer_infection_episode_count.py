import numpy as np
import pandas as pd

def compute_indicator(data, config):
    W = int(config.get('layer_episode_window_steps', 7))
    layers = ['h', 's', 'w', 'c']

    ev = data['events'][['run_id', 'step', 'partner_id', 'layer']].copy()
    ev['step'] = pd.to_numeric(ev['step'], errors='coerce')
    ev = ev[ev['run_id'].notna() & ev['step'].notna()].copy()
    if ev.empty:
        return pd.DataFrame(columns=['run_id', 'step', 'layer', 'value'])
    ev['step'] = ev['step'].astype(np.int64)
    ev = ev[ev['step'] >= 0].copy()
    if ev.empty:
        return pd.DataFrame(columns=['run_id', 'step', 'layer', 'value'])

    valid = ev[ev['partner_id'].notna() & ev['layer'].isin(layers)].copy()
    run_ids = ev['run_id'].drop_duplicates().tolist()
    frames = []
    for rid in run_ids:
        run_all = ev[ev['run_id'] == rid]
        max_step = int(run_all['step'].max())
        if max_step < 0:
            continue
        steps_out = np.arange(0, max_step + 1, dtype=np.int64)
        run_valid = valid[valid['run_id'] == rid]
        for L in layers:
            counts = run_valid[run_valid['layer'] == L].groupby('step').size()
            counts = counts.reindex(steps_out, fill_value=0).astype(np.int64)
            cum = counts.cumsum()
            shifted = cum.shift(W).fillna(0).astype(np.int64)
            windowed = cum - shifted
            vals = windowed.to_numpy().astype(np.int64)
            frames.append(pd.DataFrame({'run_id': rid, 'step': steps_out, 'layer': L, 'value': vals}))
    if len(frames) == 0:
        return pd.DataFrame(columns=['run_id', 'step', 'layer', 'value'])
    out = pd.concat(frames, ignore_index=True)
    layer_order = {'h': 0, 's': 1, 'w': 2, 'c': 3}
    out['_layer_order'] = [layer_order[x] for x in out['layer'].tolist()]
    out = out.sort_values(['run_id', 'step', '_layer_order']).drop(columns=['_layer_order']).reset_index(drop=True)
    return out[['run_id', 'step', 'layer', 'value']]