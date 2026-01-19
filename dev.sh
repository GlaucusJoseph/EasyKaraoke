#!/bin/bash
# Script para desarrollo: activa entorno y ejecuta la aplicación

# Colores para output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${BLUE}🎤 EasyKaraoke - Modo Desarrollo${NC}"

# Activa el entorno virtual
if [ -d "venv" ]; then
    source venv/Scripts/activate
    echo -e "${GREEN}✅ Entorno virtual activado${NC}"
else
    echo -e "${YELLOW}⚠️  Entorno virtual no encontrado. Ejecuta primero: bash start.sh${NC}"
    exit 1
fi

# Verifica si las dependencias están instaladas
if ! python -c "import PyQt6" 2>/dev/null; then
    echo -e "${YELLOW}⚠️  Dependencias no instaladas. Instalando...${NC}"
    pip install -r requirements.txt
    echo -e "${GREEN}✅ Dependencias instaladas${NC}"
fi

# Ejecuta la aplicación
echo -e "${BLUE}🚀 Iniciando EasyKaraoke...${NC}"
echo ""

# Verifica si existe main.py
if [ -f "src/main.py" ]; then
    # Set PYTHONPATH to project root (best practice for imports)
    PYTHONPATH="${PWD}" python src/main.py
else
    echo -e "${YELLOW}⚠️  src/main.py no encontrado. Aún no has creado el punto de entrada.${NC}"
    echo -e "${BLUE}💡 Crea src/main.py siguiendo la Fase 1 de la guía${NC}"
fi
