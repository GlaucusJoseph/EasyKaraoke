"""Free the alignment / separation models a sync loaded (RAM, VRAM).

Each karaoke aligner holds a 1-2 GB model and the vocal separator another
one; kept for the whole session they can take ~6 GB. A sync calls
:func:`release_sync_models` when it ends: the next sync loads the same pinned
weights again (a few seconds), so results do not change.
"""

from __future__ import annotations

import gc
import logging
import sys

logger = logging.getLogger(__name__)


def release_sync_models() -> int:
    """Drop cached sync models; returns how many were released."""
    released = 0
    # Only modules a sync actually imported can hold models.
    hybrid_sync = sys.modules.get("src.core.hybrid_sync")
    if hybrid_sync is not None:
        released += hybrid_sync.release_aligners()
    separation = sys.modules.get("src.core.separation")
    if separation is not None:
        released += separation.release_separator()
    if not released:
        return 0
    gc.collect()
    torch = sys.modules.get("torch")
    if torch is not None:
        try:
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception as exc:  # noqa: BLE001 - freeing VRAM is best-effort
            logger.debug("torch.cuda.empty_cache failed: %s", exc)
    logger.info("Released %d sync model(s)", released)
    return released
