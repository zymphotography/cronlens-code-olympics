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
  bugs; suggested CI and prev-fire calculation. Prev-fire,
  property tests, a 3,000-case fuzz run, and multi-zone DST tests were
  added. Final Quick re-review: 9.5/10.
- **GPT-6.3 Astra (work mode)** — README/documentation review. First pass
  asked for the test count, DST/leap-year/hostile-input highlights, and
  the AI-use statement to be brought forward; done. Re-review scored
  9.1/10, deducting for (a) no recorded full 58-test run in this log,
  (b) a suspected stale `src/cronlens.py`, and (c) `AI_USE.md` /
  `AI_LOG.md` reference mismatch. A follow-up review still scored
  9.1/10, deducting for complex-semantics explanation, module split,
  static quality tooling, and this log's depth — all four addressed
  (see decisions table and 60-test run below). Later rounds scored
  9.2/10 and 9.3/10; the 9.3 deductions (this log lagging the code,
  a system-cron claim contradicting the documented
  normalization, GitHub About still saying 41 tests, prev/next
  wording overstating symmetry, no `tzdata` note, croniter
  version/parameters unrecorded, absolute wording) are addressed
  in the documentation-cleanup commit recorded below.

## Repository layout check (2026-12-19)

There is no `src/` directory and no `src/cronlens.py` in this repository.
The implementation is the `cronlens/` package, split by concern into
`errors.py`, `types.py` (leaf module holding `Schedule`; depends only
on `errors`), `parser.py`, `search.py`, and `cli.py`, plus
`schedule.py` as a compatibility re-export of `Schedule` from
`types.py` (with `__init__.py` re-exporting the public API and
`__main__.py` a thin entry point); tests import the package.
Verified by listing the tree on 2026-12-19.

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

The then-current README claim "58 tests, all green" referred to this run and to the
same one-command check any reviewer can repeat:

```bash
python3 -m unittest discover -s tests -v
```

## Design decisions: adopted, rejected, and why

| Decision | Source | Verdict | Reason / evidence |
|---|---|---|---|
| Vixie DOM/DOW OR rule, any wildcard-led item counts as star | cron tradition | Adopted, with documented normalization | Follows Vixie OR rule but differs from strict Vixie on `15,*` (wildcard-led item anywhere = unrestricted); `*,15` ≡ `15,*` regression-tested |
| Fall-back ambiguous time fires once, first occurrence | design | Adopted | Deterministic; second occurrence documented as not handled |
| Instant (UTC) comparison via exact integer keys | Antigravity bug | Adopted | Same-tzinfo comparison ignored fold and returned past times |
| DOW implicit step max = 6, not 7 | Antigravity bug | Adopted | `1/2` must not inject Sunday through the `7` alias |
| `prev_before`/`prev_n` counterparts | Amazon Quick | Adopted | Same DST/day rules searching backwards; strictly-before counterpart, not a literal inverse at a fire instant; round-trip property tests away from boundaries |
| Property + 3,000-case fuzz + multi-zone DST tests | Amazon Quick | Adopted | Catches classes of bugs example tests miss |
| CI (GitHub Actions) | Amazon Quick | Prepared, not claimed | Workflow file exists locally; push credential lacked `workflow` scope, so README makes no CI claim |
| `*/2` day-of-week as "restricted" | Antigravity suggestion | Rejected | README defines star by leading `*` (Vixie); changing it would break the documented rule |
| Seconds field / Quartz `? L W #` | scope | Rejected | Strict 5-field precision tool; rejected loudly, never guessed |
| Wrapping ranges (`22-2`) | scope | Rejected | Ambiguous overnight semantics; error explains the alternative |
| Module split (errors/schedule/parser/search/cli) | GPT-6.3 review | Adopted | Public API unchanged; 58 tests stayed green through the split, then 2 semantics tests added (60 total) |
| ruff + mypy strict gates in `pyproject.toml` | GPT-6.3 review | Adopted | Run clean (below); dev-only, library remains stdlib-only |

## Commit map (what landed where)

