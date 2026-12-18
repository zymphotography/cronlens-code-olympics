"""CronLens: a strict 5-field cron parser and next-fire calculator.

Semantics (all documented in README and covered by tests):
- Fields: minute hour day-of-month month day-of-week.
- Supports *, lists, ranges, steps (*/n, a-b/n, a/n = a-max/n),
  month/day names (3-letter or full English, case-insensitive),
  day-of-week 0 and 7 both mean Sunday, and the @hourly/@daily/
  @midnight/@weekly/@monthly/@yearly/@annually aliases.
- Day matching follows the Vixie rule: when both day-of-month and
  day-of-week are restricted (no list item starts with '*'),
  a day matches if EITHER matches; otherwise both must match.
- Ranges do not wrap: 22-2 and FRI-MON are errors, not overnight spans.
- Times are wall-clock in the timezone of the `after` datetime.
  Nonexistent local times (spring-forward gap) are skipped;
  ambiguous local times (fall-back) fire once, at the first occurrence.
- Every malformed input raises CronError with the field and reason;
  nothing is silently guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

__all__ = [
    "CronError", "NoMatchError", "Schedule", "parse",
    "next_after", "next_n", "prev_before", "prev_n",
]
__version__ = "1.1.0"

MAX_EXPR_LEN = 500
MAX_COUNT = 1000
SEARCH_DAYS = 366 * 10 + 2  # covers the 2096->2104 leap-year gap

_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7,
    "july": 7, "aug": 8, "august": 8, "sep": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12,
    "december": 12,
}
_DOWS = {
    "sun": 0, "sunday": 0, "mon": 1, "monday": 1, "tue": 2, "tuesday": 2,
    "wed": 3, "wednesday": 3, "thu": 4, "thursday": 4, "fri": 5,
    "friday": 5, "sat": 6, "saturday": 6,
}

_ALIASES = {
    "@hourly": "0 * * * *",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@weekly": "0 0 * * 0",
    "@monthly": "0 0 1 * *",
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
}

# (name, min, max, names-or-None)
_FIELDS = [
    ("minute", 0, 59, None),
    ("hour", 0, 23, None),
    ("day-of-month", 1, 31, None),
    ("month", 1, 12, _MONTHS),
    ("day-of-week", 0, 7, _DOWS),
]

_TOKEN_RE = re.compile(r"^[A-Za-z0-9*,\-/]+$")


class CronError(ValueError):
    """Malformed or out-of-range cron expression. Message names the field."""


class NoMatchError(CronError):
    """Expression is valid but never fires within the search horizon."""


@dataclass(frozen=True)
class Schedule:
    expr: str
    minutes: frozenset
    hours: frozenset
    dom: frozenset
    months: frozenset
    dow: frozenset  # normalized: 0=Sunday .. 6=Saturday
    dom_star: bool
    dow_star: bool

    def __post_init__(self):
        # A hand-built Schedule is validated exactly like a parsed one:
        # no empty fields, no out-of-range values, no non-integer junk.
        bounds = [
            ("minutes", self.minutes, 0, 59), ("hours", self.hours, 0, 23),
            ("dom", self.dom, 1, 31), ("months", self.months, 1, 12),
            ("dow", self.dow, 0, 6),
        ]
        for name, values, lo, hi in bounds:
            try:
                frozen = frozenset(values)
            except TypeError:
                raise CronError(f"Schedule.{name} must be an iterable of integers")
            if not frozen:
                raise CronError(f"Schedule.{name} selects no values")
            for v in frozen:
                if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
                    raise CronError(f"Schedule.{name}: {v!r} is out of range {lo}-{hi}")
            object.__setattr__(self, name, frozen)
        for name in ("dom_star", "dow_star"):
            if not isinstance(getattr(self, name), bool):
                raise CronError(f"Schedule.{name} must be a bool")

    def explain(self) -> str:
        self.__post_init__()  # re-validate against tampering
        def fmt(values):
            return ",".join(str(v) for v in sorted(values))

        if not self.dom_star and not self.dow_star:
            rule = "day matches if day-of-month OR day-of-week matches (Vixie rule)"
        else:
            rule = "day matches only if day-of-month AND day-of-week match"
        return "\n".join([
            f"expression: {self.expr}",
            f"minute: {fmt(self.minutes)}",
            f"hour: {fmt(self.hours)}",
            f"day-of-month: {fmt(self.dom)}",
            f"month: {fmt(self.months)}",
            f"day-of-week: {fmt(self.dow)} (0=Sunday)",
            rule,
        ])


def _value(token: str, field: str, lo: int, hi: int, names) -> int:
    if names and token.lower() in names:
        return names[token.lower()]
    if token.isascii() and token.isdigit():
        if len(token) > 9:
            raise CronError(f"{field}: value '{token[:20]}...' is out of range {lo}-{hi}")
        value = int(token)
        if not lo <= value <= hi:
            raise CronError(f"{field}: value {value} is out of range {lo}-{hi}")
        return value
    hint = ""
    if names:
        hint = f" (expected {lo}-{hi} or a name like {sorted(names)[0].upper()})"
    raise CronError(f"{field}: '{token}' is not a valid value{hint}")


def _parse_field(text: str, field: str, lo: int, hi: int, names) -> frozenset:
    values = set()
    for item in text.split(","):
        if item == "":
            raise CronError(f"{field}: empty item in list '{text}'")
        base, slash, step_text = item.partition("/")
        if "/" in step_text:
            raise CronError(f"{field}: '{item}' has more than one '/'")
        step = 1
        if slash:
            if not (step_text.isascii() and step_text.isdigit()) or len(step_text) > 9:
                raise CronError(f"{field}: step '{step_text}' in '{item}' is not a positive integer")
            step = int(step_text)
            if step == 0:
                raise CronError(f"{field}: step in '{item}' must be at least 1")
        # Day-of-week implicit max is 6 (Saturday); 7 is only an explicit
        # Sunday alias, so 1/2 must not inject Sunday via end=7.
        implicit_hi = 6 if field == "day-of-week" else hi
        if base == "*":
            start, end = lo, implicit_hi
        elif "-" in base:
            parts = base.split("-")
            if len(parts) != 2 or not parts[0] or not parts[1]:
                raise CronError(f"{field}: '{item}' is not a valid range")
            start = _value(parts[0], field, lo, hi, names)
            end = _value(parts[1], field, lo, hi, names)
            if start > end:
                raise CronError(
                    f"{field}: range '{base}' starts after it ends; "
                    "wrapping ranges are not supported"
                )
        elif base == "":
            raise CronError(f"{field}: '{item}' is missing a value before '/'")
        else:
            start = _value(base, field, lo, hi, names)
            if slash and field == "day-of-week" and start == 7:
                start = 0  # 7/2 means Sunday onwards, like 0/2
            end = implicit_hi if slash else start
        values.update(range(start, end + 1, step))
    if not values:
        raise CronError(f"{field}: '{text}' selects no values")
    return frozenset(values)


def parse(expr) -> Schedule:
    """Parse a cron expression, raising CronError on any problem."""
    if not isinstance(expr, str):
        raise CronError(f"expression must be a string, got {type(expr).__name__}")
    if len(expr) > MAX_EXPR_LEN:
        raise CronError(f"expression is {len(expr)} characters; limit is {MAX_EXPR_LEN}")
    text = expr.strip()
    if not text:
        raise CronError("expression is empty")
    if text.startswith("@"):
        alias = text.lower()
        if alias == "@reboot":
            raise CronError("@reboot has no schedule; it cannot be calculated")
        if alias not in _ALIASES:
            raise CronError(
                f"unknown alias '{text}'; supported: {', '.join(sorted(_ALIASES))}"
            )
        text = _ALIASES[alias]
    fields = text.split()
    if len(fields) != 5:
        raise CronError(
            f"expected 5 fields (minute hour day-of-month month day-of-week), "
            f"got {len(fields)}: '{text}'"
        )
    for (name, *_), field_text in zip(_FIELDS, fields):
        if not _TOKEN_RE.match(field_text):
            bad = next(c for c in field_text if not _TOKEN_RE.match(c))
            raise CronError(f"{name}: character {bad!r} is not allowed in '{field_text}'")
    parsed = [
        _parse_field(field_text, name, lo, hi, names)
        for (name, lo, hi, names), field_text in zip(_FIELDS, fields)
    ]
    dow = frozenset(0 if v == 7 else v for v in parsed[4])
    # A field counts as "star" if ANY list item starts with '*' (so
    # "*,15" and "15,*" behave identically, as they select the same
    # days); a plain startswith on the whole field made them differ.
    return Schedule(
        expr=expr.strip(),
        minutes=parsed[0], hours=parsed[1], dom=parsed[2],
        months=parsed[3], dow=dow,
        dom_star=any(item.startswith("*") for item in fields[2].split(",")),
        dow_star=any(item.startswith("*") for item in fields[4].split(",")),
    )


def _day_matches(sched: Schedule, day) -> bool:
    if day.month not in sched.months:
        return False
    dom_ok = day.day in sched.dom
    # Python: Monday=0..Sunday=6. Cron: Sunday=0..Saturday=6.
    dow_ok = (day.weekday() + 1) % 7 in sched.dow
    if not sched.dom_star and not sched.dow_star:
        return dom_ok or dow_ok
    return dom_ok and dow_ok


def _exists_locally(candidate: datetime) -> bool:
    """False for wall times inside a spring-forward gap."""
    try:
        round_trip = candidate.astimezone(timezone.utc).astimezone(candidate.tzinfo)
    except OverflowError:
        return True  # instant beyond UTC range at calendar extremes
    return round_trip.replace(tzinfo=None) == candidate.replace(tzinfo=None)


def _instant_key(moment: datetime) -> int:
    """Microseconds since ordinal epoch, as an exact integer.

    Comparing these keys compares UTC instants (fold-safe) without
    converting through datetime, so year-1/year-9999 moments with a
    non-UTC offset cannot overflow the way astimezone(utc) would.
    """
    offset_us = moment.utcoffset() // timedelta(microseconds=1)
    wall_us = ((moment.toordinal() * 86400 + moment.hour * 3600
                + moment.minute * 60 + moment.second) * 1_000_000
               + moment.microsecond)
    return wall_us - offset_us


def _check_moment(value, label):
    if not isinstance(value, datetime):
        raise CronError(f"'{label}' must be a datetime, got {type(value).__name__}")
    if value.tzinfo is None or value.utcoffset() is None:
        raise CronError(f"'{label}' must be timezone-aware; a naive time is ambiguous")
    return value


def next_after(expr, after: datetime) -> datetime:
    """First fire time strictly after `after` (must be timezone-aware)."""
    sched = expr if isinstance(expr, Schedule) else parse(expr)
    sched.__post_init__()  # re-validate: catches object.__setattr__ tampering
    _check_moment(after, "after")
    times = sorted((h, m) for h in sched.hours for m in sched.minutes)
    after_key = _instant_key(after)
    start_day = after.date()
    for offset in range(SEARCH_DAYS):
        try:
            day = start_day + timedelta(days=offset)
        except OverflowError:
            break  # ran past datetime.max (year 9999): no match exists
        if not _day_matches(sched, day):
            continue
        for hour, minute in times:
            candidate = datetime(
                day.year, day.month, day.day, hour, minute, tzinfo=after.tzinfo
            )
            # Compare instants, not wall times: same-tzinfo comparison
            # ignores fold, which would return a past time during
            # fall-back ambiguity.
            if _instant_key(candidate) <= after_key:
                continue
            if not _exists_locally(candidate):
                continue
            return candidate
    raise NoMatchError(
        f"'{sched.expr}' never fires within 10 years after {after.isoformat()} "
        "(for example, February 31 does not exist)"
    )


def next_n(expr, after: datetime, count: int) -> list:
    """The next `count` fire times strictly after `after`."""
    if isinstance(count, bool) or not isinstance(count, int):
        raise CronError(f"count must be an integer, got {type(count).__name__}")
    if not 1 <= count <= MAX_COUNT:
        raise CronError(f"count must be between 1 and {MAX_COUNT}, got {count}")
    sched = expr if isinstance(expr, Schedule) else parse(expr)
    sched.__post_init__()  # re-validate: catches object.__setattr__ tampering
    results = []
    cursor = after
    for _ in range(count):
        cursor = next_after(sched, cursor)
        results.append(cursor)
    return results


def prev_before(expr, before: datetime) -> datetime:
    """Last fire time strictly before `before` (must be timezone-aware).

    Exact mirror of next_after: same Vixie day rule, spring-forward gap
    times never fire, fall-back ambiguous times fire once at the first
    occurrence, and the result is always strictly earlier than `before`
    as a UTC instant (fold-safe).
    """
    sched = expr if isinstance(expr, Schedule) else parse(expr)
    sched.__post_init__()  # re-validate: catches object.__setattr__ tampering
    _check_moment(before, "before")
    times = sorted(((h, m) for h in sched.hours for m in sched.minutes), reverse=True)
    before_key = _instant_key(before)
    start_day = before.date()
    for offset in range(SEARCH_DAYS):
        try:
            day = start_day - timedelta(days=offset)
        except OverflowError:
            break  # ran before datetime.min (year 1): no match exists
        if not _day_matches(sched, day):
            continue
        for hour, minute in times:
            candidate = datetime(
                day.year, day.month, day.day, hour, minute, tzinfo=before.tzinfo
            )
            if _instant_key(candidate) >= before_key:
                continue
            if not _exists_locally(candidate):
                continue
            return candidate
    raise NoMatchError(
        f"'{sched.expr}' never fires within 10 years before {before.isoformat()} "
        "(for example, February 31 does not exist)"
    )


def prev_n(expr, before: datetime, count: int) -> list:
    """The last `count` fire times strictly before `before`, newest first."""
    if isinstance(count, bool) or not isinstance(count, int):
        raise CronError(f"count must be an integer, got {type(count).__name__}")
    if not 1 <= count <= MAX_COUNT:
        raise CronError(f"count must be between 1 and {MAX_COUNT}, got {count}")
    sched = expr if isinstance(expr, Schedule) else parse(expr)
    sched.__post_init__()  # re-validate: catches object.__setattr__ tampering
    results = []
    cursor = before
    for _ in range(count):
        cursor = prev_before(sched, cursor)
        results.append(cursor)
    return results
