# CronLens

**Discipline: Precision** — Code Olympics Winter Championship 2026.

CronLens is a strict 5-field cron parser and next/previous-fire calculator. It answers
one question exactly — *when does this schedule fire next?* — and refuses to
guess when the input is empty, malformed, huge, or ambiguous. Invalid,
oversized, and unsupported inputs are rejected with a clear error naming the
field and the reason where applicable; there are no tracebacks and no silent
fallbacks.

**Precision highlights, all covered by the test suite (58 tests, all green):**

- **DST handled exactly:** nonexistent local times in a spring-forward gap
  are skipped; ambiguous fall-back times fire once, at the first occurrence,
  and never return a time in the past.
- **Leap years handled exactly:** including the 2100 century rule and the
  2096→2104 eight-year leap gap.
- **Hostile input rejected, not crashed on:** empty, malformed, oversized
  (10000-digit), NUL bytes, and unsupported Quartz syntax all fail fast with
  a clear error instead of a traceback or a silent guess. A seeded fuzz run
  (3,000 random strings) asserts nothing but `CronError` ever escapes.
- **Symmetric prev/next:** `prev_before`/`prev_n` mirror `next_after`/`next_n`
  exactly (same DST and day rules), property-tested for round-tripping.
- **Multi-zone DST:** tested in America/New_York, Europe/London,
  Australia/Sydney, Australia/Lord_Howe (30-minute shift), and
  Pacific/Apia (the whole skipped day, 2011-12-30).
- **Calendar extremes:** searching past year 9999 or before year 1
  raises `NoMatchError`, never an uncaught `OverflowError`.

## Run it

Requires Python 3.9+ (standard library only, nothing to install).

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

58 tests, all green, covering the edge cases listed below.

## Decisions

- **Fields:** `minute hour day-of-month month day-of-week`. A 6-field
  (seconds) expression is rejected, not reinterpreted.
- **Syntax:** `*`, lists (`1,15`), ranges (`9-17`), steps (`*/15`, `9-17/2`,
  and `2/20` meaning 2-to-max), month/day names (3-letter or full English,
  case-insensitive), day-of-week `0` and `7` both Sunday, and the aliases
  `@hourly @daily @midnight @weekly @monthly @yearly @annually`.
- **Day rule (Vixie):** when both day-of-month and day-of-week are
  restricted (no list item in the field starts with `*`), a day matches
  if *either* matches; otherwise *both* must match. So `0 0 1 * 1` fires
  on the 1st **and** every Monday, while `0 0 */1 * 1` fires on Mondays
  only. `*,15` and `15,*` select the same days and behave identically.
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
adding CI; property/fuzz tests and symmetric prev-fire calculation were
added instead of relying on CI claims. A second Antigravity re-review then
scored it 9.2/10 and found three boundary issues — an uncaught
`OverflowError` at calendar extremes, `*,15` vs `15,*` asymmetry, and a
missing CLI `--before` flag — all fixed with regression tests. The
follow-up re-review scored it 9.7/10; its two remaining boundary bugs
(non-UTC-offset calendar extremes, CLI empty-string arguments silently
falling back to "now") were likewise fixed with regression tests. The
final Antigravity re-review scored it 10.0/10 and the final Amazon Quick
re-review 9.5/10. All
behavior claims above are backed by the test suite in `tests/` (58 tests,
all green; the recorded full run is in [`AI_LOG.md`](AI_LOG.md), which is
also the complete AI-use statement for this submission), and the final
code was reviewed and run by the team before submission.
