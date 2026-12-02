"""CSV import intent establishes data observation, not automation authority."""

CSV_IMPORT_POLICY_VERSION = 'csv-observations-only-v2'
CSV_IMPORT_ACTIVATION_STATE = 'NOT_STARTED_CSV_IMPORT'


def is_csv_creation(event_type, payload):
    """Recognize historical CSV creation facts without rewriting their history."""
    return event_type == 'LeadCreated' and str(payload.get('source') or '').strip().upper() == 'CSV'
