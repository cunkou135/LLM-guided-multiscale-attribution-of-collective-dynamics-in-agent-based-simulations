from nc_suite.indicators import measure

def compute_indicator(data, config):
    frame = data['events'][['step', 'event_type', 'partner_id']].copy()
    return measure('daily_new_infections', frame, config)
