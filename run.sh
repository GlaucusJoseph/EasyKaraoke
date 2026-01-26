#!/bin/bash
# Script unificado para EasyKaraoke
# Combina la funcionalidad de start.sh y dev.sh
#
# Uso:
#   bash run.sh              # Ejecuta la aplicación normalmente
#   bash run.sh --reload     # Ejecuta con hot reload
#   bash run.sh --setup      # Solo configura el entorno (no ejecuta)
#   bash run.sh --shell      # Activa el entorno y abre una shell interactiva

# Colores para output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Función para mostrar ayuda
show_help() {
    echo -e "${BLUE}🎤 EasyKaraoke - Script de Ejecución${NC}"
    echo ""
    echo "Uso: bash run.sh [opción]"
    echo ""
    echo "Opciones:"
    echo "  (sin opción)    Ejecuta la aplicación normalmente"
    echo "  --reload, -r    Ejecuta con hot reload (recarga automática al cambiar archivos)"
    echo "  --setup         Solo configura el entorno virtual (no ejecuta la app)"
    echo "  --shell         Activa el entorno y abre una shell interactiva"
    echo "  --help, -h      Muestra esta ayuda"
    echo ""
}

# Función para crear/activar entorno virtual
setup_venv() {
    # Verifica si el entorno virtual existe
    if [ ! -d "venv" ]; then
        echo -e "${YELLOW} Entorno virtual no encontrado. Creándolo...${NC}"
        python -m venv venv
        if [ $? -ne 0 ]; then
            echo -e "${RED} Error al crear el entorno virtual${NC}"
            exit 1
        fi
        echo -e "${GREEN} Entorno virtual creado${NC}"
    fi

    # Activa el entorno virtual
    if [ -f "venv/Scripts/activate" ]; then
        # Windows (Git Bash)
        source venv/Scripts/activate
    elif [ -f "venv/bin/activate" ]; then
        # Linux/macOS
        source venv/bin/activate
    else
        echo -e "${RED}❌ No se pudo encontrar el script de activación${NC}"
        exit 1
    fi

    # Verifica que se activó correctamente
    if [ -n "$VIRTUAL_ENV" ]; then
        echo -e "${GREEN}✅ Entorno virtual activado: $VIRTUAL_ENV${NC}"
        echo -e "${BLUE}📦 Python: $(python --version)${NC}"
        echo -e "${BLUE}📦 Pip: $(pip --version)${NC}"
        return 0
    else
        echo -e "${RED}❌ Error: No se pudo activar el entorno virtual${NC}"
        exit 1
    fi
}

# Función para verificar/instalar dependencias
check_dependencies() {
    echo -e "${BLUE}🔍 Verificando dependencias...${NC}"

    if ! python -c "import PyQt6" 2>/dev/null; then
        echo -e "${YELLOW}⚠️  Dependencias no instaladas. Instalando...${NC}"
        pip install -r requirements.txt
        if [ $? -eq 0 ]; then
            echo -e "${GREEN}✅ Dependencias instaladas${NC}"
        else
            echo -e "${RED}❌ Error al instalar dependencias${NC}"
            exit 1
        fi
    else
        echo -e "${GREEN}✅ Dependencias ya instaladas${NC}"
    fi
}

# Función para ejecutar la aplicación
run_app() {
    local reload_flag="$1"

    # Verifica si existe main.py
    if [ ! -f "src/main.py" ]; then
        echo -e "${YELLOW}⚠️  src/main.py no encontrado.${NC}"
        echo -e "${BLUE}💡 Asegúrate de que el archivo existe en la ruta correcta${NC}"
        exit 1
    fi

    echo -e "${BLUE}🚀 Iniciando EasyKaraoke...${NC}"
    if [ -n "$reload_flag" ]; then
        echo -e "${BLUE}🔥 Hot Reload activado${NC}"
    fi
    echo ""

    # Set PYTHONPATH to project root (best practice for imports)
    if [ -n "$reload_flag" ]; then
        PYTHONPATH="${PWD}" python src/main.py --reload
    else
        PYTHONPATH="${PWD}" python src/main.py
    fi
}

# Función para abrir shell interactiva
open_shell() {
    echo -e "${GREEN}💡 Entorno virtual activado. Usa 'deactivate' para salir${NC}"
    echo -e "${GREEN}💡 Tip: Usa 'pip install -r requirements.txt' para instalar dependencias${NC}"
    echo ""
    # Mantiene la terminal abierta con el entorno activado
    exec bash
}

# Procesar argumentos
case "$1" in
    --help|-h)
        show_help
        exit 0
        ;;
    --setup)
        echo -e "${BLUE}🎤 EasyKaraoke - Configuración del Entorno${NC}"
        setup_venv
        check_dependencies
        echo -e "${GREEN}✅ Entorno configurado correctamente${NC}"
        echo -e "${BLUE}💡 Ejecuta 'bash run.sh' para iniciar la aplicación${NC}"
        ;;
    --shell)
        echo -e "${BLUE}🎤 EasyKaraoke - Shell Interactiva${NC}"
        setup_venv
        check_dependencies
        open_shell
        ;;
    --reload|-r)
        echo -e "${BLUE}🎤 EasyKaraoke - Modo Desarrollo con Hot Reload${NC}"
        setup_venv
        check_dependencies
        run_app "--reload"
        ;;
    "")
        # Sin argumentos: ejecuta normalmente
        echo -e "${BLUE}🎤 EasyKaraoke - Modo Normal${NC}"
        setup_venv
        check_dependencies
        run_app
        ;;
    *)
        echo -e "${RED}❌ Opción desconocida: $1${NC}"
        echo ""
        show_help
        exit 1
        ;;
esac
