"""Pure NumPy vocal activity detection (Ring A).

Detects voice/singing regions on an isolated vocals stem using RMS energy,
adaptive thresholding (Otsu bimodal separation), hysteresis, and gap closing.
This module is pure: it never imports torch, torchaudio, transformers, or whisperx.
"""

from __future__ import annotations

from typing import Any, Optional, Sequence

import numpy as np

DEFAULT_FRAME_LENGTH_S: float = 0.025
DEFAULT_HOP_LENGTH_S: float = 0.010
DEFAULT_MIN_SPEECH_DURATION_S: float = 0.15
DEFAULT_MIN_SILENCE_DURATION_S: float = 0.25
DEFAULT_SILENCE_FLOOR: float = 1e-5


def _otsu_threshold(values: np.ndarray, num_bins: int = 100) -> float:
    """Compute Otsu threshold for 1D float array."""
    v_min, v_max = float(np.min(values)), float(np.max(values))
    if v_max - v_min < 1e-6:
        return v_min
    counts, bin_edges = np.histogram(values, bins=num_bins, range=(v_min, v_max))
    bin_centers = (bin_edges[:-1] + bin_edges[1:]) / 2.0
    total = values.size

    weight_bg = np.cumsum(counts)
    weight_fg = total - weight_bg

    sum_bg = np.cumsum(counts * bin_centers)
    total_sum = sum_bg[-1]

    valid = (weight_bg > 0) & (weight_fg > 0)
    if not np.any(valid):
        return (v_min + v_max) / 2.0

    mean_bg = np.zeros_like(sum_bg, dtype=np.float64)
    mean_fg = np.zeros_like(sum_bg, dtype=np.float64)
    mean_bg[valid] = sum_bg[valid] / weight_bg[valid]
    mean_fg[valid] = (total_sum - sum_bg[valid]) / weight_fg[valid]

    var_between = np.zeros_like(sum_bg, dtype=np.float64)
    var_between[valid] = (
        weight_bg[valid].astype(np.float64)
        * weight_fg[valid].astype(np.float64)
        * (mean_bg[valid] - mean_fg[valid]) ** 2
    )

    best_idx = int(np.argmax(var_between))
    return float(bin_centers[best_idx])


def detect_vocal_activity(
    waveform: Any,
    sr: int,
    *,
    frame_length_s: float = DEFAULT_FRAME_LENGTH_S,
    hop_length_s: float = DEFAULT_HOP_LENGTH_S,
    min_speech_duration_s: float = DEFAULT_MIN_SPEECH_DURATION_S,
    min_silence_duration_s: float = DEFAULT_MIN_SILENCE_DURATION_S,
    threshold_db: Optional[float] = None,
    onset_threshold_db: Optional[float] = None,
    offset_threshold_db: Optional[float] = None,
    silence_floor: float = DEFAULT_SILENCE_FLOOR,
) -> list[tuple[float, float]]:
    """Detect vocal activity intervals in a waveform.

    Parameters:
        waveform: 1D array of audio samples (or 2D stereo averaged to mono).
        sr: Sample rate in Hz.
        frame_length_s: RMS analysis frame length in seconds (default 25 ms).
        hop_length_s: Hop length between frames in seconds (default 10 ms).
        min_speech_duration_s: Minimum duration to keep an active interval (drops blips).
        min_silence_duration_s: Maximum pause to bridge adjacent intervals (closes gaps).
        threshold_db: Explicit relative dB threshold (overrides adaptive).
        onset_threshold_db: Explicit onset threshold in dB (overrides adaptive).
        offset_threshold_db: Explicit offset threshold in dB (overrides adaptive).
        silence_floor: Minimum RMS value below which audio is considered pure silence.

    Returns:
        List of ``(start_s, end_s)`` tuples with detected vocal activity.
    """
    if sr <= 0:
        raise ValueError(f"sr must be positive, got {sr}")
    if frame_length_s <= 0 or hop_length_s <= 0:
        raise ValueError("frame_length_s and hop_length_s must be positive")

    sig = np.asarray(waveform, dtype=np.float32)
    if sig.size == 0:
        return []
    if sig.ndim > 1:
        if sig.shape[0] <= 2 and sig.shape[1] > sig.shape[0]:
            sig = np.mean(sig, axis=0)
        else:
            sig = np.mean(sig, axis=-1)
    sig = sig.reshape(-1)

    frame_len = max(1, int(round(sr * frame_length_s)))
    hop_len = max(1, int(round(sr * hop_length_s)))
    total_samples = len(sig)
    duration_s = total_samples / sr

    if total_samples < frame_len:
        rms_val = float(np.sqrt(np.mean(sig**2)))
        if rms_val < silence_floor:
            return []
        if duration_s >= min_speech_duration_s:
            return [(0.0, round(duration_s, 4))]
        return []

    windows = np.lib.stride_tricks.sliding_window_view(sig, window_shape=frame_len)[::hop_len]
    rms = np.sqrt(np.mean(windows**2, axis=-1))
    max_rms = float(np.max(rms))

    if max_rms < silence_floor:
        return []

    # Normalized dB relative to peak (peak is 0.0 dB)
    db = 20.0 * np.log10(rms / max_rms + 1e-12)
    db = np.maximum(db, -60.0)

    # Threshold determination
    if threshold_db is not None:
        th_high = float(threshold_db)
        th_low = (
            float(offset_threshold_db)
            if offset_threshold_db is not None
            else th_high - 4.0
        )
    elif onset_threshold_db is not None and offset_threshold_db is not None:
        th_high = float(onset_threshold_db)
        th_low = float(offset_threshold_db)
    else:
        # Adaptive thresholding
        db_min = float(np.min(db))
        db_max = float(np.max(db))
        if db_max - db_min < 6.0:
            # Virtually uniform energy across entire signal (e.g. continuous tone)
            return [(0.0, round(duration_s, 4))]

        if db_min >= -15.0:
            return [(0.0, round(duration_s, 4))]

        t_otsu = _otsu_threshold(db)
        t_otsu = max(-45.0, min(-15.0, t_otsu))
        th_high = min(-10.0, t_otsu + 2.0)
        th_low = max(-50.0, t_otsu - 4.0)

    # Hysteresis state machine
    is_active = False
    frame_active = np.zeros(len(rms), dtype=bool)
    for i, val in enumerate(db):
        if not is_active:
            if val >= th_high:
                is_active = True
                frame_active[i] = True
        else:
            if val >= th_low:
                frame_active[i] = True
            else:
                is_active = False

    # Extract raw active intervals
    raw_intervals: list[tuple[float, float]] = []
    in_interval = False
    start_idx = 0
    for i, active in enumerate(frame_active):
        if active and not in_interval:
            in_interval = True
            start_idx = i
        elif not active and in_interval:
            in_interval = False
            t_start = start_idx * hop_len / sr
            t_end = min(duration_s, (i - 1) * hop_len / sr + frame_len / sr)
            raw_intervals.append((round(t_start, 4), round(t_end, 4)))

    if in_interval:
        t_start = start_idx * hop_len / sr
        t_end = duration_s
        raw_intervals.append((round(t_start, 4), round(t_end, 4)))

    if not raw_intervals:
        return []

    # Close short gaps
    merged: list[tuple[float, float]] = []
    cur_start, cur_end = raw_intervals[0]
    for next_start, next_end in raw_intervals[1:]:
        gap = next_start - cur_end
        if gap <= min_silence_duration_s:
            cur_end = max(cur_end, next_end)
        else:
            merged.append((cur_start, cur_end))
            cur_start, cur_end = next_start, next_end
    merged.append((cur_start, cur_end))

    # Drop short blips
    filtered: list[tuple[float, float]] = [
        (s, e) for (s, e) in merged if (e - s) >= min_speech_duration_s
    ]
    return filtered


