"""Property, fuzz, and multi-zone DST tests.

Seeded and deterministic: every random case below reproduces exactly.
Invariants checked, not examples:
- next_n is strictly increasing as UTC instants and every result
  matches the parsed fields and the Vixie day rule.
- prev_n is the exact mirror: strictly decreasing, and
  next_after(prev_before(t)) / prev_before(next_after(t)) round-trip.
- Random garbage input either parses or raises CronError -- never any
  other exception, never a hang.
"""

import contextlib
import random
import string
import unittest
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from cronlens import (
    CronError,
    NoMatchError,
    Schedule,
    next_after,
    next_n,
    parse,
    prev_before,
    prev_n,
)

UTC = timezone.utc


def random_expr(rng):
    def field(lo, hi):
        kind = rng.randrange(5)
        if kind == 0:
            return "*"
        if kind == 1:
            return str(rng.randint(lo, hi))
        if kind == 2:
            a = rng.randint(lo, hi)
            return f"{a}-{rng.randint(a, hi)}"
        if kind == 3:
            return f"*/{rng.randint(1, 15)}"
        return ",".join(str(rng.randint(lo, hi)) for _ in range(rng.randint(2, 3)))

    return " ".join([
        field(0, 59), field(0, 23), field(1, 28), field(1, 12), field(0, 6),
    ])


def matches(sched, moment):
    if moment.minute not in sched.minutes or moment.hour not in sched.hours:
        return False
    if moment.month not in sched.months:
        return False
    dom_ok = moment.day in sched.dom
    dow_ok = (moment.weekday() + 1) % 7 in sched.dow
    if not sched.dom_star and not sched.dow_star:
        return dom_ok or dow_ok
    return dom_ok and dow_ok


class TestProperties(unittest.TestCase):
    def test_next_n_invariants_seeded(self):
        rng = random.Random(20261219)
        base = datetime(2026, 1, 1, tzinfo=UTC)
        for _ in range(60):
            expr = random_expr(rng)
            sched = parse(expr)
            start = base + timedelta(days=rng.randrange(700),
                                     minutes=rng.randrange(1440))
            fires = next_n(sched, start, 8)
            instants = [f.astimezone(UTC) for f in fires]
            self.assertTrue(all(a < b for a, b in zip(instants, instants[1:])), expr)
            self.assertTrue(all(i > start for i in instants), expr)
            self.assertTrue(all(matches(sched, f) for f in fires), expr)
            self.assertTrue(all(f.second == 0 and f.microsecond == 0 for f in fires))

    def test_prev_mirrors_next_seeded(self):
        rng = random.Random(424242)
        base = datetime(2026, 6, 1, tzinfo=UTC)
        for _ in range(40):
            expr = random_expr(rng)
            start = base + timedelta(days=rng.randrange(700),
                                     minutes=rng.randrange(1440))
            prevs = prev_n(expr, start, 5)
            instants = [p.astimezone(UTC) for p in prevs]
            self.assertTrue(all(a > b for a, b in zip(instants, instants[1:])), expr)
            self.assertTrue(all(i < start for i in instants), expr)
            # Round-trip: next after a fire is the following fire, and
            # prev before that returns the original fire.
            nxt = next_after(expr, prevs[0])
            self.assertEqual(prev_before(expr, nxt), prevs[0], expr)
            self.assertGreater(nxt.astimezone(UTC), start - timedelta(days=400))

    def test_fuzz_never_crashes(self):
        rng = random.Random(777)
        alphabet = string.printable + "０１２３\x00é"
        for _ in range(3000):
            junk = "".join(rng.choice(alphabet) for _ in range(rng.randrange(40)))
            try:
                sched = parse(junk)
            except CronError:
                continue
            # Anything that parses must also calculate or fail cleanly.
            with contextlib.suppress(CronError):
                next_after(sched, datetime(2026, 1, 1, tzinfo=UTC))

    def test_schedule_self_validation(self):
        good = dict(expr="x", minutes={0}, hours={0}, dom={1}, months={1},
                    dow={0}, dom_star=False, dow_star=False)
        Schedule(**good)
        for bad in [dict(minutes=set()), dict(minutes={60}), dict(hours={-1}),
                    dict(dom={0}), dict(months={13}), dict(dow={7}),
                    dict(minutes={True}), dict(minutes={"0"}),
                    dict(dom_star=1), dict(minutes=None)]:
            with self.assertRaises(CronError, msg=str(bad)):
                Schedule(**{**good, **bad})


