# CronLens

**Discipline: Precision** — Code Olympics Winter Championship 2026.

CronLens is a strict 5-field cron parser and next/previous-fire calculator. It answers
one question — *when does this schedule fire next?* — and refuses to
guess when the input is empty, malformed, huge, or ambiguous. Invalid,
oversized, and unsupported inputs are rejected with a clear error naming the
field and the reason where applicable; there are no tracebacks and no silent
fallbacks.

**Precision highlights, covered by the test suite (62 tests):**

- **DST rules pinned by tests:** nonexistent local times in a spring-forward gap
  are skipped; ambiguous fall-back times fire once, at the first occurrence,
  and do not return a time in the past.
- **Leap years:** including the 2100 century rule and the
  2096→2104 eight-year leap gap.
- **Hostile input rejected, not crashed on:** empty, malformed, oversized
  (10000-digit), NUL bytes, and unsupported Quartz syntax all fail fast with
  a clear error instead of a traceback or a silent guess. A seeded fuzz run
  (3,000 random strings) asserts nothing but `CronError` ever escapes.
- **Prev/next counterparts:** `prev_before`/`prev_n` apply the same DST
  and day rules searching backwards (strictly before, as `next_after` is
  strictly after). They are counterparts, not literal inverses at a fire
  instant; round-tripping is property-tested away from boundaries.
- **Multi-zone DST:** tested in America/New_York, Europe/London,
  Australia/Sydney, Australia/Lord_Howe (30-minute shift), and
  Pacific/Apia (the whole skipped day, 2011-12-30).
- **Calendar extremes:** searching past year 9999 or before year 1
  raises `NoMatchError` rather than leaking an `OverflowError`.

## Run it

Requires Python 3.9+ (standard library only, nothing to install for the
library itself). Named timezones (`--tz Asia/Shanghai`) use the standard
library `zoneinfo` module, which reads the operating system's IANA tz
database; on systems without one (notably Windows and minimal containers)
install the `tzdata` package (`pip install tzdata`) or use UTC / a fixed
offset, which need no tz database.

```bash
python3 -m cronlens "*/15 9-17 * * MON-FRI" --after 2026-12-19T02:05:00Z --count 3
# 2026-12-21T09:00:00+00:00
# 2026-12-21T09:15:00+00:00
# 2026-12-21T09:30:00+00:00

python3 -m cronlens "0 9 * * *" --tz Asia/Shanghai --explain
python3 demo.py
python3 -m cronlens "0 9 * * MON" --prev --count 3
```

Library use:

```python
from datetime import datetime, timezone
from cronlens import next_after, next_n, prev_before, prev_n, parse, CronError

next_after("0 0 29 2 *", datetime(2027, 3, 1, tzinfo=timezone.utc))
# datetime(2028, 2, 29, 0, 0, tzinfo=timezone.utc)
```

## Run the tests (one command)

```bash
python3 -m unittest discover -s tests -v
```

62 tests covering the edge cases listed below.

## Decisions

- **Fields:** `minute hour day-of-month month day-of-week`. A 6-field
  (seconds) expression is rejected, not reinterpreted.
- **Syntax:** `*`, lists (`1,15`), ranges (`9-17`), steps (`*/15`, `9-17/2`,
  and `2/20` meaning 2-to-max), month/day names (3-letter or full English,
  case-insensitive), day-of-week `0` and `7` both Sunday, and the aliases
  `@hourly @daily @midnight @weekly @monthly @yearly @annually`.
- **Day rule (Vixie, with one documented normalization):** when both
  day-of-month and day-of-week are restricted, a day matches if *either*
  matches; otherwise *both* must match. A field is unrestricted if any
  list item in it is wildcard-led (`*`, `*/1`, `*,15`, `15,*`). Strict
  Vixie cron only checks the field's first character, so under strict
  Vixie `15,*` would count as restricted; CronLens deliberately
  normalizes wildcard-led items anywhere in the list, because `*,15`
  and `15,*` select the same days and list order should not
  change semantics — on that case it agrees with croniter (both fire
  Mondays only for `0 0 15,* * 1`). Conversely `*/1` is unrestricted
  here, as in Vixie, so `0 0 */1 * 1` fires Mondays only; croniter
  differs on that one case and fires daily. So `0 0 1 * 1` fires on
  the 1st **and** every Monday, while `0 0 */1 * 1` fires on Mondays
  only, and `*,15` and `15,*` behave identically.
