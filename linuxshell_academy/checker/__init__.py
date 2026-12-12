"""Task checking against the sandbox state."""

from __future__ import annotations

from .engine import check_task
from .results import CheckOutcome, TaskOutcome

__all__ = ["CheckOutcome", "TaskOutcome", "check_task"]
