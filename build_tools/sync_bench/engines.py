"""Engines under benchmark. Each returns predicted blocks for a reference.

Predicted block: ``{"words": [{"start", "end", "dubious"} | None, ...]}`` with
the same word indexing as the reference (``LyricBlock.get_words``).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from src.models import LyricBlock, LyricsModel


def lyrics_model_from_reference(reference: dict, *, anchors: str = "none") -> LyricsModel:
    """Unpositioned lyrics; ``anchors="first_last"`` positions 1st/last blocks."""
    blocks = []
    count = len(reference["blocks"])
    for index, ref_block in enumerate(reference["blocks"]):
        block = LyricBlock(id=index + 1, text=ref_block["text"])
        block.alt_text = ref_block.get("alt_text")
        block.reading_text = ref_block.get("reading_text")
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


def _run_hybrid_model(reference: dict, shift_s: float | None):
    """Hybrid on unanchored lyrics; ``shift_s`` overrides ``ONSET_SHIFT_S``."""
    import src.core.hybrid_sync as hs

    model = lyrics_model_from_reference(reference)
    saved = hs.ONSET_SHIFT_S
    if shift_s is not None:
        hs.ONSET_SHIFT_S = shift_s
    try:
        report = hs.hybrid_sync(
            model,
            reference.get("mix"),
            reference["audio"],
            language=reference.get("language", "ja"),
            audio_loader=load_audio_16k,
        )
    finally:
        hs.ONSET_SHIFT_S = saved
    return model, report


def _lang_shift(reference: dict) -> float | None:
    """Candidate fix: keep +60 ms for Japanese, 0 elsewhere."""
    return None if reference.get("language", "ja").startswith("ja") else 0.0


def _hybrid_lang_shift():
    def run(reference: dict) -> list[dict]:
        model, report = _run_hybrid_model(reference, _lang_shift(reference))
        return predicted_from_model(model, report)

    return run


def pick_auto_anchors(
    predicted: list[dict], *, min_words: int = 3, min_gap_s: float | None = None
) -> list[int]:
    """Confident hybrid lines (no dubious word) to use as hard cuts.

    ``min_gap_s=None``: only the first and last confident line. Otherwise every
    confident line at least ``min_gap_s`` after the previous anchor (+ last).
    """
    confident = [
        i
        for i, block in enumerate(predicted)
        if len(block["words"]) >= min_words
        and all(w is not None and not w["dubious"] for w in block["words"])
    ]
    if len(confident) < 2:
        return confident
    if min_gap_s is None:
        return [confident[0], confident[-1]]
    picked = [confident[0]]
    for i in confident[1:-1]:
        if predicted[i]["words"][0]["start"] - predicted[picked[-1]]["words"][-1]["end"] >= min_gap_s:
            picked.append(i)
    picked.append(confident[-1])
    return picked


def _hybrid_then(engine: str, *, min_gap_s: float | None = None):
    """Hybrid places anchors (no user work), ``engine`` aligns between them.

    Anchor lines and lines outside the anchor span keep hybrid timings;
    dubious flags always come from the hybrid (the IPA ones flag ~everything).
    """

    def run(reference: dict) -> list[dict]:
        from src.core.auto_sync import sync_lyrics_to_audio

        hybrid_model, report = _run_hybrid_model(reference, _lang_shift(reference))
        hybrid_pred = predicted_from_model(hybrid_model, report)
        anchors = pick_auto_anchors(hybrid_pred, min_gap_s=min_gap_s)
        if len(anchors) < 2:
            return hybrid_pred
        model = lyrics_model_from_reference(reference)
        hybrid_blocks = hybrid_model.get_blocks()
        for index in anchors:
            block = model.get_blocks()[index]
            block.start_time = float(hybrid_blocks[index].start_time)
            block.end_time = float(hybrid_blocks[index].end_time)
            block.anchor = True
            block.mark_timing_source("manual")
        sync_lyrics_to_audio(
            model,
            reference["audio"],
            language=reference.get("language", "ja"),
            quality_mode="balanced",
            audio_source="vocals",
            align_engine=engine,
        )
        refined = predicted_from_model(model)
        anchor_set = set(anchors)
        out = []
        for index, (h_block, r_block) in enumerate(zip(hybrid_pred, refined)):
            inside = anchors[0] < index < anchors[-1] and index not in anchor_set
            if not inside or len(r_block["words"]) != len(h_block["words"]):
                out.append(h_block)
                continue
            out.append(
                {
                    "words": [
                        None if r is None else {**r, "dubious": h["dubious"] if h else True}
                        for r, h in zip(r_block["words"], h_block["words"])
                    ]
                }
            )
        return out

    return run


_AUDIO_CACHE: dict[str, object] = {}
_ALIGNERS: dict[tuple, object] = {}

# Singing-trained third-party CTC models (bench only, evaluated 2026-11-08).
SINGING_MODELS = {
    # MMS-300m fine-tuned on timed song lyrics (en/es/ja/ko/id/ur/hi);
    # personal/non-commercial license.
    "echora": "hcX02/echora-mms-300m-multilingual-lyrics-forced-aligner",
    # w2v-BERT 2.0 char CTC trained on full song mixes, multilingual; MIT.
    "w2vbert": "mrfakename/w2v-bert-2.0-music-lyrics-ctc",
}


def _vocab_aligner(model_key: str):
    """``CharCTCAligner`` over the model's own vocabulary (accents kept when
    the vocabulary has them, else stripped)."""
    import unicodedata

    from src.core.alignment.char_ctc import CharCTCAligner

    class VocabAligner(CharCTCAligner):
        def target_chars(self, text: str) -> list[str]:
            out = []
            for char in text:
                if char in self._vocab:
                    out.append(char)
                    continue
                base = unicodedata.normalize("NFKD", char)
                out.extend(b for b in base if not unicodedata.combining(b) and b in self._vocab)
            return out

    class W2VBertAligner(VocabAligner):
        """w2v-BERT takes log-mel features, not raw samples; 30 s chunks."""

        def _load(self):
            super()._load()
            from transformers import AutoFeatureExtractor

            self._features = AutoFeatureExtractor.from_pretrained(self.model_id)

        def _forward(self, tensor):
            feats = self._features(
                tensor[0].float().cpu().numpy(), sampling_rate=16000, return_tensors="pt"
            ).input_features
            return self._model(feats.to(self.device, dtype=tensor.dtype)).logits[0]

    if model_key == "w2vbert":
        return W2VBertAligner(SINGING_MODELS[model_key], max_chunk_s=30.0, overlap_s=6.0)
    return VocabAligner(SINGING_MODELS[model_key])


def _singing_ctc(model_key: str, *, input: str = "vocals"):
    """Whole-song alignment with a singing-trained model, no anchors."""

    def run(reference: dict) -> list[dict]:
        import unicodedata

        if model_key not in _ALIGNERS:
            _ALIGNERS[model_key] = _vocab_aligner(model_key)
        aligner = _ALIGNERS[model_key]
        path = reference["mix"] if input == "mix" else reference["audio"]
        audio = load_audio_16k(path)
        lines = [
            [unicodedata.normalize("NFKC", w).lower() for w in block["text"].split()]
            for block in reference["blocks"]
        ]
        try:
            result = aligner.align_lines(audio, lines)
        finally:
            aligner._cache.clear()
        return [
            {
                "words": [
                    None
                    if span is None
                    else {"start": span.start, "end": span.end, "dubious": span.score < 0.3}
                    for span in line
                ]
            }
            for line in result
        ]

    return run


def _product_karaoke(*, auto_language: bool):
    """The app's own path: ``sync_lyrics_to_audio(align_engine="karaoke")``.

    ``auto_language``: preference "Auto" (lyrics decide the profile); else the
    song's language is passed as the user preference.
    """

    def run(reference: dict) -> list[dict]:
        from src.core.auto_sync import sync_lyrics_to_audio

        model = lyrics_model_from_reference(reference)
        mix, vocals = reference.get("mix"), reference["audio"]
        report = sync_lyrics_to_audio(
            model,
            vocals,
            language=None if auto_language else reference.get("language", "ja"),
            audio_source="vocals",
            audio_meta={"mix_path": mix, "vocals_path": vocals},
            align_engine="karaoke",
        )
        return predicted_from_model(model, report)

    return run


QWEN_CACHE = Path(__file__).resolve().parent / "cache" / "qwen"


def _qwen_cached():
    """Qwen3-ForcedAligner predictions made by ``qwen_runner.py`` (own venv)."""

    def run(reference: dict) -> list[dict]:
        path = QWEN_CACHE / f"{reference['song_id']}.json"
        if not path.exists():
            raise FileNotFoundError(f"run qwen_runner.py first ({path.name})")
        return json.loads(path.read_text(encoding="utf-8"))

    return run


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
    # Candidate fixes (bench only): ONSET_SHIFT_S 0 outside Japanese, and the
    # hybrid placing automatic anchors for the IPA engine.
    "hybrid_lang_shift": _hybrid_lang_shift(),
    "hybrid_ipa_auto2": _hybrid_then("phoneme_ipa"),
    "hybrid_ipa_auto20s": _hybrid_then("phoneme_ipa", min_gap_s=20.0),
    # Singing-trained third-party models, whole song, no anchors.
    "echora_vocals": _singing_ctc("echora"),
    "w2vbert_vocals": _singing_ctc("w2vbert"),
    "w2vbert_mix": _singing_ctc("w2vbert", input="mix"),
    "qwen_fa": _qwen_cached(),
    # The app path (karaoke engine through sync_lyrics_to_audio).
    "product_karaoke_auto": _product_karaoke(auto_language=True),
    "product_karaoke_lang": _product_karaoke(auto_language=False),
}