- **No wrapping ranges:** `22-2` and `FRI-MON` are errors with an
  explanation, not overnight spans.
- **Timezones are explicit:** `after` must be timezone-aware (the CLI
  requires `Z` or an offset; `--tz` takes an IANA name). Matching is
  wall-clock in that zone. Nonexistent local times in a spring-forward gap
  are skipped; ambiguous fall-back times fire once, at the first occurrence.
- **Strictly after:** a fire time equal to `after` is not returned again.
- **Bounded work:** expressions are capped at 500 characters, `--count` at
  1000, and the search horizon is 10 years (enough for the 2096→2104
  leap-year gap). A schedule that can never fire, like `0 0 31 2 *`,
  fails fast with a clear `NoMatchError` instead of looping.

## Complex cron semantics (the parts people get wrong)

**DOM/DOW is OR, not AND — when both are restricted.** This is the
Vixie cron rule and the single most misread part of cron. "Restricted"
means no list item in the field is wildcard-led. That last phrase is a
deliberate normalization, not strict Vixie: Vixie only inspects the
field's first character, so `15,*` is restricted there but
unrestricted here (same selected days as `*,15`, so order must not
matter; croniter agrees on `15,*`). Where CronLens follows Vixie
against croniter is `*/1`: wildcard-led, hence unrestricted, so
`0 0 */1 * 1` is Mondays only here and in Vixie, while croniter
fires it daily. (Comparison checked 2026-12-19 against croniter 8.0.0
with default options, base instant 2026-12-19T00:00:00Z, three
`get_next` calls per expression; other versions/options may differ.)

| Expression | Meaning | Fires (from Sat 2026-12-19) |
|---|---|---|
| `0 0 * * *` | daily (both unrestricted → AND of two always-true) | Sun 2026-12-20, then every day |
| `0 0 */1 * */1` | daily (`*/1` is wildcard-led → unrestricted, same as `*`) | Sun 2026-12-20, then every day |
| `0 0 1 * 1` | 1st of month **OR** Monday | Mon 2026-12-21, Mon 2026-12-28, **Fri 2027-01-01** (the 1st, not a Monday) |
| `0 0 1 * *` | 1st only (DOW is `*` → AND) | 2027-01-01 |
| `0 0 * * 1` | Mondays only (DOM is `*` → AND) | Mon 2026-12-21 |
| `0 0 */1 * 1` | Mondays only (`*/1` starts with `*` → AND) | Mon 2026-12-21, not daily |

So `0 0 1 * 1` does **not** mean "the first Monday of the month" — if
you want that, cron cannot say it in one expression. The same OR rule
applies backwards: `prev_before("0 0 1 * 1", 2026-12-19)` is Monday
2026-12-14, not 2026-12-01. Covered by `test_dom_dow_or_rule`,
`test_dom_dow_or_rule_prev_direction`, `test_star_step_dom_counts_as_star`,
and `test_star_in_list_is_order_independent` (`*,15` ≡ `15,*`).

**February 29 fires only in leap years.** `0 0 29 2 *` from 2024-03-01
fires 2028, 2032, 2036 — never in 2025–2027. And 2100 is not a leap
year despite being divisible by 4: century years are leap only when
divisible by 400 (2000 was, 2100/2200/2300 are not), so after
2096-02-29 the next fire is 2104-02-29 — an eight-year gap, which is
what the 10-year search horizon exists for. Covered by
`test_leap_day`, `test_leap_century_gap`, and
`test_leap_day_sequence_skips_non_leap_years`. Impossible dates like
`0 0 31 2 *` raise `NoMatchError` instead of rolling into March.

