import numpy as np
import pandas as pd

def compute_indicator(data, config):
    df = data['agent_states'][['run_id', 'step', 'agent_id', 'exposed', 'infectious', 'symptomatic', 'severe', 'critical', 'recovered', 'dead']].copy()
    df['ever_infected'] = (
        df['exposed'].fillna(False).astype(bool)
        | df['infectious'].fillna(False).astype(bool)
        | df['symptomatic'].fillna(False).astype(bool)
        | df['severe'].fillna(False).astype(bool)
        | df['critical'].fillna(False).astype(bool)
        | df['recovered'].fillna(False).astype(bool)
        | df['dead'].fillna(False).astype(bool)
    ).astype(int)
    agents = df[df['agent_id'].notna()].copy()
    if agents.empty:
        per_agent = pd.DataFrame(columns=['run_id', 'step', 'agent_id', 'ever_infected'])
    else:
        per_agent = (
            agents.groupby(['run_id', 'step', 'agent_id'], dropna=False)['ever_infected']
            .max()
            .reset_index()
        )
    if per_agent.empty:
        counts = pd.DataFrame(columns=['run_id', 'step', 'total_infected', 'population'])
    else:
        total_infected = (
            per_agent.groupby(['run_id', 'step'], dropna=False)['ever_infected']
            .sum()
            .reset_index()
            .rename(columns={'ever_infected': 'total_infected'})
        )
        population = (
            per_agent.groupby(['run_id', 'step'], dropna=False)
            .size()
            .to_frame('population')
            .reset_index()
        )
        counts = total_infected.merge(population, on=['run_id', 'step'], how='outer')
    all_groups = df[['run_id', 'step']].drop_duplicates()
    result = all_groups.merge(counts, on=['run_id', 'step'], how='left')
    result['population'] = result['population'].fillna(0)
    result['total_infected'] = result['total_infected'].fillna(0)
    result['cumulative_infection_fraction'] = np.nan
    mask = result['population'] > 0
    result.loc[mask, 'cumulative_infection_fraction'] = (
        result.loc[mask, 'total_infected'] / result.loc[mask, 'population']
    )
    result = result.sort_values(['run_id', 'step']).reset_index(drop=True)
    out = result[['step', 'cumulative_infection_fraction']].copy()
    return out