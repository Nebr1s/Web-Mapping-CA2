"""Today's opening hours ("10am–8pm") from OpenStreetMap's opening_hours tag, e.g. "Mo-Fr 08:00-18:00; Sa 10:00-16:00; Su off".

Handles the forms used by most Dublin venues: day lists and ranges (Mo-Fr, Sa,Su, Fr-Mo), several time slots
(12:00-14:30,17:00-22:00), times past midnight (17:00-02:00), "off"/"closed", "24/7", open-ended "22:00+" (read as
22:00), and rules separated by ";" or by "," before a day. Public/school holiday rules (PH, SH) are ignored.
Anything else (months, weeks, sunrise, comments, ...) returns None, and the app shows no hours for that place.
Full spec: https://wiki.openstreetmap.org/wiki/Key:opening_hours
"""
import re
from datetime import datetime
from zoneinfo import ZoneInfo

DAYS = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]  # index = Python's weekday()
HOLIDAYS = {"PH", "SH"}
DUBLIN = ZoneInfo("Europe/Dublin")
# A new rule starts after ";", or after a time/"off" followed by "," and a day name ("Mo-Th 12:00-23:00, Fr 12:00-01:00").
# The lookbehind keeps day lists like "Sa,Su" or "PH,Mo-Su" together.
RULE_SPLIT = re.compile(r";|(?<=[0-9+f]),\s*(?=(?:Mo|Tu|We|Th|Fr|Sa|Su|PH|SH)\b)")
TIME_RANGE = re.compile(r"(\d\d):(\d\d)-(\d\d):(\d\d)\+?")


def parse(spec):
    """{weekday: [(start, end) in minutes from that day's midnight]}, or None if the tag can't be read.
    An end past 1440 runs into the next day. Days no rule mentions are closed."""
    spec = spec.strip()
    if spec == "24/7":
        return {day: [(0, 1440)] for day in range(7)}
    week = {}
    for rule in RULE_SPLIT.split(spec):
        rule = rule.strip()
        if not rule:
            continue
        rule = re.sub(r"(?<=[a-z]),\s+(?=[A-Z])", ",", rule)  # "Sa, Su" -> "Sa,Su" (a common variant)
        # Day names start with a capital ("Mo-Fr 09:00-17:00"); a rule without them applies to every day ("off")
        has_days = rule[0].isupper()
        if has_days and " " not in rule:
            return None  # days without times, e.g. "Mo-Fr"
        days_part, times_part = rule.split(" ", 1) if has_days else (None, rule)
        days = range(7) if days_part is None else parse_days(days_part)
        if days is None:
            return None
        intervals = parse_times(times_part.strip())
        if intervals is None:
            return None
        for day in days:  # a later rule replaces earlier ones for the days it names
            week[day] = intervals
    return week


def parse_days(text):
    """"Mo-Fr,Su" -> [0, 1, 2, 3, 4, 6]; holiday codes are skipped; None if anything else is in there."""
    days = []
    for item in text.split(","):
        if item in HOLIDAYS:
            continue
        first, _, last = item.partition("-")
        if first not in DAYS or (last and last not in DAYS):
            return None
        start, end = DAYS.index(first), DAYS.index(last or first)
        days += [(start + i) % 7 for i in range((end - start) % 7 + 1)]  # % 7: ranges may wrap, e.g. Fr-Mo
    return days


def parse_times(text):
    """"12:00-14:30,17:00-02:00" -> [(720, 870), (1020, 1560)]; "off" -> []; None if not understood."""
    if text in ("off", "closed"):
        return []
    intervals = []
    for item in text.split(","):
        m = TIME_RANGE.fullmatch(item.strip())
        if not m:
            return None
        h1, m1, h2, m2 = map(int, m.groups())
        start, end = h1 * 60 + m1, h2 * 60 + m2
        if end <= start:
            end += 1440  # past midnight
        intervals.append((start, end))
    return intervals


def clock(minutes):
    """Minutes from midnight as a 12-hour time: 600 -> "10am", 1230 -> "8:30pm", 1440 or 0 -> "midnight"."""
    if minutes % 1440 == 0:
        return "midnight"
    hour, minute = divmod(minutes % 1440, 60)
    return f"{hour % 12 or 12}{f':{minute:02d}' if minute else ''}{'am' if hour < 12 else 'pm'}"


def today_hours(spec, now=None):
    """Today's hours in Dublin, e.g. "10am–8pm", "12pm–2:30pm, 5pm–10pm", "Closed today" or "Open 24 hours".
    None if the tag can't be read."""
    week = parse(spec)
    if week is None:
        return None
    today = week.get((now or datetime.now(DUBLIN)).weekday(), [])
    if not today:
        return "Closed today"
    if today == [(0, 1440)]:
        return "Open 24 hours"
    return ", ".join(f"{clock(start)}–{clock(end)}" for start, end in today)
