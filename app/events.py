import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo


MALAYSIA_TZ = ZoneInfo("Asia/Kuala_Lumpur")


class InvalidEvent(ValueError):
    """Raised when an incoming event is invalid."""


@dataclass(frozen=True)
class CompanyData:
    company_name: str
    nature_of_business: str | None
    industry: str | None
    state: str | None


@dataclass(frozen=True)
class CompanyEvent:
    event_type: str
    registration_number: str
    updated_at: datetime
    data: CompanyData | None


def normalize_registration(value: object) -> str:
    if not isinstance(value, str):
        raise InvalidEvent("Missing or invalid registration number")

    value = value.strip().upper()

    if not re.fullmatch(r"SYN-[0-9]{6}", value):
        raise InvalidEvent("Invalid registration number format")

    return value


def normalize_timestamp(value: object) -> datetime:
    try:
        if type(value) is int:
            # Unix timestamp in milliseconds.
            timestamp = (
                datetime(1970, 1, 1, tzinfo=UTC)
                + timedelta(milliseconds=value)
            )

        elif isinstance(value, str):
            if "T" not in value:
                raise ValueError("Expected a full timestamp")

            timestamp = datetime.fromisoformat(value)

        else:
            raise ValueError("Unsupported timestamp type")

        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=MALAYSIA_TZ)

        return timestamp.astimezone(UTC)

    except (ValueError, OverflowError) as exc:
        raise InvalidEvent("Missing or invalid timestamp") from exc


def normalize_text(
    value: object, field: str
) -> str | None:
    if value is None:
        return None

    if not isinstance(value, str):
        raise InvalidEvent(f"Invalid text field: {field}")

    return value.strip() or None


def parse_event(payload: bytes | str) -> CompanyEvent:
    try:
        event = json.loads(payload)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise InvalidEvent("Malformed JSON") from exc

    if not isinstance(event, dict):
        raise InvalidEvent("Event must be a JSON object")

    event_type = event.get("type")

    if event_type not in (
        "company-upserted",
        "company-struck-off",
    ):
        raise InvalidEvent("Unknown event type")

    registration = normalize_registration(
        event.get("registrationNumber")
    )

    updated_at = normalize_timestamp(
        event.get("updatedAt")
    )

    if event_type == "company-struck-off":
        return CompanyEvent(
            event_type=event_type,
            registration_number=registration,
            updated_at=updated_at,
            data=None,
        )

    data = event.get("data")

    if not isinstance(data, dict):
        raise InvalidEvent("Missing or invalid company data")

    company_name = normalize_text(
        data.get("companyName"), "companyName"
    )

    if not company_name:
        raise InvalidEvent("Missing company name")

    state = normalize_text(data.get("state"), "state")

    company_data = CompanyData(
        company_name=company_name,
        nature_of_business=normalize_text(
            data.get("natureOfBusiness"),
            "natureOfBusiness",
        ),
        industry=normalize_text(
            data.get("industry"), "industry"
        ),
        state=state.title() if state else None,
    )

    return CompanyEvent(
        event_type=event_type,
        registration_number=registration,
        updated_at=updated_at,
        data=company_data,
    )