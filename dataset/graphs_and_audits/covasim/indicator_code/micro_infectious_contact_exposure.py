import pandas as pd
import numpy as np

def compute_indicator(data, config):
    agents = data['agent_states'][['run_id', 'step', 'agent_id', 'infectious']].copy()
    contacts = data['contacts'][['run_id', 'step', 'agent_id', 'partner_id', 'layer']].copy()

    agents = agents.dropna(subset=['run_id', 'step', 'agent_id']).copy()
    if agents.empty:
        out = pd.DataFrame(columns=['step', 'agent_id', 'value'])
        out['step'] = out['step'].astype('int64')
        out['agent_id'] = out['agent_id'].astype('int64')
        out['value'] = out['value'].astype('float64')
        return out

    agents['run_id'] = agents['run_id'].astype('str')
    agents['step'] = agents['step'].astype('int64')
    agents['agent_id'] = agents['agent_id'].astype('int64')
    agents['infectious'] = agents['infectious'].fillna(False).astype('bool')

    agent_status = agents.groupby(
        ['run_id', 'step', 'agent_id'], as_index=False
    )['infectious'].any()
    agent_status['infectious'] = agent_status['infectious'].fillna(False).astype('bool')

    result = agent_status[['run_id', 'step', 'agent_id']].copy()
    result['value'] = 0.0

    contacts = contacts.dropna(
        subset=['run_id', 'step', 'agent_id', 'partner_id', 'layer']
    ).copy()
    contacts = contacts[contacts['layer'].isin(['h', 's', 'w', 'c'])].copy()
    contacts = contacts[contacts['agent_id'] != contacts['partner_id']].copy()

    if not contacts.empty:
        contacts['run_id'] = contacts['run_id'].astype('str')
        contacts['step'] = contacts['step'].astype('int64')
        contacts['agent_id'] = contacts['agent_id'].astype('int64')
        contacts['partner_id'] = contacts['partner_id'].astype('int64')

        edges = contacts[['run_id', 'step', 'agent_id', 'partner_id']].copy()
        a = edges['agent_id'].to_numpy()
        b = edges['partner_id'].to_numpy()
        edges['u'] = np.where(a <= b, a, b)
        edges['v'] = np.where(a <= b, b, a)
        edges = edges[['run_id', 'step', 'u', 'v']].drop_duplicates(
            subset=['run_id', 'step', 'u', 'v']
        )

        agent_keys = result[['run_id', 'step', 'agent_id']].drop_duplicates()
        edges = edges.merge(
            agent_keys.rename(columns={'agent_id': 'u'}),
            on=['run_id', 'step', 'u'],
            how='inner'
        )
        edges = edges.merge(
            agent_keys.rename(columns={'agent_id': 'v'}),
            on=['run_id', 'step', 'v'],
            how='inner'
        )

        inf = agent_status.loc[
            agent_status['infectious'], ['run_id', 'step', 'agent_id']
        ].copy()
        inf = inf.rename(columns={'agent_id': 'infectious_id'})

        if not edges.empty and not inf.empty:
            exp_v = edges.merge(
                inf.rename(columns={'infectious_id': 'v'}),
                on=['run_id', 'step', 'v'],
                how='inner'
            )
            exp_v = exp_v[['run_id', 'step', 'u', 'v']].rename(
                columns={'u': 'agent_id', 'v': 'infectious_id'}
            )

            exp_u = edges.merge(
                inf.rename(columns={'infectious_id': 'u'}),
                on=['run_id', 'step', 'u'],
                how='inner'
            )
            exp_u = exp_u[['run_id', 'step', 'v', 'u']].rename(
                columns={'v': 'agent_id', 'u': 'infectious_id'}
            )

            exposures = pd.concat([exp_v, exp_u], ignore_index=True)
            if not exposures.empty:
                counts = exposures.groupby(
                    ['run_id', 'step', 'agent_id'], as_index=False
                )['infectious_id'].nunique()
                counts = counts.rename(columns={'infectious_id': 'exposure_count'})
                result = result.merge(
                    counts, on=['run_id', 'step', 'agent_id'], how='left'
                )
                result['value'] = result['exposure_count'].fillna(0.0).astype('float64')
                result = result.drop(columns=['exposure_count'])

    result = result.sort_values(['run_id', 'step', 'agent_id']).reset_index(drop=True)
    result['value'] = result['value'].astype('float64')
    return result[['step', 'agent_id', 'value']]