**Steps anchor at the field minimum (or the range start).** `*/15` in
minutes is 0,15,30,45; `2/20` means 2-to-max (2,22,42); day-of-week
`1/2` is Mon/Wed/Fri — Sunday is *not* injected via the `7` alias.

## Code layout and static checks

One concern per module; the public API (`parse`, `Schedule`,
`CronError`, `NoMatchError`, `next_after`, `next_n`, `prev_before`,
`prev_n`) is re-exported from `cronlens/__init__.py` unchanged:

- `cronlens/errors.py` — error types (`CronError`, `NoMatchError`; both
  raised and caught across parser/search/CLI — there is no other
  error class)
- `cronlens/types.py` — immutable, self-validating `Schedule` (leaf
  module: depends only on `errors`, so parser and search import it
  with no cycle; `cronlens/schedule.py` is a compatibility re-export)
- `cronlens/parser.py` — strict expression parsing (imports standalone:
  `python3 -c "import cronlens.parser"`)
- `cronlens/search.py` — next/previous search, Vixie rule, DST handling
- `cronlens/cli.py` — CLI (`cronlens/__main__.py` is a thin entry point)

Dev-only static gates are configured in `pyproject.toml` and were run
clean before submission (library itself stays stdlib-only). From the
repository root:

```bash
ruff check .       # All checks passed
mypy cronlens      # strict mode: no issues
```

## Edge cases covered by tests

Empty/whitespace input; wrong field counts; out-of-range values in every
field; step 0; malformed ranges, lists, and steps; wrapping ranges; unknown
names and aliases; Quartz syntax (`?`, `L`, `W`, `#`) rejected clearly;
10000-digit and non-ASCII-digit input; NUL bytes; naive datetimes;
count bounds; leap day including the 2100 century rule; April 31;
February 31 never firing; year rollover; the DOM/DOW OR rule and the
`*/1` star rule; DST spring-forward gap and fall-back ambiguity
(America/New_York); fixed-offset zones; CLI exit codes with no tracebacks.
Correctness of the search is also checked against an independent
minute-by-minute brute-force oracle on fixed and seeded-random expressions,
plus seeded property tests (strictly increasing/decreasing instants, field
matching, prev/next round-trip) and a 3,000-case fuzz run.

## Not handled (deliberately)

- Seconds field, Quartz `?`/`L`/`W`/`#`, and `@reboot` — rejected with a
  clear error rather than guessed.
- Wrapping ranges (`22-2`) — write two entries or a list instead.
- The second occurrence of an ambiguous fall-back time.
- Non-English month/day names.
- Schedules whose next fire is more than 10 years away.

## AI use

Built during the event window with AI assistance (Muse) for code and test
drafting, plus an external model for hostile-input test ideas. The code was
then cross-reviewed by Antigravity (Gemini 4 Neon), which found 2 real bugs —
a DST fall-back case that could return a past time, and a day-of-week step
that wrongly included Sunday — both fixed with regression tests added. A third independent review
(Amazon Quick, Smart tier) scored it 9.0/10 with no new bugs and suggested
adding CI; property/fuzz tests and prev-fire calculation were
added instead of relying on CI claims. A second Antigravity re-review then
scored it 9.2/10 and found three boundary issues — an uncaught
`OverflowError` at calendar extremes, `*,15` vs `15,*` asymmetry, and a
missing CLI `--before` flag — all fixed with regression tests. The
follow-up re-review scored it 9.7/10; its two remaining boundary bugs
(non-UTC-offset calendar extremes, CLI empty-string arguments silently
falling back to "now") were likewise fixed with regression tests. The
final Antigravity re-review scored it 10.0/10 and the final Amazon Quick
re-review 9.5/10. All
behavior claims above are backed by the test suite in `tests/` (62 tests;
the recorded full run is in [`AI_LOG.md`](AI_LOG.md), which is
also the complete AI-use statement for this submission), and the final
code was reviewed and run by the team before submission.
