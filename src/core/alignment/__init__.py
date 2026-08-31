"""Forced-alignment backends for Auto-sync (global CTC + hard cuts)."""

from src.core.alignment.base import (
    AlignedToken,
    AlignmentBackend,
    AlignmentError,
    AlignToken,
    TokenAlignment,
)
from src.core.alignment.cuts import (
    AnchorCut,
    first_last_cuts_from_blocks,
    resolve_alignment_spans,
    resolve_anchor_cuts,
)
from src.core.alignment.tokens import (
    build_align_tokens,
    sanitize_text_for_ctc,
    token_alignment_to_segments,
)

__all__ = [
    "AlignedToken",
    "AlignmentBackend",
    "AlignmentError",
    "AlignToken",
    "AnchorCut",
    "TokenAlignment",
    "build_align_tokens",
    "first_last_cuts_from_blocks",
    "resolve_anchor_cuts",
    "resolve_alignment_spans",
    "sanitize_text_for_ctc",
    "token_alignment_to_segments",
]
