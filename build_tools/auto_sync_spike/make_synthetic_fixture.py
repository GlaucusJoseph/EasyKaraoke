#!/usr/bin/env python3
"""Regenerate the synthetic Spanish fixture (edge-tts + silence gaps).

Requires: edge-tts (spike-only), ffmpeg on PATH.

Audio is written under fixtures/audio/ (gitignored). Reference + lyrics JSON
are committed so CI / docs know the expected layout.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import wave
from pathlib import Path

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


async def _build() -> None:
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

    first_params, _ = _read_wav(phrase_wavs[0])
    rate, nch, sw = first_params.framerate, first_params.nchannels, first_params.sampwidth
    silence = b"\x00" * (int(rate * GAP_MS / 1000) * nch * sw)

    all_frames = b""
    t = 0.0
    phrases = []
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
            all_frames += silence
            t += GAP_MS / 1000.0

    wav_out = AUDIO_DIR / "es_mix_synthetic.wav"
    with wave.open(str(wav_out), "wb") as w:
        w.setnchannels(nch)
        w.setsampwidth(sw)
        w.setframerate(rate)
        w.writeframes(all_frames)

    reference = {
        "id": "es_mix_synthetic",
        "language": "es",
        "audio": "audio/es_mix_synthetic.wav",
        "audio_note": (
            f"Synthetic edge-tts {VOICE} + silence gaps; mono 16 kHz. "
            "Not copyrighted music. Regenerate with make_synthetic_fixture.py."
        ),
        "duration_s": round(t, 4),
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
    (ROOT / "es_mix_synthetic.reference.json").write_text(
        json.dumps(reference, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    lyrics = {
        "blocks": [
            {"text": line, "start_time": 0.0, "end_time": 0.0} for line in LINES
        ]
    }
    (ROOT / "es_mix_synthetic.lyrics.json").write_text(
        json.dumps(lyrics, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    for pw in phrase_wavs:
        pw.unlink(missing_ok=True)
    print(f"Wrote {wav_out} ({t:.3f}s)")


def main() -> None:
    asyncio.run(_build())


if __name__ == "__main__":
    main()
