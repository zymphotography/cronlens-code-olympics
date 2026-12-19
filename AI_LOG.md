# AI use log

CronLens was built during the Code Olympics Winter Championship 2026 event
window with AI assistance. This file is the single record of AI use and of
the verification runs behind the claims in `README.md`. (There is no
separate `AI_USE.md`; references to AI use point here.)

## What was used, and for what

- **Muse** — code and test drafting for the parser, the next/previous-fire
  search, the CLI, and this documentation.
- **An external model** — hostile-input test ideas (oversized digits, NUL
  bytes, non-ASCII digits, Quartz syntax).
- **Antigravity (Gemini 4 Neon)** — independent code cross-review. First
  review found 2 real bugs (a DST fall-back case that could return a past
  time; a day-of-week step that wrongly included Sunday), both fixed with
  regression tests. Re-reviews scored the work 9.2/10, then 9.7/10, then
  10.0/10, each round's findings fixed with regression tests (calendar
  extremes raising `OverflowError`, `*,15` vs `15,*` asymmetry, CLI
  `--before` flag, non-UTC-offset calendar extremes, CLI empty-string
  arguments silently falling back to "now").
- **Amazon Quick (Smart tier)** — independent review, 9.0/10 with no new
  bugs; suggested CI and symmetric prev-fire calculation. Prev-fire,
  property tests, a 3,000-case fuzz run, and multi-zone DST tests were
  added. Final Quick re-review: 9.5/10.
- **GPT-6.3 Astra (work mode)** — README/documentation review. First pass
  asked for the test count, DST/leap-year/hostile-input highlights, and
  the AI-use statement to be brought forward; done. Re-review scored
  9.1/10, deducting for (a) no recorded full 58-test run in this log,
  (b) a suspected stale `src/cronlens.py`, and (c) `AI_USE.md` /
  `AI_LOG.md` reference mismatch. Addressed below; re-review pending.

## Repository layout check (2026-12-19)

There is no `src/` directory and no `src/cronlens.py` in this repository.
The single implementation is the `cronlens/` package
(`cronlens/__init__.py`, `cronlens/__main__.py`); tests import that
package. Verified by listing the tree on 2026-12-19 before this entry
was written.

## Verification runs

### 2026-12-19T00:41:34Z — full suite, 58 tests

Command (from the repository root, Python 3.12.3):

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -v
```

Result (tail of output, exit code 0):

```text
----------------------------------------------------------------------
Ran 58 tests in 2.445s

OK
```

All 58 tests passed, covering: brute-force-oracle comparison (fixed and
seeded-random expressions), parsing/syntax, CLI behavior and exit codes,
calendar edges (leap century rule, DOM/DOW OR rule, DST gap/fall-back),
hostile input, multi-zone DST (London, Sydney, Lord Howe, Apia),
seeded property tests, the 3,000-case fuzz run, review regressions,
and `Schedule` tamper re-validation.

The README claim "58 tests, all green" refers to this run and to the
same one-command check any reviewer can repeat:

```bash
python3 -m unittest discover -s tests -v
```

## CI status

A GitHub Actions workflow (`.github/workflows/tests.yml`, Python
3.9/3.12 matrix running the same unittest command) has been prepared
locally but is **not** claimed as running: the push credential available
at submission time lacked the `workflow` scope, so the workflow file
could not be pushed. The README therefore makes no CI claim; the
58-test claim rests on the recorded local run above.
