from nc_suite.indicators import alarm_contact_degrees
import pandas as pd

def compute_indicator(data, config):
    contacts = data['contacts'][['run_id', 'step', 'event_type', 'agent_id']]
    return alarm_contact_degrees(contacts)
