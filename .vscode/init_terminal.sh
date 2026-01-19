#!/bin/bash
# Script de inicialización para terminales en Cursor/VSCode

# Colores
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m'

# Activa el entorno virtual si existe
if [ -d "venv" ]; then
    source venv/Scripts/activate 2>/dev/null || source venv/bin/activate 2>/dev/null
    if [ -n "$VIRTUAL_ENV" ]; then
        echo -e "${GREEN}✅ Entorno virtual activado: $(basename $VIRTUAL_ENV)${NC}"
    fi
else
    echo -e "${YELLOW}⚠️  Entorno virtual no encontrado. Ejecuta: python -m venv venv${NC}"
fi

# Muestra información útil
echo -e "${BLUE}🎤 EasyKaraoke - Terminal lista${NC}"
echo ""
