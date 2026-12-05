from nc_suite.indicators import alarm_components
import numpy as np
import pandas as pd
from collections import Counter, defaultdict, deque


def compute_indicator(data, config):
    contacts = data['contacts'][['run_id', 'step', 'event_type', 'agent_id', 'partner_id']].copy()
    agent_states = data['agent_states'][['run_id', 'step', 'agent_id', 'role', 'fright']].copy()

    contacts = contacts[contacts['event_type'].eq('alarm_contact')].copy()
    contacts = contacts.dropna(subset=['run_id', 'step', 'agent_id', 'partner_id']).copy()

    output_columns = ['run_id', 'step', 'component_id', 'value']
    if contacts.empty:
        result = pd.DataFrame(columns=output_columns)
        result['component_id'] = result['component_id'].astype('int64')
        result['value'] = result['value'].astype('float64')
        return result

    states = agent_states[agent_states['role'].eq('fish')].copy()
    states = states[states['fright'].notna()].copy()
    states = states.drop_duplicates(subset=['run_id', 'step', 'agent_id'], keep='first').copy()

    records = []
    receiver_keys = ['run_id', 'step', 'agent_id']
    received = contacts[receiver_keys].drop_duplicates()
    observed = received.merge(states[receiver_keys + ['fright']], on=receiver_keys, how='inner')
    observed = {key: pd.Series(frame['fright'].to_numpy(), index=frame['agent_id'].to_numpy()) for key, frame in observed.groupby(['run_id','step'], sort=False)}
    for (run_id, step), group in contacts.groupby(['run_id', 'step'], sort=True, dropna=False):
        count, labels, vertices = alarm_components(group)
        output = pd.DataFrame({'component_id': range(count), 'value': np.full(count, np.nan)})
        if (run_id, step) in observed:
            fright = observed[(run_id, step)].reindex(vertices)
            counts = pd.DataFrame({'component_id': labels, 'fright': fright.to_numpy()}).dropna()
            values = counts.assign(social=counts['fright'].eq(2)).groupby('component_id')['social'].mean()
            output['value'] = values.reindex(output['component_id']).to_numpy()
        output = output.assign(run_id=run_id, step=step)
        records.append(output)
    result = pd.concat(records, ignore_index=True)
    result = result[output_columns].copy()
    result['component_id'] = result['component_id'].astype('int64')
    result['value'] = result['value'].astype('float64')
    return result