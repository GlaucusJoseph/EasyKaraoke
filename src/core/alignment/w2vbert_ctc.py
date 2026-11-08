"""Lyrics CTC aligner for non-Japanese songs: ``mrfakename/w2v-bert-2.0-music-lyrics-ctc``.

w2v-BERT 2.0 character CTC trained on full song mixes (multilingual Latin,
Cyrillic, kana... vocabulary; MIT). Evaluated on JamendoLyrics en/es/de/fr
(docs/procesos/EVAL_MULTI_IDIOMA.md): 2 % of words off by > 250 ms versus 14 %
for the Japanese karaoke model on the same songs.

Differences from :class:`CharCTCAligner`: the model takes log-mel features
(not raw samples), attention cost limits chunks to 30 s, and the vocabulary
keeps accents (characters it lacks fall back to their unaccented base).
"""

from __future__ import annotations

import unicodedata

from src.core.alignment.char_ctc import CharCTCAligner

W2VBERT_MODEL = "mrfakename/w2v-bert-2.0-music-lyrics-ctc"


def lyrics_ctc_text(word: str) -> str:
    """Lowercase NFKC word (the model's text normalisation)."""
    return unicodedata.normalize("NFKC", word or "").lower()


class W2VBertLyricsAligner(CharCTCAligner):
    def __init__(self, **kwargs) -> None:
        kwargs.setdefault("max_chunk_s", 30.0)
        kwargs.setdefault("overlap_s", 6.0)
        super().__init__(model_id=W2VBERT_MODEL, **kwargs)
        self._features = None

    def _load(self):
        if self._model is not None:
            return
        super()._load()
        from transformers import AutoFeatureExtractor

        from src.core.alignment.model_source import pretrained_args

        source, pin = pretrained_args(self.model_id)
        self._features = AutoFeatureExtractor.from_pretrained(source, **pin)

    def _forward(self, tensor):
        feats = self._features(
            tensor[0].float().cpu().numpy(), sampling_rate=16000, return_tensors="pt"
        ).input_features
        return self._model(feats.to(self.device, dtype=tensor.dtype)).logits[0]

    def target_chars(self, text: str) -> list[str]:
        out = []
        for char in text:
            if char in self._vocab:
                out.append(char)
                continue
            base = unicodedata.normalize("NFKD", char)
            out.extend(b for b in base if not unicodedata.combining(b) and b in self._vocab)
        return out
