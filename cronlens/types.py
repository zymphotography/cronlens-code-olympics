"""Shared value types: the parsed-schedule object.

Schedule lives here, in a leaf module that depends only on
``cronlens.errors``, so the parser and the search engine can both
import it without any import cycle (parser -> types, search -> types;
types imports neither). ``cronlens.schedule`` re-exports it for
compatibility.

A Schedule is immutable and self-validating: a hand-built instance is
checked exactly like a parsed one, and every use re-validates, so
tampering via ``object.__setattr__`` is caught before any calculation.
"""

from __future__ import annotations

from dataclasses import dataclass

from .errors import CronError


@dataclass(frozen=True)
class Schedule:
    expr: str
    minutes: frozenset[int]
    hours: frozenset[int]
    dom: frozenset[int]
    months: frozenset[int]
    dow: frozenset[int]  # normalized: 0=Sunday .. 6=Saturday
    dom_star: bool
    dow_star: bool

    def __post_init__(self) -> None:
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
                raise CronError(
                    f"Schedule.{name} must be an iterable of integers"
                ) from None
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

        def fmt(values: frozenset[int]) -> str:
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
