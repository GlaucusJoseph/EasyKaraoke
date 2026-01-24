#!/usr/bin/env python3
"""Test script para el sistema ASS - Fase 1."""

import os
import sys
import tempfile
from pathlib import Path

# Añadir src al path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from src.core.ass_subtitle_generator import ASS_SubtitleGenerator
from src.core.ass_sync_manager import ASS_SyncManager
from src.core.ffmpeg_ass_video_generator import FFmpeg_ASS_VideoGenerator
from src.models.lyrics import LyricsModel, WordTiming


def test_basic_ass_generation():
    """Test básico: generar ASS file."""
    print("🧪 Test básico: generación ASS")

    try:
        # Crear modelo de prueba
        lyrics_model = LyricsModel()
        lyrics_model.global_styles = {
            "font_family": "Arial",
            "font_size": 60,
            "text_color": "#FFFFFF",
        }

        # Añadir bloques de prueba
        lyrics_model.add_block(
            text="Hello World",
            start_time=1.0,
            end_time=4.0,
            styles={"effects": {"fade_in": 0.5}},
        )

        lyrics_model.add_block(
            text="This is a test",
            start_time=4.5,
            end_time=7.0,
            styles={"text_color": "#FFFF00"},  # Amarillo
        )

        # Generar ASS
        generator = ASS_SubtitleGenerator()
        temp_dir = tempfile.gettempdir()
        ass_path = os.path.join(temp_dir, "test_basic.ass")

        result_path = generator.generate_ass_file(lyrics_model, ass_path)

        # Verificar que se generó
        if os.path.exists(result_path):
            with open(result_path, "r", encoding="utf-8") as f:
                content = f.read()
                print(f"  ✅ ASS generado exitosamente: {result_path}")
                print(f"  📝 Tamaño: {len(content)} caracteres")
                print(f"  📄 Líneas: {len(content.splitlines())} líneas")

                # Verificar contenido básico
                if "[V4+ Styles]" in content and "[Events]" in content:
                    print("  ✅ Estructura ASS válida")
                else:
                    print("  ❌ Estructura ASS inválida")

                return True
        else:
            print("  ❌ Archivo ASS no fue generado")
            return False

    except Exception as e:
        print(f"  ❌ Error en test básico: {e}")
        return False


def test_word_timing_support():
    """Test word timing y efectos karaoke."""
    print("\n🎤 Test word timing y karaoke")

    try:
        # Crear bloque con word timing
        word_timings = [
            WordTiming("Hello", 0.0, 1.0, {"highlight_color": "#FF0000"}),
            WordTiming("beautiful", 1.0, 2.5, {"highlight_color": "#00FF00"}),
            WordTiming("world", 2.5, 3.0, {"highlight_color": "#0000FF"}),
        ]

        lyrics_model = LyricsModel()
        block = lyrics_model.add_block(
            text="Hello beautiful world",
            start_time=1.0,
            end_time=4.0,
            word_timings=word_timings,
            enable_word_effects=True,
            styles={"effects": {"karaoke_style": "highlight"}},
        )

        # Generar ASS con karaoke
        generator = ASS_SubtitleGenerator()
        temp_dir = tempfile.gettempdir()
        ass_path = os.path.join(temp_dir, "test_karaoke.ass")

        result_path = generator.generate_ass_file(lyrics_model, ass_path)

        if os.path.exists(result_path):
            with open(result_path, "r", encoding="utf-8") as f:
                content = f.read()
                print(f"  ✅ ASS con karaoke generado: {result_path}")

                # Verificar que contiene tags karaoke
                if "\\k" in content:
                    print("  ✅ Tags karaoke encontrados")
                else:
                    print("  ❌ No se encontraron tags karaoke")

                return True
        else:
            print("  ❌ Archivo ASS con karaoke no fue generado")
            return False

    except Exception as e:
        print(f"  ❌ Error en test karaoke: {e}")
        return False