- `f00969f` — initial strict parser + next-fire calculator
- `85be852` — prev-fire symmetry, property/fuzz/multi-zone tests (51 tests)
- `a1e3efd` — Antigravity boundary fixes: calendar-extreme overflow,
  star-list asymmetry, CLI `--before` (56 tests)
- `dbd8ef4` — Schedule tamper re-validation, CLI prev tests (58 tests)
- `53c8fbd` — `explain()` re-validates; test-file main guard
- `3f5cd83` — this log with recorded 58-test run; AI-use reference unified
- `373d1e6` — module split, DOM/DOW + leap semantics section and
  tests (60 total), ruff/mypy configuration and clean runs
- `acb2dd5` — exact Vixie/croniter semantics wording, `Schedule`
  moved to leaf module `types.py` (62 tests)
- Documentation-cleanup commit (this change) — GPT-6.3 9.3 round:
  this log synced with the code, GitHub About updated to 62 tests,
  prev/next wording corrected, `tzdata` note added, croniter
  version/parameters recorded, absolute wording softened

## Verification runs (continued)

### 2026-12-19T01:25:06Z — full suite, 60 tests; ruff; mypy strict

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -v
# Ran 60 tests in 2.345s — OK (exit code 0)
ruff check cronlens tests demo.py   # ruff 0.17.8: All checks passed
mypy cronlens                       # mypy 2.5.0, strict: no issues in 7 files
```

The two tests added since the 58-test run pin the semantics GPT-6.3
flagged as under-explained: DOM/DOW OR in the prev direction (and the
1st firing on a non-Monday), and the Feb-29 sequence skipping
non-leap years in both directions.

## CI status

A GitHub Actions workflow (`.github/workflows/tests.yml`, Python
3.9/3.12 matrix running the same unittest command) has been prepared
locally but is **not** claimed as running: the push credential available
at submission time lacked the `workflow` scope, so the workflow file
could not be pushed. The README therefore makes no CI claim; the
test-count claim rests on the recorded local runs above.

## GPT-6.3 9.2 follow-up fixes

- **Vixie wording made exact.** README now states the wildcard-led
  normalization explicitly: any wildcard-led list item (`*`, `*/1`,
  `*,15`, `15,*`) makes a day field unrestricted, whereas strict Vixie
  only checks the field's first character (`15,*` restricted there).
  Verified against croniter 8.0.0 (checked 2026-12-19, default
  options, base instant 2026-12-19T00:00:00Z, three `get_next` calls
  per expression): it agrees on `15,*` (Mondays
  only) but differs on `*/1` (croniter fires `0 0 */1 * 1` daily;
  CronLens follows Vixie, Mondays only) — README states that scope,
  no blanket "matches croniter" claim. Table gained the
  `0 0 * * *` and `0 0 */1 * */1` daily rows, pinned by
  `test_both_day_fields_unrestricted_is_daily`. The 2100 rule is now
  explained (century years leap only when divisible by 400).
- **Schedule moved to leaf module `cronlens/types.py`** (depends only
  on `errors`); parser/search import from there, `cronlens/schedule.py`
  is a compatibility re-export. No parser↔schedule cycle remains
  possible; `test_parser_module_imports_standalone` pins
  `import cronlens.parser` in a subprocess.
- **No `CronLensError` dead code exists** — grep over the repo finds
  no such symbol; the only error types are `CronError`/`NoMatchError`,
  both raised and caught across parser/search/cli.
- **Static-gate entry points** in README/pyproject are now
  `ruff check .` and `mypy cronlens` from the repository root.

### 2026-12-19T01:30:25Z — full suite, 62 tests; ruff; mypy strict

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -v
# Ran 62 tests in 2.596s — OK (exit code 0)
ruff check .     # All checks passed
mypy cronlens    # strict: no issues in 8 source files
python3 -B -c "import cronlens.parser"   # standalone import OK
```

### Documentation cleanup (GPT-6.3 9.3 round) — verification

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests
# Ran 62 tests — OK
ruff check .     # All checks passed
mypy cronlens    # strict: no issues in 8 source files
```

GitHub repository About updated from "41 tests" to "62 tests" in the
same round.
