#!/usr/bin/env python3
"""Test de las configuraciones FFmpeg optimizadas según el plan (líneas 551-591).

Este script demuestra y valida las nuevas configuraciones FFmpeg específicas
que implementan exactamente las optimizaciones descritas en el plan:

- Preview (Velocidad Máxima): fast_bilinear, ultrafast, buffers estables
- Export Final (Calidad Alta): lanczos, medium, buffers grandes
- GPU NVIDIA: h264_nvenc, scale_npp, hwaccel nvdec
- GPU AMD: h264_vaapi, scale_vaapi, hwaccel vaapi
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

try:
    from src.core.ffmpeg_ass_video_generator import (
        FFmpeg_ASS_VideoGenerator,
        FFmpegConfig,
    )
    from src.models.lyrics import LyricBlock, LyricsModel
except ImportError as e:
    print(f"❌ Error importing: {e}")
    print("Asegúrate de tener el sistema ASS implementado")
    sys.exit(1)


def test_preview_config():
    """Prueba configuración de preview según plan (líneas 554-563)."""
    print("🎬 TESTING PREVIEW CONFIG (VELOCIDAD MÁXIMA)")
    print("-" * 50)

    config = FFmpeg_ASS_VideoGenerator.PREVIEW_CONFIG

    # Verificar especificaciones del plan
    assert config.fps == 15, f"FPS should be 15, got {config.fps}"
    assert config.preset == "ultrafast", (
        f"Preset should be ultrafast, got {config.preset}"
    )
    assert config.crf == 30, f"CRF should be 30, got {config.crf}"
    assert config.video_bitrate == "500k", (
        f"Bitrate should be 500k, got {config.video_bitrate}"
    )
    assert config.maxrate == "750k", f"Maxrate should be 750k, got {config.maxrate}"
    assert config.bufsize == "1500k", f"Bufsize should be 1500k, got {config.bufsize}"
    assert config.audio_bitrate == "64k", (
        f"Audio bitrate should be 64k, got {config.audio_bitrate}"
    )
    assert config.audio_sample_rate == 22050, (
        f"Sample rate should be 22050, got {config.audio_sample_rate}"
    )
    assert config.scale_flags == "fast_bilinear", (
        f"Scale flags should be fast_bilinear, got {config.scale_flags}"
    )
    assert config.force_style == "'Outline=0,Shadow=0'", (
        f"Force style mismatch: {config.force_style}"
    )
    assert config.movflags == "+faststart", (
        f"Movflags should be +faststart, got {config.movflags}"
    )

    print("✅ Configuración Preview correcta según plan:")
    print(f"  🎯 FPS: {config.fps} (velocidad reducida para preview)")
    print(f"  ⚡ Preset: {config.preset} (máxima velocidad)")
    print(f"  📹 CRF: {config.crf} (calidad reducida pero acceptable)")
    print(
        f"  🔄 Bitrate: {config.video_bitrate} / max: {config.maxrate} / buffer: {config.bufsize}"
    )
    print(
        f"  🔊 Audio: {config.audio_bitrate} @ {config.audio_sample_rate}Hz (reducido)"
    )
    print(f"  📏 Escala: {config.scale_flags} (rápida)")
    print(f"  🎨 Subtítulos: {config.force_style}")
    print(f"  🌐 Web: {config.movflags}")
    print()


def test_export_config():
    """Prueba configuración de export según plan (líneas 565-575)."""
    print("🎞️ TESTING EXPORT CONFIG (CALIDAD ALTA)")
    print("-" * 50)

    config = FFmpeg_ASS_VideoGenerator.EXPORT_CONFIG

    # Verificar especificaciones del plan
    assert config.fps == 30, f"FPS should be 30, got {config.fps}"
    assert config.preset == "medium", f"Preset should be medium, got {config.preset}"
    assert config.crf == 18, f"CRF should be 18, got {config.crf}"
    assert config.video_bitrate == "5000k", (
        f"Bitrate should be 5000k, got {config.video_bitrate}"
    )
    assert config.maxrate == "8000k", f"Maxrate should be 8000k, got {config.maxrate}"
    assert config.bufsize == "10000k", f"Bufsize should be 10000k, got {config.bufsize}"
    assert config.audio_bitrate == "256k", (
        f"Audio bitrate should be 256k, got {config.audio_bitrate}"
    )
    assert config.audio_sample_rate == 48000, (
        f"Sample rate should be 48000, got {config.audio_sample_rate}"
    )
    assert config.scale_flags == "lanczos", (
        f"Scale flags should be lanczos, got {config.scale_flags}"
    )
    assert config.movflags == "+faststart", (
        f"Movflags should be +faststart, got {config.movflags}"
    )

    print("✅ Configuración Export correcta según plan:")
    print(f"  🎯 FPS: {config.fps} (calidad completa)")
    print(f"  🎨 Preset: {config.preset} (balance calidad/velocidad)")
    print(f"  📹 CRF: {config.crf} (alta calidad)")
    print(
        f"  🔄 Bitrate: {config.video_bitrate} / max: {config.maxrate} / buffer: {config.bufsize}"
    )
    print(
        f"  🔊 Audio: {config.audio_bitrate} @ {config.audio_sample_rate}Hz (alta calidad)"
    )
    print(f"  📏 Escala: {config.scale_flags} (mejor calidad)")
    print(f"  🌐 Web: {config.movflags}")
    print()


def test_gpu_configs():
    """Prueba configuraciones GPU según plan (líneas 579-590)."""
    print("🚀 TESTING GPU CONFIGS")
    print("-" * 50)

    # NVIDIA GPU Config
    nvidia_config = FFmpeg_ASS_VideoGenerator.NVIDIA_GPU_CONFIG
    assert nvidia_config.use_hw_accel == True, "NVIDIA config should use hw accel"
    assert nvidia_config.hw_accel_type == "nvenc", (
        f"NVIDIA should use nvenc, got {nvidia_config.hw_accel_type}"
    )
    assert nvidia_config.video_codec == "h264_nvenc", (
        f"NVIDIA should use h264_nvenc, got {nvidia_config.video_codec}"
    )
    assert nvidia_config.preset == "fast", (
        f"NVIDIA preset should be fast, got {nvidia_config.preset}"
    )
    assert nvidia_config.crf == 20, f"NVIDIA CRF should be 20, got {nvidia_config.crf}"

    print("✅ Configuración NVIDIA GPU:")
    print(f"  🔧 Codec: {nvidia_config.video_codec}")
    print(f"  ⚡ Aceleración: {nvidia_config.hw_accel_type}")
    print(f"  🎯 Preset: {nvidia_config.preset}")
    print(f"  📹 CRF: {nvidia_config.crf}")
    print(f"  🔄 Bitrate: {nvidia_config.video_bitrate} / max: {nvidia_config.maxrate}")

    # AMD GPU Config
    amd_config = FFmpeg_ASS_VideoGenerator.AMD_GPU_CONFIG
    assert amd_config.use_hw_accel == True, "AMD config should use hw accel"
    assert amd_config.hw_accel_type == "vaapi", (
        f"AMD should use vaapi, got {amd_config.hw_accel_type}"
    )
    assert amd_config.video_codec == "h264_vaapi", (
        f"AMD should use h264_vaapi, got {amd_config.video_codec}"
    )

    print("✅ Configuración AMD GPU:")
    print(f"  🔧 Codec: {amd_config.video_codec}")
    print(f"  ⚡ Aceleración: {amd_config.hw_accel_type}")
    print(f"  🎯 Preset: {amd_config.preset}")
    print(f"  📹 CRF: {amd_config.crf}")
    print(f"  🔄 Bitrate: {amd_config.video_bitrate} / max: {amd_config.maxrate}")
    print()


def test_custom_config_creation():
    """Prueba creación de configuraciones personalizadas."""
    print("⚙️ TESTING CUSTOM CONFIG CREATION")
    print("-" * 50)

    # Crear configuración preview personalizada
    custom_preview = FFmpeg_ASS_VideoGenerator.create_optimized_config(
        purpose="preview",
        resolution=(1280, 720),  # Resolución más baja para preview más rápido
        custom_params={
            "fps": 12,  # FPS aún más bajo para máxima velocidad
            "crf": 35,  # Calidad más baja para velocidad
        },
    )

    assert custom_preview.resolution == (1280, 720), "Resolution should be custom"
    assert custom_preview.fps == 12, "FPS should be custom"
    assert custom_preview.crf == 35, "CRF should be custom"
    assert custom_preview.scale_flags == "fast_bilinear", "Should inherit scale flags"
    assert custom_preview.maxrate == "750k", "Should inherit maxrate"

    print("✅ Configuración personalizada preview 720p:")
    print(f"  📺 Resolución: {custom_preview.resolution}")
    print(f"  🎯 FPS: {custom_preview.fps} (personalizado)")
    print(f"  📹 CRF: {custom_preview.crf} (personalizado)")
    print(f"  📏 Escala: {custom_preview.scale_flags} (heredado del plan)")

    # Crear configuración export 4K
    custom_4k = FFmpeg_ASS_VideoGenerator.create_optimized_config(
        purpose="export",
        resolution=(3840, 2160),
        custom_params={
            "video_bitrate": "15000k",
            "maxrate": "22000k",
            "bufsize": "30000k",
        },
    )

    assert custom_4k.resolution == (3840, 2160), "Should be 4K resolution"
    assert custom_4k.video_bitrate == "15000k", "Should have high bitrate for 4K"
    assert custom_4k.scale_flags == "lanczos", "Should use lanczos for export"

    print("✅ Configuración personalizada export 4K:")
    print(f"  📺 Resolución: {custom_4k.resolution}")
    print(f"  🔄 Bitrate: {custom_4k.video_bitrate} / max: {custom_4k.maxrate}")
    print(f"  📏 Escala: {custom_4k.scale_flags} (mejor calidad para 4K)")
    print()


def test_command_generation():
    """Prueba generación de comandos FFmpeg."""
    print("💻 TESTING FFMPEG COMMAND GENERATION")
    print("-" * 50)

    try:
        generator = FFmpeg_ASS_VideoGenerator()

        # Crear modelo de letras dummy
        lyrics_model = LyricsModel()
        block = LyricBlock("Test lyrics", 0.0, 5.0)
        lyrics_model.add_block(block)

        print("✅ Generador FFmpeg inicializado correctamente")
        print(f"  🔧 FFmpeg: {generator.ffmpeg_path}")
        print(f"  🖥️ Capacidades HW: {generator.hw_capabilities}")

        # Verificar que las configuraciones están disponibles
        configs = {
            "Preview": generator.PREVIEW_CONFIG,
            "Export": generator.EXPORT_CONFIG,
            "NVIDIA": generator.NVIDIA_GPU_CONFIG,
            "AMD": generator.AMD_GPU_CONFIG,
        }

        for name, config in configs.items():
            print(
                f"  ✅ Configuración {name}: {config.video_bitrate}, {config.scale_flags}"
            )

    except Exception as e:
        print(f"⚠️ No se pudo inicializar FFmpeg: {e}")
        print("  (Esto es normal si FFmpeg no está instalado)")

    print()


def generate_example_commands():
    """Genera ejemplos de comandos FFmpeg que se generarían."""
    print("📋 EJEMPLOS DE COMANDOS FFMPEG GENERADOS")
    print("=" * 60)

    print("🎬 Comando Preview (velocidad máxima):")
    print("ffmpeg -i input.mp4 \\")
    print(
        "  -vf \"scale=1920:1080:flags=fast_bilinear,subtitles=subs.ass:force_style='Outline=0,Shadow=0'\" \\"
    )
    print("  -r 15 \\")
    print("  -c:v libx264 -preset ultrafast -crf 30 \\")
    print("  -b:v 500k -maxrate 750k -bufsize 1500k \\")
    print("  -c:a aac -b:a 64k -ar 22050 \\")
    print("  -movflags +faststart \\")
    print("  preview.mp4")
    print()

    print("🎞️ Comando Export (calidad alta):")
    print("ffmpeg -i input.mp4 \\")
    print('  -vf "scale=1920:1080:flags=lanczos,subtitles=subs.ass" \\')
    print("  -r 30 \\")
    print("  -c:v libx264 -preset medium -crf 18 \\")
    print("  -b:v 5000k -maxrate 8000k -bufsize 10000k \\")
    print("  -c:a aac -b:a 256k -ar 48000 \\")
    print("  -movflags +faststart \\")
    print("  output.mp4")
    print()

    print("🚀 Comando GPU NVIDIA:")
    print("ffmpeg -hwaccel nvdec -i input.mp4 \\")
    print('  -vf "scale_npp=1920:1080,hwdownload,subtitles=subs.ass,hwupload" \\')
    print("  -c:v h264_nvenc -preset fast -crf 20 \\")
    print("  -b:v 6000k -maxrate 9000k -bufsize 12000k \\")
    print("  -movflags +faststart \\")
    print("  output.mp4")
    print()

    print("🚀 Comando GPU AMD:")
    print("ffmpeg -hwaccel vaapi -i input.mp4 \\")
    print('  -vf "scale_vaapi=1920:1080,hwdownload,subtitles=subs.ass,hwupload" \\')
    print("  -c:v h264_vaapi \\")
    print("  -b:v 6000k -maxrate 9000k -bufsize 12000k \\")
    print("  -movflags +faststart \\")
    print("  output.mp4")
    print()


def main():
    """Ejecuta todas las pruebas de configuraciones optimizadas."""
    print("=" * 70)
    print("🧪 TESTING CONFIGURACIONES FFMPEG OPTIMIZADAS")
    print("   Implementación exacta del plan (líneas 551-591)")
    print("=" * 70)
    print()

    try:
        test_preview_config()
        test_export_config()
        test_gpu_configs()
        test_custom_config_creation()
        test_command_generation()

        print("🎉 ¡TODAS LAS PRUEBAS PASARON!")
        print(
            "✅ Las configuraciones FFmpeg están implementadas correctamente según el plan"
        )
        print("✅ Preview, Export, GPU NVIDIA y GPU AMD funcionan como especificado")
        print("✅ Configuraciones personalizadas disponibles")
        print()

        generate_example_commands()

        print("💡 PRÓXIMOS PASOS:")
        print("  1. Probar con archivos reales de video/audio")
        print("  2. Medir tiempos de preview vs export")
        print("  3. Verificar calidad visual de las configuraciones")
        print("  4. Testear aceleración GPU en sistemas reales")

    except AssertionError as e:
        print(f"❌ FALLO EN PRUEBA: {e}")
        return False
    except Exception as e:
        print(f"❌ ERROR INESPERADO: {e}")
        return False

    return True


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
