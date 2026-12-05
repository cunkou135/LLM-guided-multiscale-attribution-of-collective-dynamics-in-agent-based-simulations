import pandas as pd

def compute_indicator(data, config):
    df = data['agent_states'][['run_id', 'step', 'agent_id', 'rel_sus']].copy()
    df = df[df['run_id'].notna() & df['step'].notna() & df['agent_id'].notna()].copy()
    df['rel_sus'] = pd.to_numeric(df['rel_sus'], errors='coerce')
    df = df[df['rel_sus'].notna()].copy()
    if df.empty:
        return pd.DataFrame(columns=['step', 'agent_id', 'relative_susceptibility'])
    df = df.sort_values(['run_id', 'step', 'agent_id']).reset_index(drop=True)
    out = df[['step', 'agent_id', 'rel_sus']].copy()
    out = out.rename(columns={'rel_sus': 'relative_susceptibility'})
    out = out[['step', 'agent_id', 'relative_susceptibility']].copy()
    return out