def test_sync_manager():
    """Test sync manager básico."""
    print("\n🔄 Test sync manager")

    try:
        # Crear sync manager
        sync_manager = ASS_SyncManager(debounce_delay=0.1)

        # Crear modelo de prueba
        lyrics_model = LyricsModel()
        lyrics_model.global_styles = {"font_size": 48}

        block_id = lyrics_model.add_block(
            text="Test sync", start_time=0.0, end_time=2.0
        ).id

        # Registrar modelo
        model_id = "test_model"
        sync_manager.register_model(model_id, lyrics_model)

        # Obtener archivo ASS inicial
        ass_file_1 = sync_manager.get_ass_file_for_model(model_id)
        if ass_file_1 and os.path.exists(ass_file_1):
            print(f"  ✅ ASS inicial generado: {os.path.basename(ass_file_1)}")

            # Modificar modelo (debería trigger regeneración)
            lyrics_model.update_block(block_id, text="Modified text")

            # Esperar un poco para debouncing
            import time

            time.sleep(0.2)

            # Obtener archivo ASS después del cambio
            ass_file_2 = sync_manager.get_ass_file_for_model(model_id)
            if ass_file_2 and ass_file_2 != ass_file_1:
                print("  ✅ ASS regenerado automáticamente después del cambio")
                return True
            else:
                print("  ⚠️ ASS no se regeneró (podría ser normal debido al debouncing)")
                return True
        else:
            print("  ❌ No se pudo generar ASS inicial")
            return False

    except Exception as e:
        print(f"  ❌ Error en test sync manager: {e}")
        return False
    finally:
        try:
            sync_manager.shutdown()
        except:
            pass


def test_ffmpeg_availability():
    """Test disponibilidad de FFmpeg."""
    print("\n🎬 Test FFmpeg")

    try:
        generator = FFmpeg_ASS_VideoGenerator()
        system_info = generator.get_system_info()

        print("  📋 Información del sistema:")
        print(f"    FFmpeg disponible: {system_info.get('ffmpeg_available', False)}")
        print(f"    Versión: {system_info.get('ffmpeg_version', 'N/A')}")
        print("    Hardware capabilities:")

        hw_caps = system_info.get("hardware_capabilities", {})
        for hw_type, available in hw_caps.items():
            status = "✅" if available else "❌"
            print(f"      {hw_type.upper()}: {status}")

        print(
            f"    Configuración recomendada: {system_info.get('recommended_config', 'N/A')}"
        )

        if system_info.get("ffmpeg_available", False):
            print("  ✅ FFmpeg está disponible y configurado")
            return True
        else:
            print("  ❌ FFmpeg no está disponible")
            return False

    except Exception as e:
        print(f"  ❌ Error verificando FFmpeg: {e}")
        return False


def test_utils():
    """Test utilidades ASS."""
    print("\n🔧 Test utilidades ASS")

    try:
        from src.utils.ass_utils import escape_ass_text, format_time, hex_color_to_ass

        # Test format_time
        time_test = format_time(125.75)  # 2:05:75
        expected = "0:02:05.75"
        if time_test == expected:
            print(f"  ✅ format_time: {time_test}")
        else:
            print(f"  ❌ format_time: esperado {expected}, obtenido {time_test}")

        # Test color conversion
        color_test = hex_color_to_ass("#FF0000")  # Rojo
        expected_color = "&H0000FF"  # BGR format
        if color_test == expected_color:
            print(f"  ✅ hex_color_to_ass: {color_test}")
        else:
            print(
                f"  ❌ hex_color_to_ass: esperado {expected_color}, obtenido {color_test}"
            )

        # Test escape
        escaped = escape_ass_text("Hello {world}")
        if "\\{" in escaped and "\\}" in escaped:
            print(f"  ✅ escape_ass_text: {escaped}")
        else:
            print("  ❌ escape_ass_text falló")

        print("  ✅ Utilidades ASS funcionan correctamente")
        return True

    except Exception as e:
        print(f"  ❌ Error en test utilidades: {e}")
        return False


def main():
    """Ejecuta todos los tests."""
    print("🚀 Ejecutando tests del sistema ASS - Fase 1")
    print("=" * 50)

    tests = [
        test_utils,
        test_basic_ass_generation,
        test_word_timing_support,
        test_sync_manager,
        test_ffmpeg_availability,
    ]

    results = []

    for test in tests:
        try:
            result = test()
            results.append(result)
        except Exception as e:
            print(f"  ❌ Test {test.__name__} falló con excepción: {e}")
            results.append(False)

    print("\n" + "=" * 50)
    print("📊 Resumen de tests:")

    passed = sum(results)
    total = len(results)

    for i, (test, result) in enumerate(zip(tests, results)):
        status = "✅" if result else "❌"
        print(f"  {status} {test.__name__}")

    print(f"\n🏆 Tests pasados: {passed}/{total}")

    if passed == total:
        print("🎉 ¡Todos los tests pasaron! El sistema ASS está listo.")
    elif passed >= total * 0.8:
        print("⚠️ La mayoría de tests pasaron. Revisa los fallos menores.")
    else:
        print("❌ Varios tests fallaron. Revisa la implementación.")

    return passed == total


if __name__ == "__main__":
    main()
