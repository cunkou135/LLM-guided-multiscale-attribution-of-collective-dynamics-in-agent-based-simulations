import pandas as pd

def compute_indicator(data, config):
    agent_states = data['agent_states'][['run_id', 'step', 'agent_id']].copy()
    events = data['events'][['run_id', 'step', 'partner_id']].copy()

    agent_states = agent_states[agent_states['run_id'].notna() & agent_states['step'].notna() & agent_states['agent_id'].notna()].copy()
    events = events[events['run_id'].notna() & events['step'].notna() & events['partner_id'].notna()].copy()

    agent_states['step'] = agent_states['step'].astype('int64')
    events['step'] = events['step'].astype('int64')

    agent_obs = agent_states[['run_id', 'step', 'agent_id']].drop_duplicates()
    agent_obs = agent_obs.sort_values(['run_id', 'step', 'agent_id']).reset_index(drop=True)

    output_columns = ['agent_id', 'step', 'value']
    if agent_obs.empty:
        return pd.DataFrame(columns=output_columns)

    if events.empty:
        event_counts = pd.DataFrame(columns=['run_id', 'step', 'partner_id', 'event_count'])
    else:
        event_counts = events.groupby(['run_id', 'step', 'partner_id'], as_index=False).size()
        event_counts = event_counts.rename(columns={'size': 'event_count'})
        event_counts['event_count'] = event_counts['event_count'].astype('int64')
        event_counts = event_counts.sort_values(['run_id', 'partner_id', 'step']).reset_index(drop=True)

    result_parts = []
    for run_value, run_obs in agent_obs.groupby('run_id', sort=False):
        if event_counts.empty:
            run_events = event_counts
        else:
            run_events = event_counts[event_counts['run_id'] == run_value]
        for agent_value, agent_rows in run_obs.groupby('agent_id', sort=False):
            observed_steps = agent_rows['step'].drop_duplicates().sort_values().tolist()
            if run_events.empty:
                values = [0 for _ in observed_steps]
            else:
                agent_events = run_events[run_events['partner_id'] == agent_value][['step', 'event_count']]
                agent_events = agent_events.sort_values('step')
                if agent_events.empty:
                    values = [0 for _ in observed_steps]
                else:
                    event_steps = agent_events['step'].tolist()
                    event_values = agent_events['event_count'].tolist()
                    event_index = 0
                    running_total = 0
                    values = []
                    for observed_step in observed_steps:
                        while event_index < len(event_steps) and event_steps[event_index] <= observed_step:
                            running_total = running_total + event_values[event_index]
                            event_index = event_index + 1
                        values.append(running_total)
            result_parts.append(pd.DataFrame({
                'step': observed_steps,
                'agent_id': [agent_value] * len(observed_steps),
                'value': values
            }))

    if len(result_parts) == 0:
        return pd.DataFrame(columns=output_columns)
    result = pd.concat(result_parts, ignore_index=True)
    result = result.sort_values(['step', 'agent_id']).reset_index(drop=True)
    result = result[output_columns]
    return result