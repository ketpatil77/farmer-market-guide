from datetime import UTC, datetime


def parse_utc_timestamp(value: str | None) -> datetime | None:
    """Normalize ISO timestamps to the store's legacy timezone-naive UTC."""
    if not value:
        return None
    try:
        timestamp = datetime.fromisoformat(value)
        if timestamp.tzinfo is not None:
            return timestamp.astimezone(UTC).replace(tzinfo=None)
        return timestamp
    except (ValueError, OverflowError):
        return None
