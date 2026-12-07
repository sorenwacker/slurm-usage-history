"""UTC times for tokens and stored records; datetime.utcnow() is deprecated since Python 3.12."""

from datetime import UTC, datetime


def utc_now() -> datetime:
    """The current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)


def parse_utc(text: str) -> datetime:
    """A stored ISO 8601 time as aware UTC; earlier versions stored naive UTC times without an offset."""
    parsed = datetime.fromisoformat(text)
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
