from nc_suite.indicators import measure

def compute_indicator(data, config):
    frame = data['agent_states'][['step', 'role', 'fright']].copy()
    return measure('startled_fraction', frame, config)
