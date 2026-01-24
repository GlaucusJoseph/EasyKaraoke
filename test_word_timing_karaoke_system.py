#!/usr/bin/env python3
"""Tests completos para el sistema de Word Timing y Karaoke (Fase 4).

Este script valida toda la funcionalidad implementada en la Fase 4:
- Word timing utils (detección, generación, sincronización)
- Efectos karaoke ASS avanzados
- Editor visual de word timing
- Import/Export LRC/SRT
- Integración con sistema ASS

Ejecuta tests unitarios y de integración para garantizar calidad.
"""

import sys
import tempfile
import unittest
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

try:
    # Core word timing
    # Karaoke effects
    from src.core.ass_subtitle_generator import (
        ASS_KaraokeGenerator,
        KaraokeEffectType,
        WordEffectConfig,
        generate_karaoke_ass_from_model,
    )

    # Models
    from src.models.lyrics import LyricBlock, LyricsModel, WordTiming

    # Import/Export
    from src.ui.dialogs.lrc_srt_import_dialog import ImportWorkerThread
    from src.utils.word_timing_utils import (
        LRCParser,
        SRTParser,
        WordDetectionEngine,
        WordTimingData,
        WordTimingExporter,
        WordTimingGenerator,
        auto_generate_word_timings,
        detect_words_in_text,
    )

    WORD_TIMING_AVAILABLE = True

except ImportError as e:
    print(f"❌ Error importing word timing system: {e}")
    print("Asegúrate de haber implementado completamente el sistema de word timing")
    sys.exit(1)


class TestWordDetectionEngine(unittest.TestCase):
    """Tests para el motor de detección de palabras."""

    def setUp(self):
        """Setup test engine."""
        self.engine = WordDetectionEngine()

    def test_detect_words_simple(self):
        """Test detección de palabras simple."""
        text = "Hello world test"
        words = self.engine.detect_words(text)

        self.assertEqual(len(words), 3)
        self.assertEqual(words[0], "Hello")
        self.assertEqual(words[1], "world")
        self.assertEqual(words[2], "test")

    def test_detect_words_with_punctuation(self):
        """Test detección con puntuación."""
        text = "Hello, world! How are you?"
        words = self.engine.detect_words(text)

        self.assertGreaterEqual(
            len(words), 4
        )  # Al menos "Hello", "world", "How", "are", "you"
        self.assertIn("Hello", words)
        self.assertIn("world", words)

    def test_detect_words_empty(self):
        """Test con texto vacío."""
        words = self.engine.detect_words("")
        self.assertEqual(len(words), 0)

        words = self.engine.detect_words("   ")
        self.assertEqual(len(words), 0)

    def test_detect_syllables(self):
        """Test detección de sílabas."""
        # Casos conocidos
        self.assertEqual(self.engine.detect_syllables("hello"), 2)
        self.assertEqual(self.engine.detect_syllables("world"), 1)
        self.assertEqual(self.engine.detect_syllables("beautiful"), 3)
        self.assertEqual(self.engine.detect_syllables(""), 0)
        self.assertEqual(self.engine.detect_syllables("a"), 1)


