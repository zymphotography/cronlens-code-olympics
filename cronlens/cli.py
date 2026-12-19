"""Command line interface (python3 -m cronlens ...); see cronlens/__main__.py."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .errors import CronError
from .parser import parse
from .search import next_n, prev_n


def _parse_moment(text: str, flag: str) -> datetime:
    cleaned = text.strip()
    if cleaned.endswith(("Z", "z")):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(cleaned)
    except ValueError:
        raise CronError(
            f"{flag} '{text}' is not an ISO 8601 datetime "
            "(example: 2026-12-19T02:05:00Z)"
        ) from None
    if parsed.tzinfo is None:
        raise CronError(
            f"{flag} '{text}' has no timezone offset; add Z or an offset "
            "like +08:00 so the time is unambiguous"
        )
    return parsed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="cronlens",
        description="Validate a 5-field cron expression and print its "
                    "next (or with --prev, previous) fire times.",
    )
    parser.add_argument("expression", help='cron expression, e.g. "*/15 9-17 * * MON-FRI"')
    parser.add_argument("--after", help="ISO 8601 start time with offset (default: now, UTC)")
    parser.add_argument("--before", help="ISO 8601 end time with offset for --prev "
                                         "(default: now, UTC)")
    parser.add_argument("--count", type=int, default=5,
                        help="how many fire times (1-1000, default 5)")
    parser.add_argument("--tz",
                        help="IANA timezone for wall-clock matching, e.g. Asia/Shanghai")
    parser.add_argument("--explain", action="store_true",
                        help="also print the parsed fields")
    parser.add_argument("--prev", action="store_true",
                        help="print previous fire times (newest first) instead of next")
    args = parser.parse_args(argv)

    try:
        schedule = parse(args.expression)
        # is-not-None, not truthiness: an empty string is a bad value
        # to reject, not a silent fallback to "now".
        if args.after is not None and args.before is not None:
            raise CronError("use either --after or --before, not both")
        if args.before is not None and not args.prev:
            raise CronError("--before only makes sense together with --prev")
        # --after stays accepted with --prev as a legacy alias for the
        # same moment; --before is the symmetric name.
        moment_text = args.before if args.before is not None else args.after
        flag = "--before" if args.before is not None else "--after"
        after = (_parse_moment(moment_text, flag) if moment_text is not None
                 else datetime.now(timezone.utc))
        if args.tz is not None:
            try:
                zone = ZoneInfo(args.tz)
            except (ZoneInfoNotFoundError, ValueError):
                raise CronError(f"--tz '{args.tz}' is not a known IANA timezone") from None
            after = after.astimezone(zone)
        if args.explain:
            print(schedule.explain())
        fires = (prev_n(schedule, after, args.count) if args.prev
                 else next_n(schedule, after, args.count))
        for fire in fires:
            print(fire.isoformat())
    except CronError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OverflowError:
        print("error: that moment is outside the representable date range",
              file=sys.stderr)
        return 2
    except BrokenPipeError:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
