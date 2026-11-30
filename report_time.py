"""Display saved run timestamps consistently in India time."""
from datetime import datetime, timedelta, timezone

INDIA = timezone(timedelta(hours=5, minutes=30))
TIME_HEADER = 'Date & time (IST)'
EXCEL_TIME_FORMAT = 'dd-mmm-yyyy" / "hh:mm:ss AM/PM" IST"'
DISPLAY_TIME_FORMAT = '%d-%b-%Y / %I:%M:%S %p IST'


def ist_datetime(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(INDIA)


def excel_time(value):
    # Excel stores a local clock value without timezone information.
    return ist_datetime(value).replace(tzinfo=None)


def format_ist(value):
    return ist_datetime(value).strftime(DISPLAY_TIME_FORMAT)
