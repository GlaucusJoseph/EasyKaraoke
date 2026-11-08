"""Karaoke profile by language: Japanese stays on the hybrid models, other
languages use the w2v-BERT lyrics model (no models loaded: fake aligners)."""

import pytest

from src.core.alignment.karaoke_language import (
    alignment_language_for,
    detect_lyrics_language,
    lyrics_look_japanese,
    normalize_song_language,
    resolve_karaoke_language,
)
from src.core.hybrid_sync import (
    CONFIDENCE_SINGLE,
    LYRICS_AGREE_S,
    LYRICS_DEFAULT_SHIFT_S,
    LYRICS_ONSET_SHIFT_S,
    ONSET_SHIFT_S,
    fuse_word,
    hybrid_sync,
)
from src.models import LyricBlock
from tests.test_hybrid_sync import FakeAligner, _loader, _model, _span


def _blocks(*texts, alt=None):
    blocks = [LyricBlock(id=i + 1, text=t) for i, t in enumerate(texts)]
    if alt:
        blocks[0].alt_text = alt
    return blocks


SPANISH = ("quiero bailar contigo esta noche", "dame tu corazón mi amor")
ENGLISH = ("give me the same love tonight", "I can't stop thinking of you")
ROMAJI = ("kimi no koe ga kikoeru", "yume no naka de aitai")


@pytest.mark.parametrize("texts", [SPANISH, ENGLISH])
def test_latin_lyrics_are_not_japanese(texts):
    assert not lyrics_look_japanese(_blocks(*texts))


def test_romaji_kana_or_stored_japanese_script_is_japanese():
    assert lyrics_look_japanese(_blocks(*ROMAJI))
    assert lyrics_look_japanese(_blocks("君の声が聞こえる"))
    assert lyrics_look_japanese(_blocks(*SPANISH, alt="君の声"))


SPANISH_SONG = (
    "quiero bailar contigo esta noche y no me digas que no",
    "dame tu corazón mi amor porque eres todo para mí",
    "cuando te veo se me olvida la vida que tengo",
)
ENGLISH_SONG = (
    "give me the love that you know I can feel tonight",
    "I'm not the one for you but it's all I want",
    "and when the night is over we will be alright",
)
GERMAN_SONG = (
    "ich bin nicht mehr der mann der ich mal war und du",
    "weißt das auch wenn wir uns nicht mehr sehen",
    "es ist so kalt und ich kann dich nicht vergessen",
)


def test_auto_reads_the_lyrics():
    assert resolve_karaoke_language(_blocks(*ROMAJI), None) == ("ja", "detected")
    assert resolve_karaoke_language(_blocks(*ROMAJI), "auto") == ("ja", "detected")
    assert resolve_karaoke_language(_blocks(*SPANISH_SONG), "auto") == ("es", "detected")
    assert resolve_karaoke_language(_blocks(*ENGLISH_SONG), None) == ("en", "detected")
    # Too little text to tell the language: pooled timing ("auto").
    assert resolve_karaoke_language(_blocks(*SPANISH), "auto") == ("auto", "detected")


def test_manual_choice_is_always_respected():
    assert resolve_karaoke_language(_blocks(*SPANISH), "ja") == ("ja", "user")
    # Multilingual keeps the lyrics model even for romaji lyrics.
    assert resolve_karaoke_language(_blocks(*ROMAJI), "multi") == ("auto", "user")
    assert resolve_karaoke_language(_blocks(*GERMAN_SONG), "multi") == ("de", "user")
    # Legacy language codes are used as given.
    assert resolve_karaoke_language(_blocks(*ROMAJI), "es") == ("es", "user")


def test_detect_lyrics_language_main_language_or_none():
    assert detect_lyrics_language(_blocks(*SPANISH_SONG)) == "es"
    assert detect_lyrics_language(_blocks(*ENGLISH_SONG)) == "en"
    assert detect_lyrics_language(_blocks(*GERMAN_SONG)) == "de"
    assert detect_lyrics_language(_blocks(*ROMAJI)) is None


def test_fallback_engines_get_a_language_code():
    assert alignment_language_for(_blocks(*SPANISH), "ja") == "ja"
    assert alignment_language_for(_blocks(*ROMAJI), "auto") == "ja"
    assert alignment_language_for(_blocks(*SPANISH_SONG), "auto") == "es"
    assert alignment_language_for(_blocks(*ROMAJI), "multi") is None


def test_normalize_song_language():
    assert normalize_song_language(None) == "auto"
    assert normalize_song_language("es") == "auto"
    assert normalize_song_language("multi") == "multi"
    assert normalize_song_language("ja") == "ja"


def test_non_japanese_song_uses_lyrics_model_on_vocals_and_mix():
    lyrics = FakeAligner()
    model = _model(*SPANISH)
    report = hybrid_sync(
        model, "mix.wav", "vocals.wav", language="es",
        aligners={"lyrics": lyrics}, audio_loader=_loader,
    )
    assert report["opinions_used"] == ["lyrics_mix", "lyrics_vocals"]
    assert report["align_model_id"] == "w2vbert_music_lyrics"
    assert report["onset_shift_s"] == LYRICS_ONSET_SHIFT_S["es"]
    # Lyrics text keeps accents for the multilingual vocabulary.
    lines, _window = lyrics.calls[0]
    assert lines[1][1] == "tu" and lines[1][2] == "corazón"
    first = model.get_blocks()[0].word_timings[0]
    assert first.start_time == pytest.approx(1.0 + LYRICS_ONSET_SHIFT_S["es"], abs=1e-6)


def test_unknown_language_uses_pooled_shift_and_japanese_keeps_its_own():
    report = hybrid_sync(
        _model(*SPANISH), "mix.wav", "vocals.wav", language="auto",
        aligners={"lyrics": FakeAligner()}, audio_loader=_loader,
    )
    assert report["onset_shift_s"] == LYRICS_DEFAULT_SHIFT_S
    report = hybrid_sync(
        _model(*ROMAJI), "mix.wav", "vocals.wav", language="ja",
        aligners={"romaji": FakeAligner(), "kana": FakeAligner()}, audio_loader=_loader,
    )
    assert report["onset_shift_s"] == ONSET_SHIFT_S
    assert report["opinions_used"] == ["kana_vocals", "karaoke_mix", "karaoke_vocals"]


def test_lyrics_fusion_flags_disagreement_and_low_scores():
    near, far = _span(1.0), _span(1.2)
    assert fuse_word([near, far], LYRICS_AGREE_S).confidence > CONFIDENCE_SINGLE
    assert fuse_word([near, _span(1.4)], LYRICS_AGREE_S).confidence == CONFIDENCE_SINGLE
    low_a, low_b = _span(1.0), _span(1.05)
    low_a.score = low_b.score = 0.1
    assert fuse_word([low_a, low_b], LYRICS_AGREE_S, flag_low_scores=True).confidence == CONFIDENCE_SINGLE
    assert fuse_word([low_a, low_b], LYRICS_AGREE_S).confidence > CONFIDENCE_SINGLE