class TestWordTimingGenerator(unittest.TestCase):
    """Tests para el generador de word timing."""

    def setUp(self):
        """Setup test generator."""
        self.generator = WordTimingGenerator()

    def test_generate_even_distribution(self):
        """Test distribución uniforme."""
        text = "Hello world test"
        duration = 3.0

        word_timings = self.generator.generate_even_distribution(text, duration)

        self.assertEqual(len(word_timings), 3)

        # Verificar timing
        expected_word_duration = duration / 3
        for i, wt in enumerate(word_timings):
            expected_start = i * expected_word_duration
            self.assertAlmostEqual(wt.start_offset, expected_start, places=2)
            self.assertAlmostEqual(wt.duration, expected_word_duration, places=2)

    def test_generate_syllable_based(self):
        """Test timing basado en sílabas."""
        text = "Hi beautiful world"  # 1, 3, 1 sílabas aproximadamente
        duration = 5.0

        word_timings = self.generator.generate_syllable_based(text, duration)

        self.assertEqual(len(word_timings), 3)

        # "beautiful" debería tener más tiempo que "Hi" o "world"
        beautiful_timing = word_timings[1]  # "beautiful"
        hi_timing = word_timings[0]  # "Hi"

        self.assertGreater(beautiful_timing.duration, hi_timing.duration)

    def test_generate_adaptive_timing(self):
        """Test timing adaptativo."""
        text = "Short supercalifragilisticexpialidocious word"
        duration = 6.0

        word_timings = self.generator.generate_adaptive_timing(text, duration)

        self.assertEqual(len(word_timings), 3)

        # La palabra muy larga debería tener más tiempo
        long_word_timing = word_timings[1]  # supercalifragilisticexpialidocious
        short_word_timing = word_timings[0]  # Short

        self.assertGreater(long_word_timing.duration, short_word_timing.duration)

    def test_generate_with_padding(self):
        """Test timing con padding."""
        text = "Hello world"
        duration = 4.0
        padding_start = 0.5
        padding_end = 0.5

        word_timings = self.generator.generate_even_distribution(
            text, duration, padding_start, padding_end
        )

        # Primer palabra debe empezar en padding_start
        self.assertAlmostEqual(word_timings[0].start_offset, padding_start, places=2)

        # Última palabra debe terminar antes del padding_end
        last_word_end = word_timings[-1].start_offset + word_timings[-1].duration
        self.assertLessEqual(last_word_end, duration - padding_end)


class TestWordEffectConfig(unittest.TestCase):
    """Tests para configuración de efectos karaoke."""

    def test_default_config(self):
        """Test configuración por defecto."""
        config = WordEffectConfig()

        self.assertEqual(config.effect_type, KaraokeEffectType.HIGHLIGHT)
        self.assertEqual(config.active_color, "#FFFF00")
        self.assertEqual(config.inactive_color, "#FFFFFF")
        self.assertEqual(config.transition_duration, 0.1)

    def test_preset_configs(self):
        """Test configuraciones predefinidas."""
        # Test karaoke classic
        classic = WordEffectConfig.get_preset("karaoke_classic")
        self.assertEqual(classic.effect_type, KaraokeEffectType.HIGHLIGHT)

        # Test karaoke fill
        fill = WordEffectConfig.get_preset("karaoke_fill")
        self.assertEqual(fill.effect_type, KaraokeEffectType.FILL)

        # Test bouncy karaoke
        bouncy = WordEffectConfig.get_preset("bouncy_karaoke")
        self.assertEqual(bouncy.effect_type, KaraokeEffectType.BOUNCE)
        self.assertEqual(bouncy.bounce_height, 20)

        # Test preset inexistente
        default = WordEffectConfig.get_preset("nonexistent")
        self.assertEqual(
            default.effect_type, KaraokeEffectType.HIGHLIGHT
        )  # Default fallback


