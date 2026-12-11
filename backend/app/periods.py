import re
from calendar import monthrange
from datetime import date

FRENCH_MONTHS = {
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4,
    "mai": 5, "juin": 6, "juillet": 7, "août": 8, "aout": 8,
    "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12,
}
PERIOD_TOKEN = re.compile(
    r"(?P<iso_date>(?<![\w-])[0-9]{4}-[0-9]{2}-[0-9]{2}(?![\w-]))"
    rf"|\b(?P<month>{'|'.join(FRENCH_MONTHS)})\s+(?P<year>[0-9]{{4}})\b"
)


def parse_period(start_date: str, end_date: str) -> tuple[date, date]:
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)
    if start.isoformat() != start_date or end.isoformat() != end_date:
        raise ValueError("Dates must use the YYYY-MM-DD format.")
    if end < start:
        raise ValueError("The end date must be on or after the start date.")
    return start, end


def requested_periods(text: str) -> list[tuple[str, str]]:
    text = text.casefold()
    tokens = list(PERIOD_TOKEN.finditer(text))
    if any(token["month"] for token in tokens) and re.search(r"[0-9]", PERIOD_TOKEN.sub("", text)):
        return []

    periods = []
    pending_start = None
    try:
        for token in tokens:
            if iso_date := token["iso_date"]:
                if pending_start is None:
                    pending_start = iso_date
                    continue
                parse_period(pending_start, iso_date)
                periods.append((pending_start, iso_date))
                pending_start = None
                continue

            if pending_start is not None:
                return []
            month, year = FRENCH_MONTHS[token["month"]], int(token["year"])
            start = date(year, month, 1)
            end = date(year, month, monthrange(year, month)[1])
            periods.append((start.isoformat(), end.isoformat()))
    except ValueError:
        return []
    return periods if pending_start is None and len(periods) <= 2 else []


def period_arguments(periods: list[tuple[str, str]]) -> dict[str, str]:
    if len(periods) == 1:
        start_date, end_date = periods[0]
        return {"start_date": start_date, "end_date": end_date}

    (first_start, first_end), (second_start, second_end) = periods
    return {
        "first_start_date": first_start,
        "first_end_date": first_end,
        "second_start_date": second_start,
        "second_end_date": second_end,
    }
