from app.config import get_settings

SESSION_PREP_TABLE = "SESSION-PREP"
SESSION_HISTORY_TABLE = "SESSION-HISTORY"

GSI1_NAME = "GSI1"


def get_prep_table_name() -> str:
    return get_settings().session_prep_table


def get_history_table_name() -> str:
    return get_settings().session_history_table
