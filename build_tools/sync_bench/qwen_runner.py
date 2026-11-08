"""Qwen3-ForcedAligner-0.6B-hf on the benchmark (bench only, own venv).

The aligner needs a newer ``transformers`` than the app, so it runs in
``venv_qwen`` and never imports ``src``::

    venv/Scripts/python -m build_tools.sync_bench.qwen_runner export --corpus jamendo
    venv_qwen/Scripts/python build_tools/sync_bench/qwen_runner.py run
    venv/Scripts/python -m build_tools.sync_bench.run --corpus jamendo --engines qwen_fa

``export`` writes ``cache/qwen/jobs.json`` (vocals path, words per line, and
split points for songs longer than the model's 5-minute limit, taken from the
saved ``hybrid_lang_shift`` line times). ``run`` writes one prediction file per
song in the ``engines.py`` block format, read back by the ``qwen_fa`` engine.
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "cache" / "qwen"
MODEL_ID = "Qwen/Qwen3-ForcedAligner-0.6B-hf"
LANGUAGES = {"en": "English", "es": "Spanish", "de": "German", "fr": "French",
             "ja": "Japanese", "pt": "Portuguese", "it": "Italian"}
MAX_CHUNK_S = 280.0
PAD_S = 1.5


def export(corpus: str) -> None:
    sys.path.insert(0, str(HERE.parents[1]))
    from build_tools.sync_bench.reference import ensure_vocals, load_reference
    from build_tools.sync_bench.run import RESULTS_DIR, SEPARATION_CACHE, load_corpus

    jobs = []
    for entry in load_corpus(corpus):
        reference = load_reference(entry, HERE)
        ensure_vocals(reference, SEPARATION_CACHE)
        lines = [block["text"].split() for block in reference["blocks"]]
        line_times = [None] * len(lines)
        saved = RESULTS_DIR / "hybrid_lang_shift" / f"{reference['song_id']}.json"
        if saved.exists():
            for pair in json.loads(saved.read_text(encoding="utf-8"))["pairs"]:
                if pair["pred_start"] is None:
                    continue
                b = pair["block"]
                lo, hi = line_times[b] or (pair["pred_start"], pair["pred_end"])
                line_times[b] = (min(lo, pair["pred_start"]), max(hi, pair["pred_end"]))
        jobs.append({
            "song": reference["song_id"],
            "language": reference.get("language", "ja"),
            "vocals": reference["audio"],
            "lines": lines,
            "line_times": line_times,
        })
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "jobs.json").write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
    print(f"{len(jobs)} jobs -> {OUT / 'jobs.json'}")


def _norm(word: str) -> str:
    text = unicodedata.normalize("NFKC", word).lower()
    return re.sub(r"[^\w]", "", text)


def _chunks(job: dict, duration: float) -> list[tuple[float, float, list[int]]]:
    """``(t0, t1, line_indices)``; one chunk unless the song is too long."""
    all_lines = [i for i, words in enumerate(job["lines"]) if words]
    if duration <= MAX_CHUNK_S:
        return [(0.0, duration, all_lines)]
    times = job["line_times"]
    chunks, current, c0 = [], [], 0.0
    for i in all_lines:
        t = times[i]
        if current and t is not None and t[1] + PAD_S - c0 > MAX_CHUNK_S:
            prev_end = max(times[j][1] for j in current if times[j] is not None)
            cut = (prev_end + t[0]) / 2
            chunks.append((c0, cut, current))
            current, c0 = [], max(0.0, cut - PAD_S)
        current.append(i)
    chunks.append((c0, duration, current))
    return chunks


def run(only: list[str] | None = None) -> None:
    import numpy as np
    import soundfile as sf
    import torch
    import torchaudio.functional as AF
    from transformers import AutoModelForTokenClassification, AutoProcessor

    jobs = json.loads((OUT / "jobs.json").read_text(encoding="utf-8"))
    processor = AutoProcessor.from_pretrained(MODEL_ID)
    model = AutoModelForTokenClassification.from_pretrained(
        MODEL_ID, dtype=torch.bfloat16, device_map="cuda:0"
    )
    model.eval()
    for job in jobs:
        out_path = OUT / f"{job['song']}.json"
        if only and job["song"] not in only:
            continue
        if out_path.exists():
            continue
        signal, sr = sf.read(job["vocals"], dtype="float32", always_2d=True)
        signal = torch.from_numpy(signal.mean(axis=1))
        if sr != 16000:
            signal = AF.resample(signal, sr, 16000)
        audio = signal.numpy()
        duration = len(audio) / 16000
        predicted = [{"words": [None] * len(words)} for words in job["lines"]]
        for c0, c1, line_ids in _chunks(job, duration):
            ours = [(i, w) for i in line_ids for w in range(len(job["lines"][i]))]
            tokens = [job["lines"][i][w] for i, w in ours]
            keep = [k for k, t in enumerate(tokens) if _norm(t)]
            transcript = " ".join(tokens[k] for k in keep)
            piece = audio[int(c0 * 16000): int(c1 * 16000)]
            inputs, word_lists = processor.prepare_forced_aligner_inputs(
                audio=piece, transcript=transcript, language=LANGUAGES[job["language"]]
            )
            inputs = inputs.to(model.device, model.dtype)
            with torch.inference_mode():
                logits = model(**inputs).logits
            items = processor.decode_forced_alignment(
                logits=logits,
                input_ids=inputs["input_ids"],
                word_lists=word_lists,
                timestamp_token_id=model.config.timestamp_token_id,
            )[0]
            theirs = [_norm(item["text"]) for item in items]
            mine = [_norm(tokens[k]) for k in keep]
            matcher = SequenceMatcher(a=mine, b=theirs, autojunk=False)
            for block in matcher.get_matching_blocks():
                for d in range(block.size):
                    i, w = ours[keep[block.a + d]]
                    item = items[block.b + d]
                    predicted[i]["words"][w] = {
                        "start": c0 + float(item["start_time"]),
                        "end": c0 + float(item["end_time"]),
                        "dubious": False,
                    }
        out_path.write_text(json.dumps(predicted), encoding="utf-8")
        placed = sum(w is not None for b in predicted for w in b["words"])
        total = sum(len(b["words"]) for b in predicted)
        print(f"{job['song']}: {placed}/{total} words, {duration:.0f}s", flush=True)


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "run"
    if command == "export":
        corpus = sys.argv[sys.argv.index("--corpus") + 1] if "--corpus" in sys.argv else "jamendo"
        export(corpus)
    else:
        run(sys.argv[2:] or None)
