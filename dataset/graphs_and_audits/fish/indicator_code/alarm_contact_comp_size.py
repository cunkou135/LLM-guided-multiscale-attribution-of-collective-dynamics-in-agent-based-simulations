from nc_suite.indicators import alarm_components
import pandas as pd

def compute_indicator(data, config):
    contacts = data['contacts'][['run_id', 'step', 'event_type', 'agent_id', 'partner_id']].copy()
    alarm = contacts.loc[contacts['event_type'].eq('alarm_contact')].copy()
    output_columns = ['step', 'component_id', 'value']
    if alarm.empty:
        return pd.DataFrame(columns=output_columns)
    records = []
    for (run_id, step), group in alarm.groupby(['run_id', 'step'], sort=False):
        count, labels, vertices = alarm_components(group)
        components = pd.DataFrame({'label': labels, 'vertex': vertices}).groupby('label')['vertex']
        for vertex, size in zip(components.min(), components.size()):
            records.append({'run_id': run_id, 'step': step, 'component_id': vertex, 'value': size})
    result = pd.DataFrame(records, columns=['run_id', 'step', 'component_id', 'value'])
    if result.empty:
        return pd.DataFrame(columns=output_columns)
    result = result.sort_values(['run_id', 'step', 'component_id']).reset_index(drop=True)
    return result[['step', 'component_id', 'value']].copy()