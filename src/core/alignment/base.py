"""Substitutable forced-alignment backend contract."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Optional, Sequence

from src.core.user_errors import UserFacingError


class AlignmentError(UserFacingError):
    """Forced-alignment backend failed (deps, OOM, empty window, or CTC)."""


@dataclass(frozen=True)
class AlignToken:
    """One CTC target: an alignable unit or a ``<star>`` wildcard.

    ``unit`` is canonical (grapheme, phoneme, romanized character, or space).
    ``char`` is a backward-compatible alias kept so existing constructors and
    readers keep working during the phonetic migration.
    """

    kind: str
    char: Optional[str] = None
    block_id: Optional[int] = None
    word_index: Optional[int] = None
    unit: Optional[str] = None

    def __post_init__(self) -> None:
        if (
            self.unit is not None
            and self.char is not None
            and self.unit != self.char
        ):
            raise ValueError("AlignToken.unit and AlignToken.char disagree")
        canonical = self.unit if self.unit is not None else self.char
        object.__setattr__(self, "unit", canonical)
        object.__setattr__(self, "char", canonical)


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
    unit_kind: Optional[str] = None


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
