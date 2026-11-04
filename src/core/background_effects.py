"""Effects applied to the background video of an export (not to the lyrics).

The filters run in the FFmpeg ``-vf`` chain before ``ass=``, so the burned
subtitles stay sharp. Order in the chain::

    crop (zoom) -> scale -> hflip -> gblur -> hue -> colorchannelmixer -> ass=
"""

from __future__ import annotations

from dataclasses import dataclass

# Blur strength is defined for 1080p output and scaled with the output height,
# so a "light" blur looks the same at 720p and 1080p.
_BLUR_REFERENCE_HEIGHT = 1080


@dataclass(frozen=True)
class BackgroundEffects:
    """Look of the background video.

    Attributes:
        dim: Darkening, 0.0 (none) to 1.0 (black). Like a black layer with
            this opacity.
        blur: Gaussian blur sigma at 1080p output (0 = none).
        flip: Horizontal mirror.
        grayscale: Black and white.
        zoom: Centered zoom factor (1.0 = none, 1.1 = 110%).
    """

    dim: float = 0.0
    blur: float = 0.0
    flip: bool = False
    grayscale: bool = False
    zoom: float = 1.0

    @property
    def is_active(self) -> bool:
        return bool(
            self.dim > 0 or self.blur > 0 or self.flip or self.grayscale or self.zoom > 1.0
        )

    @property
    def needs_scale(self) -> bool:
        """Zoom crops the frame, so it must be scaled back to the output size."""
        return self.zoom > 1.0

    def pre_scale_filters(self) -> list[str]:
        """Filters that go before ``scale`` (the zoom crop)."""
        if self.zoom <= 1.0:
            return []
        z = f"{self.zoom:g}"
        # Centered crop (crop's default x/y), even sizes for yuv420p.
        return [f"crop=trunc(iw/{z}/2)*2:trunc(ih/{z}/2)*2"]

    def post_scale_filters(self, output_height: int) -> list[str]:
        """Filters that go after ``scale`` and before ``ass=``."""
        filters: list[str] = []
        if self.flip:
            filters.append("hflip")
        if self.blur > 0:
            height = output_height if output_height > 0 else _BLUR_REFERENCE_HEIGHT
            sigma = self.blur * height / _BLUR_REFERENCE_HEIGHT
            filters.append(f"gblur=sigma={sigma:.2f}")
        if self.grayscale:
            filters.append("hue=s=0")
        if self.dim > 0:
            k = max(0.0, 1.0 - min(1.0, self.dim))
            filters.append(f"colorchannelmixer=rr={k:.2f}:gg={k:.2f}:bb={k:.2f}")
        return filters
