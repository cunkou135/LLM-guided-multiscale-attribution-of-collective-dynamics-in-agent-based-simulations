from nc_suite.indicators import measure

def compute_indicator(data, config):
    frame = data['model_states'][['step', 'infectious']].copy()
    return measure('active_infectious_load', frame, config)
