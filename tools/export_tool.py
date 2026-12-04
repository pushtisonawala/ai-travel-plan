from datetime import datetime, timedelta, timezone
import uuid


def create_itinerary_markdown(destination, start_date, end_date, itinerary, preferences):
    return (
        f"# Trip to {destination}\n\n"
        f"**Dates:** {start_date.isoformat()} to {end_date.isoformat()}\n\n"
        f"**Travel preferences:** {preferences}\n\n"
        f"## Itinerary\n\n{itinerary.strip()}\n"
    )


def _escape_ical(value):
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace("\r", "\\n")
    )


def _fold_ical_line(line):
    chunks = []
    current = ""
    current_size = 0
    for character in line:
        size = len(character.encode("utf-8"))
        if current_size + size > 75:
            chunks.append(current)
            current = " " + character
            current_size = 1 + size
        else:
            current += character
            current_size += size
    chunks.append(current)
    return "\r\n".join(chunks)


def create_calendar_event(destination, start_date, end_date, itinerary):
    if end_date < start_date:
        raise ValueError("Trip end date cannot be before its start date.")

    exclusive_end = end_date + timedelta(days=1)
    timestamp = datetime.now(timezone.utc)
    description = itinerary.strip() or f"Trip to {destination}"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//AI Travel Planner//Trip Calendar//EN",
        "CALSCALE:GREGORIAN",
        "BEGIN:VEVENT",
        f"UID:{uuid.uuid4()}@ai-travel-plan",
        f"DTSTAMP:{timestamp.strftime('%Y%m%dT%H%M%SZ')}",
        f"DTSTART;VALUE=DATE:{start_date.strftime('%Y%m%d')}",
        f"DTEND;VALUE=DATE:{exclusive_end.strftime('%Y%m%d')}",
        f"SUMMARY:{_escape_ical(f'Trip to {destination}')}",
        f"DESCRIPTION:{_escape_ical(description)}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(_fold_ical_line(line) for line in lines) + "\r\n"