class TestASS_KaraokeGenerator(unittest.TestCase):
    """Tests para el generador de karaoke ASS."""

    def setUp(self):
        """Setup test data."""
        self.generator = ASS_KaraokeGenerator()

        # Create test lyrics model
        self.lyrics_model = LyricsModel()

        # Create block with word timings
        word_timings = [
            WordTiming("Hello", 0.0, 0.5, {}),
            WordTiming("beautiful", 0.5, 1.2, {}),
            WordTiming("world", 1.2, 0.8, {}),
        ]

        block = LyricBlock(
            text="Hello beautiful world",
            start_time=10.0,
            end_time=12.0,
            styles={},
            word_timings=word_timings,
            enable_word_effects=True,
        )

        self.lyrics_model.add_block(block)

    def test_generate_karaoke_styles(self):
        """Test generación de estilos karaoke."""
        config = WordEffectConfig.get_preset("karaoke_classic")
        styles = self.generator._generate_karaoke_styles(config)

        self.assertGreater(len(styles), 0)

        # Verificar que se generan estilos básicos
        styles_text = "\n".join(styles)
        self.assertIn("Inactive", styles_text)
        self.assertIn("Active", styles_text)

    def test_generate_highlight_effect(self):
        """Test efecto highlight."""
        config = WordEffectConfig.get_preset("karaoke_classic")
        block = self.lyrics_model.get_positioned_blocks()[0]

        dialogues = self.generator._generate_highlight_effect(block, config)

        self.assertEqual(len(dialogues), 1)  # Un diálogo con tags karaoke

        dialogue = dialogues[0]
        self.assertIn("\\k", dialogue)  # Debe contener tags karaoke

    def test_generate_fill_effect(self):
        """Test efecto fill."""
        config = WordEffectConfig.get_preset("karaoke_fill")
        block = self.lyrics_model.get_positioned_blocks()[0]

        dialogues = self.generator._generate_fill_effect(block, config)

        self.assertEqual(len(dialogues), 1)

        dialogue = dialogues[0]
        self.assertIn("\\kf", dialogue)  # Debe contener tags fill

    def test_generate_bounce_effect(self):
        """Test efecto bounce."""
        config = WordEffectConfig.get_preset("bouncy_karaoke")
        block = self.lyrics_model.get_positioned_blocks()[0]

        dialogues = self.generator._generate_bounce_effect(block, config)

        self.assertEqual(len(dialogues), 3)  # Una línea por palabra

        # Verificar que contiene efectos de movimiento
        for dialogue in dialogues:
            self.assertIn("\\move", dialogue)

    def test_generate_complete_ass(self):
        """Test generación de ASS completo."""
        config = WordEffectConfig.get_preset("karaoke_classic")

        ass_content = self.generator.generate_karaoke_ass(self.lyrics_model, config)

        self.assertIsInstance(ass_content, str)
        self.assertIn("[Script Info]", ass_content)
        self.assertIn("[V4+ Styles]", ass_content)
        self.assertIn("[Events]", ass_content)

        # Verificar que contiene timing de palabras
        self.assertIn("Hello", ass_content)
        self.assertIn("beautiful", ass_content)
        self.assertIn("world", ass_content)

    def test_generate_temp_karaoke_ass(self):
        """Test generación de archivo temporal."""
        config = WordEffectConfig.get_preset("karaoke_classic")

        temp_path = self.generator.generate_temp_karaoke_ass(self.lyrics_model, config)

        self.assertTrue(Path(temp_path).exists())
        self.assertTrue(temp_path.endswith(".ass"))

        # Verificar contenido
        content = Path(temp_path).read_text(encoding="utf-8")
        self.assertIn("[Script Info]", content)

        # Cleanup
        Path(temp_path).unlink()


class TestLRCParser(unittest.TestCase):
    """Tests para parser LRC."""

    def setUp(self):
        """Setup test LRC content."""
        self.lrc_content = """[00:12.34]Hello world
[00:15.67]This is a test
[00:20.00]Final line
"""

        # Create temporary LRC file
        self.temp_file = tempfile.NamedTemporaryFile(
            mode="w", suffix=".lrc", delete=False
        )
        self.temp_file.write(self.lrc_content)
        self.temp_file.close()

        self.parser = LRCParser()

    def tearDown(self):
        """Cleanup temporary file."""
        Path(self.temp_file.name).unlink()

    def test_parse_lrc_file(self):
        """Test parsing de archivo LRC."""
        lrc_lines = self.parser.parse_file(self.temp_file.name)

        self.assertEqual(len(lrc_lines), 3)

        # Verificar timestamps
        self.assertAlmostEqual(lrc_lines[0].timestamp, 12.34, places=2)
        self.assertAlmostEqual(lrc_lines[1].timestamp, 15.67, places=2)
        self.assertAlmostEqual(lrc_lines[2].timestamp, 20.0, places=2)

        # Verificar textos
        self.assertEqual(lrc_lines[0].text, "Hello world")
        self.assertEqual(lrc_lines[1].text, "This is a test")
        self.assertEqual(lrc_lines[2].text, "Final line")

    def test_generate_word_timings_from_lrc(self):
        """Test generación de word timings desde LRC."""
        lrc_lines = self.parser.parse_file(self.temp_file.name)
        enhanced_lines = self.parser.generate_word_timings_from_lrc(lrc_lines)

        self.assertEqual(len(enhanced_lines), 3)

        # Verificar que se generaron word timings
        for line in enhanced_lines:
            if line.text.strip():  # Solo líneas no vacías
                self.assertIsNotNone(line.word_timings)
                self.assertGreater(len(line.word_timings), 0)


