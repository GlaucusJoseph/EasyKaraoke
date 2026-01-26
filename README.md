# 🎤 EasyKaraoke

Software de escritorio para crear videos de karaoke con sincronización automática y manual, efectos de texto personalizables, y preview en tiempo real.

## ✨ Características

- 🎵 Soporte para archivos de audio y video
- 📝 Input manual de letras
- 🎬 Generación automática de videos karaoke
- ⚡ Sincronización automática voz-letra (opcional, offline)
- 🎚️ Reproducción en múltiples velocidades
- 🖱️ Ajuste manual de timings (línea y palabra) con teclado/ratón
- 🎨 Efectos de texto (transiciones, colores, posiciones)
- 👁️ Preview antes de exportar

## 🚀 Inicio Rápido

### Requisitos Previos

- Python 3.12 o superior
- FFmpeg instalado y en PATH

### Instalación

1. Clona o descarga este repositorio
2. Ejecuta el script de configuración (crea el entorno virtual e instala dependencias):
   ```bash
   bash run.sh --setup
   ```
3. Ejecuta la aplicación:
   ```bash
   bash run.sh
   ```

**Opciones del script:**
- `bash run.sh` - Ejecuta la aplicación normalmente
- `bash run.sh --reload` - Ejecuta con hot reload (recarga automática)
- `bash run.sh --setup` - Solo configura el entorno (no ejecuta)
- `bash run.sh --shell` - Activa el entorno y abre una shell interactiva

**Instalación manual (alternativa):**
```bash
python -m venv venv
source venv/bin/activate  # Linux/macOS
# o venv\Scripts\activate  # Windows
pip install -r requirements.txt
python src/main.py
```

## 📖 Documentación

Consulta [GUIA_DESARROLLO.md](GUIA_DESARROLLO.md) para la guía completa de desarrollo, incluyendo:
- Stack tecnológico detallado
- Configuración del entorno
- Desarrollo por fases
- Plugins recomendados
- Mejores prácticas
- Troubleshooting

## 🛠️ Stack Tecnológico

- **Python 3.12+**: Lenguaje principal
- **PyQt6**: Framework de UI
- **FFmpeg + MoviePy**: Procesamiento de video
- **Librosa**: Análisis de audio
- **Vosk**: Sincronización automática (opcional)

## 📝 Licencia

Este proyecto es de código abierto. Siéntete libre de usarlo y modificarlo.

## 🤝 Contribuciones

Las contribuciones son bienvenidas. Por favor, abre un issue o pull request.

---

**Desarrollado con ❤️ para la comunidad de karaoke**

