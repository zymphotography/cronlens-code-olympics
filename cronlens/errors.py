"""Error types for CronLens.

Kept in their own module so the parser, the search engine, and the CLI
can all raise/catch them without circular imports.
"""


class CronError(ValueError):
    """Malformed or out-of-range cron expression. Message names the field."""


class NoMatchError(CronError):
    """Expression is valid but never fires within the search horizon."""
