import json, re, urllib.request, html
from datetime import datetime, date, timedelta, time
from zoneinfo import ZoneInfo
from icalendar import Calendar
import recurring_ical_events
from pathlib import Path

ZONE = ZoneInfo("America/New_York")
URL = "https://calendar.google.com/calendar/ical/theacademyvumc%40gmail.com/public/basic.ics"
# Explicit title allowlist; only sanitized family-facing descriptions and known locations.
RULES = [
    (r"chapel", "Academy Chapel"),
    (r"(academy closed|closed for christmas break)", "Academy Closed"),
    (r"(holiday spirit week( and parties)?|halloween spirit week|spirit week)", "Spirit Week"),
    (r"(valentines classroom parties|st\. patrick day parties|halloween parties)", "Classroom Celebrations"),
    (r"easter egg hunt", "Easter Egg Hunt"),
    (r"veterans day program", "Veterans Day Program"),
    (r"ice cream sundaes with (mom|dad and grandfathers)", "Family Ice Cream Celebration"),
    (r"trick or treat", "Trick or Treat"),
]
def local(value):
    if isinstance(value, datetime):
        return value.replace(tzinfo=ZONE) if value.tzinfo is None else value.astimezone(ZONE)
    return datetime.combine(value, time.min, ZONE)

today = datetime.now(ZONE).date()
with urllib.request.urlopen(URL, timeout=30) as response:
    calendar = Calendar.from_ical(response.read())
events = []
seen = set()
for event in recurring_ical_events.of(calendar).between(today, today + timedelta(days=180)):
    if str(event.get("STATUS", "")).upper() == "CANCELLED" or str(event.get("CLASS", "")).upper() in ("PRIVATE", "CONFIDENTIAL"):
        continue
    raw = str(event.get("SUMMARY", "")).strip().casefold()
    title = next((label for pattern, label in RULES if re.fullmatch(pattern, raw)), None)
    if not title:
        continue
    start = event.decoded("DTSTART")
    end = event.decoded("DTEND") if "DTEND" in event else start
    all_day = not isinstance(start, datetime)
    s, e = local(start), local(end)
    if all_day and e <= s:
        e = s + timedelta(days=1)
    if e <= datetime.combine(today, time.min, ZONE):
        continue
    key = (title, s.isoformat())
    if key in seen:
        continue
    seen.add(key)
    label = s.strftime("%a, %b %d").replace(" 0", " ")
    if all_day and (e.date() - s.date()).days > 1:
        label += " – " + (e - timedelta(days=1)).strftime("%b %d").replace(" 0", " ")
    description = html.unescape(re.sub(r"<[^>]*>", "", re.sub(r"(?i)<br\\s*/?>|</p>", "\\n", str(event.get("DESCRIPTION", ""))))).strip()
    # Fail closed for links, contact details, meeting credentials or sensitive topics.
    if re.search(r"(?i)https?://|www\\.|@|\\b(?:zoom|passcode|password|meeting id|student name|medical|billing|interview|confidential|private|phone number)\\b|\\b\\d{3}[-. ]?\\d{3}[-. ]?\\d{4}\\b", description):
        description = ""
    location_raw = str(event.get("LOCATION", "")).strip().casefold()
    location = "The Academy at VUMC" if location_raw == "vumc" or location_raw.startswith("versailles united methodist church") else ""
    if title == "Academy Closed":
        location = ""
    events.append({"description": description[:1200], "location": location, "title": title, "startISO": s.isoformat(), "endISO": e.isoformat(), "dateShort": label, "time": "" if all_day else s.strftime("%I:%M %p").lstrip("0") + (" – " + e.strftime("%I:%M %p").lstrip("0") if e > s else "")})
events.sort(key=lambda e: e["startISO"])
Path("academy-events.json").write_text(json.dumps({"ok": True, "events": events}, indent=2) + "\n", encoding="utf-8")
