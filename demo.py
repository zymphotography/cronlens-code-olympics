"""Short demo: python3 demo.py"""

from datetime import datetime, timezone

from cronlens import CronError, next_n

AFTER = datetime(2026, 12, 19, 2, 5, tzinfo=timezone.utc)

for expr in ["*/15 9-17 * * MON-FRI", "0 0 29 2 *", "0 0 1 * 1", "@weekly"]:
    print(expr)
    for fire in next_n(expr, AFTER, 3):
        print("  ", fire.isoformat())

for expr in ["61 * * * *", "0 0 31 2 *", "0 22-2 * * *"]:
    try:
        next_n(expr, AFTER, 1)
    except CronError as exc:
        print(expr, "->", exc)

from cronlens import prev_n
print("prev of 0 9 * * MON:")
for fire in prev_n("0 9 * * MON", AFTER, 3):
    print("  ", fire.isoformat())
