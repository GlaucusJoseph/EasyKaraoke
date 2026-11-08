"""Kana CTC aligner: ``sakasegawa/japanese-wav2vec2-large-hiragana-ctc``.

reazon-research japanese-wav2vec2-large (35k h) + dual CTC heads (kana at the
last layer, phonemes at layer 12); Apache-2.0. Model definition adapted from
github.com/nyosegawa/hiragana-asr (Apache-2.0). Trained on speech, so it is an
independent second opinion next to the karaoke romaji model, not a replacement.
"""

from __future__ import annotations

import os

from src.core.alignment.char_ctc import CharCTCAligner

KANA_MODEL_REPO = "sakasegawa/japanese-wav2vec2-large-hiragana-ctc"
KANA_CHECKPOINT = "best-medium-ep5-inference.pt"
KANA_ENCODER = "reazon-research/japanese-wav2vec2-large"

# fmt: off
KANA = [
    "あ", "い", "う", "え", "お", "か", "き", "く", "け", "こ",
    "さ", "し", "す", "せ", "そ", "た", "ち", "つ", "て", "と",
    "な", "に", "ぬ", "ね", "の", "は", "ひ", "ふ", "へ", "ほ",
    "ま", "み", "む", "め", "も", "や", "ゆ", "よ",
    "ら", "り", "る", "れ", "ろ", "わ", "を", "ん",
    "が", "ぎ", "ぐ", "げ", "ご", "ざ", "じ", "ず", "ぜ", "ぞ",
    "だ", "ぢ", "づ", "で", "ど", "ば", "び", "ぶ", "べ", "ぼ",
    "ぱ", "ぴ", "ぷ", "ぺ", "ぽ",
    "ぁ", "ぃ", "ぅ", "ぇ", "ぉ", "っ", "ゃ", "ゅ", "ょ", "ゎ",
    "ー",
]
# fmt: on

# Kana outside the model vocabulary → closest sound.
_FALLBACK = {"ゔ": "ぶ"}


class KanaCTCAligner(CharCTCAligner):
    def __init__(self, **kwargs) -> None:
        kwargs.setdefault("use_word_delimiter", False)
        super().__init__(model_id=KANA_MODEL_REPO, **kwargs)

    def _load(self):
        if self._model is not None:
            return
        import torch
        from transformers import Wav2Vec2Config, Wav2Vec2Model

        from src.core.alignment.model_source import hub_file, pretrained_args

        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS", "1")
        if self.device is None:
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
        path = hub_file(KANA_MODEL_REPO, KANA_CHECKPOINT)
        checkpoint = torch.load(path, map_location="cpu", weights_only=True)
        state = checkpoint.get("model_state_dict", checkpoint)
        pretrained = checkpoint.get("pretrained", KANA_ENCODER)
        source, pin = pretrained_args(pretrained)
        config = Wav2Vec2Config.from_pretrained(source, **pin)
        config.mask_time_prob = 0.0
        encoder = Wav2Vec2Model(config)
        model = torch.nn.Module()
        model.encoder = encoder
        model.kana_head = torch.nn.Linear(config.hidden_size, len(KANA) + 1)
        model.phoneme_head = torch.nn.Linear(config.hidden_size, 43)
        missing, unexpected = model.load_state_dict(state, strict=False)
        if any(k.startswith("kana_head") for k in missing):
            raise RuntimeError(f"kana checkpoint incomplete: {missing[:5]}")
        model.to(self.device).eval()
        if str(self.device).startswith("cuda"):
            model.half()
        self._model = model
        self._vocab = {k: i + 1 for i, k in enumerate(KANA)}
        self._blank_id = 0
        self._delimiter_id = None

    def _forward(self, tensor):
        hidden = self._model.encoder(tensor).last_hidden_state
        return self._model.kana_head(hidden)[0]

    def target_chars(self, text: str) -> list[str]:
        out = []
        for char in text:
            char = _FALLBACK.get(char, char)
            if char in self._vocab:
                out.append(char)
        return out