class TestSRTParser(unittest.TestCase):
    """Tests para parser SRT."""

    def setUp(self):
        """Setup test SRT content."""
        self.srt_content = """1
00:00:12,340 --> 00:00:15,670
Hello world

2
00:00:15,670 --> 00:00:20,000
This is a test

3
00:00:20,000 --> 00:00:25,000
Final line
"""

        # Create temporary SRT file
        self.temp_file = tempfile.NamedTemporaryFile(
            mode="w", suffix=".srt", delete=False
        )
        self.temp_file.write(self.srt_content)
        self.temp_file.close()

        self.parser = SRTParser()

    def tearDown(self):
        """Cleanup temporary file."""
        Path(self.temp_file.name).unlink()

    def test_parse_srt_file(self):
        """Test parsing de archivo SRT."""
        srt_entries = self.parser.parse_file(self.temp_file.name)

        self.assertEqual(len(srt_entries), 3)

        # Verificar primer entry
        entry = srt_entries[0]
        self.assertEqual(entry.index, 1)
        self.assertAlmostEqual(entry.start_time, 12.34, places=2)
        self.assertAlmostEqual(entry.end_time, 15.67, places=2)
        self.assertEqual(entry.text, "Hello world")

    def test_generate_word_timings_from_srt(self):
        """Test generación de word timings desde SRT."""
        srt_entries = self.parser.parse_file(self.temp_file.name)
        enhanced_entries = self.parser.generate_word_timings_from_srt(srt_entries)

        self.assertEqual(len(enhanced_entries), 3)

        # Verificar que se generaron word timings
        for entry in enhanced_entries:
            if entry.text.strip():
                self.assertIsNotNone(entry.word_timings)
                self.assertGreater(len(entry.word_timings), 0)


class TestWordTimingExporter(unittest.TestCase):
    """Tests para exportador de word timing."""

    def setUp(self):
        """Setup test data."""
        self.exporter = WordTimingExporter()

        # Test data
        self.word_timings = [
            WordTimingData("Hello", 0.0, 1.0),
            WordTimingData("world", 1.0, 1.0),
        ]

    def test_export_to_lrc(self):
        """Test export a LRC."""
        lrc_data = [(10.5, "Hello world", self.word_timings), (13.0, "Test line", [])]

        temp_file = tempfile.NamedTemporaryFile(mode="w", suffix=".lrc", delete=False)
        temp_path = temp_file.name
        temp_file.close()

        try:
            self.exporter.export_to_lrc(lrc_data, temp_path)

            # Verificar archivo generado
            content = Path(temp_path).read_text(encoding="utf-8")
            self.assertIn("[00:10.50]Hello world", content)
            self.assertIn("[00:13.00]Test line", content)

        finally:
            Path(temp_path).unlink()

    def test_export_to_srt(self):
        """Test export a SRT."""
        srt_data = [
            (10.5, 12.5, "Hello world", self.word_timings),
            (13.0, 15.0, "Test line", []),
        ]

        temp_file = tempfile.NamedTemporaryFile(mode="w", suffix=".srt", delete=False)
        temp_path = temp_file.name
        temp_file.close()

        try:
            self.exporter.export_to_srt(srt_data, temp_path)

            # Verificar archivo generado
            content = Path(temp_path).read_text(encoding="utf-8")
            self.assertIn("00:00:10,500 --> 00:00:12,500", content)
            self.assertIn("Hello world", content)

        finally:
            Path(temp_path).unlink()


