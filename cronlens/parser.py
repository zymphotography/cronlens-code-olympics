"""Strict 5-field cron expression parser.

Syntax: ``*``, lists (``1,15``), ranges (``9-17``), steps (``*/15``,
``9-17/2``, and ``2/20`` meaning 2-to-max), month/day names (3-letter or
full English, case-insensitive), day-of-week ``0`` and ``7`` both Sunday,
and the aliases ``@hourly @daily @midnight @weekly @monthly @yearly
@annually``. Ranges do not wrap. Every malformed input raises CronError
naming the field and the reason; nothing is silently guessed.
"""

from __future__ import annotations

import re

from .errors import CronError
from .schedule import Schedule

MAX_EXPR_LEN = 500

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
_FIELDS: list[tuple[str, int, int, dict[str, int] | None]] = [
    ("minute", 0, 59, None),
    ("hour", 0, 23, None),
    ("day-of-month", 1, 31, None),
    ("month", 1, 12, _MONTHS),
    ("day-of-week", 0, 7, _DOWS),
]

_TOKEN_RE = re.compile(r"^[A-Za-z0-9*,\-/]+$")


def _value(
    token: str, field: str, lo: int, hi: int, names: dict[str, int] | None
) -> int:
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


def _parse_field(
    text: str, field: str, lo: int, hi: int, names: dict[str, int] | None
) -> frozenset[int]:
    values: set[int] = set()
    for item in text.split(","):
        if item == "":
            raise CronError(f"{field}: empty item in list '{text}'")
        base, slash, step_text = item.partition("/")
        if "/" in step_text:
            raise CronError(f"{field}: '{item}' has more than one '/'")
        step = 1
        if slash:
            if not (step_text.isascii() and step_text.isdigit()) or len(step_text) > 9:
                raise CronError(
                    f"{field}: step '{step_text}' in '{item}' is not a positive integer"
                )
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


def parse(expr: object) -> Schedule:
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