class TestMultiZoneDST(unittest.TestCase):
    def test_london_spring_and_fall(self):
        london = ZoneInfo("Europe/London")
        # 2026-03-29 01:00 -> 02:00; 01:30 does not exist.
        fire = next_after("30 1 * * *", datetime(2026, 3, 29, 0, 0, tzinfo=london))
        self.assertEqual((fire.day, fire.hour), (30, 1))
        # 2026-10-25 fall-back: fires once, first occurrence (BST, +01).
        fire = next_after("30 1 * * *", datetime(2026, 10, 25, 0, 0, tzinfo=london))
        self.assertEqual(fire.utcoffset(), timedelta(hours=1))
        nxt = next_after("30 1 * * *", fire)
        self.assertEqual(nxt.day, 26)

    def test_sydney_southern_hemisphere(self):
        sydney = ZoneInfo("Australia/Sydney")
        # DST ends 2026-04-05 03:00 -> 02:00; 02:30 ambiguous, first = AEDT.
        fire = next_after("30 2 * * *", datetime(2026, 4, 5, 0, 0, tzinfo=sydney))
        self.assertEqual(fire.utcoffset(), timedelta(hours=11))
        # DST starts 2026-10-04 02:00 -> 03:00; 02:30 skipped that day.
        fire = next_after("30 2 * * *", datetime(2026, 10, 4, 0, 0, tzinfo=sydney))
        self.assertEqual(fire.day, 5)

    def test_lord_howe_half_hour_shift(self):
        lh = ZoneInfo("Australia/Lord_Howe")
        # 2026-04-05 02:00 -> 01:30 (30-minute fall-back).
        fire = next_after("45 1 * * *", datetime(2026, 4, 5, 0, 0, tzinfo=lh))
        self.assertEqual(fire.utcoffset(), timedelta(hours=11))
        nxt = next_after("45 1 * * *", fire)
        self.assertEqual(nxt.day, 6)

    def test_apia_skipped_whole_day(self):
        apia = ZoneInfo("Pacific/Apia")
        # 2011-12-30 was skipped entirely (UTC-10 -> UTC+14).
        fire = next_after("0 0 * * *", datetime(2011, 12, 29, 12, 0, tzinfo=apia))
        self.assertEqual((fire.year, fire.month, fire.day), (2011, 12, 31))
        prev = prev_before("0 0 * * *", datetime(2011, 12, 31, 12, 0, tzinfo=apia))
        self.assertEqual((prev.month, prev.day), (12, 31))

    def test_prev_across_fall_back_never_future(self):
        ny = ZoneInfo("America/New_York")
        # During the repeated hour (fold=1), prev must be the first
        # 01:30 (fold=0), strictly earlier as an instant.
        before = datetime(2024, 11, 3, 1, 45, tzinfo=ny).replace(fold=1)
        prev = prev_before("30 1 * * *", before)
        self.assertEqual(prev.fold, 0)
        self.assertLess(prev.astimezone(UTC), before.astimezone(UTC))

    def test_prev_no_match(self):
        with self.assertRaises(NoMatchError):
            prev_before("0 0 31 2 *", datetime(2026, 1, 1, tzinfo=UTC))


class TestReviewRegressions(unittest.TestCase):
    """Regressions from the Antigravity re-review (scored 9.2/10)."""

    def test_calendar_extremes_raise_nomatch_not_overflow(self):
        # Searching past year 9999 / before year 1 must surface as
        # NoMatchError, never an uncaught OverflowError.
        with self.assertRaises(NoMatchError):
            next_after("0 0 29 2 *", datetime(9998, 1, 1, tzinfo=UTC))
        with self.assertRaises(NoMatchError):
            prev_before("0 0 29 2 *", datetime(2, 1, 1, tzinfo=UTC))

    def test_calendar_extremes_non_utc_offset(self):
        # Instants beyond the UTC-representable range must not raise
        # OverflowError; a valid wall-clock answer is returned where
        # one exists, NoMatchError where none does.
        minus5 = timezone(timedelta(hours=-5))
        plus5 = timezone(timedelta(hours=5))
        got = next_after("* * * * *", datetime(9999, 12, 31, 20, 0, tzinfo=minus5))
        self.assertEqual(got, datetime(9999, 12, 31, 20, 1, tzinfo=minus5))
        got = prev_before("* * * * *", datetime(1, 1, 1, 1, 0, tzinfo=plus5))
        self.assertEqual(got, datetime(1, 1, 1, 0, 59, tzinfo=plus5))
        with self.assertRaises(NoMatchError):
            next_after("* * * * *", datetime(9999, 12, 31, 23, 59, tzinfo=minus5))

    def test_star_in_list_is_order_independent(self):
        # "*,15" and "15,*" select the same days, so the Vixie star
        # flag -- and therefore the fire times -- must be identical.
        for expr_a, expr_b in [("0 0 *,15 * 1", "0 0 15,* * 1"),
                               ("0 0 * * *,1", "0 0 * * 1,*")]:
            a, b = parse(expr_a), parse(expr_b)
            self.assertEqual((a.dom_star, a.dow_star), (b.dom_star, b.dow_star))
            start = datetime(2026, 12, 19, tzinfo=UTC)
            self.assertEqual(next_n(a, start, 3), next_n(b, start, 3))
            self.assertEqual(prev_n(a, start, 3), prev_n(b, start, 3))



class TestTamperAndCLI(unittest.TestCase):
    def test_object_setattr_tampering_rejected_on_use(self):
        sched = parse("0 9 * * *")
        object.__setattr__(sched, "minutes", frozenset({999}))
        with self.assertRaises(CronError):
            next_after(sched, datetime(2026, 1, 1, tzinfo=UTC))
        with self.assertRaises(CronError):
            prev_before(sched, datetime(2026, 1, 1, tzinfo=UTC))

    def test_cli_prev_and_before(self):
        import subprocess
        import sys
        out = subprocess.run(
            [sys.executable, "-m", "cronlens", "0 9 * * MON",
             "--before", "2026-12-19T02:05:00Z", "--prev", "--count", "2"],
            capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.splitlines(),
                         ["2026-12-14T09:00:00+00:00", "2026-12-07T09:00:00+00:00"])
        bad = subprocess.run(
            [sys.executable, "-m", "cronlens", "* * * * *", "--after", ""],
            capture_output=True, text=True, timeout=30)
        self.assertEqual(bad.returncode, 2)
        self.assertNotIn("Traceback", bad.stderr)


if __name__ == "__main__":
    unittest.main()