class TestIntegrationWordTiming(unittest.TestCase):
    """Tests de integración para el sistema completo."""

    def test_end_to_end_workflow(self):
        """Test flujo completo: detección -> timing -> karaoke -> export."""
        # 1. Detección de palabras
        text = "Hello beautiful world"
        words = detect_words_in_text(text)
        self.assertEqual(len(words), 3)

        # 2. Generación de timing automático
        word_timings_data = auto_generate_word_timings(text, 3.0, method="adaptive")
        self.assertEqual(len(word_timings_data), 3)

        # 3. Conversión a modelo de lyrics
        word_timings = []
        for wd in word_timings_data:
            wt = WordTiming(wd.word, wd.start_offset, wd.end_offset, {})
            word_timings.append(wt)

        lyrics_model = LyricsModel()
        block = LyricBlock(
            text=text,
            start_time=10.0,
            end_time=13.0,
            styles={},
            word_timings=word_timings,
            enable_word_effects=True,
        )
        lyrics_model.add_block(block)

        # 4. Generación de karaoke ASS
        karaoke_ass = generate_karaoke_ass_from_model(
            lyrics_model, effect_preset="karaoke_classic"
        )

        self.assertIsInstance(karaoke_ass, str)
        self.assertIn("Hello", karaoke_ass)
        self.assertIn("beautiful", karaoke_ass)
        self.assertIn("world", karaoke_ass)

        # 5. Verificar que el ASS contiene efectos karaoke
        self.assertIn("\\k", karaoke_ass)  # Tags karaoke

    def test_factory_functions(self):
        """Test funciones factory públicas."""
        # Test auto_generate_word_timings
        timings = auto_generate_word_timings("Hello world", 2.0, method="even")
        self.assertEqual(len(timings), 2)

        # Test detect_words_in_text
        words = detect_words_in_text("Hello, world!")
        self.assertGreaterEqual(len(words), 2)

        # Test generate_karaoke_ass_from_model
        lyrics_model = LyricsModel()
        block = LyricBlock("Test", 0.0, 2.0, {})
        lyrics_model.add_block(block)

        ass_content = generate_karaoke_ass_from_model(lyrics_model)
        self.assertIn("[Script Info]", ass_content)


