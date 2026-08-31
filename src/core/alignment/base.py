"""Substitutable forced-alignment backend contract."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Optional, Sequence


class AlignmentError(Exception):
    """Forced-alignment backend failed (deps, OOM, empty window, or CTC)."""


@dataclass(frozen=True)
class AlignToken:
    """One CTC target: a lyric character or a ``<star>`` wildcard."""

    kind: str
    char: Optional[str] = None
    block_id: Optional[int] = None
    word_index: Optional[int] = None


@dataclass(frozen=True)
class AlignedToken:
    """A target token placed on the audio timeline."""

    token: AlignToken
    start: float
    end: float
    # CTC confidence in the bounded 0..1 range.
    score: float = 0.0


@dataclass(frozen=True)
class TokenAlignment:
    """Monotone token→time mapping for one global (or windowed) pass."""

    tokens: Sequence[AlignedToken]
    duration: float


class AlignmentBackend(ABC):
    """Produce token timings from audio. Does not rewrite lyric text."""

    @abstractmethod
    def align_global(
        self,
        audio: Any,
        tokens: Sequence[AlignToken],
        language: str,
        device: str,
        *,
        window: Optional[tuple[float, float]] = None,
    ) -> TokenAlignment:
        """Align ``tokens`` to ``audio`` (optionally cropped to ``window``)."""
