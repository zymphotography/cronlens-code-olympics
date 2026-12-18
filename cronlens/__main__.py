"""Command line interface: python3 -m cronlens "*/15 9-17 * * MON-FRI" """

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import CronError, next_n, parse, prev_n


def _parse_after(text: str) -> datetime:
    cleaned = text.strip()
    if cleaned.endswith(("Z", "z")):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(cleaned)
    except ValueError:
        raise CronError(
            f"--after '{text}' is not an ISO 8601 datetime "
            "(example: 2026-12-19T02:05:00Z)"
        )
    if parsed.tzinfo is None:
        raise CronError(
            f"--after '{text}' has no timezone offset; add Z or an offset "
            "like +08:00 so the time is unambiguous"
        )
    return parsed


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="cronlens",
        description="Validate a 5-field cron expression and print its next fire times.",
    )
    parser.add_argument("expression", help='cron expression, e.g. "*/15 9-17 * * MON-FRI"')
    parser.add_argument("--after", help="ISO 8601 start time with offset (default: now, UTC)")
    parser.add_argument("--count", type=int, default=5, help="how many fire times (1-1000, default 5)")
    parser.add_argument("--tz", help="IANA timezone for wall-clock matching, e.g. Asia/Shanghai")
    parser.add_argument("--explain", action="store_true", help="also print the parsed fields")
    parser.add_argument("--prev", action="store_true",
                        help="print previous fire times (newest first) instead of next")
    args = parser.parse_args(argv)

    try:
        schedule = parse(args.expression)
        after = _parse_after(args.after) if args.after else datetime.now(timezone.utc)
        if args.tz:
            try:
                zone = ZoneInfo(args.tz)
            except (ZoneInfoNotFoundError, ValueError):
                raise CronError(f"--tz '{args.tz}' is not a known IANA timezone")
            after = after.astimezone(zone)
        if args.explain:
            print(schedule.explain())
        fires = prev_n(schedule, after, args.count) if args.prev else next_n(schedule, after, args.count)
        for fire in fires:
            print(fire.isoformat())
    except CronError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
