"""Which weekdays a class meets, for rollover.

Classes can move days between terms (Tue/Thu one year, Mon/Wed the next),
so the instructor picks the target term's meeting days at rollover time.
A holiday or break is then flagged only when it lands on an actual class
day, instead of whenever it touches the week's start date. A schedule
with a row per class meeting has each meeting dated on those days
(chalk.rollover.preview). Days are `datetime.date.weekday()` numbers:
0 = Monday ... 6 = Sunday.
"""

from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from collections.abc import Iterable

from chalk.models import Week

DAY_ABBREVIATIONS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

_DAY_NAMES = {
    "monday": 0, "mon": 0,
    "tuesday": 1, "tues": 1, "tue": 1,
    "wednesday": 2, "wed": 2,
    "thursday": 3, "thurs": 3, "thur": 3, "thu": 3,
    "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5,
    "sunday": 6, "sun": 6,
}  # fmt: skip
# Registrar-style letter codes: "MWF", "TR", "TTh". "S" alone is ambiguous.
_CODE_LETTERS = {"M": 0, "T": 1, "Tu": 1, "W": 2, "R": 3, "Th": 3, "F": 4, "Sa": 5, "Su": 6}
_CODE_PART_RE = re.compile(r"Th|Tu|Sa|Su|[MTWRF]")


def parse_meeting_days(meeting_pattern: str) -> tuple[int, ...]:
    """Best-effort read of a syllabus's meeting pattern, e.g. "MW 10:45-12:05"
    or "Tuesdays and Thursdays" -> (0, 2) / (1, 3). Empty when it names no
    days ("Online async")."""
    days: set[int] = set()
    for token in re.findall(r"[A-Za-z]+", meeting_pattern):
        name = token.lower().removesuffix("s") if token.lower().endswith("days") else token.lower()
        if name in _DAY_NAMES:
            days.add(_DAY_NAMES[name])
            continue
        parts = _CODE_PART_RE.findall(token)
        if parts and "".join(parts) == token:
            days.update(_CODE_LETTERS[part] for part in parts)
    return tuple(sorted(days))


def schedule_meeting_days(weeks: Iterable[Week]) -> tuple[int, ...]:
    """The weekdays a class with a row per class meeting met on, read from
    its dated rows: the most common set of weekdays among the weeks with
    the most rows ("Week 2 (1/13)", "Week 2 (1/15)" -> Tue/Thu). Empty
    for a schedule with one row per week."""
    days_by_week: dict[int, set[int]] = {}
    for week in weeks:
        if week.meeting is not None and week.date is not None and not week.is_break:
            days_by_week.setdefault(week.week_number, set()).add(week.date.weekday())
    if not days_by_week:
        return ()
    most = max(len(days) for days in days_by_week.values())
    full_weeks = Counter(tuple(sorted(days)) for days in days_by_week.values() if len(days) == most)
    return full_weeks.most_common(1)[0][0]


_USUAL_DAY_SHARE = 0.75


def usual_row_weekday(weeks: Iterable[Week]) -> tuple[int, ...]:
    """For a schedule with one row per week, the weekday most of its rows
    are dated on ("Week 1 (8/26)", "Week 2 (9/2)" -> Wed), as a guess at
    the class day when the syllabus doesn't say. Empty when the rows don't
    mostly share one weekday, or the schedule has a row per meeting."""
    dates = [week.date for week in weeks if not week.is_break and week.meeting is None and week.date is not None]
    if not dates:
        return ()
    day, count = Counter(date.weekday() for date in dates).most_common(1)[0]
    return (day,) if count >= _USUAL_DAY_SHARE * len(dates) else ()


def days_in_order_from(start: dt.date, days: Iterable[int]) -> list[int]:
    """`days` in the order they come in a week that begins on `start`'s
    weekday: from a Wednesday, Mon/Wed is (Wed, Mon)."""
    return sorted(days, key=lambda day: (day - start.weekday()) % 7)


def format_meeting_days(days: tuple[int, ...]) -> str:
    return "/".join(DAY_ABBREVIATIONS[day] for day in sorted(days))


