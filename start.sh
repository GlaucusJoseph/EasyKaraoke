#!/bin/bash
# Script para activar el entorno virtual de EasyKaraoke

# Colores para output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}🎤 EasyKaraoke - Activando entorno virtual...${NC}"

# Verifica si el entorno virtual existe
if [ ! -d "venv" ]; then
    echo -e "${GREEN}⚠️  Entorno virtual no encontrado. Creándolo...${NC}"
    python -m venv venv
    echo -e "${GREEN}✅ Entorno virtual creado${NC}"
fi

# Activa el entorno virtual
source venv/Scripts/activate

# Verifica que se activó correctamente
if [ -n "$VIRTUAL_ENV" ]; then
    echo -e "${GREEN}✅ Entorno virtual activado: $VIRTUAL_ENV${NC}"
    echo -e "${BLUE}📦 Python: $(python --version)${NC}"
    echo -e "${BLUE}📦 Pip: $(pip --version)${NC}"
    echo ""
    echo -e "${GREEN}💡 Tip: Usa 'deactivate' para desactivar el entorno${NC}"
    echo -e "${GREEN}💡 Tip: Usa 'pip install -r requirements.txt' para instalar dependencias${NC}"

    # Mantiene la terminal abierta con el entorno activado
    exec bash
else
    echo -e "${RED}❌ Error: No se pudo activar el entorno virtual${NC}"
    exit 1
fi
