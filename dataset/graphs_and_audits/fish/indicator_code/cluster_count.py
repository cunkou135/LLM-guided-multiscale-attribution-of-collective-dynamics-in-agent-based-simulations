from nc_suite.indicators import measure

def compute_indicator(data, config):
    frame = data['agent_states'][['step', 'role', 'x', 'y']].copy()
    return measure('cluster_count', frame, config)
