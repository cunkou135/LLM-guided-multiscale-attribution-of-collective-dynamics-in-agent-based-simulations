import numpy as np
import pandas as pd

def compute_indicator(data, config):
    df = data['agent_states'][['run_id', 'step', 'agent_id', 'role', 'fright']].copy()
    df = df.loc[df['role'] == 'fish'].copy()
    df['value'] = np.nan
    df['value'] = df['value'].astype('float64')
    fright_num = pd.to_numeric(df['fright'], errors='coerce')
    valid = fright_num.notna()
    df.loc[valid, 'value'] = (fright_num.loc[valid] == 2).astype('float64')
    out = df[['agent_id', 'step', 'value']].copy()
    return out