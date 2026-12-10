"""Abstain policies for agent pre-speech guard behavior."""

from __future__ import annotations

from enum import StrEnum


class AbstainPolicy(StrEnum):
    """How `guard` behaves when some draft claims fail verification."""

    HARD = "hard"
    """Reject the entire answer if any claim fails (default abstain-over-guess)."""

    SOFT = "soft"
    """Emit verified claims only and record dropped claim text in `Answer.dropped_claims`."""