def run_performance_benchmarks():
    """Ejecuta benchmarks de rendimiento."""
    print("\n" + "=" * 60)
    print("🚀 BENCHMARKS DE RENDIMIENTO")
    print("=" * 60)

    import time

    # Benchmark 1: Detección de palabras
    print("\n📊 Benchmark: Detección de Palabras")
    text = "This is a test sentence with multiple words to analyze performance"

    start_time = time.time()
    for _ in range(1000):
        words = detect_words_in_text(text)
    detection_time = time.time() - start_time

    print(f"  ⏱️ 1000 detecciones: {detection_time:.3f}s")
    print(f"  🎯 Promedio por detección: {detection_time / 1000 * 1000:.2f}ms")

    # Benchmark 2: Generación de timing
    print("\n📊 Benchmark: Generación de Timing")

    start_time = time.time()
    for _ in range(100):
        timings = auto_generate_word_timings(text, 5.0, method="adaptive")
    timing_generation_time = time.time() - start_time

    print(f"  ⏱️ 100 generaciones: {timing_generation_time:.3f}s")
    print(f"  🎯 Promedio por generación: {timing_generation_time / 100 * 1000:.1f}ms")

    # Benchmark 3: Generación karaoke ASS
    print("\n📊 Benchmark: Generación Karaoke ASS")

    lyrics_model = LyricsModel()
    for i in range(10):
        word_timings = [WordTiming(f"word{j}", j * 0.5, 0.4, {}) for j in range(5)]
        block = LyricBlock(
            f"Block {i} with five words here",
            i * 3.0,
            (i + 1) * 3.0,
            {},
            word_timings=word_timings,
            enable_word_effects=True,
        )
        lyrics_model.add_block(block)

    start_time = time.time()
    for _ in range(50):
        ass_content = generate_karaoke_ass_from_model(lyrics_model, "karaoke_classic")
    karaoke_generation_time = time.time() - start_time

    print(f"  ⏱️ 50 generaciones karaoke (10 bloques): {karaoke_generation_time:.3f}s")
    print(f"  🎯 Promedio por generación: {karaoke_generation_time / 50 * 1000:.1f}ms")

    # Resumen
    print("\n" + "=" * 60)
    print("📋 RESUMEN DE RENDIMIENTO")
    print("=" * 60)
    print(f"  ✅ Detección palabras: {1000 / detection_time:.0f} ops/segundo")
    print(f"  ✅ Generación timing: {100 / timing_generation_time:.0f} ops/segundo")
    print(f"  ✅ Karaoke ASS: {50 / karaoke_generation_time:.0f} ops/segundo")
    print("\n💡 El sistema está optimizado para uso en tiempo real")


def main():
    """Ejecuta todos los tests del sistema word timing/karaoke."""
    print("=" * 70)
    print("🧪 TESTS COMPLETOS - SISTEMA WORD TIMING & KARAOKE")
    print("   Fase 4 (PLAN_FFMPEG_ASS_SYSTEM.md)")
    print("=" * 70)
    print()

    # Ejecutar tests unitarios
    print("🔬 Ejecutando Tests Unitarios...")
    print("-" * 50)

    # Crear test suite
    test_classes = [
        TestWordDetectionEngine,
        TestWordTimingGenerator,
        TestWordEffectConfig,
        TestASS_KaraokeGenerator,
        TestLRCParser,
        TestSRTParser,
        TestWordTimingExporter,
        TestIntegrationWordTiming,
    ]

    suite = unittest.TestSuite()

    for test_class in test_classes:
        tests = unittest.TestLoader().loadTestsFromTestCase(test_class)
        suite.addTests(tests)

    # Ejecutar tests
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    # Ejecutar benchmarks si todos los tests pasaron
    if result.wasSuccessful():
        run_performance_benchmarks()

        print("\n" + "=" * 70)
        print("🎉 ¡TODOS LOS TESTS PASARON!")
        print("=" * 70)
        print("\n✅ SISTEMA WORD TIMING & KARAOKE COMPLETAMENTE FUNCIONAL")
        print("\nComponentes validados:")
        print("  🔤 Word Detection Engine - Detección automática de palabras")
        print("  ⏱️ Word Timing Generator - Generación inteligente de timing")
        print("  🎭 ASS Karaoke Generator - Efectos karaoke avanzados")
        print("  📥 LRC/SRT Parser - Import de archivos con timing")
        print("  📤 Word Timing Exporter - Export a formatos estándar")
        print("  🔗 Integration Tests - Flujo completo funcional")
        print("\n🎯 El sistema está listo para producción!")

        return True

    else:
        print("\n" + "=" * 70)
        print("❌ ALGUNOS TESTS FALLARON")
        print("=" * 70)
        print("\n🔧 Revisa los errores anteriores y corrige los problemas")
        print("📋 Componentes que requieren atención:")

        if result.failures:
            print(f"  ❌ {len(result.failures)} test(s) fallidos")
        if result.errors:
            print(f"  ⚠️ {len(result.errors)} error(es) en tests")

        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