def total_vocal_activity_duration(intervals: Sequence[tuple[float, float]]) -> float:
    """Sum total duration across vocal intervals in seconds."""
    total = sum(max(0.0, float(end) - float(start)) for start, end in intervals)
    return round(total, 4)


def is_frame_vocal(
    frame_times: np.ndarray,
    vocal_intervals: Sequence[tuple[float, float]],
    margin_s: float = 0.05,
) -> np.ndarray:
    """Boolean mask indicating whether each frame timestamp falls in vocal activity."""
    times = np.asarray(frame_times, dtype=np.float32)
    if times.size == 0 or not vocal_intervals:
        return np.zeros(times.shape, dtype=bool)
    mask = np.zeros(times.shape, dtype=bool)
    for start, end in vocal_intervals:
        mask |= (times >= (float(start) - margin_s)) & (times <= (float(end) + margin_s))
    return mask


def _subtract_spans(
    span: tuple[float, float],
    mask_spans: Sequence[tuple[float, float]],
) -> list[tuple[float, float]]:
    """Subtract a set of mask spans from a single [start, end] span."""
    remaining = [span]
    for m_start, m_end in mask_spans:
        new_remaining = []
        for r_start, r_end in remaining:
            if m_end <= r_start or m_start >= r_end:
                new_remaining.append((r_start, r_end))
            else:
                if m_start > r_start:
                    new_remaining.append((r_start, m_start))
                if m_end < r_end:
                    new_remaining.append((m_end, r_end))
        remaining = new_remaining
    return remaining


def find_unmatched_activity_intervals(
    vocal_intervals: Sequence[tuple[float, float]],
    block_spans: Sequence[tuple[float, float]],
    *,
    min_unmatched_duration_s: float = 0.5,
) -> list[tuple[float, float]]:
    """Identify vocal activity intervals not covered by any lyric block.

    Returns suspicious vocal segments (potential ad-libs or missing lyrics)
    that exceed ``min_unmatched_duration_s``. Never alters lyric timings.
    """
    valid_blocks = [
        (float(s), float(e))
        for s, e in block_spans
        if e > s
    ]
    if not valid_blocks:
        merged_blocks: list[tuple[float, float]] = []
    else:
        sorted_blocks = sorted(valid_blocks, key=lambda item: item[0])
        merged_blocks = [sorted_blocks[0]]
        for start, end in sorted_blocks[1:]:
            prev_start, prev_end = merged_blocks[-1]
            if start <= prev_end:
                merged_blocks[-1] = (prev_start, max(prev_end, end))
            else:
                merged_blocks.append((start, end))

    unmatched: list[tuple[float, float]] = []
    for v_start, v_end in vocal_intervals:
        v_start = float(v_start)
        v_end = float(v_end)
        if v_end <= v_start:
            continue
        remaining = _subtract_spans((v_start, v_end), merged_blocks)
        for r_start, r_end in remaining:
            if (r_end - r_start) >= min_unmatched_duration_s:
                unmatched.append((round(r_start, 4), round(r_end, 4)))

    return unmatched
