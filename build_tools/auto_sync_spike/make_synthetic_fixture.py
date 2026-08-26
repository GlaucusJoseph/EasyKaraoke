#!/usr/bin/env python3
"""Regenerate synthetic Spanish fixtures (edge-tts + silence gaps).

Variants:
  - es_mix_synthetic: phrases from t≈0 (short clip, no intro)
  - es_mix_synthetic_intro: ~10 s silence pad + same phrases (intro failure case)

Requires: edge-tts (spike-only), ffmpeg on PATH.

Audio is written under fixtures/audio/ (gitignored). Reference + lyrics JSON
are committed so CI / docs know the expected layout.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import wave
from pathlib import Path
from typing import List, Sequence, Tuple

ROOT = Path(__file__).resolve().parent / "fixtures"
AUDIO_DIR = ROOT / "audio"

LINES = [
    "Hola amigos del karaoke",
    "Cantemos juntos esta noche",
    "La musica suena fuerte",
    "Y el ritmo no se detiene",
]
GAP_MS = 400
VOICE = "es-ES-ElviraNeural"
INTRO_PAD_S = 10.0


async def _speak(line: str, out_mp3: Path) -> None:
    import edge_tts

    await edge_tts.Communicate(line, VOICE).save(str(out_mp3))


def _mp3_to_wav(mp3: Path, wav: Path) -> None:
    subprocess.check_call(
        ["ffmpeg", "-y", "-i", str(mp3), "-ac", "1", "-ar", "16000", str(wav)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _read_wav(path: Path):
    with wave.open(str(path), "rb") as w:
        return w.getparams(), w.readframes(w.getnframes())


def _concat_phrases(
    phrase_wavs: Sequence[Path],
    *,
    intro_pad_s: float = 0.0,
) -> Tuple[bytes, int, int, int, float, List[dict]]:
    first_params, _ = _read_wav(phrase_wavs[0])
    rate, nch, sw = first_params.framerate, first_params.nchannels, first_params.sampwidth
    silence_gap = b"\x00" * (int(rate * GAP_MS / 1000) * nch * sw)
    silence_intro = b"\x00" * (int(rate * intro_pad_s) * nch * sw)

    all_frames = silence_intro
    t = float(intro_pad_s)
    phrases: List[dict] = []
    for i, (line, pw) in enumerate(zip(LINES, phrase_wavs)):
        params, frames = _read_wav(pw)
        assert params.framerate == rate
        nframes = len(frames) // (nch * sw)
        dur = nframes / rate
        start, end = t, t + dur
        words = line.split()
        wdur = dur / len(words)
        word_refs = [
            {
                "word": w,
                "start": round(start + j * wdur, 4),
                "end": round(start + (j + 1) * wdur, 4),
            }
            for j, w in enumerate(words)
        ]
        phrases.append(
            {
                "text": line,
                "start": round(start, 4),
                "end": round(end, 4),
                "words": word_refs,
            }
        )
        all_frames += frames
        t = end
        if i < len(LINES) - 1:
            all_frames += silence_gap
            t += GAP_MS / 1000.0
    return all_frames, rate, nch, sw, t, phrases


def _write_fixture(
    *,
    fixture_id: str,
    wav_name: str,
    frames: bytes,
    rate: int,
    nch: int,
    sw: int,
    duration_s: float,
    phrases: Sequence[dict],
    intro_pad_s: float,
) -> Path:
    wav_out = AUDIO_DIR / wav_name
    with wave.open(str(wav_out), "wb") as w:
        w.setnchannels(nch)
        w.setsampwidth(sw)
        w.setframerate(rate)
        w.writeframes(frames)

    intro_note = (
        f" Leading silence pad {intro_pad_s:.1f}s (intro failure fixture)."
        if intro_pad_s > 0
        else ""
    )
    reference = {
        "id": fixture_id,
        "language": "es",
        "audio": f"audio/{wav_name}",
        "audio_note": (
            f"Synthetic edge-tts {VOICE} + silence gaps; mono 16 kHz.{intro_note} "
            "Not copyrighted music. Regenerate with make_synthetic_fixture.py."
        ),
        "duration_s": round(duration_s, 4),
        "intro_pad_s": intro_pad_s,
        "tts_voice": VOICE,
        "phrase_ref_quality": "exact_from_concat",
        "word_ref_quality": (
            "equal_split_approx_within_phrase (weak; phrase MAE is primary)"
        ),
        "blocks": [
            {
                "text": p["text"],
                "ref_start": p["start"],
                "ref_end": p["end"],
                "ref_words": p["words"],
            }
            for p in phrases
        ],
    }
    (ROOT / f"{fixture_id}.reference.json").write_text(
        json.dumps(reference, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    lyrics = {
        "blocks": [
            {"text": line, "start_time": 0.0, "end_time": 0.0} for line in LINES
        ]
    }
    (ROOT / f"{fixture_id}.lyrics.json").write_text(
        json.dumps(lyrics, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Wrote {wav_out} ({duration_s:.3f}s); ref_start[0]={phrases[0]['start']}")
    return wav_out


async def _build(*, with_intro: bool, short_only: bool) -> None:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    phrase_wavs = []
    for i, line in enumerate(LINES):
        mp3 = AUDIO_DIR / f"_phrase_{i}.mp3"
        wav = AUDIO_DIR / f"_phrase_{i}.wav"
        print("TTS:", line)
        await _speak(line, mp3)
        _mp3_to_wav(mp3, wav)
        mp3.unlink(missing_ok=True)
        phrase_wavs.append(wav)

    if not short_only:
        frames, rate, nch, sw, dur, phrases = _concat_phrases(phrase_wavs, intro_pad_s=0.0)
        _write_fixture(
            fixture_id="es_mix_synthetic",
            wav_name="es_mix_synthetic.wav",
            frames=frames,
            rate=rate,
            nch=nch,
            sw=sw,
            duration_s=dur,
            phrases=phrases,
            intro_pad_s=0.0,
        )

    if with_intro:
        frames, rate, nch, sw, dur, phrases = _concat_phrases(
            phrase_wavs, intro_pad_s=INTRO_PAD_S
        )
        _write_fixture(
            fixture_id="es_mix_synthetic_intro",
            wav_name="es_mix_synthetic_intro.wav",
            frames=frames,
            rate=rate,
            nch=nch,
            sw=sw,
            duration_s=dur,
            phrases=phrases,
            intro_pad_s=INTRO_PAD_S,
        )

    for pw in phrase_wavs:
        pw.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--intro-only",
        action="store_true",
        help="Only regenerate the intro-pad fixture",
    )
    parser.add_argument(
        "--no-intro",
        action="store_true",
        help="Only regenerate the short (no-intro) fixture",
    )
    args = parser.parse_args()
    if args.intro_only and args.no_intro:
        parser.error("Use only one of --intro-only / --no-intro")
    if args.intro_only:
        asyncio.run(_build(with_intro=True, short_only=True))
    elif args.no_intro:
        asyncio.run(_build(with_intro=False, short_only=False))
    else:
        asyncio.run(_build(with_intro=True, short_only=False))


if __name__ == "__main__":
    main()
