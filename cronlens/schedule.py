"""Compatibility re-export: Schedule now lives in ``cronlens.types``.

Kept so ``from cronlens.schedule import Schedule`` keeps working; new
code should import from ``cronlens.types`` (or the package root).
"""

from .types import Schedule

__all__ = ["Schedule"]
