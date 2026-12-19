import random
import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cronlens import CronError, NoMatchError, next_after, next_n, parse, prev_before

UTC = timezone.utc


def at(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


class TestBasic(unittest.TestCase):
    def test_every_minute_strictly_after(self):
        self.assertEqual(next_after("* * * * *", at("2026-12-19T02:05:00Z")),
                         at("2026-12-19T02:06:00Z"))

    def test_seconds_push_to_next_minute(self):
        self.assertEqual(next_after("* * * * *", at("2026-12-19T02:05:30Z")),
                         at("2026-12-19T02:06:00Z"))

    def test_step_and_range_and_names(self):
        # 2026-12-19 is a Saturday; next weekday slot is Monday 09:00.
        got = next_after("*/15 9-17 * * MON-FRI", at("2026-12-19T02:05:00Z"))
        self.assertEqual(got, at("2026-12-21T09:00:00Z"))

    def test_list(self):
        got = next_n("0,30 12 * * *", at("2026-12-19T12:00:00Z"), 2)
        self.assertEqual(got, [at("2026-12-19T12:30:00Z"), at("2026-12-20T12:00:00Z")])

    def test_start_step_means_to_max(self):
        # 2/20 in minutes = 2,22,42
        self.assertEqual(parse("2/20 * * * *").minutes, frozenset({2, 22, 42}))

    def test_range_step(self):
        self.assertEqual(parse("1-10/3 * * * *").minutes, frozenset({1, 4, 7, 10}))

    def test_sunday_zero_and_seven(self):
        self.assertEqual(parse("0 0 * * 0").dow, parse("0 0 * * 7").dow)
        self.assertEqual(parse("0 0 * * 5-7").dow, frozenset({5, 6, 0}))

    def test_names_case_insensitive_and_full(self):
        self.assertEqual(parse("0 0 * january monday").months, frozenset({1}))
        self.assertEqual(parse("0 0 * JAN MON").dow, frozenset({1}))

    def test_aliases(self):
        self.assertEqual(next_after("@daily", at("2026-12-19T02:05:00Z")),
                         at("2026-12-20T00:00:00Z"))
        self.assertEqual(next_after("@hourly", at("2026-12-19T02:05:00Z")),
                         at("2026-12-19T03:00:00Z"))
        self.assertEqual(next_after("@weekly", at("2026-12-19T02:05:00Z")),
                         at("2026-12-20T00:00:00Z"))  # Sunday

    def test_extra_whitespace(self):
        self.assertEqual(next_after("  0   0  * *  * ", at("2026-12-19T02:05:00Z")),
                         at("2026-12-20T00:00:00Z"))

    def test_step_larger_than_range_and_duplicates(self):
        self.assertEqual(parse("*/100 * * * *").minutes, frozenset({0}))
        self.assertEqual(parse("5,5,5 * * * *").minutes, frozenset({5}))
        self.assertEqual(parse("0 0 * * 7-7").dow, frozenset({0}))

    def test_explain_mentions_rule(self):
        self.assertIn("OR", parse("0 0 1 * 1").explain())
        self.assertIn("AND", parse("0 0 1 * *").explain())


class TestCalendarEdges(unittest.TestCase):
    def test_leap_day(self):
        self.assertEqual(next_after("0 0 29 2 *", at("2027-03-01T00:00:00Z")),
                         at("2028-02-29T00:00:00Z"))

    def test_leap_century_gap(self):
        # 2100 is not a leap year: 2096 -> 2104.
        self.assertEqual(next_after("0 0 29 2 *", at("2096-03-01T00:00:00Z")),
                         at("2104-02-29T00:00:00Z"))

    def test_april_31_never_but_may_31(self):
        self.assertEqual(next_after("0 0 31 * *", at("2026-04-01T00:00:00Z")),
                         at("2026-05-31T00:00:00Z"))

    def test_february_31_never_fires(self):
        with self.assertRaises(NoMatchError):
            next_after("0 0 31 2 *", at("2026-01-01T00:00:00Z"))

    def test_year_rollover(self):
        self.assertEqual(next_after("59 23 31 12 *", at("2026-12-31T23:59:00Z")),
                         at("2027-12-31T23:59:00Z"))

    def test_dom_dow_or_rule(self):
        # 2026-12-19 is Saturday. "1st OR Monday": Monday 2026-12-21 wins.
        self.assertEqual(next_after("0 0 1 * 1", at("2026-12-19T00:00:00Z")),
                         at("2026-12-21T00:00:00Z"))

    def test_dom_dow_or_rule_prev_direction(self):
        # Same OR rule backwards: before Sat 2026-12-19, "1st OR Monday"
        # last fired Monday 2026-12-14, not 2026-12-01.
        self.assertEqual(prev_before("0 0 1 * 1", at("2026-12-19T00:00:00Z")),
                         at("2026-12-14T00:00:00Z"))
        # And the 1st itself fires even when it is not a Monday
        # (2027-01-01 is a Friday): OR, not AND.
        self.assertEqual(next_after("0 0 1 * 1", at("2026-12-29T00:00:00Z")),
                         at("2027-01-01T00:00:00Z"))

    def test_leap_day_sequence_skips_non_leap_years(self):
        # Feb 29 fires only in leap years; 2025-2027 and 2100 have none.
        fires = next_n("0 0 29 2 *", at("2024-03-01T00:00:00Z"), 3)
        self.assertEqual(fires, [at("2028-02-29T00:00:00Z"),
                                 at("2032-02-29T00:00:00Z"),
                                 at("2036-02-29T00:00:00Z")])
        self.assertEqual(prev_before("0 0 29 2 *", at("2027-03-01T00:00:00Z")),
                         at("2024-02-29T00:00:00Z"))

    def test_star_step_dom_counts_as_star(self):
        # */1 starts with '*', so AND rule: Mondays only, not daily.
        self.assertEqual(next_after("0 0 */1 * 1", at("2026-12-19T00:00:00Z")),
                         at("2026-12-21T00:00:00Z"))

    def test_both_day_fields_unrestricted_is_daily(self):
        # README table rows: plain stars and */1 stars both mean daily.
        for expr in ("0 0 * * *", "0 0 */1 * */1"):
            self.assertEqual(
                next_n(expr, at("2026-12-19T00:00:00Z"), 3),
                [at("2026-12-20T00:00:00Z"), at("2026-12-21T00:00:00Z"),
                 at("2026-12-22T00:00:00Z")], expr)

    def test_parser_module_imports_standalone(self):
        # Schedule lives in the leaf types module: importing the parser
        # alone must not drag in (or cycle through) the search engine.
        root = Path(__file__).resolve().parent.parent
        proc = subprocess.run(
            [sys.executable, "-B", "-c",
             "import cronlens.parser, cronlens.types; "
             "from cronlens.schedule import Schedule; "
             "assert Schedule is cronlens.types.Schedule"],
            cwd=root, capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_dom_only_and_dow_only(self):
        self.assertEqual(next_after("0 0 1 * *", at("2026-12-19T00:00:00Z")),
                         at("2027-01-01T00:00:00Z"))
        self.assertEqual(next_after("0 0 * * 0", at("2026-12-19T00:00:00Z")),
                         at("2026-12-20T00:00:00Z"))

    def test_dst_spring_forward_gap_skipped(self):
        ny = ZoneInfo("America/New_York")
        # 2026-03-08 02:30 does not exist in New York.
        got = next_after("30 2 * * *", datetime(2026, 3, 7, 12, 0, tzinfo=ny))
        self.assertEqual((got.month, got.day, got.hour, got.minute), (3, 9, 2, 30))

    def test_dst_fall_back_fires_once(self):
        ny = ZoneInfo("America/New_York")
        # 2026-11-01 01:30 happens twice; fire once (first), then next day.
        first = next_after("30 1 * * *", datetime(2026, 10, 31, 12, 0, tzinfo=ny))
        second = next_after("30 1 * * *", first)
        self.assertEqual((first.month, first.day), (11, 1))
        self.assertEqual(first.utcoffset(), timedelta(hours=-4))
        self.assertEqual((second.month, second.day), (11, 2))

    def test_dst_fall_back_after_second_occurrence_not_past(self):
        # Regression (Antigravity review): same-tzinfo comparison ignores
        # fold, so after=01:15 fold=1 returned 01:30 fold=0 (in the past).
        ny = ZoneInfo("America/New_York")
        after = datetime(2024, 11, 3, 1, 15, tzinfo=ny, fold=1)
        got = next_after("30 1 * * *", after)
        self.assertGreater(got.astimezone(timezone.utc),
                           after.astimezone(timezone.utc))
        self.assertEqual((got.month, got.day, got.hour, got.minute), (11, 4, 1, 30))

    def test_dow_step_does_not_inject_sunday(self):
        # Regression (Antigravity review): implicit max for day-of-week
        # steps is 6, not 7, so 1/2 is Mon/Wed/Fri without Sunday.
        self.assertEqual(parse("0 0 * * 1/2").dow, frozenset({1, 3, 5}))
        self.assertEqual(parse("0 0 * * 7/2").dow, frozenset({0, 2, 4, 6}))
        self.assertEqual(parse("0 0 * * 5-7").dow, frozenset({5, 6, 0}))

    def test_fixed_offset_preserved(self):
        shanghai = ZoneInfo("Asia/Shanghai")
        got = next_after("0 9 * * *", datetime(2026, 12, 19, 2, 5, tzinfo=shanghai))
        self.assertEqual(got.isoformat(), "2026-12-19T09:00:00+08:00")


class TestHostileInput(unittest.TestCase):
    def assertCronError(self, expr, needle=None):
        with self.assertRaises(CronError) as ctx:
            parse(expr)
        if needle:
            self.assertIn(needle, str(ctx.exception))

    def test_empty_and_wrong_field_counts(self):
        for expr in ["", "   ", "* * * *", "* * * * * *", "0 0 0 0 0 0"]:
            self.assertCronError(expr)

    def test_out_of_range_each_field(self):
        self.assertCronError("61 0 1 1 1", "minute")
        self.assertCronError("0 24 1 1 1", "hour")
        self.assertCronError("0 0 0 1 1", "day-of-month")
        self.assertCronError("0 0 32 1 1", "day-of-month")
        self.assertCronError("0 0 1 13 1", "month")
        self.assertCronError("0 0 1 0 1", "month")
        self.assertCronError("0 0 1 1 8", "day-of-week")

    def test_malformed_pieces(self):
        for expr in ["*/0 * * * *", "1-5/0 * * * *", "1-2-3 * * * *",
                     "1,,2 * * * *", ",1 * * * *", "1, * * * *",
                     "1/2/3 * * * *", "/5 * * * *", "5/ * * * *",
                     "-5 * * * *", "5- * * * *", "** * * * *",
                     "*/-1 * * * *", "*/x * * * *", "1.5 * * * *",
                     "+5 * * * *", "0x10 * * * *", "*** * * * *",
                     "*/* * * * *", "0-999999999/9 * * * *"]:
            self.assertCronError(expr)

    def test_wrapping_ranges_rejected(self):
        self.assertCronError("0 22-2 * * *", "wrapping")
        self.assertCronError("0 0 * * FRI-MON", "wrapping")

    def test_unknown_names_and_aliases(self):
        self.assertCronError("* * * * FOO", "day-of-week")
        self.assertCronError("* * * FOO *", "month")
        self.assertCronError("@reboot", "no schedule")
        self.assertCronError("@sometimes")
        self.assertCronError("@daily extra")

    def test_quartz_extensions_rejected_clearly(self):
        # ?, L, W, # are Quartz syntax; we reject instead of guessing.
        for expr in ["0 0 ? * MON", "0 0 L * *", "0 0 15W * *", "0 0 * * 5#3"]:
            self.assertCronError(expr)

    def test_huge_and_non_ascii(self):
        self.assertCronError("9" * 10000 + " * * * *")  # length cap
        self.assertCronError("٩ * * * *")  # Arabic-Indic digit
        self.assertCronError("５ * * * *")  # full-width digit
        self.assertCronError("0 0 * * *\x00")
        self.assertCronError("*/9999999999 * * * *")

    def test_non_string_and_naive_after(self):
        for bad in [None, 42, ["* * * * *"]]:
            with self.assertRaises(CronError):
                parse(bad)
        with self.assertRaises(CronError):
            next_after("* * * * *", datetime(2026, 12, 19, 2, 5))  # naive

    def test_count_bounds(self):
        for bad in [0, -1, 1001, 2.5, True, "3"]:
            with self.assertRaises(CronError):
                next_n("* * * * *", at("2026-12-19T02:05:00Z"), bad)

    def test_error_names_the_field(self):
        try:
            parse("0 99 * * *")
            self.fail("should have raised")
        except CronError as exc:
            self.assertIn("hour", str(exc))
            self.assertIn("99", str(exc))


def brute_force(expr, after, horizon_days=45):
    """Independent minute-by-minute oracle using the parsed field sets."""
    sched = parse(expr)
    cursor = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    deadline = after + timedelta(days=horizon_days)
    while cursor <= deadline:
        dom_ok = cursor.day in sched.dom
        dow_ok = (cursor.weekday() + 1) % 7 in sched.dow
        if not sched.dom_star and not sched.dow_star:
            day_ok = dom_ok or dow_ok
        else:
            day_ok = dom_ok and dow_ok
        if (cursor.minute in sched.minutes and cursor.hour in sched.hours
                and cursor.month in sched.months and day_ok):
            return cursor
        cursor += timedelta(minutes=1)
    return None


class TestAgainstBruteForce(unittest.TestCase):
    def test_fixed_expressions(self):
        exprs = ["*/7 */5 * * *", "13 4 1,15 * *", "0 0 29 2 *",
                 "30 6 * * 1-5", "0 12 15 * 5", "59 23 31 12 *",
                 "0 0 */3 * 2", "17 3 28-31 * *"]
        starts = [at("2026-12-19T02:05:00Z"), at("2028-02-27T23:59:00Z"),
                  at("2026-04-29T12:00:00Z")]
        for expr in exprs:
            for start in starts:
                expected = brute_force(expr, start)
                if expected is None:
                    continue
                self.assertEqual(next_after(expr, start), expected, expr)

    def test_random_expressions_seeded(self):
        rng = random.Random(20261219)
        checked = 0
        for _ in range(60):
            minute = rng.choice(["*", f"*/{rng.randint(2, 30)}",
                                 str(rng.randint(0, 59))])
            hour = rng.choice(["*", str(rng.randint(0, 23)),
                               f"{(a := rng.randint(0, 12))}-{a + rng.randint(0, 11)}"])
            dom = rng.choice(["*", str(rng.randint(1, 28)), f"*/{rng.randint(2, 9)}"])
            dow = rng.choice(["*", str(rng.randint(0, 7)), "1-5"])
            expr = f"{minute} {hour} {dom} * {dow}"
            start = at("2026-12-19T02:05:00Z") + timedelta(days=rng.randint(0, 60),
                                                            minutes=rng.randint(0, 1439))
            expected = brute_force(expr, start, horizon_days=120)
            if expected is None:
                continue  # rare AND combinations can exceed the oracle window
            checked += 1
            self.assertEqual(next_after(expr, start), expected, expr)
        self.assertGreaterEqual(checked, 40)

    def test_next_n_is_strictly_increasing_and_matches(self):
        fires = next_n("*/20 9-17 * * MON-FRI", at("2026-12-19T02:05:00Z"), 50)
        self.assertTrue(all(b > a for a, b in zip(fires, fires[1:])))
        for fire in fires:
            self.assertIn(fire.minute, {0, 20, 40})
            self.assertTrue(9 <= fire.hour <= 17)
            self.assertLess(fire.weekday(), 5)


class TestCLI(unittest.TestCase):
    root = Path(__file__).resolve().parent.parent

    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "cronlens", *args],
                              capture_output=True, text=True, cwd=self.root)

    def test_cli_happy_path(self):
        result = self.run_cli("*/15 9-17 * * MON-FRI",
                              "--after", "2026-12-19T02:05:00Z", "--count", "2")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(),
                         ["2026-12-21T09:00:00+00:00", "2026-12-21T09:15:00+00:00"])

    def test_cli_tz(self):
        result = self.run_cli("0 9 * * *", "--after", "2026-12-19T02:05:00Z",
                              "--tz", "Asia/Shanghai", "--count", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        # 02:05Z is 10:05 in Shanghai, so the next 09:00 is the next day.
        self.assertEqual(result.stdout.strip(), "2026-12-20T09:00:00+08:00")

    def test_cli_prev_before_flag(self):
        # --before is the symmetric name for the --prev end time;
        # 2026-12-19 is a Saturday, previous Monday 09:00 is the 14th.
        result = self.run_cli("0 9 * * MON", "--prev",
                              "--before", "2026-12-19T00:00:00Z", "--count", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "2026-12-14T09:00:00+00:00")
        for args in [("0 9 * * MON", "--prev", "--before", "2026-12-19T00:00:00Z",
                      "--after", "2026-12-19T00:00:00Z"),
                     ("0 9 * * MON", "--before", "2026-12-19T00:00:00Z"),
                     ("0 9 * * MON", "--prev", "--before", "not-a-date")]:
            result = self.run_cli(*args)
            self.assertEqual(result.returncode, 2, args)
            self.assertIn("error:", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_cli_empty_string_args_rejected(self):
        # "" is a bad value, not a silent fallback to "now".
        for args in [("* * * * *", "--after", ""),
                     ("* * * * *", "--prev", "--before", ""),
                     ("* * * * *", "--before", ""),
                     ("* * * * *", "--tz", "")]:
            result = self.run_cli(*args)
            self.assertEqual(result.returncode, 2, args)
            self.assertIn("error:", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_cli_bad_input_no_traceback(self):
        for args in [("99 * * * *",), ("* * * * *", "--after", "2026-12-19"),
                     ("* * * * *", "--after", "not-a-date"),
                     ("* * * * *", "--tz", "Mars/Olympus"),
                     ("* * * * *", "--after", "2026-01-01T00:00:00+25:00"),
                     ("0 0 31 2 *", "--after", "2026-01-01T00:00:00Z")]:
            result = self.run_cli(*args)
            self.assertEqual(result.returncode, 2, args)
            self.assertIn("error:", result.stderr)
            self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
