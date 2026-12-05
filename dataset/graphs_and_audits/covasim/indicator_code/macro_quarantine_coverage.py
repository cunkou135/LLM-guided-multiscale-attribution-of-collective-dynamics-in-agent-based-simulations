import pandas as pd


def compute_indicator(data, config):
    model_states = data['model_states'][['run_id', 'step', 'agent_id', 'population', 'quarantined']].copy()
    base = model_states[['run_id', 'step']].drop_duplicates().copy()
    system_rows = model_states[model_states['agent_id'].isna()][['run_id', 'step', 'population', 'quarantined']].copy()
    system_rows = system_rows.drop_duplicates(subset=['run_id', 'step'], keep='first')
    out = base.merge(system_rows, on=['run_id', 'step'], how='left')
    population = out['population'].astype(float)
    quarantined = out['quarantined'].astype(float)
    out['quarantine_coverage'] = quarantined / population.where(population > 0)
    out = out[['run_id', 'step', 'quarantine_coverage']].copy()
    out = out.sort_values(['run_id', 'step'])
    return out[['run_id', 'step', 'quarantine_coverage']]