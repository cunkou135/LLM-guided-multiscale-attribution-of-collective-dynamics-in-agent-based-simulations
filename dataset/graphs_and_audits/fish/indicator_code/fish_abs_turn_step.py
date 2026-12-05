import numpy as np
import pandas as pd

def compute_indicator(data, config):
    df = data['agent_states'][['run_id', 'step', 'agent_id', 'role', 'heading']].copy()
    df = df[df['role'] == 'fish'].copy()
    df['step'] = pd.to_numeric(df['step'], errors='coerce')
    df['agent_id'] = pd.to_numeric(df['agent_id'], errors='coerce')
    df['heading'] = pd.to_numeric(df['heading'], errors='coerce')
    df = df.sort_values(['run_id', 'agent_id', 'step']).reset_index(drop=True)
    grouped = df.groupby(['run_id', 'agent_id'], sort=False)
    df['prev_step'] = grouped['step'].shift(1)
    df['prev_heading'] = grouped['heading'].shift(1)
    current_heading = df['heading']
    previous_heading = df['prev_heading']
    valid = (
        df['step'].notna()
        & df['agent_id'].notna()
        & df['prev_step'].notna()
        & current_heading.notna()
        & previous_heading.notna()
        & (df['step'] > 0)
        & ((df['step'] - df['prev_step']) == 1)
    )
    delta = np.arctan2(
        np.sin(current_heading - previous_heading),
        np.cos(current_heading - previous_heading)
    )
    df['value'] = np.where(valid, np.abs(delta), np.nan)
    return df[['step', 'agent_id', 'value']].copy()