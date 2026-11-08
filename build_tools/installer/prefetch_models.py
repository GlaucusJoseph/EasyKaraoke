"""Download the Auto-sync models at install time.

Run by ``setup_runtime.cmd`` inside the freshly installed runtime, with
``HF_HOME`` / ``TORCH_HOME`` / ``EASYKARAOKE_SEPARATION_MODELS`` pointing into
the install folder. Each model is fetched through the same loader the app
uses, so the files land exactly where the app later looks for them.

The app files are not copied yet when this runs, so the model ids are repeated
here. Keep them in sync with:
    src/core/alignment/char_ctc.py   DEFAULT_KARAOKE_MODEL
    src/core/alignment/kana_ctc.py   KANA_MODEL_REPO, KANA_CHECKPOINT, KANA_ENCODER
    src/core/alignment/model_registry.py   revision pins (MODELS, EXTRA_PINNED_REPOS)
    src/core/alignment/w2vbert_ctc.py   W2VBERT_MODEL
    src/core/auto_sync.py            _ASR_MODEL_DEFAULT
    src/core/separation.py           VOCALS_MODEL

Optional engines (``phoneme_ipa``, ``mms_fa``) and align models for other
languages are not prefetched; the app still downloads them on first use.
"""

import gc
import logging
import os
import sys
import tempfile

KARAOKE_MODEL = "NextFire/mms-300m-ForcedAligner-karaoke-ja-Latn"
KANA_MODEL_REPO = "sakasegawa/japanese-wav2vec2-large-hiragana-ctc"
KANA_CHECKPOINT = "best-medium-ep5-inference.pt"
KANA_ENCODER = "reazon-research/japanese-wav2vec2-large"
W2VBERT_MODEL = "mrfakename/w2v-bert-2.0-music-lyrics-ctc"
# Pinned commits (same as model_registry.py). Changing one re-runs this script.
REVISIONS = {
    KARAOKE_MODEL: "2ab2b5f46539ee284703c281f286b01d2410ee12",
    KANA_MODEL_REPO: "d30d246cd24a225821d03d183de7bb2e769e18df",
    KANA_ENCODER: "55969d3700533972fcc4ff0e3747f0bc3c21e4c1",
    W2VBERT_MODEL: "1be91455793f86de803ac0707303a0998e423ce1",
}
ASR_MODEL = "base"
ALIGN_LANGUAGES = ("ja", "en", "es")
VOCALS_MODEL = "vocals_mel_band_roformer.ckpt"


def fetch_karaoke_aligner():
    from transformers import AutoModelForCTC, AutoProcessor

    AutoProcessor.from_pretrained(KARAOKE_MODEL, revision=REVISIONS[KARAOKE_MODEL])
    AutoModelForCTC.from_pretrained(KARAOKE_MODEL, revision=REVISIONS[KARAOKE_MODEL])


def fetch_lyrics_aligner():
    from transformers import AutoFeatureExtractor, AutoModelForCTC, AutoProcessor

    revision = REVISIONS[W2VBERT_MODEL]
    AutoProcessor.from_pretrained(W2VBERT_MODEL, revision=revision)
    AutoFeatureExtractor.from_pretrained(W2VBERT_MODEL, revision=revision)
    AutoModelForCTC.from_pretrained(W2VBERT_MODEL, revision=revision)


def fetch_kana_aligner():
    import torch
    from huggingface_hub import hf_hub_download
    from transformers import Wav2Vec2Config

    path = hf_hub_download(KANA_MODEL_REPO, KANA_CHECKPOINT, revision=REVISIONS[KANA_MODEL_REPO])
    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    encoder = checkpoint.get("pretrained", KANA_ENCODER)
    Wav2Vec2Config.from_pretrained(encoder, revision=REVISIONS.get(encoder))


def fetch_speech_model():
    import whisperx

    whisperx.load_model(ASR_MODEL, "cpu", compute_type="int8", language="ja")


def fetch_align_models():
    import whisperx

    for language in ALIGN_LANGUAGES:
        print(f"  idioma: {language}", flush=True)
        whisperx.load_align_model(language_code=language, device="cpu")
        gc.collect()


def fetch_separation_model():
    from audio_separator.separator import Separator

    with tempfile.TemporaryDirectory() as output_dir:
        separator = Separator(
            output_dir=output_dir,
            model_file_dir=os.environ["EASYKARAOKE_SEPARATION_MODELS"],
            output_format="WAV",
            log_level=logging.WARNING,
        )
        separator.load_model(model_filename=VOCALS_MODEL)


STEPS = [
    ("Alineador karaoke", fetch_karaoke_aligner),
    ("Alineador kana", fetch_kana_aligner),
    ("Alineador de letras (otros idiomas)", fetch_lyrics_aligner),
    ("Detector de voz (Whisper)", fetch_speech_model),
    ("Alineadores por idioma", fetch_align_models),
    ("Separador de voz", fetch_separation_model),
]


def main() -> int:
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS", "1")
    for index, (label, fetch) in enumerate(STEPS, start=1):
        print(f"Modelo {index}/{len(STEPS)}: {label}", flush=True)
        try:
            fetch()
        except Exception as exc:  # noqa: BLE001 — report and let the installer retry
            print(f"ERROR descargando {label}: {exc}", flush=True)
            return 1
        gc.collect()
    return 0


if __name__ == "__main__":
    sys.exit(main())
