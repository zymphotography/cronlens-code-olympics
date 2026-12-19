"""Next/previous fire-time search.

Day matching follows the Vixie rule (see README "Complex cron
semantics"): when both day-of-month and day-of-week are restricted (no
list item starts with '*'), a day matches if EITHER matches; otherwise
both must match. Times are wall-clock in the timezone of the reference
datetime. Nonexistent local times (spring-forward gap) are skipped;
ambiguous local times (fall-back) fire once, at the first occurrence.
Comparisons are by UTC instant (exact integer keys), never by wall
time, so fold ambiguity can never yield a time in the past.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from .errors import CronError, NoMatchError
from .parser import parse
from .schedule import Schedule

MAX_COUNT = 1000
SEARCH_DAYS = 366 * 10 + 2  # covers the 2096->2104 leap-year gap


def _day_matches(sched: Schedule, day: date) -> bool:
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
    offset = moment.utcoffset()
    assert offset is not None  # guaranteed by _check_moment / construction
    offset_us = offset // timedelta(microseconds=1)
    wall_us = ((moment.toordinal() * 86400 + moment.hour * 3600
                + moment.minute * 60 + moment.second) * 1_000_000
               + moment.microsecond)
    return wall_us - offset_us


def _check_moment(value: object, label: str) -> datetime:
    if not isinstance(value, datetime):
        raise CronError(f"'{label}' must be a datetime, got {type(value).__name__}")
    if value.tzinfo is None or value.utcoffset() is None:
        raise CronError(f"'{label}' must be timezone-aware; a naive time is ambiguous")
    return value


def _as_schedule(expr: str | Schedule) -> Schedule:
    sched = expr if isinstance(expr, Schedule) else parse(expr)
    sched.__post_init__()  # re-validate: catches object.__setattr__ tampering
    return sched


def _check_count(count: object) -> int:
    if isinstance(count, bool) or not isinstance(count, int):
        raise CronError(f"count must be an integer, got {type(count).__name__}")
    if not 1 <= count <= MAX_COUNT:
        raise CronError(f"count must be between 1 and {MAX_COUNT}, got {count}")
    return count


def next_after(expr: str | Schedule, after: datetime) -> datetime:
    """First fire time strictly after `after` (must be timezone-aware)."""
    sched = _as_schedule(expr)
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


def next_n(expr: str | Schedule, after: datetime, count: int) -> list[datetime]:
    """The next `count` fire times strictly after `after`."""
    count = _check_count(count)
    sched = _as_schedule(expr)
    results: list[datetime] = []
    cursor = after
    for _ in range(count):
        cursor = next_after(sched, cursor)
        results.append(cursor)
    return results


def prev_before(expr: str | Schedule, before: datetime) -> datetime:
    """Last fire time strictly before `before` (must be timezone-aware).

    Exact mirror of next_after: same Vixie day rule, spring-forward gap
    times never fire, fall-back ambiguous times fire once at the first
    occurrence, and the result is always strictly earlier than `before`
    as a UTC instant (fold-safe).
    """
    sched = _as_schedule(expr)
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


def prev_n(expr: str | Schedule, before: datetime, count: int) -> list[datetime]:
    """The last `count` fire times strictly before `before`, newest first."""
    count = _check_count(count)
    sched = _as_schedule(expr)
    results: list[datetime] = []
    cursor = before
    for _ in range(count):
        cursor = prev_before(sched, cursor)
        results.append(cursor)
    return results
