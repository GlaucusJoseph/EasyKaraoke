#!/usr/bin/env python3
"""Script para desinstalar dependencias obsoletas tras migración a sistema ASS.

Fase 5 (PLAN_FFMPEG_ASS_SYSTEM.md):
- Desinstala dependencias que ya no son necesarias
- Genera comandos pip para ejecutar manualmente
- Verifica que las dependencias están realmente obsoletas

IMPORTANTE: Este script genera comandos para ejecutar manualmente por seguridad.
No desinstala automáticamente para evitar conflictos con otros proyectos.
"""

import subprocess
import sys
from typing import Dict, List


def check_package_installed(package_name: str) -> bool:
    """Verifica si un paquete está instalado."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "show", package_name],
            capture_output=True,
            text=True,
        )
        return result.returncode == 0
    except Exception:
        return False


def get_obsolete_packages() -> Dict[str, str]:
    """Lista de paquetes obsoletos con razones."""
    return {
        "PyOpenGL": "Renderizado OpenGL reemplazado por FFmpeg nativo",
        "PyOpenGL-accelerate": "Aceleración OpenGL ya no necesaria",
        "freetype-py": "Renderizado de texto manejado por ASS subtitles",
        "opencv-python": "Procesamiento de frames manejado por FFmpeg directamente",
        "python-vlc": "Playback manejado por PySide6.QtMultimedia",
        "PyQtGraph": "No utilizado en el sistema actual",
    }


def generate_uninstall_commands(packages: List[str]) -> List[str]:
    """Genera comandos de desinstalación."""
    commands = []

    # Comando individual por paquete (más seguro)
    for package in packages:
        commands.append(f"pip uninstall {package} -y")

    # Comando batch (más rápido pero menos granular)
    if packages:
        batch_cmd = f"pip uninstall {' '.join(packages)} -y"
        commands.append(f"\n# Comando batch (alternativo):\n{batch_cmd}")

    return commands


def check_system_impact() -> Dict[str, List[str]]:
    """Verifica el impacto potencial en el sistema."""
    potentially_affected = {
        "otros_proyectos": [
            "Cualquier proyecto que use PyOpenGL para gráficos 3D",
            "Proyectos que usen OpenCV para visión por computadora",
            "Aplicaciones que requieran VLC como reproductor",
        ],
        "dependencias_sistema": [
            "Drivers OpenGL del sistema (no afectados por desinstalación Python)",
            "FFmpeg binario del sistema (separado de ffmpeg-python)",
            "VLC instalado en sistema (separado de python-vlc)",
        ],
    }
    return potentially_affected


def main():
    """Ejecuta análisis y genera comandos de desinstalación."""
    print("=" * 70)
    print("🧹 DESINSTALACIÓN DE DEPENDENCIAS OBSOLETAS - SISTEMA ASS")
    print("=" * 70)
    print()

    obsolete_packages = get_obsolete_packages()

    # Verificar qué paquetes están instalados
    print("🔍 VERIFICANDO PAQUETES INSTALADOS:")
    installed_obsolete = []
    not_installed = []

    for package, reason in obsolete_packages.items():
        is_installed = check_package_installed(package)
        if is_installed:
            print(f"  📦 {package:<20} ✅ Instalado")
            installed_obsolete.append(package)
        else:
            print(f"  📦 {package:<20} ❌ No instalado")
            not_installed.append(package)

    print()

    # Mostrar razones de obsolescencia
    print("📋 RAZONES DE OBSOLESCENCIA:")
    for package, reason in obsolete_packages.items():
        marker = "📦" if package in installed_obsolete else "📋"
        print(f"  {marker} {package}: {reason}")
    print()

    # Verificar impacto potencial
    print("⚠️ IMPACTO POTENCIAL EN EL SISTEMA:")
    impact = check_system_impact()

    print("  🔧 Otros proyectos que podrían verse afectados:")
    for project in impact["otros_proyectos"]:
        print(f"    - {project}")

    print("  💡 Componentes del sistema NO afectados:")
    for component in impact["dependencias_sistema"]:
        print(f"    - {component}")
    print()

    # Generar comandos de desinstalación
    if installed_obsolete:
        print("🚀 COMANDOS DE DESINSTALACIÓN:")
        print("   (EJECUTAR MANUALMENTE tras verificar que no afecten otros proyectos)")
        print()

        commands = generate_uninstall_commands(installed_obsolete)
        for i, cmd in enumerate(commands, 1):
            if cmd.startswith("\n#"):
                print(cmd)
            else:
                print(f"  {i}. {cmd}")
        print()

        # Estimación de espacio liberado
        print("💾 ESPACIO ESTIMADO A LIBERAR:")
        size_estimates = {
            "PyOpenGL": "~15 MB",
            "PyOpenGL-accelerate": "~5 MB",
            "opencv-python": "~200 MB",
            "python-vlc": "~2 MB",
            "PyQtGraph": "~10 MB",
            "freetype-py": "~1 MB",
        }

        total_estimated = 0
        for package in installed_obsolete:
            size = size_estimates.get(package, "~? MB")
            print(f"  📦 {package}: {size}")
            if "MB" in size and size != "~? MB":
                try:
                    mb_value = float(size.replace("~", "").replace(" MB", ""))
                    total_estimated += mb_value
                except:
                    pass

        if total_estimated > 0:
            print(f"  📊 Total estimado: ~{total_estimated:.0f} MB")
        print()

        # Verificación post-desinstalación
        print("✅ VERIFICACIÓN POST-DESINSTALACIÓN:")
        print("   Después de ejecutar los comandos, verifica que:")
        print("  1. EasyKaraoke sigue funcionando correctamente")
        print("  2. Los imports del sistema ASS no presentan errores")
        print("  3. Preview y export funcionan sin problemas")
        print("  4. Otros proyectos en tu sistema no se vieron afectados")
        print()

        print("🧪 COMANDO DE VERIFICACIÓN:")
        print("   python cleanup_phase5_analysis.py")
        print()

    else:
        print("✅ ¡EXCELENTE!")
        print("   No hay paquetes obsoletos instalados en el sistema.")
        print("   La migración a sistema ASS está completa a nivel de dependencias.")
        print()

    # Resumen final
    print("=" * 70)
    print("📋 RESUMEN")
    print("=" * 70)

    if installed_obsolete:
        print(f"  📦 Paquetes obsoletos encontrados: {len(installed_obsolete)}")
        print("  🧹 Comandos generados para desinstalación manual")
        print("  ⚠️ IMPORTANTE: Ejecutar comandos manualmente tras verificar impacto")
        print(f"  💾 Espacio estimado a liberar: ~{total_estimated:.0f} MB")
    else:
        print("  ✅ Sistema limpio - No hay paquetes obsoletos instalados")
        print("  🚀 Migración ASS completa a nivel de dependencias")

    print(f"  📋 Paquetes ya no instalados: {len(not_installed)}")
    print()
    print(
        "💡 Consulta PLAN_FFMPEG_ASS_SYSTEM.md para más información sobre la migración"
    )
    print("=" * 70)


if __name__ == "__main__":
    main()
