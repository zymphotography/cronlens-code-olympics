"""CronLens: a strict 5-field cron parser and next/previous-fire calculator.

Public API (unchanged by the internal module split):
    parse, Schedule, CronError, NoMatchError,
    next_after, next_n, prev_before, prev_n

Internals, one concern per module:
    cronlens.errors   — CronError / NoMatchError
    cronlens.schedule — the immutable, self-validating Schedule value
    cronlens.parser   — strict expression parsing
    cronlens.search   — next/previous fire-time search (Vixie day rule,
                        DST gap/fall-back handling, instant comparison)
    cronlens.cli      — command line interface (python3 -m cronlens)

Semantics are documented in README ("Complex cron semantics") and
covered by the test suite.
"""

from .errors import CronError, NoMatchError
from .parser import MAX_EXPR_LEN, parse
from .schedule import Schedule
from .search import MAX_COUNT, SEARCH_DAYS, next_after, next_n, prev_before, prev_n

__all__ = [
    "CronError", "NoMatchError", "Schedule", "parse",
    "next_after", "next_n", "prev_before", "prev_n",
    "MAX_EXPR_LEN", "MAX_COUNT", "SEARCH_DAYS",
]
__version__ = "1.2.0"
