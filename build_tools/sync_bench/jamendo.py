"""JamendoLyrics MultiLang references (en/es/de/fr, word-level, hand-annotated).

Dataset: https://huggingface.co/datasets/jamendolyrics/jamendolyrics
(Durand, Stoller, Ewert, ICASSP 2023). Only the data files are used: each
``subsets/<lang>/metadata.jsonl`` row lists the words with start/end and a
``line_end`` flag; the audio is ``subsets/<lang>/<file_name>`` (full mix).

Expected local layout (gitignored)::

    build_tools/sync_bench/corpus/jamendolyrics/subsets/<lang>/metadata.jsonl
    build_tools/sync_bench/corpus/jamendolyrics/subsets/<lang>/mp3/*.mp3

Download (data files only; no dataset code is run, every MP3 header checked)::

    venv/Scripts/python -m build_tools.sync_bench.jamendo --download
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional

DEFAULT_ROOT = Path(__file__).resolve().parent / "corpus" / "jamendolyrics"
HF_BASE = "https://huggingface.co/datasets/jamendolyrics/jamendolyrics/resolve/main"
LANGUAGES = ("en", "es", "de", "fr")


def _is_mp3(head: bytes) -> bool:
    return head[:3] == b"ID3" or (
        len(head) > 1 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0
    )


def _fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "sync-bench-downloader"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def download(root: Path = DEFAULT_ROOT) -> tuple[int, int]:
    """Fetch metadata + MP3s by direct URL; skip files already present.

    Returns ``(ok, rejected)``; a file whose header is not MP3 is discarded.
    """
    ok = rejected = 0
    for language in LANGUAGES:
        subset = root / "subsets" / language
        subset.mkdir(parents=True, exist_ok=True)
        meta = subset / "metadata.jsonl"
        if not meta.exists():
            meta.write_bytes(_fetch(f"{HF_BASE}/subsets/{language}/metadata.jsonl"))
        for line in meta.read_text(encoding="utf-8").splitlines():
            rel = json.loads(line)["file_name"]
            target = subset / rel
            if target.exists() and _is_mp3(target.read_bytes()[:4]):
                ok += 1
                continue
            data = _fetch(f"{HF_BASE}/subsets/{language}/{urllib.parse.quote(rel)}")
            if not _is_mp3(data[:4]):
                rejected += 1
                print(f"NOT MP3, discarded: {rel}", flush=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            ok += 1
            print(f"{language} {len(data) // 1024:6d} KB {target.name}", flush=True)
    return ok, rejected


def blocks_from_words(words: list[dict]) -> list[dict]:
    """Group annotated words into lyric lines using their ``line_end`` flag."""
    blocks: list[dict] = []
    current: list[dict] = []
    for word in words:
        text = (word.get("text") or "").strip()
        if text and float(word["end"]) > float(word["start"]):
            current.append(
                {
                    "word": text,
                    "start": float(word["start"]),
                    "end": float(word["end"]),
                    "verified": True,  # hand-annotated by the dataset authors
                }
            )
        if word.get("line_end") and current:
            blocks.append(_block(current))
            current = []
    if current:
        blocks.append(_block(current))
    return blocks


def _block(words: list[dict]) -> dict:
    return {
        "text": " ".join(w["word"] for w in words),
        "start": words[0]["start"],
        "end": words[-1]["end"],
        "words": words,
    }


def song_id(row: dict) -> str:
    return f"jl_{row['language']}_{row['name']}"


def manifest_entries(
    root: Path = DEFAULT_ROOT, languages: Optional[set[str]] = None
) -> list[dict]:
    """One manifest entry per song whose metadata and audio are present."""
    entries = []
    for meta in sorted(root.glob("subsets/*/metadata.jsonl")):
        language = meta.parent.name
        if languages and language not in languages:
            continue
        for line in meta.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if not (meta.parent / row["file_name"]).exists():
                continue
            entries.append(
                {
                    "id": song_id(row),
                    "kind": "jamendo",
                    "metadata": str(meta),
                    "name": row["name"],
                    "language": row["language"],
                }
            )
    return entries


def reference_from_jamendo(metadata: str | Path, name: str) -> dict:
    meta = Path(metadata)
    for line in meta.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["name"] == name:
            return {
                "song_id": song_id(row),
                "language": row["language"],
                "audio": None,  # vocals separated from the mix like the app
                "mix": str(meta.parent / row["file_name"]),
                "blocks": blocks_from_words(row["words"]),
                "source": "jamendolyrics",
                "flags": {
                    k: row.get(k) for k in ("lyric_overlap", "polyphonic", "non_lexical")
                },
            }
    raise KeyError(f"{name!r} not in {meta}")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--download", action="store_true")
    if parser.parse_args().download:
        ok, rejected = download()
        print(f"done: {ok} ok, {rejected} rejected")
    else:
        print(f"{len(manifest_entries())} songs available under {DEFAULT_ROOT}")
