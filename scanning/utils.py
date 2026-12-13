import datetime

from django.utils.dateparse import parse_date, parse_datetime, parse_time


def parse_scan_datetime(date_value, time_value):
    """The confirmed scan file (Z1-R3A1.csv) carries a full timestamp in
    Date (e.g. "2026-06-26 22:55:52") with Time usually blank — but handles
    a plain date + separate time too, and a native datetime/date object if
    the source was xlsx rather than csv."""
    if isinstance(date_value, datetime.datetime):
        return date_value
    if isinstance(date_value, datetime.date):
        return datetime.datetime.combine(date_value, datetime.time())
    if not date_value:
        return None

    text = str(date_value).strip()
    dt = parse_datetime(text)
    if dt:
        return dt

    date_part = parse_date(text)
    if not date_part:
        return None
    time_part = parse_time(str(time_value).strip()) if time_value else None
    return datetime.datetime.combine(date_part, time_part or datetime.time())
