"""Script de diagnóstico para exportación de video."""

# =============================================================================
# BUILD = SIEMPRE ARCHIVO INSTALABLE (no solo el .exe para abrir el programa)
# =============================================================================
#
# Comando único para generar el instalable según la plataforma:
#
#   ./build_installable.sh
#
# Resultado:
#   - En WINDOWS → dist/EasyKaraoke_Setup_1.0.0.exe (instalador Inno Setup)
#   - En LINUX   → dist/easykaraoke_1.0.0_amd64.deb
#
# (En Linux la primera vez: chmod +x build_installable.sh)
#
# FFmpeg: Si ejecutas una vez "python build_tools/download_ffmpeg.py", FFmpeg
# queda en la carpeta ffmpeg/ del proyecto. A partir de ahí, cada build lo
# incluirá automáticamente y el usuario final lo tendrá instalado con el programa.
#
# Requisitos previos:
#   - pip install -r requirements.txt
#   - (Recomendado) python build_tools/download_ffmpeg.py
#   - Windows: Inno Setup 6 instalado
#   - Verificación: python build_tools/pre_build_check.py
#
# =============================================================================

import logging
import sys
from pathlib import Path

from src.core.project_manager import ProjectManager
from src.models import LyricsModel

# Configure logging to see all messages
logging.basicConfig(
    level=logging.DEBUG,
    format="%(levelname)s - %(name)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)


def diagnose_project(project_path: str):
    """Diagnose a project to see if it's ready for export."""
    print("=" * 80)
    print("DIAGNÓSTICO DE PROYECTO PARA EXPORTACIÓN")
    print("=" * 80)
    print()

    # Load project
    print(f"Cargando proyecto: {project_path}")
    pm = ProjectManager()

    try:
        pm.open_project(project_path)
        print("✓ Proyecto cargado exitosamente")
    except Exception as e:
        print(f"✗ Error al cargar proyecto: {e}")
        return

    print()

    # Get project data
    project_data = pm.get_project_data()
    if not project_data:
        print("✗ No hay datos de proyecto")
        return

    print("DATOS DEL PROYECTO:")
    print(f"  - Nombre: {pm.get_project_name()}")
    print(f"  - Ruta: {pm.get_project_path()}")
    print()

    # Check media file
    media_file = project_data.get("media_file")
    print("ARCHIVO DE MEDIA:")
    if media_file:
        print(f"  - Archivo: {media_file}")
        # Try to resolve path
        project_path_obj = pm.get_project_path()
        if project_path_obj:
            full_path = project_path_obj / media_file
            if full_path.exists():
                print(f"  - Ruta completa: {full_path}")
                print("  - ✓ Archivo existe")
            else:
                print(f"  - ✗ Archivo no encontrado en: {full_path}")
        else:
            print("  - ? No se pudo verificar existencia")
    else:
        print("  - ✗ No hay archivo de media configurado")
    print()

    # Check blocks
    print("BLOQUES DE LETRA:")
    blocks_data = project_data.get("blocks", [])
    print(f"  - Total de bloques: {len(blocks_data)}")

    if not blocks_data:
        print("  - ✗ No hay bloques de letra")
        return

    # Load into model
    lyrics_model = LyricsModel()
    lyrics_model.from_dict_list(blocks_data)

    positioned = lyrics_model.get_positioned_blocks()
    unpositioned = lyrics_model.get_unpositioned_blocks()

    print(f"  - Bloques sincronizados: {len(positioned)}")
    print(f"  - Bloques sin sincronizar: {len(unpositioned)}")
    print()

    if not positioned:
        print("  ✗ NO HAY BLOQUES SINCRONIZADOS - El video no tendrá subtítulos")
        print()
    else:
        print("  Primeros bloques sincronizados:")
        for i, block in enumerate(positioned[:5]):
            print(
                f"    {i + 1}. [{block.start_time:.2f}s - {block.end_time:.2f}s] "
                f"'{block.text[:50]}'"
            )
        if len(positioned) > 5:
            print(f"    ... y {len(positioned) - 5} bloques más")
        print()

    # Check styles
    print("ESTILOS:")
    global_styles = project_data.get("global_styles", {})
    if global_styles:
        print("  Estilos globales:")
        for key, value in global_styles.items():
            print(f"    - {key}: {value}")
    else:
        print("  - ⚠ No hay estilos globales configurados (se usarán por defecto)")
    print()

    groups_config = project_data.get("groups", {})
    if groups_config:
        print(f"  Grupos configurados: {len(groups_config)}")
        for group_name, group_data in groups_config.items():
            print(f"    - {group_name}: {group_data.get('styles', {})}")
    else:
        print("  - No hay grupos configurados")
    print()

    # Summary
    print("=" * 80)
    print("RESUMEN:")

    can_export = True
    issues = []

    if not media_file:
        can_export = False
        issues.append("No hay archivo de media")

    if not positioned:
        issues.append("No hay bloques sincronizados (video sin subtítulos)")

    if can_export:
        print("✓ El proyecto puede exportarse")
        if issues:
            print()
            print("⚠ ADVERTENCIAS:")
            for issue in issues:
                print(f"  - {issue}")
    else:
        print("✗ El proyecto NO puede exportarse")
        print()
        print("PROBLEMAS:")
        for issue in issues:
            print(f"  - {issue}")

    print("=" * 80)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python debug_export.py <ruta_al_proyecto.json>")
        print()
        print("Ejemplo:")
        print("  python debug_export.py C:/MiProyecto/proyecto.json")
        sys.exit(1)

    project_file = sys.argv[1]
    if not Path(project_file).exists():
        print(f"Error: El archivo no existe: {project_file}")
        sys.exit(1)

    diagnose_project(project_file)