def class_dates_in_week(week_date: dt.date, meeting_days: tuple[int, ...]) -> list[dt.date]:
    """The dates a class meets in the week containing `week_date`. With no
    meeting days known, the week's own date stands in for the whole week."""
    if not meeting_days:
        return [week_date]
    monday = week_date - dt.timedelta(days=week_date.weekday())
    return [monday + dt.timedelta(days=day) for day in sorted(meeting_days)]


def meeting_days_changed_flag(meeting_pattern: str, meeting_days: tuple[int, ...]) -> str | None:
    """Flag when the instructor picked different days than the syllabus lists,
    since the syllabus's meeting-pattern line is never rewritten."""
    listed = parse_meeting_days(meeting_pattern)
    if not listed or not meeting_days or set(listed) == set(meeting_days):
        return None
    return (
        f"The syllabus lists class meetings as \"{meeting_pattern}\", but this rollover checks "
        f"{format_meeting_days(meeting_days)} — update the class days and time to match."
    )


_FULL_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_CODES = ("M", "T", "W", "R", "F", "Sa", "Su")
_DAY_SEPARATOR_RE = re.compile(r"[\s/,&+]*")


def with_meeting_days(pattern: str, days: tuple[int, ...]) -> str:
    """`pattern` (the class days and time) with its days changed to `days`,
    written the way it wrote them: "Thursday 6:00 - 10:00 pm" with Wed
    picked is "Wednesday 6:00 - 10:00 pm", so only the time is left to
    check (Dec 9 UAT). Days go in front of a pattern that names none;
    with no days picked it's unchanged."""
    if not days:
        return pattern
    tokens = [(match, _day_style(match.group())) for match in re.finditer(r"[A-Za-z]+", pattern)]
    first = next((index for index, (_, style) in enumerate(tokens) if style), None)
    if first is None:
        return f"{_write_days(days, 'full', plural=False, slash=False)} {pattern}".strip()
    last = _end_of_day_run(pattern, tokens, first)
    start, end = tokens[first][0].start(), tokens[last][0].end()
    styles = {style for _, style in tokens[first : last + 1] if style}
    style = styles.pop() if len(styles) == 1 else "abbreviated"
    plural = tokens[first][0].group().lower().endswith("days")
    new_days = _write_days(days, style, plural=plural, slash="/" in pattern[start:end])
    return pattern[:start] + new_days + pattern[end:]


def _day_style(token: str) -> str | None:
    """How `token` writes a day: "full" (Thursday), "abbreviated" (Thu,
    Thurs), "code" (TR, MWF), or None if it isn't one."""
    lower = token.lower()
    name = lower.removesuffix("s") if lower.endswith("days") else lower
    if name in _DAY_NAMES:
        return "full" if name.endswith("day") else "abbreviated"
    parts = _CODE_PART_RE.findall(token)
    return "code" if parts and "".join(parts) == token else None


def _end_of_day_run(pattern: str, tokens: list, first: int) -> int:
    """The last day token in the run starting at `first`: days joined by
    "/", ",", "&", or "and" ("Tues & Thurs", "Mondays and Wednesdays")."""
    last, previous_end = first, tokens[first][0].end()
    for index in range(first + 1, len(tokens)):
        match, style = tokens[index]
        if not _DAY_SEPARATOR_RE.fullmatch(pattern[previous_end : match.start()]):
            break
        if style:
            last = index
        elif match.group().lower() != "and":
            break
        previous_end = match.end()
    return last


def _write_days(days: tuple[int, ...], style: str, *, plural: bool, slash: bool) -> str:
    ordered = sorted(days)
    if style == "code":
        return "".join(_CODES[day] for day in ordered)
    names = [(_FULL_NAMES if style == "full" else DAY_ABBREVIATIONS)[day] for day in ordered]
    if style == "full" and plural:
        names = [f"{name}s" for name in names]
    if slash:
        return "/".join(names)
    if len(names) == 1:
        return names[0]
    return f"{', '.join(names[:-1])} and {names[-1]}"
