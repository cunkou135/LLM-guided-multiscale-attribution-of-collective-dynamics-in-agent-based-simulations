from nc_suite.indicators import measure

def compute_indicator(data, config):
    frame = data['agent_states'][['step', 'role', 'heading']].copy()
    return measure('global_polarization', frame, config)
