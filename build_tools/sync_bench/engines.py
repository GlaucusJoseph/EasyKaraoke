"""Engines under benchmark. Each returns predicted blocks for a reference.

Predicted block: ``{"words": [{"start", "end", "dubious"} | None, ...]}`` with
the same word indexing as the reference (``LyricBlock.get_words``).
"""

from __future__ import annotations

from typing import Callable

from src.models import LyricBlock, LyricsModel


def lyrics_model_from_reference(reference: dict, *, anchors: str = "none") -> LyricsModel:
    """Unpositioned lyrics; ``anchors="first_last"`` positions 1st/last blocks."""
    blocks = []
    count = len(reference["blocks"])
    for index, ref_block in enumerate(reference["blocks"]):
        block = LyricBlock(id=index + 1, text=ref_block["text"])
        if anchors == "first_last" and index in (0, count - 1):
            block.start_time = float(ref_block["start"])
            block.end_time = float(ref_block["end"])
            block.anchor = True
            block.mark_timing_source("manual")
        blocks.append(block)
    return LyricsModel(blocks)


def predicted_from_model(model: LyricsModel, report: dict | None = None) -> list[dict]:
    dubious_by_id: dict[int, set[int]] = {}
    for entry in (report or {}).get("blocks") or []:
        dubious_by_id[entry.get("block_id")] = set(
            entry.get("low_conf_word_indices") or []
        ) | set(entry.get("dubious_word_indices") or [])
    predicted = []
    for block in model.get_blocks():
        flagged = dubious_by_id.get(block.id, set())
        words = []
        for index, timing in enumerate(block.word_timings or []):
            words.append(
                {
                    "start": timing.start_time,
                    "end": timing.end_time,
                    "dubious": index in flagged,
                }
            )
        predicted.append({"words": words})
    return predicted


def _current(engine: str, anchors: str, quality: str = "balanced"):
    def run(reference: dict) -> list[dict]:
        from src.core.auto_sync import sync_lyrics_to_audio

        model = lyrics_model_from_reference(reference, anchors=anchors)
        report = sync_lyrics_to_audio(
            model,
            reference["audio"],
            language=reference.get("language", "ja"),
            quality_mode=quality,
            audio_source="vocals",
            align_engine=engine,
        )
        return predicted_from_model(model, report)

    return run


def _hybrid(**options):
    def run(reference: dict) -> list[dict]:
        from src.core.hybrid_sync import hybrid_sync

        model = lyrics_model_from_reference(reference, anchors=options.get("anchors", "none"))
        report = hybrid_sync(
            model,
            None if options.get("vocals_only") else reference.get("mix"),
            None if options.get("mix_only") else reference["audio"],
            language=reference.get("language", "ja"),
            audio_loader=load_audio_16k,
        )
        return predicted_from_model(model, report)

    return run


_AUDIO_CACHE: dict[str, object] = {}
_ALIGNERS: dict[tuple, object] = {}


def load_audio_16k(path: str):
    """Product loader (ffmpeg: mp4/m4a/wav...), cached per path."""
    if path not in _AUDIO_CACHE:
        from src.core.hybrid_sync import load_audio_16k as product_load

        _AUDIO_CACHE[path] = product_load(path)
    return _AUDIO_CACHE[path]


def _karaoke_ctc(**options):
    """Spike: whole-song char CTC, no anchors (Fase 2 candidate).

    Options: ``input`` (``vocals``|``mix``), ``speeds`` (time-stretch views,
    fused when they agree), ``shift_s`` (onset bias), ``delimiter``.
    """

    def run(reference: dict) -> list[dict]:
        from src.core.alignment.align_text import classify_block_words
        from src.core.alignment.char_ctc import STAR, CharCTCAligner, romaji_ctc_text

        kana = options.get("kana", False)
        key = ("kana",) if kana else ("romaji", options.get("delimiter", True))
        if key not in _ALIGNERS:
            if kana:
                from src.core.alignment.kana_ctc import KanaCTCAligner

                _ALIGNERS[key] = KanaCTCAligner()
            else:
                _ALIGNERS[key] = CharCTCAligner(use_word_delimiter=key[1])
        aligner = _ALIGNERS[key]
        path = reference["mix"] if options.get("input") == "mix" else reference["audio"]
        audio = load_audio_16k(path)
        if kana:
            lines = [
                [w.kana if w.lang == "ja" else STAR for w in classify_block_words(block["text"].split())]
                for block in reference["blocks"]
            ]
        else:
            lines = [
                [romaji_ctc_text(w) for w in block["text"].split()]
                for block in reference["blocks"]
            ]
        views = [aligner.align_lines(audio, lines, speed=s) for s in options.get("speeds", (1.0,))]
        shift = options.get("shift_s", 0.0)
        out = []
        for line_index, line in enumerate(views[0]):
            words = []
            for word_index, span in enumerate(line):
                if span is None:
                    words.append(None)
                    continue
                starts = [
                    v[line_index][word_index].start
                    for v in views
                    if v[line_index][word_index] is not None
                ]
                start = span.start
                if len(starts) == len(views) and max(starts) - min(starts) <= 0.1:
                    start = sum(starts) / len(starts)
                words.append(
                    {
                        "start": start + shift,
                        "end": span.end + shift,
                        "dubious": span.score < 0.3,
                    }
                )
            out.append({"words": words})
        return out

    return run


ENGINES: dict[str, Callable[[dict], list[dict]]] = {
    "karaoke_ctc": _karaoke_ctc(),
    "karaoke_ctc_nodelim": _karaoke_ctc(delimiter=False),
    "karaoke_ctc_mix": _karaoke_ctc(input="mix"),
    "karaoke_ctc_views": _karaoke_ctc(speeds=(1.0, 1.05, 0.95)),
    "kana_ctc": _karaoke_ctc(kana=True),
    "kana_ctc_mix": _karaoke_ctc(kana=True, input="mix"),
    "karaoke_ctc_mix_views": _karaoke_ctc(input="mix", speeds=(1.0, 1.05, 0.95)),
    "current_ipa_firstlast": _current("phoneme_ipa", "first_last"),
    "current_ipa_noanchor": _current("phoneme_ipa", "none"),
    "current_mms_firstlast": _current("mms_fa", "first_last"),
    # WhisperX wav2vec2 model of the song's language (de/fr/pt/en/es...).
    # Non-karaoke engines need anchors: without them the product degrades to
    # the ASR "windows" fallback whatever the engine (so *_noanchor runs of
    # different engines are identical). First+last manual lines = fair setup.
    "grapheme_firstlast": _current("grapheme", "first_last"),
    "hybrid": _hybrid(),
    "hybrid_mix_only": _hybrid(mix_only=True),
    "hybrid_vocals_only": _hybrid(vocals_only=True),
}
