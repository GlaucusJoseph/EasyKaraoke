# 🎤 Guía de Desarrollo - EasyKaraoke

## 📋 Tabla de Contenidos

1. [Visión General](#visión-general)
2. [Stack Tecnológico](#stack-tecnológico)
3. [Configuración del Entorno](#configuración-del-entorno)
4. [Estructura del Proyecto](#estructura-del-proyecto)
5. [Instalación de Dependencias](#instalación-de-dependencias)
6. [Desarrollo por Fases](#desarrollo-por-fases)
7. [Internacionalización (i18n) - Multiidioma](#internacionalización-i18n---multiidioma)
8. [Empaquetado y Distribución](#empaquetado-y-distribución)
9. [Plugins y Extensiones Recomendadas](#plugins-y-extensiones-recomendadas)
10. [Mejores Prácticas](#mejores-prácticas)
11. [Optimización y Performance](#optimización-y-performance)
12. [Troubleshooting](#troubleshooting)
13. [Recursos Adicionales](#recursos-adicionales)

---

## 🎯 Visión General

**EasyKaraoke** es una aplicación de escritorio para crear videos de karaoke con sincronización automática y manual, efectos de texto personalizables, y preview en tiempo real.

### Características Principales

1. ✅ Recepción de archivos de audio/video
2. ✅ Input manual de letras
3. ✅ Generación automática de video combinado
4. ✅ Sincronización automática voz-letra (opcional, offline)
5. ✅ Reproducción en múltiples velocidades
6. ✅ Ajuste manual de timings (línea y palabra) con teclado/ratón
7. ✅ Efectos de texto (transiciones, colores, posiciones)
8. ✅ Preview antes de exportar

### Requisitos del Sistema

**Para Desarrollo:**
- **OS**: Windows 10/11, macOS, o Linux
- **Python**: 3.12 o superior
- **RAM**: Mínimo 4GB (8GB recomendado para procesamiento de video)
- **Espacio**: ~2GB para dependencias y modelos STT
- **GPU**: Opcional pero recomendada para renderizado rápido

**Para Usuarios Finales (Versión Instalable):**
- **OS**: Windows 10/11 o Linux (distribuciones principales)
- **RAM**: Mínimo 4GB (8GB recomendado)
- **Espacio**: ~500MB-2GB (depende si incluyes modelos STT)
- **FFmpeg**: Puede venir incluido en el instalador o requerir instalación separada
- **Sin Python**: No requiere Python instalado (viene incluido en el ejecutable)

---

## 🛠 Stack Tecnológico

### Lenguaje Principal
- **Python 3.12+**: Ideal para procesamiento de media, abundantes librerías open-source, fácil de aprender

### Framework de UI
- **PyQt6** (Qt for Python): Framework profesional para aplicaciones de escritorio
  - Alternativa: **PySide6** (mismo API, licencia LGPL más permisiva)
  - Ventajas: Timeline interactiva, drag-and-drop, video player embebido, efectos gráficos avanzados

### Procesamiento de Audio/Video
- **FFmpeg**: Motor de procesamiento de media (usado por MoviePy internamente)
  - **Alternativa opcional**: `ffmpeg-python` - Wrapper Python para control directo de FFmpeg
    - Útil solo si necesitas llamar a FFmpeg directamente con parámetros personalizados
    - MoviePy ya usa FFmpeg internamente, así que normalmente no es necesario
- **MoviePy**: Wrapper Python-friendly para generar videos con overlays
- **Librosa**: Análisis de audio, detección de onset, extracción de features
- **PyDub**: Manipulación simple de audio (split, normalize, etc.)

### Sincronización Automática (Opcional)
- **Librosa**: Detección de actividad vocal (VAD), onset detection, y análisis de energía
  - ✅ **Recomendado para este caso**: No requiere modelos de idioma, detecta voz sobre música
  - Detecta cuándo hay voz y cuándo empiezan los sonidos (onsets)
  - Ideal para sincronizar letras con sonidos sin necesidad de transcripción precisa
- **Vosk** (Opcional): STT offline gratuito, ligero (~50MB), múltiples idiomas
  - Útil solo si necesitas alineación palabra por palabra más precisa
  - Requiere modelos de idioma específicos
  - Alternativa: **Whisper.cpp** (más preciso, requiere más RAM)
- **NumPy/SciPy**: Cálculos matemáticos para alineación y timings

### Playback y Preview
- **VLC.py** o **mpv.py**: Reproducción integrada con velocidades variables
- **PyQtGraph**: Waveform visual eficiente para timeline

### Utilidades
- **NumPy**: Arrays eficientes para procesamiento
- **Matplotlib**: Visualización de waveforms (alternativa a PyQtGraph)
- **watchdog**: Detección de cambios de archivos para hot reload

### Estilos y Diseño

#### Para la UI de la Aplicación (PyQt6)
- **QSS (Qt Style Sheets)**: Sistema de estilos nativo de Qt, similar a CSS
  - ✅ **Recomendado**: Es la herramienta estándar y más poderosa para PyQt6
  - Archivos `.qss` para temas y estilos personalizados
  - Soporte completo para: colores, fuentes, bordes, sombras, gradientes, animaciones básicas
  - Permite temas claro/oscuro
  - Se carga con `QApplication.setStyleSheet()` o `widget.setStyleSheet()`
  - **Alternativas** (no recomendadas para este proyecto):
    - Estilos inline en código (menos mantenible)
    - Qt Designer (solo para diseño visual, no estilos avanzados)

#### Para Efectos de Texto en Videos (MoviePy)
- **MoviePy**: Librería principal para efectos de texto en videos
  - `TextClip`: Crea clips de texto con estilos (color, fuente, tamaño, posición)
  - `CompositeVideoClip`: Combina texto con video/audio
  - Funciones de animación: `fadein()`, `fadeout()`, `fl_time()`, `make_frame()`
  - **Alternativas** (más complejas):
    - FFmpeg directamente (más control pero más difícil)
    - OpenCV (más bajo nivel, más complejo)

---

## ⚙️ Configuración del Entorno

### Paso 1: Instalar Python

1. Descarga Python 3.12+ desde [python.org](https://www.python.org/downloads/)
2. Durante la instalación, marca **"Add Python to PATH"**
3. Verifica la instalación:
   ```bash
   python --version
   pip --version
   ```

### Paso 2: Instalar FFmpeg

**Windows:**
1. Descarga desde [ffmpeg.org](https://ffmpeg.org/download.html) o usa [chocolatey](https://chocolatey.org/):
   ```bash
   choco install ffmpeg
   ```
2. Verifica: `ffmpeg -version`

**macOS:**
```bash
brew install ffmpeg
```

**Linux:**
```bash
sudo apt-get install ffmpeg  # Debian/Ubuntu
sudo yum install ffmpeg      # RHEL/CentOS
```

### Paso 3: Crear Entorno Virtual

```bash
# Navega a tu directorio del proyecto
cd C:\ProgramacionPersonal\EasyKaraoke

# Crea el entorno virtual
python -m venv venv

# Activa el entorno virtual
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate
```

**💡 Tip**: Configura Cursor para usar el entorno virtual automáticamente (ver sección de Plugins).

---

## 📁 Estructura del Proyecto

**Nota**: Esta es una estructura sugerida. Puedes empezar simple y agregar carpetas/archivos según los necesites.

```
EasyKaraoke/
├── src/                        # Código fuente principal
│   ├── __init__.py
│   ├── main.py                 # Punto de entrada (lo crearás en Fase 1)
│   ├── ui/                     # Componentes de interfaz (los crearás según avances)
│   │   └── __init__.py
│   ├── core/                   # Lógica de negocio (los crearás según avances)
│   │   └── __init__.py
│   └── utils/                  # Utilidades (los crearás si los necesitas)
│       └── __init__.py
├── resources/                  # Recursos (iconos, modelos, etc.)
│   ├── translations/           # Traducciones (Fase 16)
│   │   ├── easykaraoke_es.qm
│   │   ├── easykaraoke_en.qm
│   │   └── ...
│   ├── models/                 # Modelos STT (si usas sincronización automática)
│   ├── icons/                  # Iconos de la aplicación
│   └── styles/                 # Estilos QSS
├── build/                      # Archivos de build (gitignore)
│   ├── windows/
│   └── linux/
├── dist/                       # Distribución (gitignore)
├── output/                     # Videos generados (gitignore)
├── temp/                       # Archivos temporales (gitignore)
├── .gitignore
├── requirements.txt
├── easykaraoke.spec            # Configuración PyInstaller (Fase 17)
├── build.py                    # Script de empaquetado (Fase 17)
├── README.md
└── GUIA_DESARROLLO.md         # Este archivo
```

**Estrategia**: Empieza con `src/main.py` y `src/ui/main_window.py`. Crea otros archivos y carpetas solo cuando los necesites. No crees estructura vacía "por si acaso".

---

## 📦 Instalación de Dependencias

### Crear requirements.txt

Crea un archivo `requirements.txt` con:

```txt
# UI Framework
PyQt6>=6.6.0
PyQt6-Qt6>=6.6.0
PyQt6-sip>=13.6.0

# Procesamiento de Media
moviepy>=1.0.3
librosa>=0.10.1
pydub>=0.25.1
soundfile>=0.12.1

# Opcional: Control directo de FFmpeg (solo si necesitas llamar FFmpeg directamente)
# ffmpeg-python>=0.2.0  # Descomenta si necesitas control avanzado de FFmpeg

# Análisis y Sincronización
numpy>=1.26.0
scipy>=1.11.0
# vosk>=0.3.45  # Opcional: Solo si necesitas alineación palabra por palabra más precisa

# Playback
python-vlc>=3.0.20123
mpv>=2.0.0

# Visualización
PyQtGraph>=0.13.3
matplotlib>=3.8.0

# Utilidades
watchdog>=3.0.0
python-dotenv>=1.0.0

# Desarrollo
pytest>=7.4.0
black>=23.11.0
ruff>=0.1.6

# Empaquetado
pyinstaller>=6.0.0
```

### Instalar Dependencias

```bash
# Asegúrate de estar en el entorno virtual
pip install --upgrade pip
pip install -r requirements.txt
```

### Descargar Modelos STT (Opcional - Solo si usas Vosk)

**Nota**: Si usas el enfoque recomendado con **Librosa** (detección de voz y onsets), **NO necesitas descargar modelos STT**. Librosa funciona directamente sin modelos adicionales.

**Vosk (Solo si necesitas alineación palabra por palabra más precisa):**
```bash
# Crea el directorio
mkdir -p resources/models/vosk

# Descarga modelo (ejemplo: español, ~50MB)
# Visita: https://alphacephei.com/vosk/models
# Descarga y extrae en resources/models/vosk/
```

**Whisper (alternativa más precisa, pero más pesada):**
```bash
# Whisper se descarga automáticamente al usarlo por primera vez
# O descarga manualmente desde: https://github.com/openai/whisper
```

**Nota para Distribución**:
- Si usas Librosa: No necesitas incluir modelos adicionales (ya viene con la librería)
- Si usas Vosk/Whisper: Los modelos pueden incluirse en el instalador (aumenta el tamaño)
- O pueden descargarse la primera vez que el usuario use la función de auto-sync
- Para distribución offline completa, inclúyelos en el instalador

---

## 🎨 Arquitectura de la Interfaz de Usuario

La interfaz de EasyKaraoke está diseñada como una aplicación de ventana única con componentes organizados en un layout específico. Todos los componentes permanecen visibles y accesibles durante todo el flujo de trabajo.

### Layout General

La ventana principal utiliza un layout de cuadrícula (grid) que divide la interfaz en secciones funcionales:

```
┌─────────────────────────────────────────────────────────────────┐
│  [Barra de Menú: File, Edit, View, Help, etc.]                 │
├──────────────┬──────────────────────────┬───────────────────────┤
│              │                          │                       │
│   Preview    │   Configuración/         │   Letra               │
│   de Video   │   Comienzo               │   (Editor de Texto)  │
│              │                          │                       │
│   (Izquierda)│   [Cargar Archivo]       │   (Derecha Superior) │
│              │   [Auto-Sync] [Manual]   │                       │
│              │                          │                       │
├──────────────┴──────────────────────────┴───────────────────────┤
│                                                                   │
│   Línea Temporal                                                  │
│   (Ocupa 2 columnas, parte inferior)                             │
│   ────────────────────────────────────────────────────────────  │
│   | 0:00 ──────|──────|──────|──────|──────|──────|──────> 3:45 │
│   | Bloque 1: "Hola, como estas? Mi amor, mi vida."             │
│   | Bloque 2: "Tengo hambre."                                   │
│   | Bloque 3: ...                                                │
│                                                                   │
├───────────────────────────────────────────────────────────────────┤
│   Estilos                                                         │
│   ┌─────────────────────────┐  ┌─────────────────────────┐      │
│   │ Estilos de Grupo        │  │ Estilos de Bloque       │      │
│   │ (Superior)              │  │ (Inferior)              │      │
│   │                         │  │ [Color] [Fuente] ...   │      │
│   │ [Grupo 1] [Grupo 2] ... │  │ [Grupos: A, B, C]      │      │
│   └─────────────────────────┘  └─────────────────────────┘      │
│   (Derecha Inferior)                                              │
└───────────────────────────────────────────────────────────────────┘
```

### Componentes Detallados

#### 1. Componente Barra de Menú (`MenuBar`)

**Ubicación**: Parte superior de la ventana (barra estándar de QMainWindow)

**Funcionalidad**:
- **File**:
  - Nuevo Proyecto (crea nueva carpeta de proyecto)
  - Abrir Proyecto (abre carpeta de proyecto existente)
  - Guardar Proyecto (guarda estado actual)
  - Guardar Proyecto Como (guarda en nueva ubicación)
  - Exportar video (Fase 10)
  - Salir (cierra la aplicación)
- **Edit**: Deshacer/Rehacer, Preferencias (implementado en Fase 14)
- **View**: Zoom, Mostrar/Ocultar componentes
- **Help**: Acerca de, Documentación

**Estado inicial**: Menús básicos con gestión de proyectos implementada (Fase 1)

**Archivo**: `src/ui/components/menu_bar.py`

---

#### 2. Componente Preview de Video (`VideoPreview`)

**Ubicación**: Cuadro izquierdo (columna 0, filas 0-1)

**Funcionalidad**:
- Muestra preview del video/audio cargado
- Si es video: usa `QVideoWidget` para mostrar el video
- Si es solo audio: muestra waveform estático o placeholder visual
- Sincronizado con la línea temporal (se actualiza según posición de reproducción)

**Características**:
- Tamaño fijo pero redimensionable
- Mantiene aspect ratio del video
- Muestra indicador de tiempo actual durante reproducción

**Archivo**: `src/ui/components/video_preview.py`

---

#### 3. Componente Letra (`LyricsEditor`)

**Ubicación**: Cuadro derecho superior (columna 2, fila 0)

**Funcionalidad**:
- Editor de texto libre (`QTextEdit`) para ingresar letras
- El usuario escribe las letras manualmente
- El texto se divide automáticamente en bloques según espacios en blanco:
  - **Bloque**: Conjunto de líneas separadas por una línea vacía
  - Ejemplo:
    ```
    "Hola, como estas?
    Mi amor, mi vida.

    Tengo hambre."
    ```
    - Bloque 1: "Hola, como estas?\nMi amor, mi vida."
    - Bloque 2: "Tengo hambre."

**Características**:
- Editor de texto con formato básico
- Guarda automáticamente cambios
- Actualiza la línea temporal cuando cambia el texto

**Archivo**: `src/ui/components/lyrics_editor.py`

---

#### 4. Componente Configuración/Comienzo (`ControlPanel`)

**Ubicación**: Cuadro central (columna 1, fila 0)

**Funcionalidad**:
- **Cargar archivo**: Botón para seleccionar archivo de audio/video
- **Configuraciones extras**: Área reservada para configuraciones futuras (por ahora placeholder)
- **Botón Auto-Sync**: Inicia sincronización automática de música con letra
- **Botón Manual**: Inicia modo de sincronización manual

**Características**:
- Panel de control principal
- Muestra información del archivo cargado
- Indica estado de sincronización

**Archivo**: `src/ui/components/control_panel.py`

---

#### 5. Componente Línea Temporal (`TimelineWidget`)

**Ubicación**: Sección inferior (ocupa columnas 0-1, fila 1)

**Funcionalidad**:
- **Eje X**: Línea temporal con duración total de la canción/video
- **Eje Y**: Cada bloque de letra se muestra como una fila
- **Bloques**: Cada bloque (separado por línea vacía en el editor) aparece como una fila
- **Estado inicial**: Todos los bloques apilados verticalmente sin posicionamiento temporal
- **Sincronización**:
  - Al usar Auto-Sync: los bloques se posicionan automáticamente en el tiempo
  - Al usar Manual: el usuario puede arrastrar bloques a posiciones temporales
  - Los bloques pueden moverse arrastrándolos en la línea temporal

**Características**:
- Widget interactivo con `QGraphicsView` o `QWidget` personalizado
- Selección de bloques (click para seleccionar, mantiene selección)
- Visualización de posición actual del reproductor
- Waveform opcional en el fondo para referencia
- Drag & drop de bloques para ajustar timings

**Archivo**: `src/ui/components/timeline_widget.py`

**Estructura de datos**:
```python
# Cada bloque tiene:
{
    "id": 1,
    "text": "Hola, como estas?\nMi amor, mi vida.",
    "start_time": 0.0,  # En segundos
    "end_time": 5.0,    # En segundos
    "group": None,      # Grupo asignado (opcional)
    "styles": {...}     # Estilos aplicados
}
```

---

#### 6. Componente Estilos (`StylePanel`)

**Ubicación**: Cuadro derecho inferior (columna 2, fila 1)

**Funcionalidad**:
- **Panel Superior**: Estilos de Grupo
  - Se activa cuando existen grupos definidos
  - Permite aplicar estilos a todos los bloques de un grupo
  - Muestra lista de grupos disponibles
  - Configuración de estilos grupales (color, fuente, efectos, etc.)

- **Panel Inferior**: Estilos de Bloque
  - Edita estilos del bloque seleccionado en la línea temporal
  - Si no hay selección, está deshabilitado
  - Controles:
    - Color de texto
    - Fuente y tamaño
    - Efectos (fade, slide, etc.)
    - Posición en pantalla
  - **Asignación a Grupos**: Permite asignar el bloque seleccionado a un grupo existente o crear uno nuevo

**Características**:
- Dos paneles separados (superior e inferior)
- Panel superior solo visible cuando hay grupos
- Panel inferior requiere bloque seleccionado
- Cambios se aplican en tiempo real al preview

**Archivo**: `src/ui/components/style_panel.py`

---

### Flujo de Trabajo

1. **Cargar archivo** → Se muestra en Preview
2. **Ingresar letras** → Se dividen en bloques automáticamente
3. **Bloques aparecen en línea temporal** → Apilados verticalmente
4. **Sincronizar** (Auto o Manual) → Bloques se posicionan en el tiempo
5. **Seleccionar bloque** → Editar estilos en panel derecho
6. **Asignar a grupos** → Aplicar estilos grupales
7. **Exportar** → Generar video final

---

### Estructura de Archivos de Componentes

```
src/ui/
├── __init__.py
├── main_window.py          # Ventana principal con layout
└── components/
    ├── __init__.py
    ├── menu_bar.py         # Componente 1: Barra de menú
    ├── video_preview.py    # Componente 2: Preview de video
    ├── lyrics_editor.py    # Componente 3: Editor de letras
    ├── control_panel.py    # Componente 4: Panel de control
    ├── timeline_widget.py  # Componente 5: Línea temporal
    └── style_panel.py      # Componente 6: Panel de estilos
```

---

## 📁 Sistema de Gestión de Proyectos

EasyKaraoke utiliza un sistema de gestión de proyectos basado en **carpetas**. Cada proyecto es una carpeta que contiene todos los archivos y configuraciones relacionadas con un video de karaoke.

### Concepto de Proyecto

- **Cada proyecto es una carpeta**: Un proyecto de EasyKaraoke es una carpeta que contiene:
  - Archivo de configuración del proyecto (`project.json`)
  - Archivo de audio/video original (o referencia a él)
  - Archivos temporales y cache (si es necesario)
  - Videos exportados (opcional, pueden guardarse en otra ubicación)

### Estructura de un Proyecto

```
MiProyectoKaraoke/
├── project.json          # Configuración del proyecto (letras, timings, estilos)
├── media/                # Carpeta para archivos de media
│   └── video_original.mp4
├── exports/              # Videos exportados (opcional)
│   └── karaoke_final.mp4
└── cache/                # Cache temporal (opcional)
    └── audio_analysis.json
```

### Estados de la Aplicación

1. **Estado inicial (sin proyecto)**:
   - Al abrir la aplicación por primera vez, no hay proyecto abierto
   - Los componentes están vacíos/deshabilitados
   - Solo están disponibles: "Nuevo Proyecto", "Abrir Proyecto"

2. **Con proyecto abierto**:
   - Todos los componentes están habilitados
   - Se puede trabajar con archivos, letras, timings, etc.
   - Se puede guardar el proyecto (actualiza `project.json`)

3. **Último proyecto al iniciar**:
   - La aplicación recuerda el último proyecto abierto
   - Al iniciar, si existe un último proyecto, se abre automáticamente
   - Se guarda la ruta del último proyecto en configuración de usuario

### Funcionalidades del Menú File

- **Nuevo Proyecto**: Crea una nueva carpeta de proyecto
  - Diálogo para seleccionar ubicación y nombre
  - Crea la estructura de carpetas básica
  - Inicializa `project.json` vacío
  - Abre el nuevo proyecto

- **Abrir Proyecto**: Abre una carpeta de proyecto existente
  - Diálogo para seleccionar carpeta
  - Valida que sea un proyecto válido (contiene `project.json`)
  - Carga la configuración y archivos del proyecto
  - Actualiza el último proyecto abierto

- **Guardar Proyecto**: Guarda el estado actual del proyecto
  - Actualiza `project.json` con:
    - Ruta del archivo de audio/video
    - Texto de letras completo
    - Lista de bloques con timings, grupos y estilos
    - Configuraciones de la aplicación
  - Si no hay proyecto abierto, abre diálogo "Guardar Como"

- **Guardar Proyecto Como**: Guarda el proyecto en una nueva ubicación
  - Permite crear una copia del proyecto o guardar por primera vez
  - Crea nueva carpeta si es necesario

- **Salir**: Cierra la aplicación
  - Si hay cambios sin guardar, pregunta al usuario

### Formato de project.json

```json
{
  "version": "1.0",
  "name": "Mi Proyecto Karaoke",
  "created": "2024-01-15T10:30:00",
  "modified": "2024-01-15T15:45:00",
  "media_file": "media/video_original.mp4",
  "lyrics": {
    "text": "Texto completo de las letras...",
    "blocks": [
      {
        "id": 0,
        "text": "Primera línea",
        "start_time": 0.0,
        "end_time": 5.0,
        "group_id": 0,
        "style": {...}
      }
    ]
  },
  "settings": {
    "auto_save": true,
    "export_quality": "high"
  }
}
```

### Configuración de Usuario

La aplicación guarda configuración del usuario en:
- **Windows**: `%APPDATA%/EasyKaraoke/config.json`
- **Linux/macOS**: `~/.config/EasyKaraoke/config.json`

Contiene:
```json
{
  "last_project_path": "/ruta/al/ultimo/proyecto",
  "window_geometry": {...},
  "auto_save_enabled": true,
  "auto_save_interval": 30
}
```

#### Separación de Configuraciones

**Configuraciones del Programa (Preferences/Settings)**:
- Ubicación: `config.json` del usuario
- Acceso: Menú Edit → Preferences...
- Contiene:
  - **Autoguardado**: Habilitar/deshabilitar autoguardado automático
  - **Intervalo de autoguardado**: Tiempo en segundos entre autoguardados (default: 30s, rango: 5-300s)
  - **Futuro**: Tema (claro/oscuro), idioma, otras preferencias globales

**Configuraciones del Proyecto**:
- Ubicación: `project.json` dentro de cada proyecto
- Acceso: Configuraciones específicas del proyecto (a implementar)
- Contiene:
  - Calidad de exportación
  - Otras configuraciones específicas del proyecto

**Nota importante**: El menú de preferencias/configuración debe implementarse en los pasos finales (Fase 14 o posterior), después de que las funcionalidades principales estén completas. Esto permite tener una mejor idea de qué configuraciones son realmente necesarias.

#### Funciones de Configuración (`src/utils/config.py`)

El módulo `config.py` proporciona funciones para leer y escribir configuraciones:

```python
# Obtener configuraciones
get_auto_save_enabled() -> bool  # Default: True
get_auto_save_interval() -> int  # Default: 30 segundos

# Guardar configuraciones
save_auto_save_enabled(enabled: bool) -> None
save_auto_save_interval(interval: int) -> None

# Gestión de proyectos
get_last_project() -> Optional[str]
save_last_project(project_path: str) -> None
```

#### Integración con ProjectManager

El `ProjectManager` lee las configuraciones al inicializarse y proporciona métodos para actualizarlas:

```python
# En ProjectManager
project_manager.set_auto_save_enabled(enabled: bool)
project_manager.set_auto_save_interval(interval: int)
```

Estos métodos:
- Actualizan el estado interno del ProjectManager
- Guardan la configuración en `config.json`
- Reinician el timer de autoguardado si es necesario

---

## 🚀 Desarrollo por Fases - Plan Paso a Paso

> **Importante**: Trabaja una fase a la vez. No pases a la siguiente hasta que la actual funcione correctamente. Las fases están diseñadas para construir la interfaz componente por componente, siguiendo la arquitectura descrita arriba.

---

### Fase 1: Estructura Base y Layout de Componentes

**Objetivo**: Crear la ventana principal con el layout de componentes y la estructura básica de la interfaz.

**Pasos a seguir**:

1. **Crear el punto de entrada** (`src/main.py`)
   - Importa PyQt6 (QApplication)
   - Crea una función `main()` que inicialice la aplicación
   - Ejecuta la aplicación

2. **Crear la ventana principal** (`src/ui/main_window.py`)
   - Hereda de `QMainWindow`
   - Configura título "EasyKaraoke" y tamaño mínimo (1200x800)
   - Crea el layout de cuadrícula (grid) para organizar componentes:
     - Fila 0: Preview (col 0), ControlPanel (col 1), LyricsEditor (col 2)
     - Fila 1: TimelineWidget (col 0-1), StylePanel (col 2)
   - Crea placeholders vacíos para cada componente (QWidget con borde/color para visualizar)

3. **Crear estructura de componentes** (archivos vacíos con clases básicas)
   - `src/ui/components/__init__.py`
   - `src/ui/components/menu_bar.py` - Barra de menú placeholder
   - `src/ui/components/video_preview.py` - Widget placeholder
   - `src/ui/components/lyrics_editor.py` - Widget placeholder
   - `src/ui/components/control_panel.py` - Widget placeholder
   - `src/ui/components/timeline_widget.py` - Widget placeholder
   - `src/ui/components/style_panel.py` - Widget placeholder

4. **Integrar componentes en MainWindow**
   - Importa todos los componentes
   - Agrega cada componente al layout en su posición correspondiente
   - Configura proporciones de columnas/filas (ej: col 0: 30%, col 1: 40%, col 2: 30%)

5. **Agregar barra de menú básica**
   - Crea menús placeholder: File, Edit, View, Help
   - Agrega acciones básicas:
     - **File**: Nuevo Proyecto, Abrir Proyecto, Guardar Proyecto, Exit
     - **Edit**: Undo, Redo (placeholders)
     - **View**: Zoom In, Zoom Out (placeholders)
     - **Help**: About (placeholder)
   - Conecta File > Exit para cerrar la aplicación

6. **Implementar sistema básico de gestión de proyectos** (versión simplificada)
   - Crea módulo `src/core/project_manager.py`:
     - Clase `ProjectManager` básica que maneja:
       - Estado del proyecto actual (abierto/cerrado, ruta)
       - Crear nuevo proyecto (crea carpeta y `project.json` básico)
       - Abrir proyecto existente (valida existencia de `project.json`)
       - Guardar proyecto básico (actualiza `project.json` con estructura mínima)
       - Guardar último proyecto abierto en configuración de usuario
   - Crea módulo `src/utils/config.py`:
     - Funciones para leer/escribir configuración de usuario
     - Obtener ruta de configuración según OS
     - Guardar/cargar último proyecto
   - Conecta acciones del menú File con ProjectManager:
     - Nuevo Proyecto → `QFileDialog.getExistingDirectory()` para seleccionar ubicación
     - Abrir Proyecto → `QFileDialog.getExistingDirectory()` para seleccionar carpeta
     - Guardar Proyecto → Llama a `ProjectManager.save_project()`
     - Guardar Proyecto Como → Diálogo para nueva ubicación
   - Al iniciar la aplicación:
     - Verifica si hay último proyecto guardado
     - Si existe y es válido, pregunta al usuario si desea abrirlo
     - Si no hay proyecto, la aplicación inicia sin proyecto abierto

   **Nota**: Esta es una versión básica. La funcionalidad completa (validación, metadatos, autoguardado) se implementa en la Fase 1B.

7. **Estado inicial sin proyecto**
   - Cuando no hay proyecto abierto:
     - Los componentes principales están deshabilitados o muestran mensaje "Abre un proyecto para comenzar"
     - Solo están habilitados: File > Nuevo Proyecto, File > Abrir Proyecto
   - Cuando hay proyecto abierto:
     - Todos los componentes están habilitados
     - El título de la ventana muestra: "EasyKaraoke - [Nombre del Proyecto]"

8. **Verificar layout y gestión de proyectos**
   - Ejecuta la aplicación
   - Debe mostrar una ventana con 6 áreas visibles (placeholders con bordes)
   - El layout debe ser responsive (se ajusta al redimensionar)
   - Prueba crear un nuevo proyecto
   - Prueba abrir un proyecto existente
   - Verifica que se guarde el último proyecto abierto

**Checkpoint**: ✅ Ventana con layout completo, estructura de componentes visible, y sistema básico de gestión de proyectos funcionando.

---

### Fase 1B: Sistema Completo de Gestión de Proyectos y Autoguardado

**Objetivo**: Completar el sistema de gestión de proyectos con validación, metadatos, manejo de cambios sin guardar y autoguardado.

**Pasos a seguir**:

1. **Extender ProjectManager con funcionalidad completa**
   - Validación de proyectos al cargar (verificar formato, versión, integridad)
   - Metadatos completos del proyecto:
     - Versión del formato de proyecto
     - Fecha de creación y última modificación
     - Nombre del proyecto
     - Configuraciones de la aplicación
   - Manejo de cambios sin guardar:
     - Rastrear si hay cambios pendientes
     - Diálogo de confirmación antes de cerrar proyecto con cambios sin guardar
   - Migraciones de versión de formato:
     - Detectar versiones antiguas de proyectos
     - Convertir automáticamente a formato actual
   - Guardar datos completos:
     - Ruta del archivo de audio/video (relativa a la carpeta del proyecto)
     - Texto de letras completo
     - Lista de bloques con timings, grupos y estilos (cuando estén disponibles)
     - Configuraciones de la aplicación

2. **Implementar sistema de autoguardado**
   - Crear timer para guardar automáticamente cada X segundos (configurable, default: 30s)
   - Preguntar al usuario si desea guardar al cerrar la aplicación (si hay cambios sin guardar):
     - Implementar `closeEvent()` en `MainWindow` que detecte cambios sin guardar
     - Mostrar diálogo con opciones: Guardar, Descartar cambios, Cancelar
     - Si el usuario elige Guardar: guardar proyecto y cerrar
     - Si el usuario elige Descartar: cerrar sin guardar
     - Si el usuario elige Cancelar: prevenir el cierre de la aplicación
   - Indicador visual de estado de guardado:
     - Mostrar "Guardado" / "Guardando..." / "Cambios sin guardar" en la barra de estado o título
     - Icono o texto que indique el estado actual
   - Configuración de autoguardado:
     - Opción para habilitar/deshabilitar autoguardado
     - Configurar intervalo de autoguardado (en segundos)
     - Guardar preferencias en configuración de usuario usando `src/utils/config.py`
   - Implementación:
     ```python
     # En ProjectManager
     class ProjectManager:
         def __init__(self):
             self.auto_save_enabled = get_auto_save_enabled()  # Lee de config
             self.auto_save_interval = get_auto_save_interval()  # Lee de config
             self._auto_save_timer = QTimer()
             self._auto_save_timer.timeout.connect(self._auto_save)
             self._has_unsaved_changes = False

         def start_auto_save(self):
             if self.auto_save_enabled and self.is_project_open:
                 self._auto_save_timer.start(self.auto_save_interval * 1000)

         def _auto_save(self):
             if self._has_unsaved_changes:
                 self.save_project(silent=True)  # Guarda sin diálogo
                 self._has_unsaved_changes = False
                 self.auto_save_status_changed.emit("Guardado")
     ```
   - **Implementación de closeEvent en MainWindow**:
     ```python
     # En MainWindow
     def closeEvent(self, event: QEvent):
         """Handle window close event."""
         # Check for unsaved changes
         if self.project_manager.has_unsaved_changes():
             reply = QMessageBox.question(
                 self,
                 "Unsaved Changes",
                 "You have unsaved changes. Do you want to save before exiting?",
                 QMessageBox.StandardButton.Save
                 | QMessageBox.StandardButton.Discard
                 | QMessageBox.StandardButton.Cancel,
                 QMessageBox.StandardButton.Save,
             )

             if reply == QMessageBox.StandardButton.Cancel:
                 event.ignore()  # Prevent closing
                 return
             elif reply == QMessageBox.StandardButton.Save:
                 if not self.project_manager.save_project():
                     QMessageBox.warning(self, "Error", "Failed to save project.")
                     event.ignore()  # Prevent closing if save failed
                     return

         event.accept()  # Allow closing
     ```
   - **Nota**: El diálogo de preferencias para configurar estas opciones se implementa en Fase 14 (pasos finales). Por ahora, las configuraciones se pueden modificar directamente en `config.json` o mediante las funciones en `src/utils/config.py`.

3. **Mejorar diálogos y manejo de errores**
   - Diálogo de confirmación si hay cambios sin guardar:
     - Al cerrar proyecto
     - Al abrir nuevo proyecto
     - Al cerrar la aplicación
   - Diálogo de error si el proyecto está corrupto o incompleto
   - Validación de formato de proyecto al cargar
   - Mensajes de error claros y útiles

4. **Integrar con componentes existentes**
   - Conectar ProjectManager con componentes para detectar cambios
   - Actualizar indicador de estado de guardado cuando hay cambios
   - Guardar automáticamente cuando se modifican datos importantes

**Checkpoint**: ✅ Sistema completo de gestión de proyectos con autoguardado funcionando. Los proyectos se guardan automáticamente y se valida su integridad.

---

### Fase 2: Componente ControlPanel y VideoPreview

**Objetivo**: Implementar la carga de archivos y el preview de video/audio.

**Pasos a seguir**:

1. **Implementar ControlPanel** (`src/ui/components/control_panel.py`)
   - Agrega botón "Cargar Archivo"
   - Usa `QFileDialog` para seleccionar archivos
   - Filtra por formatos: audio (mp3, wav, m4a) y video (mp4, avi, mkv)
   - Muestra información del archivo cargado (nombre, duración, formato)
   - Emite señal cuando se carga un archivo (para conectar con otros componentes)

2. **Implementar VideoPreview** (`src/ui/components/video_preview.py`)
   - Si es video: usa `QVideoWidget` con `QMediaPlayer`
   - Si es solo audio: muestra placeholder con waveform básico (usar PyQtGraph)
   - Mantiene aspect ratio del video
   - Muestra indicador de tiempo actual durante reproducción
   - Conecta con ControlPanel para recibir archivo cargado

3. **Agregar controles básicos de reproducción**
   - Integra botones Play/Pause en ControlPanel o como overlay en VideoPreview
   - Slider de posición (seek) - puede ir en ControlPanel o TimelineWidget
   - Label que muestre tiempo actual / tiempo total

4. **Probar con diferentes formatos**
   - Prueba con MP3, MP4, WAV
   - Verifica que el preview funcione correctamente

**Checkpoint**: ✅ Puedes cargar archivos y ver preview de video/audio.

---

### Fase 3: Componente LyricsEditor y Parser de Bloques

**Objetivo**: Implementar el editor de letras y el sistema de división en bloques.

**Pasos a seguir**:

1. **Implementar LyricsEditor** (`src/ui/components/lyrics_editor.py`)
   - Usa `QTextEdit` para editor de texto libre
   - Guarda automáticamente cambios (conecta señal `textChanged`)
   - Emite señal cuando el texto cambia (para actualizar TimelineWidget)

2. **Crear estructura de datos para bloques**
   - Crea clase `LyricBlock` en `src/core/models.py`:
     ```python
     class LyricBlock:
         id: int
         text: str
         start_time: float
         end_time: float
         group: Optional[str]
         styles: dict
     ```
   - Crea clase `LyricsModel` para manejar lista de bloques

3. **Implementar parser de bloques**
   - Función que divide texto por líneas vacías (doble salto de línea)
   - Cada bloque contiene todas las líneas hasta la siguiente línea vacía
   - Ejemplo:
     ```
     "Hola, como estas?
     Mi amor, mi vida.

     Tengo hambre."
     ```
     → Bloque 1: "Hola, como estas?\nMi amor, mi vida."
     → Bloque 2: "Tengo hambre."

4. **Conectar LyricsEditor con parser**
   - Al cambiar texto, parsea automáticamente en bloques
   - Emite señal con lista de bloques actualizada

5. **Mostrar información de bloques**
   - Opcional: muestra contador de bloques en LyricsEditor
   - Muestra preview de cómo se dividieron los bloques

**Checkpoint**: ✅ Puedes ingresar letras y se dividen automáticamente en bloques.

---

### Fase 4: Componente TimelineWidget - Visualización Básica

**Objetivo**: Crear la línea temporal que muestra los bloques de letras.

**Pasos a seguir**:

1. **Implementar TimelineWidget básico** (`src/ui/components/timeline_widget.py`)
   - Usa `QWidget` personalizado o `QGraphicsView` para dibujar
   - Dibuja eje X (línea temporal) con duración total del audio/video
   - Muestra marcadores de tiempo (0:00, 0:30, 1:00, etc.)

2. **Visualizar bloques en timeline**
   - Cada bloque se muestra como una fila (eje Y)
   - Inicialmente todos apilados verticalmente sin posición temporal
   - Muestra el texto del bloque en cada fila
   - Usa colores diferentes para distinguir bloques

3. **Implementar selección de bloques**
   - Click en un bloque para seleccionarlo
   - Bloque seleccionado se resalta visualmente
   - Mantiene selección hasta que se seleccione otro
   - Emite señal cuando cambia la selección (para StylePanel)

4. **Conectar con LyricsEditor**
   - Recibe actualizaciones cuando cambian los bloques
   - Actualiza visualización automáticamente

5. **Conectar con VideoPreview/ControlPanel**
   - Muestra posición actual del reproductor en la timeline
   - Click en timeline para hacer seek (saltar a posición)

**Checkpoint**: ✅ Línea temporal muestra bloques y permite selección.

---

### Fase 4.5: Sistema de Undo/Redo

**Objetivo**: Implementar sistema de deshacer/rehacer para todas las acciones de edición usando Command Pattern.

**Pasos a seguir**:

1. **Crear sistema de comandos (Command Pattern)**
   - Crea módulo `src/core/command_manager.py`:
     - Clase base `Command` con métodos `execute()` y `undo()`
     - Clase `CommandManager` que maneja:
       - Stack de comandos para undo (historial)
       - Stack de comandos para redo
       - Límite de historial (ej: 50 acciones)
       - Señales para notificar cambios en el historial
   - Implementación básica:
     ```python
     class Command:
         def execute(self):
             """Ejecuta la acción"""
             pass
         def undo(self):
             """Revierte la acción"""
             pass

     class CommandManager:
         def __init__(self, max_history=50):
             self.undo_stack = []
             self.redo_stack = []
             self.max_history = max_history
             self.history_changed = pyqtSignal()  # Señal cuando cambia el historial

         def execute_command(self, command: Command):
             command.execute()
             self.undo_stack.append(command)
             self.redo_stack.clear()  # Limpiar redo al hacer nueva acción
             if len(self.undo_stack) > self.max_history:
                 self.undo_stack.pop(0)  # Eliminar comando más antiguo
             self.history_changed.emit()

         def undo(self):
             if self.undo_stack:
                 command = self.undo_stack.pop()
                 command.undo()
                 self.redo_stack.append(command)
                 self.history_changed.emit()

         def redo(self):
             if self.redo_stack:
                 command = self.redo_stack.pop()
                 command.execute()
                 self.undo_stack.append(command)
                 self.history_changed.emit()

         def can_undo(self) -> bool:
             return len(self.undo_stack) > 0

         def can_redo(self) -> bool:
             return len(self.redo_stack) > 0
     ```

2. **Implementar comandos básicos**
   - `EditLyricsCommand`: Cambios en el editor de letras
     - Guarda texto anterior y nuevo
     - Restaura texto al deshacer
   - `MoveBlockCommand`: Movimiento de bloques en timeline
     - Guarda posición anterior y nueva
     - Restaura posición al deshacer
   - `ChangeTimingCommand`: Cambios de timings (start_time/end_time)
     - Guarda timings anteriores y nuevos
     - Restaura timings al deshacer
   - `ChangeStyleCommand`: Cambios de estilos de bloques
     - Guarda estilos anteriores y nuevos
     - Restaura estilos al deshacer

3. **Conectar con UI**
   - Integrar `CommandManager` en `MainWindow` o crear instancia global
   - Conectar menú Edit > Undo/Redo con `CommandManager`:
     - Habilitar/deshabilitar según disponibilidad de historial
     - Actualizar texto del menú (ej: "Undo Editar letras")
   - Implementar atajos de teclado:
     - **Ctrl+Z**: Undo
     - **Ctrl+Y** o **Ctrl+Shift+Z**: Redo
   - Actualizar estado de menú dinámicamente cuando cambia el historial

4. **Extender comandos según funcionalidad disponible**
   - `GroupBlocksCommand`: Agrupación de bloques (cuando esté disponible)
   - `DeleteBlockCommand`: Eliminación de bloques
   - `AddBlockCommand`: Agregar nuevos bloques
   - `ChangeBlockTextCommand`: Cambios de texto en bloques individuales

5. **Integrar comandos en componentes**
   - LyricsEditor: Envolver cambios de texto en `EditLyricsCommand`
   - TimelineWidget: Envolver movimientos y cambios de timing en comandos
   - StylePanel: Envolver cambios de estilos en `ChangeStyleCommand`
   - Todos los cambios deben pasar por `CommandManager.execute_command()`

**Checkpoint**: ✅ Sistema de undo/redo funcionando. Puedes deshacer/rehacer todas las acciones principales con Ctrl+Z / Ctrl+Y.

---

### Fase 5: TimelineWidget - Drag & Drop y Ajuste Manual

**Objetivo**: Permitir arrastrar bloques en la timeline para ajustar timings manualmente.

**Pasos a seguir**:

1. **Implementar drag & drop de bloques**
   - Permite arrastrar bloques horizontalmente en la timeline
   - Actualiza `start_time` y `end_time` del bloque cuando se mueve
   - Muestra feedback visual durante el arrastre
   - Snap opcional a marcadores de tiempo (cada 0.5s o 1s)

2. **Agregar waveform visual** (opcional pero recomendado)
   - Usa PyQtGraph para mostrar waveform del audio en el fondo de la timeline
   - Ayuda a visualizar dónde hay sonido para mejor sincronización
   - Se actualiza cuando se carga un archivo

3. **Implementar redimensionamiento de bloques**
   - Permite ajustar duración del bloque (arrastrar extremos)
   - Actualiza `end_time` cuando se redimensiona
   - Muestra duración visual del bloque

4. **Agregar controles de zoom en timeline**
   - Zoom in/out para ver más detalle o más rango temporal
   - Scroll horizontal para navegar por timeline larga

5. **Guardar timings** ✅
   - Guarda los timings ajustados en la estructura de datos de bloques
   - Los timings persisten cuando se cambia el texto (si el bloque sigue existiendo)

**Checkpoint**: ✅ Puedes arrastrar bloques en la timeline para ajustar timings manualmente.

---

### Fase 6: Sincronización Manual Guiada

**Objetivo**: Implementar un sistema de sincronización manual guiada donde el usuario marca el inicio y fin de cada bloque mientras escucha el audio.

**Por qué esta fase antes que la automática**: La sincronización manual es la funcionalidad principal y más confiable. La automática (Fase 9) es una mejora/optimización opcional.

**Pasos a seguir**:

1. **Agregar botón "Configuración Manual" en ControlPanel**
   - Botón visible solo cuando hay proyecto, audio y bloques parseados
   - Al presionar, muestra un diálogo explicativo antes de comenzar
   - El diálogo explica el proceso: "Vas a marcar el inicio y fin de cada bloque de texto presionando ESPACIO mientras escuchas el audio"

2. **Crear ventana de sincronización manual** (`src/ui/dialogs/manual_sync_dialog.py`)
   - Ventana modal o widget embebido en la ventana principal
   - Componentes principales:
     - **Reproductor de audio** con controles de play/pausa
     - **Visualización de waveform** del audio completo
     - **Bloque de texto actual** mostrado de forma destacada
     - **Indicador de progreso**: "Bloque 1 de 10"
     - **Marcadores visuales** en el waveform para inicio y fin

3. **Implementar controles de reproducción**
   - **Botón "Iniciar" (o Play)**: Inicia reproducción del audio
   - **Botón "Pausa"**: Pausa la reproducción
   - **Botón "Regresar"**: Deshace la última acción
     - Si ya marcó inicio y fin → Elimina el fin
     - Si solo marcó inicio → Elimina el inicio
     - Si no hay marcas → Retrocede al bloque anterior
   - **Botón "Reiniciar"**: Reinicia el proceso desde el bloque actual (limpia marcas)
   - **Control de velocidad**:
     - Botón "Más lento" (0.75x, 0.5x, 0.25x)
     - Botón "Más rápido" (1.25x, 1.5x, 2.0x)
     - Display que muestra velocidad actual

4. **Implementar marcado de timings**
   - **Tecla ESPACIO** o **Botón "Marcar Inicio"**:
     - Marca el tiempo actual como `start_time` del bloque
     - Muestra indicador visual en el waveform (línea verde)
     - Habilita el botón "Marcar Final"
   - **Botón "Marcar Final"** (habilitado solo después de marcar inicio):
     - Marca el tiempo actual como `end_time` del bloque
     - Muestra indicador visual en el waveform (línea roja)
     - Habilita el botón "Guardar y Avanzar"
   - **Feedback visual**: Área sombreada entre inicio y fin

5. **Implementar avance al siguiente bloque**
   - **Tecla ENTER** o **Botón "Guardar y Avanzar"**:
     - Solo habilitado cuando inicio y fin están marcados
     - Guarda los timings en el bloque actual
     - Avanza al siguiente bloque
     - Reinicia el estado de marcadores
     - Muestra mensaje en la parte inferior: "Presiona ENTER para continuar" (cuando esté listo)
   - Si es el último bloque, muestra diálogo de finalización

6. **Visualización y feedback**
   - **Waveform interactivo**:
     - Muestra forma de onda del audio completo
     - Indicador de posición actual (línea vertical que se mueve)
     - Bloques ya configurados mostrados como rectángulos de colores
     - Bloque actual resaltado
   - **Texto del bloque actual**:
     - Mostrado en grande y centrado
     - Resaltado para fácil lectura
   - **Indicadores visuales**:
     - Inicio marcado: Línea verde vertical
     - Fin marcado: Línea roja vertical
     - Área entre inicio y fin: Sombreado semi-transparente

7. **Manejo de casos especiales**
   - Validación: `end_time` debe ser mayor que `start_time` (mínimo 0.1s de diferencia)
   - Si el usuario marca mal, puede usar "Regresar" para corregir
   - Opción para saltar bloques (botón "Saltar" que deja el bloque sin timing)
   - Al cerrar la ventana, pregunta si quiere guardar el progreso parcial

8. **Integración con el proyecto**
   - Los timings se guardan automáticamente en el modelo de bloques
   - Al finalizar, actualiza TimelineWidget con los nuevos timings
   - Los bloques se guardan en `project_data["blocks"]` (persistencia)

**Flujo de trabajo del usuario**:

```
1. Usuario hace clic en "Configuración Manual"
2. Ve diálogo explicativo → OK
3. Ventana de sincronización se abre
4. Ve el primer bloque de texto
5. Presiona "Iniciar" para reproducir audio
6. Escucha y cuando empieza la voz → presiona ESPACIO (marca inicio)
7. Escucha y cuando termina la voz → presiona ESPACIO de nuevo (marca fin)
8. Ve mensaje "Presiona ENTER para continuar"
9. Presiona ENTER → Avanza al siguiente bloque
10. Repite pasos 6-9 para todos los bloques
11. Al terminar, ve diálogo de confirmación
12. Cierra ventana → TimelineWidget muestra bloques sincronizados
```

**Checkpoint**: ✅ Puedes sincronizar manualmente todos los bloques con el audio usando el sistema guiado.

---

### Fase 7: Preview Básico con Subtítulos Sincronizados

**Objetivo**: Mostrar los subtítulos de karaoke en el preview del video/audio después de sincronizar, permitiendo al usuario verificar que la sincronización es correcta antes de aplicar estilos.

**Por qué esta fase antes de estilos**: Es importante que el usuario pueda verificar que la sincronización funciona correctamente antes de invertir tiempo en personalizar estilos. Si la sincronización está mal, necesita corregirla primero.

**Pasos a seguir**:

1. **Extender VideoPreview para mostrar subtítulos** ✅ **COMPLETADO**
   - ✅ Cuando hay bloques sincronizados (con `start_time` y `end_time`), muestra los subtítulos en el preview
   - ✅ Los subtítulos aparecen y desaparecen según los timings configurados
   - ✅ Usa `QGraphicsTextItem` personalizado para renderizar texto sobre el video/audio

   **Implementación**:
   - `SubtitleGraphicsItem`: Widget personalizado para renderizar subtítulos con fondo semi-transparente
   - `VideoGraphicsView`: Vista gráfica que maneja video y subtítulos en capas (z-index)
   - `VideoPreview.update_blocks()`: Método que recibe el modelo de bloques sincronizados
   - `VideoPreview._sorted_blocks`: Cache de bloques ordenados por start_time para búsqueda rápida

2. **Implementar renderizado de subtítulos en tiempo real** ✅ **COMPLETADO**
   - ✅ Durante la reproducción, muestra el bloque activo según el tiempo actual
   - ✅ El texto aparece cuando `start_time <= tiempo_actual <= end_time`
   - ✅ El texto desaparece cuando el tiempo sale del rango del bloque
   - ✅ Muestra solo el bloque activo (el que corresponde al tiempo actual)

   **Implementación**:
   - `VideoPreview._update_subtitle_display()`: Método que busca y muestra el bloque activo
   - Se llama automáticamente en:
     - `_update_time_indicator()`: Durante reproducción normal (cada 100ms)
     - `_on_position_changed()`: Cuando el media player cambia de posición
     - `_on_slider_value_changed()`: Durante seek manual con el slider
     - `set_position()`: Cuando se establece la posición programáticamente
   - Algoritmo de búsqueda: Itera bloques ordenados hasta encontrar el primero que contiene el tiempo actual

3. **Estilos básicos para preview inicial** ✅ **COMPLETADO**
   - ✅ Usa estilos por defecto simples (texto blanco, fuente estándar, posición centrada)
   - ✅ No requiere configuración de estilos avanzados todavía
   - ✅ El objetivo es verificar sincronización, no estética

   **Implementación**:
   - Fuente: Arial 32pt, negrita, color blanco (255, 255, 255)
   - Fondo: Negro semi-transparente (0, 0, 0, 200) con esquinas redondeadas (10px)
   - Posición: Centrada horizontalmente, 30px desde el borde inferior
   - Borde: Negro sólido de 3px alrededor del fondo
   - Z-index: 1000 (siempre visible sobre el video)

4. **Sincronización con timeline** ✅ **COMPLETADO**
   - ✅ El preview se actualiza cuando el usuario hace seek en la timeline
   - ✅ Los subtítulos aparecen/desaparecen correctamente al saltar a diferentes tiempos
   - ✅ Indicador visual en timeline muestra qué bloque está activo

   **Implementación**:
   - `TimelineWidget._active_block_id`: Atributo que rastrea el bloque activo
   - `TimelineWidget._update_active_block()`: Método que determina el bloque activo según el tiempo actual
   - `TimelineWidget.set_position()`: Actualiza el bloque activo cuando cambia la posición
   - `TimelineWidget._draw_blocks()`: Dibuja el bloque activo con borde verde brillante (0, 255, 150) y efecto de glow
   - Conexión de señales en `MainWindow`:
     - `preview.position_changed → timeline_widget.set_position`: Actualiza posición en timeline cuando cambia en preview
     - `timeline_widget.seek_requested → preview.set_position`: Actualiza preview cuando usuario hace clic en timeline

   **Características visuales**:
   - Bloque activo tiene borde verde brillante de 3px de grosor
   - Efecto de glow semi-transparente alrededor del bloque activo
   - Color ligeramente más brillante (10%) para distinguirlo de bloques normales
   - Se actualiza en tiempo real durante la reproducción y al hacer seek

5. **Controles de reproducción integrados** ✅ **COMPLETADO**
   - ✅ Play/Pause desde el preview
   - ✅ Seek desde timeline actualiza preview y subtítulos
   - ✅ Muestra tiempo actual y bloque activo

   **Implementación**:
   - `VideoPreview._create_playback_controls()`: Crea controles de reproducción (Play, Pause, Stop)
   - Botones de control:
     - Play (▶): Inicia reproducción, desactiva botón Play, activa Pause
     - Pause (⏸): Pausa reproducción, activa botón Play, desactiva Pause
     - Stop (⏹): Detiene reproducción, resetea posición a 0:00, oculta subtítulos
   - Slider horizontal para seek manual (0-1000 rango normalizado)
   - Indicador de tiempo: Muestra "MM:SS / MM:SS" (actual / total)
   - Se actualiza cada 100ms durante reproducción
   - Conexión bidireccional con timeline (seek en timeline actualiza preview y viceversa)

6. **Feedback visual** ✅ **COMPLETADO**
   - ✅ Resalta el bloque activo en la timeline (con borde verde brillante y glow effect)
   - ✅ Muestra texto del bloque actual en el preview (con fondo semi-transparente)
   - 🔲 Opcional: muestra siguiente bloque que aparecerá (NO IMPLEMENTADO - feature opcional)

   **Implementación**:
   - Timeline: Bloque activo con borde verde (0, 255, 150) de 3px + efecto glow
   - Preview: Subtítulo aparece/desaparece según timing, posicionado en parte inferior centrada
   - Sincronización automática: El bloque activo se actualiza en tiempo real durante reproducción
   - Feedback inmediato al hacer seek: Subtítulo y resaltado se actualizan instantáneamente

**Checkpoint**: ✅ Puedes ver los subtítulos de karaoke apareciendo en el preview sincronizados con el audio/video, permitiendo verificar que la sincronización es correcta.

---

### Fase 8: Componente StylePanel - Estilos de Bloque

**Objetivo**: Implementar el panel de estilos para editar bloques seleccionados (**estilos individuales por bloque**).

**Pasos a seguir**:

1. **Implementar panel inferior de StylePanel** (`src/ui/components/style_panel.py`)
   - Panel se habilita solo cuando hay un bloque seleccionado en TimelineWidget
   - Conecta con señal de selección de TimelineWidget
   - Muestra información del bloque seleccionado

2. **Agregar controles de estilo básicos**
   - **Color de texto**: `QColorDialog` para seleccionar color
   - **Fuente**: `QFontDialog` para seleccionar fuente y tamaño
   - **Tamaño**: Slider o SpinBox para tamaño de fuente
   - **Posición**: ComboBox con opciones (centro, arriba, abajo) o coordenadas X/Y

3. **Agregar efectos básicos**
   - Checkboxes o ComboBox para efectos:
     - Fade in/out
     - Slide (entrada desde lados)
     - Highlight (resaltar palabra actual)
   - Sliders para duración de efectos

4. **Implementar asignación a grupos**
   - ComboBox para seleccionar grupo existente o "Nuevo grupo"
   - Botón para crear nuevo grupo
   - Al asignar, actualiza el bloque con el grupo

5. **Aplicar estilos en tiempo real**
   - Los cambios se guardan inmediatamente en el bloque seleccionado
   - Preview opcional: muestra cómo se verá el texto con los estilos

6. **Guardar estilos en estructura de datos**
   - Cada bloque tiene diccionario `styles` que se actualiza
   - Los estilos persisten cuando se cambia selección

**Checkpoint**: ✅ Puedes editar estilos de bloques seleccionados y asignarlos a grupos.

---

### Fase 9: Componente StylePanel - Estilos de Grupo

**Objetivo**: Implementar el panel superior para aplicar estilos a grupos de bloques.

**Pasos a seguir**:

1. **Implementar panel superior de StylePanel**
   - Panel solo visible cuando existen grupos definidos
   - Muestra lista de grupos disponibles (ComboBox o ListWidget)
   - Se actualiza automáticamente cuando se crean/asignan grupos

2. **Agregar controles de estilo grupal**
   - Mismos controles que panel inferior (color, fuente, efectos, posición)
   - Al cambiar un estilo, se aplica a TODOS los bloques del grupo seleccionado
   - Muestra preview de cuántos bloques pertenecen al grupo

3. **Gestión de grupos**
   - Botón para renombrar grupo
   - Botón para eliminar grupo (los bloques quedan sin grupo)
   - Visualización de bloques por grupo (opcional: lista expandible)

4. **Sincronización de estilos**
   - Si un bloque está en modo "Individual", sus estilos pueden sobrescribir estilos grupales
   - Opción: "Aplicar estilo grupal" para resetear estilos individuales
   - Opción: "Sincronizar con grupo" para que cambios grupales afecten al bloque

5. **Guardar configuración de grupos**
   - Los grupos y sus estilos se guardan en la estructura de datos
   - Persisten al guardar/cargar proyecto

**Checkpoint**: ✅ Puedes aplicar estilos a grupos de bloques y gestionar grupos.

---

### Fase 9.5: Sistema de Estilos - Jerarquía Global / Grupo / Individual

**Objetivo**: Definir (y luego implementar) un sistema de estilos con **3 niveles** y una **resolución determinística** para que los subtítulos puedan estilizarse de forma consistente en preview y generación final.

**Niveles de configuración**:

1. **Global (predeterminado)**
   - Estilo base del proyecto (aplica a todos los bloques por defecto).
2. **Por grupo**
   - Estilo asociado a un grupo (aplica a todos los bloques que pertenecen a ese grupo cuando el bloque está en modo "Grupo").
3. **Por bloque (Individual)**
   - Estilo propio del bloque, editable en `StylePanel` cuando el bloque está en modo "Individual".

**Regla clave**:
- **El predeterminado es Global**.
- Al seleccionar un bloque individual, el usuario puede elegir la **fuente de estilo** del bloque: **Global**, **Grupo** o **Individual**.

**Modelo de datos propuesto**:

- En cada `LyricBlock`:
  - `style_mode`: `"global" | "group" | "individual"`
    - Default: `"global"`.
  - `group`: `str | None` (ya existe)
  - `styles`: `dict` (ya existe; se usa principalmente cuando `style_mode == "individual"`)
- En el proyecto (`project.json`):
  - `global_styles`: `dict` (nuevo) → estilos por defecto del proyecto
  - `groups`: `dict` (ya existe) → se extenderá para guardar `group_styles` por grupo

**Resolución de estilos (cómo obtener el estilo efectivo)**:

- **Modo Global**:
  - Estilo efectivo = `global_styles`
- **Modo Grupo**:
  - Si `block.group` existe:
    - Estilo efectivo = `merge(global_styles, groups[block.group].styles)`
  - Si `block.group` NO existe:
    - Estilo efectivo = `global_styles` (fallback)
- **Modo Individual**:
  - Si `block.group` existe:
    - Estilo efectivo = `merge(global_styles, groups[block.group].styles, block.styles)`
  - Si `block.group` NO existe:
    - Estilo efectivo = `merge(global_styles, block.styles)`

> Nota: `merge(...)` significa “heredar y sobrescribir”: si una clave existe en el nivel superior, sobrescribe al nivel inferior.
> Esto permite que grupos/individuales definan solo algunas propiedades sin “romper” defaults.

**UI (a implementar en fases siguientes)**:

- En `StylePanel` (cuando hay bloque seleccionado):
  - Selector: **Fuente de estilo**: Global / Grupo / Individual
  - Si el usuario elige:
    - **Global**: controles del bloque quedan en “solo lectura” o muestran defaults globales (según UX)
    - **Grupo**: controles del bloque pueden ocultarse y se muestra un acceso al editor de grupo (Fase 9)
    - **Individual**: se habilitan controles actuales del panel inferior (Fase 8)
- En `StylePanel` superior (Fase 9):
  - Editor de estilos del grupo seleccionado
- Configuración global:
  - Se recomienda una sección dedicada (p.ej. Preferencias del proyecto o un panel “Global Styles”)

**Impacto en preview y generación**:

- `VideoPreview` y el pipeline de generación deben renderizar siempre usando el **estilo efectivo** resuelto por esta jerarquía, no valores hardcodeados.

**Compatibilidad / migración sugerida**:

- Proyectos antiguos sin `global_styles`:
  - Crear `global_styles` con defaults (p.ej. blanco, Arial, tamaño 48, posición Abajo, etc.)
- Bloques antiguos sin `style_mode`:
  - Si `block.styles` tiene valores → asumir `"individual"`
  - Si `block.styles` está vacío → asumir `"global"`

**Checkpoint**: ✅ Existe una definición clara de jerarquía, estructura de datos y reglas de resolución para implementar estilos Global/Grupo/Individual sin ambigüedades.

---

### Fase 10: Preview con Estilos Aplicados

**Objetivo**: Actualizar el preview para mostrar los subtítulos con los estilos personalizados aplicados, permitiendo al usuario ver cómo se verá el video final antes de generarlo.

**Por qué esta fase antes de generación**: El usuario necesita poder ver y ajustar los estilos en tiempo real antes de invertir tiempo en generar el video completo. Esto permite iterar rápidamente en el diseño.

**Pasos a seguir**:

1. **Actualizar VideoPreview para aplicar estilos**
   - Cuando se cambian estilos en StylePanel, actualiza el preview en tiempo real
   - Aplica color, fuente, tamaño, posición y efectos configurados
   - Los cambios se reflejan inmediatamente sin necesidad de regenerar

2. **Implementar renderizado de estilos en preview**
   - **Color**: Aplica color de texto configurado
   - **Fuente y tamaño**: Usa fuente y tamaño seleccionados
   - **Posición**: Posiciona texto según configuración (centro, arriba, abajo, personalizado)
   - **Efectos básicos**:
     - Fade in/out: Transición de opacidad al aparecer/desaparecer
     - Slide: Animación de entrada desde los lados (si está configurado)
     - Highlight: Resaltado de palabra actual (si está configurado)

3. **Aplicar estilos grupales**
   - Resolver estilos con jerarquía **Global / Grupo / Individual** (ver Fase 9.5)
   - Preview muestra el resultado final combinado (estilo efectivo)

4. **Sincronización con cambios de estilos**
   - Al cambiar estilos en StylePanel, el preview se actualiza automáticamente
   - No requiere regenerar video, solo actualizar renderizado de texto
   - Cambios instantáneos para mejor experiencia de usuario

5. **Toggle entre preview original y preview con estilos**
   - Botón o opción para alternar entre:
     - Preview original (solo video/audio sin subtítulos)
     - Preview con subtítulos básicos (Fase 7)
     - Preview con estilos aplicados (esta fase)
   - Permite comparar y verificar cambios

6. **Optimización de rendimiento**
   - Renderizado ligero para preview (no requiere MoviePy completo)
   - Usa QPainter o widgets Qt para renderizar texto con estilos
   - Solo renderiza el bloque activo, no todos los bloques a la vez

**Checkpoint**: ✅ Puedes ver los subtítulos con todos los estilos personalizados aplicados en el preview, permitiendo ajustar y verificar el diseño antes de generar el video final.

---

### Fase 11: Sincronización Automática con Detección de Voz (Opcional)

**Objetivo**: Implementar sincronización automática de bloques con el audio usando detección de voz como mejora/optimización.

**Nota**: Esta fase es **opcional** y puede implementarse más adelante. La sincronización manual (Fase 6) es suficiente para la funcionalidad básica de la aplicación.

**Enfoque Recomendado**: Usar **Librosa** para detectar actividad vocal y onsets (inicios de sonidos), en lugar de STT tradicional. Esto es ideal porque:
- ✅ No requiere modelos de idioma
- ✅ Funciona con cualquier idioma o mezcla de idiomas
- ✅ Detecta voz sobre música
- ✅ Identifica cuándo empiezan los sonidos (onsets)
- ✅ No necesita transcripción precisa, solo sincronización de sonidos con letras

**Pasos a seguir**:

1. **Implementar detección de actividad vocal (VAD) con Librosa**
   - Crea módulo `src/core/audio_analyzer.py`
   - Usa `librosa.effects.preemphasis()` y análisis espectral
   - Detecta segmentos donde hay voz (filtra música de fondo)
   - Usa análisis de energía en frecuencias vocales (300-3400 Hz)
   - Guarda timestamps de segmentos con voz

2. **Implementar detección de onsets (inicios de sonidos)**
   - Usa `librosa.onset.onset_detect()` para detectar cuándo empiezan los sonidos
   - Esto identifica los momentos donde empiezan palabras/sílabas
   - Ajusta sensibilidad según el tipo de audio
   - Retorna lista de timestamps de onsets

3. **Alinear bloques con onsets detectados**
   - Algoritmo de alineación: distribuye bloques en el tiempo según onsets
   - Divide duración total entre número de bloques
   - Ajusta posiciones basándose en densidad de onsets en cada región
   - Maneja casos donde hay más/menos onsets que bloques (interpolación)

4. **Conectar botón Auto-Sync en ControlPanel**
   - Botón "Auto-Sync" ejecuta la sincronización automática
   - Muestra diálogo de progreso durante el proceso
   - Actualiza TimelineWidget con los timings calculados
   - Los bloques se reposicionan automáticamente en la timeline

5. **Permitir ajuste manual después**
   - Los timings automáticos son una base inicial
   - El usuario puede ajustar manualmente arrastrando bloques (Fase 5)
   - O usar sincronización manual guiada (Fase 6) para refinar

**Alternativa con Vosk (si necesitas más precisión palabra por palabra)**:
- Si la detección con Librosa no es suficientemente precisa, puedes usar Vosk como alternativa
- Vosk requiere modelos de idioma, pero puede dar timings más precisos por palabra
- Útil solo si necesitas alineación muy precisa y tienes modelos de idioma disponibles

**Checkpoint**: ✅ Botón Auto-Sync genera timings automáticos y actualiza la timeline.

**Nota**: Si esta fase es muy compleja o no funciona bien, puedes omitirla. Las fases 5 y 6 son suficientes para sincronización completa.

---

### Fase 12: Generación de Video con Estilos Aplicados

**Objetivo**: Generar el video karaoke final aplicando todos los estilos y sincronizaciones configuradas.

**Nota**: Esta fase viene después del preview con estilos (Fase 10), permitiendo al usuario verificar todo antes de generar el video completo.

**Pasos a seguir**:

1. **Crear módulo de generación de video** (`src/core/video_generator.py`)
   - Usa MoviePy para generar el video
   - Toma el archivo de audio/video original
   - Toma los bloques con sus timings y estilos
   - Genera clips de texto con estilos aplicados

2. **Implementar aplicación de estilos con MoviePy**
   - **Color y fuente**: Usa `TextClip` con parámetros `color` y `font`
   - **Posición**: Usa `set_position()` para posicionar texto
   - **Fade in/out**: Usa `fadein()` y `fadeout()` de MoviePy
   - **Slide**: Anima posición con `fl_time()` o `make_frame()`
   - **Highlight**: Cambia color dinámicamente según tiempo

3. **Aplicar estilos grupales**
   - Si un bloque pertenece a un grupo, aplica estilos del grupo
   - Si el bloque tiene estilos individuales, estos sobrescriben los grupales
   - Resuelve conflictos según configuración del usuario

4. **Combinar clips**
   - Crea `TextClip` para cada bloque en su tiempo correspondiente
   - Usa `CompositeVideoClip` para combinar video/audio con textos
   - Maneja superposición de bloques si es necesario

5. **Agregar botón "Exportar Video" en ControlPanel o menú File**
   - Diálogo para seleccionar ubicación y nombre del archivo
   - Muestra progreso durante la generación (QProgressDialog)
   - Guarda el video en carpeta `output/`

6. **Optimización opcional**
   - Si el render es muy lento, considera usar FFmpeg directamente
   - Usa `subprocess` para llamar FFmpeg con parámetros optimizados
   - O instala `ffmpeg-python` para wrapper más fácil

**Checkpoint**: ✅ Puedes generar video karaoke con todos los estilos y sincronizaciones aplicadas.

---

### Fase 13: Reproducción en Múltiples Velocidades y Mejoras de Preview

**Objetivo**: Agregar controles de velocidad y mejoras adicionales al preview.

**Pasos a seguir**:

1. **Agregar controles de velocidad en ControlPanel**
   - Slider o ComboBox para seleccionar velocidad (0.5x, 0.75x, 1x, 1.25x, 1.5x, 2x)
   - Conecta con QMediaPlayer para cambiar velocidad de reproducción
   - Útil para ajustar timings con más precisión

2. **Actualizar timeline según velocidad**
   - La timeline debe reflejar correctamente el tiempo según la velocidad
   - Los marcadores y posiciones deben ajustarse visualmente

3. **Mejoras adicionales de preview**
   - Muestra indicador de qué bloque está activo durante reproducción
   - Resalta texto según timings configurados
   - Sincroniza con timeline
   - Render rápido de sección seleccionada (opcional)
   - Comparación lado a lado: video original vs preview con subtítulos

4. **Preview de sección específica**
   - Permite seleccionar un rango de tiempo en la timeline
   - Genera preview rápido solo de esa sección
   - Útil para verificar estilos en partes específicas sin renderizar todo

**Checkpoint**: ✅ Puedes reproducir a diferentes velocidades y ver preview mejorado del video con subtítulos y estilos.

---

### Notas sobre Efectos y Estilos

**Herramientas Específicas**:

- **MoviePy para efectos de video**:
  - `TextClip`: Crea clips de texto con estilos
  - `CompositeVideoClip`: Combina múltiples clips (video + texto)
  - `fadein()`, `fadeout()`: Transiciones de opacidad
  - `fl_time()`: Anima propiedades a lo largo del tiempo
  - `make_frame()`: Crea frames personalizados para animaciones complejas

- **PyQt6 para el panel de configuración**:
  - `QColorDialog`: Selector de color
  - `QFontDialog`: Selector de fuente
  - `QSlider` / `QSpinBox`: Para valores numéricos (tamaño, posición)
  - `QComboBox`: Para opciones predefinidas (posiciones, tipos de transición)

**Posicionamiento**
   - Opciones predefinidas: centro, arriba, abajo
   - Opción de posición personalizada (coordenadas X, Y con spinboxes)
   - Usa MoviePy para posicionar texto: `TextClip.set_position()`

3. **Transiciones básicas**
   - **Fade in/out**: Usa `CompositeVideoClip` con `fadein()` y `fadeout()` de MoviePy
   - **Slide**: Anima la posición con `make_frame()` o `fl_time()`
   - **Highlight palabra actual**: Cambia color dinámicamente usando `TextClip` con `set_color()` por frame
   - **Zoom**: Usa `resize()` con animación de escala

4. **Aplicar efectos al generar video**
   - Modifica la función de generación para usar los efectos configurados
   - Crea clips de texto con MoviePy aplicando los efectos
   - Combina con `CompositeVideoClip` para overlay sobre el video/audio
   - Prueba diferentes combinaciones

**Herramientas Específicas**:

- **MoviePy para efectos de video**:
  - `TextClip`: Crea clips de texto con estilos
  - `CompositeVideoClip`: Combina múltiples clips (video + texto)
  - `fadein()`, `fadeout()`: Transiciones de opacidad
  - `fl_time()`: Anima propiedades a lo largo del tiempo
  - `make_frame()`: Crea frames personalizados para animaciones complejas

- **PyQt6 para el panel de configuración**:
  - `QColorDialog`: Selector de color
  - `QFontDialog`: Selector de fuente
  - `QSlider` / `QSpinBox`: Para valores numéricos (tamaño, posición)
  - `QComboBox`: Para opciones predefinidas (posiciones, tipos de transición)

**Checkpoint**: ✅ Puedes personalizar la apariencia del texto en el video.

### Ejemplos de Código para Efectos

#### Ejemplo 1: Texto con Fade In/Out (MoviePy)
```python
from moviepy.editor import TextClip, CompositeVideoClip

# Crear clip de texto
text_clip = TextClip(
    "Línea de letra",
    fontsize=50,
    color='white',
    font='Arial-Bold'
).set_duration(5).set_position('center')

# Aplicar fade in/out
text_clip = text_clip.fadein(0.5).fadeout(0.5)

# Combinar con video/audio
final = CompositeVideoClip([video_clip, text_clip])
```

#### Ejemplo 2: Highlight de Palabra Actual (MoviePy)
```python
# Cambiar color dinámicamente por frame
def make_frame(t):
    # Determina qué palabra está activa según el tiempo
    if 2.0 <= t < 2.5:
        color = 'yellow'  # Palabra actual
    else:
        color = 'white'   # Palabras normales

    return TextClip(
        palabra,
        color=color,
        fontsize=50
    ).make_frame(t)
```

#### Ejemplo 3: Cargar Estilos QSS para la UI
```python
# src/utils/style_loader.py
from PyQt6.QtWidgets import QApplication
from pathlib import Path

def load_style(style_name: str = "dark"):
    """Carga un archivo QSS"""
    style_path = Path(f"resources/styles/{style_name}.qss")

    if style_path.exists():
        with open(style_path, 'r', encoding='utf-8') as f:
            QApplication.instance().setStyleSheet(f.read())
    else:
        print(f"Estilo {style_name} no encontrado")
```

#### Ejemplo 4: Archivo QSS Básico (resources/styles/dark.qss)
```css
/* Tema oscuro para EasyKaraoke */
QMainWindow {
    background-color: #2b2b2b;
    color: #ffffff;
}

QPushButton {
    background-color: #4a4a4a;
    color: white;
    border: 1px solid #5a5a5a;
    border-radius: 5px;
    padding: 8px;
    font-size: 12px;
}

QPushButton:hover {
    background-color: #5a5a5a;
}

QPushButton:pressed {
    background-color: #3a3a3a;
}

QTextEdit {
    background-color: #1e1e1e;
    color: #ffffff;
    border: 1px solid #4a4a4a;
    border-radius: 3px;
    padding: 5px;
}
```

---

### Fase 14: Mejoras de Proyectos y Atajos de Teclado

**Objetivo**: Mejorar la gestión de proyectos y agregar atajos de teclado.

**Nota**: El sistema básico de gestión de proyectos ya fue implementado en la Fase 1. Esta fase se enfoca en mejoras y funcionalidades avanzadas.

**Pasos a seguir**:

1. **Mejorar guardar/cargar proyectos**
   - Extender `ProjectManager` para guardar:
     - Ruta del archivo de audio/video (relativa a la carpeta del proyecto)
     - Texto de letras completo
     - Lista completa de bloques con timings, grupos y estilos
     - Configuraciones avanzadas de la aplicación
     - Metadatos del proyecto (versión, fecha de creación/modificación)
   - Implementar validación de proyectos al cargar
   - Manejar migraciones de versiones de formato de proyecto
   - Agregar diálogo de confirmación si hay cambios sin guardar

2. **Implementar atajos de teclado adicionales**
   - **Espacio**: Play/Pause
   - **Flechas izquierda/derecha**: Navegar entre bloques en timeline
   - **Flechas arriba/abajo**: Ajustar tiempo del bloque seleccionado (pequeños incrementos)
   - **Ctrl+S**: Guardar proyecto
   - **Ctrl+O**: Abrir proyecto
   - **Ctrl+E**: Exportar video
   - **Ctrl+Z / Ctrl+Y**: Deshacer/Rehacer (ya implementado en Fase 4.5)
   - **Ctrl+N**: Nuevo proyecto
   - **Ctrl+Shift+S**: Guardar proyecto como

3. **Implementar menú de Preferencias/Configuración**
   - **Nota**: Este menú debe implementarse en los pasos finales, después de que las funcionalidades principales estén completas
   - Crear diálogo de preferencias (`src/ui/components/preferences_dialog.py`):
     - Diálogo modal con formulario de configuraciones
     - Sección de Autoguardado:
       - Checkbox para habilitar/deshabilitar autoguardado
       - SpinBox para configurar intervalo (5-300 segundos)
       - Label informativo sobre la funcionalidad
     - Botones OK/Cancel
     - Al aceptar, guarda configuraciones en `config.json` y actualiza `ProjectManager`
   - Agregar opción "Preferences..." al menú Edit:
     - Separador visual entre Undo/Redo y Preferences
     - Conectar acción con el diálogo de preferencias
   - Funciones de configuración en `src/utils/config.py`:
     - `get_auto_save_enabled()` / `save_auto_save_enabled(enabled)`
     - `get_auto_save_interval()` / `save_auto_save_interval(interval)`
   - Integración con `ProjectManager`:
     - `set_auto_save_enabled(enabled)` - Actualiza estado y reinicia timer si es necesario
     - `set_auto_save_interval(interval)` - Actualiza intervalo y reinicia timer
   - **Estructura del diálogo**:
     ```python
     class PreferencesDialog(QDialog):
         def __init__(self, parent=None, project_manager=None):
             # Cargar configuraciones actuales
             # Crear UI con controles
             # Conectar señales

         def _load_settings(self):
             # Cargar desde config.json

         def _save_and_accept(self):
             # Guardar en config.json
             # Actualizar ProjectManager
             # Aceptar diálogo
     ```

4. **Mejoras de UI**
   - Agrega iconos a botones principales
   - Aplica estilos QSS para tema consistente (archivos `.qss` en `resources/styles/`)
   - Agrega tooltips informativos
   - Mejora feedback visual (cambios de estado, hover effects)

5. **Manejo de errores y validación**
   - Validación de archivos antes de cargar
   - Mensajes de error claros y útiles
   - Manejo de excepciones en operaciones críticas
   - Validación de formato de proyecto al cargar
   - Manejo de proyectos corruptos o incompletos

6. **Optimización de performance**
   - Si el render es lento, investiga optimizaciones
   - Usa threading para no bloquear la UI durante procesamiento pesado
   - Muestra progress bars durante operaciones largas

**Checkpoint**: ✅ Aplicación pulida y lista para uso.

---

## 🌍 Internacionalización (i18n) - Multiidioma

**Objetivo**: Hacer que la aplicación soporte múltiples idiomas completamente offline.

### Consideraciones Importantes

- ✅ **100% Offline**: Todas las traducciones deben venir con la instalación
- ✅ **Sin Internet**: No se descargará nada durante la ejecución
- ✅ **Fácil de Extender**: Agregar nuevos idiomas debe ser simple

### Herramientas para i18n en PyQt6

PyQt6 incluye soporte nativo para internacionalización usando **Qt Linguist**:
- `QTranslator`: Carga traducciones
- `tr()`: Marca strings para traducción
- `.ts` files: Archivos de traducción (XML)
- `.qm` files: Archivos compilados (binarios, más eficientes)

### Fase 15: Optimización y Pulido Final

**Objetivo**: Optimizar rendimiento y pulir detalles finales.

**Pasos a seguir**:

1. **Optimización de rendimiento**
   - Optimizar renderizado de timeline (usar QGraphicsView eficientemente)
   - Optimizar generación de video (usar FFmpeg directamente si es necesario)
   - Reducir uso de memoria (limpiar recursos no usados)
   - Lazy loading de componentes pesados

2. **Mejoras de sincronización**
   - Ajuste fino de algoritmo de auto-sync
   - Mejorar detección de onsets según tipo de audio
   - Permitir ajustar sensibilidad de detección

3. **Funcionalidades adicionales**
   - Ajuste fino por palabra (opcional, extensión de Fase 5)
   - Exportar solo audio con letras (subtítulos)
   - Plantillas de estilos predefinidas
   - Historial de deshacer/rehacer

4. **Testing y depuración**
   - Probar con diferentes formatos de audio/video
   - Probar con letras en diferentes idiomas
   - Verificar que todos los componentes funcionen correctamente
   - Depurar problemas de sincronización

**Checkpoint**: ✅ Aplicación optimizada y lista para distribución.

---

### Fase 16: Implementar Multiidioma

**Cuándo implementarlo**: Después de Fase 14, cuando la UI esté estable.

**Pasos a seguir**:

1. **Preparar el código para traducción**
   - Marca todos los strings traducibles con `self.tr()` o `QApplication.translate()`
   - Ejemplo:
     ```python
     # Antes
     button.setText("Cargar Archivo")

     # Después
     button.setText(self.tr("Cargar Archivo"))
     ```

2. **Crear archivos de traducción (.ts)**
   - Usa `pylupdate6` para extraer strings del código
   - Genera archivos `.ts` para cada idioma
   - Idiomas sugeridos: Español, Inglés, Francés, Alemán, etc.

3. **Traducir usando Qt Linguist**
   - Instala Qt Linguist (viene con Qt)
   - Abre los archivos `.ts` y traduce los strings
   - Guarda las traducciones

4. **Compilar traducciones (.qm)**
   - Usa `lrelease` para compilar `.ts` → `.qm`
   - Los archivos `.qm` son binarios y más eficientes

5. **Cargar traducciones en la aplicación**
   - Detecta el idioma del sistema
   - Carga el archivo `.qm` correspondiente
   - Permite cambiar idioma desde la UI (opcional)

6. **Incluir traducciones en la distribución**
   - Todos los archivos `.qm` deben incluirse en el instalador
   - Organiza en `resources/translations/`

### Estructura de Archivos de Traducción

```
resources/
└── translations/
    ├── easykaraoke_es.qm      # Español (compilado)
    ├── easykaraoke_en.qm      # Inglés (compilado)
    ├── easykaraoke_fr.qm      # Francés (compilado)
    ├── easykaraoke_es.ts      # Español (fuente, para editar)
    ├── easykaraoke_en.ts      # Inglés (fuente)
    └── easykaraoke_fr.ts      # Francés (fuente)
```

### Ejemplo de Implementación

```python
# src/utils/translator.py
from PyQt6.QtCore import QTranslator, QLocale
from PyQt6.QtWidgets import QApplication
import os

class TranslationManager:
    def __init__(self, app: QApplication):
        self.app = app
        self.translator = QTranslator()

    def load_translation(self, language_code: str = None):
        """Carga traducción para un idioma específico"""
        if language_code is None:
            # Detecta idioma del sistema
            language_code = QLocale.system().name()[:2]  # 'es', 'en', etc.

        translation_path = f"resources/translations/easykaraoke_{language_code}.qm"

        if os.path.exists(translation_path):
            self.translator.load(translation_path)
            self.app.installTranslator(self.translator)
            return True
        return False
```

### Comandos Útiles

```bash
# Extraer strings del código (genera .ts)
pylupdate6 src/**/*.py -ts resources/translations/easykaraoke_es.ts

# Compilar traducción (.ts → .qm)
lrelease resources/translations/easykaraoke_es.ts -qm resources/translations/easykaraoke_es.qm
```

### Checklist de i18n

- [ ] Todos los strings de UI usan `tr()`
- [ ] Archivos `.ts` creados para cada idioma
- [ ] Traducciones completas en Qt Linguist
- [ ] Archivos `.qm` compilados
- [ ] Detección automática de idioma del sistema
- [ ] Selector de idioma en la UI (opcional)
- [ ] Traducciones incluidas en el instalador

**Checkpoint**: ✅ Aplicación soporta múltiples idiomas offline.

---

## 📦 Empaquetado y Distribución

**Objetivo**: Crear instaladores ejecutables para Windows y Linux.

### Consideraciones

- ✅ **Ejecutable Standalone**: No requiere Python instalado
- ✅ **Incluir Dependencias**: Todas las librerías deben venir incluidas
- ✅ **Incluir Recursos**: Traducciones, modelos STT, iconos
- ✅ **Incluir FFmpeg**: O verificar que esté instalado
- ✅ **Instalador Profesional**: Para Windows (.exe) y Linux (.AppImage/.deb)

### Herramientas de Empaquetado

#### Opción 1: PyInstaller (Recomendado)
- ✅ Soporta Windows y Linux
- ✅ Crea ejecutables standalone
- ✅ Incluye dependencias automáticamente
- ✅ Puede crear instaladores

#### Opción 2: cx_Freeze
- ✅ Multiplataforma
- ✅ Más control sobre qué incluir
- ⚠️ Requiere más configuración

#### Opción 3: Nuitka
- ✅ Compila a código nativo (más rápido)
- ✅ Ejecutables más pequeños
- ⚠️ Requiere compilador C++

### Fase 17: Empaquetado

**Cuándo implementarlo**: Después de completar todas las fases funcionales.

**Pasos a seguir**:

1. **Preparar el proyecto para empaquetado**
   - Crea un script `build.py` o usa PyInstaller directamente
   - Define qué archivos incluir (traducciones, modelos, etc.)

2. **Configurar PyInstaller**
   - Crea archivo `easykaraoke.spec` (configuración de PyInstaller)
   - Especifica qué incluir y qué excluir
   - Configura iconos, versiones, etc.

3. **Incluir recursos**
   - Traducciones (`.qm` files)
   - Modelos STT (si el usuario los quiere incluir)
   - Iconos y estilos
   - FFmpeg (o instrucciones para instalarlo)

4. **Crear ejecutable**
   - Windows: `.exe` standalone
   - Linux: `.AppImage` o `.deb` package

5. **Crear instalador** (Opcional pero recomendado)
   - Windows: Usa Inno Setup o NSIS
   - Linux: `.deb` package o AppImage

### Estructura para Empaquetado

```
build/
├── windows/
│   ├── EasyKaraoke.exe
│   └── EasyKaraoke_Installer.exe
└── linux/
    ├── EasyKaraoke.AppImage
    └── easykaraoke.deb
```

### Ejemplo de Configuración PyInstaller

```python
# build.py
import PyInstaller.__main__

PyInstaller.__main__.run([
    'src/main.py',
    '--name=EasyKaraoke',
    '--windowed',  # Sin consola
    '--icon=resources/icons/app_icon.ico',
    '--add-data=resources;resources',  # Incluir recursos
    '--hidden-import=PyQt6',
    '--hidden-import=moviepy',
    # ... más opciones
])
```

### Archivo .spec de Ejemplo

```python
# easykaraoke.spec
a = Analysis(
    ['src/main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('resources/translations', 'resources/translations'),
        ('resources/icons', 'resources/icons'),
    ],
    hiddenimports=['PyQt6', 'moviepy', 'librosa'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='EasyKaraoke',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # Sin consola
    icon='resources/icons/app_icon.ico',
)
```

### Incluir FFmpeg

**Opción 1: Incluir FFmpeg en el instalador** (Recomendado)
- Copia FFmpeg a una carpeta dentro del ejecutable
- La aplicación busca FFmpeg en esa ubicación primero
- Si no lo encuentra, busca en PATH del sistema

**Opción 2: Verificar FFmpeg al iniciar**
- Al iniciar, verifica si FFmpeg está instalado
- Si no está, muestra mensaje con instrucciones
- Proporciona link de descarga

### Checklist de Empaquetado

- [ ] PyInstaller configurado correctamente
- [ ] Todos los recursos incluidos (traducciones, iconos)
- [ ] FFmpeg incluido o verificación implementada
- [ ] Modelos STT opcionales (o instrucciones para descargarlos)
- [ ] Ejecutable probado en sistema limpio (sin Python)
- [ ] Instalador creado (Windows .exe, Linux .deb/.AppImage)
- [ ] Documentación de instalación actualizada

### Crear Instalador para Windows (Inno Setup)

1. Descarga Inno Setup: https://jrsoftware.org/isinfo.php
2. Crea script `.iss`:
   ```iss
   [Setup]
   AppName=EasyKaraoke
   AppVersion=1.0
   DefaultDirName={pf}\EasyKaraoke
   DefaultGroupName=EasyKaraoke
   OutputDir=build\windows
   OutputBaseFilename=EasyKaraoke_Setup

   [Files]
   Source: "dist\EasyKaraoke.exe"; DestDir: "{app}"
   Source: "resources\*"; DestDir: "{app}\resources"; Flags: recursesubdirs
   Source: "ffmpeg\*"; DestDir: "{app}\ffmpeg"; Flags: recursesubdirs

   [Icons]
   Name: "{group}\EasyKaraoke"; Filename: "{app}\EasyKaraoke.exe"
   ```

### Crear Package para Linux (.deb)

```bash
# Estructura para .deb
easykaraoke_1.0/
├── DEBIAN/
│   └── control          # Metadatos del paquete
├── usr/
│   ├── bin/
│   │   └── easykaraoke  # Script de lanzamiento
│   └── share/
│       └── easykaraoke/ # Archivos de la aplicación
│           ├── EasyKaraoke
│           └── resources/

# Crear .deb
dpkg-deb --build easykaraoke_1.0
```

**Checkpoint**: ✅ Aplicación empaquetada como instalador para Windows y Linux.

---

## 🔌 Plugins y Extensiones Recomendadas

### Esenciales para Cursor/VSCode

#### Python
- **Python** (Microsoft): IntelliSense, debugging, linting
- **Pylance** (Microsoft): Language server avanzado para Python
- **Ruff** (Astral Software): Linter y formatter ultra-rápido
- **Python Test Explorer**: Ejecutar tests desde la UI

#### PyQt/Qt
- **Qt for Python** (Qt Company): Snippets y autocompletado para PyQt6
- **Qt Tools**: Integración con Qt Designer (opcional)

#### Git
- **GitLens**: Visualización avanzada de Git

#### Productividad
- **Error Lens**: Muestra errores inline
- **Todo Tree**: Navegación de TODOs
- **Path Intellisense**: Autocompletado de rutas

#### Formateo y Calidad
- **Black Formatter**: Formateo automático (o usa Ruff)
- **isort**: Organización de imports

#### Media y Debugging
- **Hex Editor**: Para inspeccionar archivos binarios (opcional)

### Configuración Recomendada de Cursor

Crea `.vscode/settings.json`:

```json
{
  "python.defaultInterpreterPath": "${workspaceFolder}/venv/Scripts/python.exe",
  "python.linting.enabled": true,
  "python.linting.ruffEnabled": true,
  "python.formatting.provider": "none",
  "[python]": {
    "editor.defaultFormatter": "charliermarsh.ruff",
    "editor.formatOnSave": true,
    "editor.codeActionsOnSave": {
      "source.organizeImports": true
    }
  },
  "files.exclude": {
    "**/__pycache__": true,
    "**/*.pyc": true,
    "**/venv": false
  },
  "python.analysis.extraPaths": [
    "${workspaceFolder}/src"
  ],
  "python.testing.pytestEnabled": true,
  "python.testing.unittestEnabled": false
}
```

### Configuración de Hot Reload

Crea `.vscode/tasks.json`:

```json
{
  "version": "2.0.0",
  "tasks": [
    {
      "label": "Run with Hot Reload",
      "type": "shell",
      "command": "${workspaceFolder}/venv/Scripts/python.exe",
      "args": ["src/main.py", "--reload"],
      "problemMatcher": [],
      "isBackground": true
    }
  ]
}
```

---

## 💡 Mejores Prácticas

### Estructura de Código

1. **Separación de Concerns**: UI separada de lógica de negocio
2. **MVC o Similar**: Modelos, vistas, controladores claros
3. **Configuración Externa**: Usa `.env` o archivos JSON para configs
4. **Logging**: Usa `logging` module, no `print()`

### Manejo de Archivos

1. **Rutas Relativas**: Usa `pathlib.Path` en lugar de strings
2. **Validación**: Verifica existencia y formato de archivos
3. **Temporales**: Limpia archivos temp después de usar
4. **Backup**: Guarda proyectos antes de exportar

### Performance

1. **Threading**: Procesamiento pesado en threads separados
2. **Progress**: Muestra progress bars para operaciones largas
3. **Cache**: Cachea resultados de análisis de audio
4. **Lazy Loading**: Carga modelos STT solo cuando se necesitan

### UX

1. **Feedback Visual**: Loading spinners, progress bars
2. **Undo/Redo**: Implementa para ajustes de timings
3. **Atajos**: Keyboard shortcuts para acciones comunes
4. **Tooltips**: Explica funciones complejas

### Testing

1. **Unit Tests**: Funciones puras (parsing, cálculos)
2. **Integration Tests**: Flujos completos (cargar → sync → export)
3. **Mock Data**: Usa archivos de prueba pequeños
4. **CI/CD**: GitHub Actions para tests automáticos (opcional)

---

## ⚡ Optimización y Performance

### ¿Puede ser Rápida y Eficiente? ✅ SÍ, con las Optimizaciones Correctas

**Respuesta Corta**: Sí, la aplicación puede ser rápida y eficiente, pero requiere implementar optimizaciones específicas. Python no es el lenguaje más rápido, pero las librerías que usas (FFmpeg, NumPy, PyQt6) están optimizadas en C/C++, lo que compensa.

### Análisis del Stack

#### ✅ **Puntos Fuertes (Rápidos)**

1. **FFmpeg**: Escrito en C, extremadamente rápido para procesamiento de video
   - Usado por profesionales y es el estándar de la industria
   - Soporta GPU acceleration (NVIDIA, AMD, Intel)
   - MoviePy lo usa internamente, así que obtienes su velocidad

2. **NumPy/SciPy**: Escritos en C/Fortran, muy eficientes
   - Operaciones matemáticas vectorizadas (miles de veces más rápido que Python puro)
   - Usado por Librosa para análisis de audio

3. **PyQt6**: Framework nativo de Qt (C++)
   - UI muy responsiva
   - Renderizado acelerado por hardware
   - Threading nativo eficiente

4. **PyQtGraph**: Optimizado para visualización en tiempo real
   - Mejor que Matplotlib para waveforms interactivos

#### ⚠️ **Cuellos de Botella Potenciales**

1. **MoviePy**: Puede ser lento para renders largos
   - **Solución**: Usa threading, reduce resolución para preview, considera FFmpeg directo para export final

2. **Análisis de Audio (Librosa)**: Puede ser pesado en archivos largos
   - **Solución**: Cache, downsampling, procesamiento en chunks

3. **Sincronización Automática (Librosa/Vosk)**: Requiere CPU/RAM
   - **Solución**: Opcional, procesar en background thread
   - Librosa es más ligero que Vosk (no requiere modelos grandes)

4. **Python GIL**: Limita threading en CPU-bound tasks
   - **Solución**: Usa multiprocessing para tareas pesadas, o delega a FFmpeg

### Estrategias de Optimización por Componente

#### Renderizado de Video

1. **Resolución Adaptativa**: Render a resolución más baja para preview (720p vs 1080p/4K)
   - Preview: 720p o 480p (rápido)
   - Export final: 1080p o 4K (lento pero necesario)

2. **Secciones**: Render solo la sección visible en preview
   - Preview de 10-30 segundos en lugar de todo el video
   - Reduce tiempo de preview de minutos a segundos

3. **GPU Acceleration**: Usa hardware acceleration cuando esté disponible
   ```python
   # MoviePy con GPU (si está disponible)
   clip.write_videofile("output.mp4", codec='libx264', preset='fast',
                        threads=4, ffmpeg_params=['-hwaccel', 'auto'])
   ```
   **Nota**: MoviePy ya pasa estos parámetros a FFmpeg internamente. Solo necesitas `ffmpeg-python` si quieres control más directo.

4. **Threading/Multiprocessing**: Render en background thread
   - UI no se congela durante render
   - Usa `QThread` o `multiprocessing` para export final

5. **FFmpeg Directo para Export Final** (Opcional, más complejo)
   - Más control y velocidad que MoviePy
   - **Opción A**: Usa `subprocess` para llamar FFmpeg directamente con parámetros optimizados (no requiere dependencias extra)
   - **Opción B**: Instala `ffmpeg-python` (dependencia opcional) para un wrapper más Python-friendly
   - **Cuándo usar**: Solo si MoviePy no te da suficiente control, velocidad, o necesitas parámetros muy específicos de FFmpeg
   - **Recomendación**: Empieza con MoviePy, solo usa FFmpeg directo si realmente lo necesitas

#### Análisis de Audio

1. **Cache**: Guarda análisis de audio en disco (pickle/JSON)
   - Analiza una vez, reutiliza resultados
   - Guarda waveform, timings, features

2. **Downsampling**: Analiza a sample rate más bajo si es suficiente
   - 16kHz suele ser suficiente para detección de voz (vs 44.1kHz)
   - Reduce tiempo de procesamiento significativamente

3. **Chunking**: Procesa audio en chunks para no cargar todo en RAM
   - Procesa en segmentos de 30-60 segundos
   - Libera memoria después de cada chunk

4. **Lazy Loading**: Carga modelos STT solo cuando se necesitan
   - Vosk solo se carga si el usuario activa auto-sync

#### UI Responsiva

1. **QThread**: Mueve procesamiento pesado fuera del thread principal
   ```python
   class RenderThread(QThread):
       finished = pyqtSignal(str)  # Path del video generado

       def run(self):
           # Procesamiento pesado aquí
           result = generate_video(...)
           self.finished.emit(result)
   ```

2. **Signals/Slots**: Comunica entre threads con Qt signals
   - Thread-safe, no bloquea UI

3. **Debouncing**: Limita actualizaciones de UI durante drag
   - Actualiza timeline solo cada 50-100ms durante arrastre
   - Evita lag visual

4. **Virtualización**: Para listas grandes de letras
   - Solo renderiza líneas visibles en el viewport

#### Memoria

1. **Garbage Collection**: Limpia referencias grandes explícitamente
   ```python
   import gc
   # Después de procesar video grande
   del large_video_clip
   gc.collect()
   ```

2. **Streaming**: Lee archivos grandes en chunks
   - No carga todo el video en RAM a la vez

3. **Memory Profiling**: Usa `memory_profiler` para identificar leaks
   ```bash
   pip install memory-profiler
   python -m memory_profiler script.py
   ```

### Expectativas Realistas de Rendimiento

#### Operaciones Rápidas (< 1 segundo)
- ✅ Cargar archivo de audio/video
- ✅ Reproducir audio/video
- ✅ Mostrar waveform básico
- ✅ Ajustar timings manualmente
- ✅ Cambiar efectos de texto
- ✅ Preview de sección corta (10-30s) a baja resolución

#### Operaciones Moderadas (1-10 segundos)
- ⏱️ Análisis de audio básico (waveform, duración)
- ⏱️ Preview de sección media (30-60s) a 720p
- ⏱️ Sincronización automática (Vosk) para audio corto (< 2 min)

#### Operaciones Lentas (10+ segundos - esperado)
- 🐌 Render de video completo a alta resolución (1080p/4K)
- 🐌 Sincronización automática para audio largo (> 5 min)
- 🐌 Análisis completo de audio muy largo

**Nota**: Las operaciones lentas son normales y esperadas. La clave es:
- Hacerlas en background (no bloquear UI)
- Mostrar progress bars
- Permitir cancelación
- Optimizar preview para que sea rápido

### Comparación con Alternativas

| Aspecto | Python + MoviePy | C++ + FFmpeg | Node.js + ffmpeg.wasm |
|---------|------------------|--------------|----------------------|
| **Velocidad de Render** | ⭐⭐⭐⭐ (bueno) | ⭐⭐⭐⭐⭐ (excelente) | ⭐⭐ (lento) |
| **Facilidad de Desarrollo** | ⭐⭐⭐⭐⭐ (muy fácil) | ⭐⭐ (difícil) | ⭐⭐⭐ (medio) |
| **UI Desktop** | ⭐⭐⭐⭐⭐ (PyQt6 excelente) | ⭐⭐⭐ (Qt C++) | ⭐⭐ (Electron pesado) |
| **Ecosistema** | ⭐⭐⭐⭐⭐ (muchas librerías) | ⭐⭐⭐ (menos) | ⭐⭐⭐⭐ (bueno) |

**Conclusión**: Python + MoviePy es un buen balance entre velocidad y facilidad de desarrollo.

### Checklist de Optimización

- [ ] Render en background thread (QThread)
- [ ] Preview a resolución baja (720p o menos)
- [ ] Cache de análisis de audio
- [ ] Downsampling para análisis (16kHz)
- [ ] GPU acceleration si está disponible
- [ ] Procesamiento en chunks para archivos grandes
- [ ] Lazy loading de modelos STT
- [ ] Debouncing en UI durante drag
- [ ] Progress bars para operaciones largas
- [ ] Limpieza explícita de memoria después de renders

### Recomendaciones Finales

1. **Empieza Simple**: Implementa funcionalidad primero, optimiza después
2. **Mide Performance**: Usa `time.time()` o `cProfile` para identificar cuellos de botella
3. **Optimiza lo que Importa**: Enfócate en operaciones que el usuario hace frecuentemente
4. **Background Processing**: Siempre mueve operaciones pesadas fuera del thread principal
5. **Feedback al Usuario**: Progress bars y mensajes claros hacen que la app "se sienta" más rápida

**Veredicto Final**: ✅ **Sí, puede ser rápida y eficiente** con las optimizaciones adecuadas. El stack elegido es sólido y las librerías están optimizadas. La clave está en implementar threading, caching, y optimizaciones específicas.

---

## 🐛 Troubleshooting

### Problemas Comunes

#### FFmpeg no encontrado
```
Error: ffmpeg not found
```
**Solución**: Verifica que FFmpeg esté en PATH o especifica ruta completa.

#### PyQt6 no se instala
```
Error: Failed building wheel for PyQt6
```
**Solución**: Instala build tools:
```bash
pip install --upgrade pip setuptools wheel
```

#### Audio no se reproduce
**Solución**: Verifica codecs instalados. En Windows, instala codecs adicionales si es necesario.

#### Vosk modelo no carga
**Solución**: Verifica que el modelo esté en `resources/models/vosk/` y la ruta sea correcta.

#### MoviePy render lento
**Solución**:
- Usa `threading` para render en background
- Reduce resolución para preview
- Considera usar FFmpeg directamente para más control (opcional)
  - Puedes usar `subprocess` para llamar FFmpeg directamente
  - O instalar `ffmpeg-python` como dependencia opcional para un wrapper más fácil

#### Memory Error en procesamiento
**Solución**:
- Procesa audio en chunks
- Reduce sample rate para análisis
- Cierra archivos después de usar

### Debugging Tips

1. **Logging**: Usa niveles DEBUG, INFO, WARNING, ERROR
2. **Breakpoints**: Usa debugger de Cursor/VSCode
3. **Print Statements**: Temporalmente para inspeccionar valores
4. **Qt Inspector**: Usa `pyqt6-tools` para inspeccionar UI en runtime

---

## 🎯 Enfoque Recomendado: Detección de Voz con Librosa

### ¿Por qué Librosa en lugar de Vosk/Whisper?

Para tu caso de uso específico (detectar voz sobre música y sincronizar letras con sonidos, sin necesidad de transcripción precisa ni reconocimiento de idiomas), **Librosa es la mejor opción**:

#### ✅ Ventajas de Librosa:
1. **No requiere modelos de idioma**: Funciona con cualquier idioma o mezcla
2. **Detección de voz sobre música**: Puede separar voz de música usando análisis espectral
3. **Onset detection**: Detecta cuándo empiezan los sonidos (perfecto para sincronización)
4. **Ligero**: No necesita descargar modelos grandes (50MB+)
5. **Ya está en tu stack**: Ya lo tienes en requirements.txt para análisis de audio
6. **Offline y gratis**: 100% offline, sin dependencias externas

#### ⚠️ Cuándo usar Vosk/Whisper:
- Solo si necesitas alineación palabra por palabra muy precisa
- Si necesitas transcripción real del texto
- Si tienes modelos de idioma específicos disponibles

### Implementación con Librosa

#### 1. Detección de Actividad Vocal (VAD)

```python
import librosa
import numpy as np

def detect_voice_activity(audio_path, sr=22050):
    """
    Detecta segmentos donde hay voz en el audio.
    Filtra música de fondo usando análisis espectral.
    """
    # Cargar audio
    y, sr = librosa.load(audio_path, sr=sr)

    # Análisis espectral
    S = librosa.stft(y)
    magnitude = np.abs(S)

    # Frecuencias vocales típicas: 300-3400 Hz
    # Convertir frecuencias a índices de bins
    freqs = librosa.fft_frequencies(sr=sr)
    voice_mask = (freqs >= 300) & (freqs <= 3400)

    # Energía en frecuencias vocales
    voice_energy = np.sum(magnitude[voice_mask, :], axis=0)

    # Normalizar y detectar umbral
    voice_energy_norm = voice_energy / np.max(voice_energy)
    threshold = 0.3  # Ajustable según el audio

    # Detectar segmentos con voz
    voice_segments = voice_energy_norm > threshold

    # Convertir a timestamps
    times = librosa.frames_to_time(np.arange(len(voice_segments)), sr=sr)

    return times[voice_segments], voice_energy_norm
```

#### 2. Detección de Onsets (Inicios de Sonidos)

```python
def detect_onsets(audio_path, sr=22050):
    """
    Detecta cuándo empiezan los sonidos (onsets).
    Perfecto para sincronizar palabras con letras.
    """
    y, sr = librosa.load(audio_path, sr=sr)

    # Detectar onsets
    onsets = librosa.onset.onset_detect(
        y=y,
        sr=sr,
        units='time',
        hop_length=512,
        backtrack=True  # Retrocede al inicio real del sonido
    )

    return onsets
```

#### 3. Alineación de Letras con Onsets

```python
def align_lyrics_with_onsets(lyrics_text, onsets):
    """
    Alinea palabras de la letra con onsets detectados.
    """
    # Dividir letras en palabras
    words = lyrics_text.split()

    # Si hay más palabras que onsets, interpolar
    if len(words) > len(onsets):
        # Crear onsets adicionales interpolando
        from scipy.interpolate import interp1d
        if len(onsets) > 1:
            f = interp1d(
                np.arange(len(onsets)),
                onsets,
                kind='linear',
                fill_value='extrapolate'
            )
            onsets = f(np.linspace(0, len(onsets)-1, len(words)))
        else:
            # Si solo hay un onset, distribuir uniformemente
            duration = onsets[0] * 2  # Estimación
            onsets = np.linspace(0, duration, len(words))

    # Si hay más onsets que palabras, agrupar onsets
    elif len(onsets) > len(words):
        # Agrupar onsets cercanos
        grouped_onsets = []
        for i, word in enumerate(words):
            start_idx = int(i * len(onsets) / len(words))
            end_idx = int((i + 1) * len(onsets) / len(words))
            word_onset = np.mean(onsets[start_idx:end_idx])
            grouped_onsets.append(word_onset)
        onsets = np.array(grouped_onsets)

    # Crear diccionario palabra -> tiempo
    word_timings = {}
    for word, onset in zip(words, onsets):
        word_timings[word] = float(onset)

    return word_timings
```

#### 4. Función Completa de Auto-Sync

```python
def auto_sync_lyrics(audio_path, lyrics_text):
    """
    Función principal para sincronización automática.
    """
    # 1. Detectar onsets
    onsets = detect_onsets(audio_path)

    # 2. Alinear letras con onsets
    word_timings = align_lyrics_with_onsets(lyrics_text, onsets)

    # 3. Opcional: Filtrar usando VAD para mejorar precisión
    voice_times, voice_energy = detect_voice_activity(audio_path)

    # Filtrar onsets que están en segmentos sin voz
    filtered_timings = {}
    for word, time in word_timings.items():
        # Verificar si el tiempo está en un segmento con voz
        if any(abs(time - vt) < 0.1 for vt in voice_times):
            filtered_timings[word] = time

    return filtered_timings if filtered_timings else word_timings
```

### Ajustes y Parámetros

- **Sensibilidad de onsets**: Ajusta `hop_length` y `backtrack` en `onset_detect()`
- **Umbral de voz**: Ajusta `threshold` en `detect_voice_activity()` según el nivel de música
- **Sample rate**: Usa 22050 Hz para balance entre calidad y velocidad

### Ejemplo de Uso

```python
# Audio con música y voz
audio_path = "cancion.mp3"
lyrics = "Hola how are u tomodachi"

# Sincronización automática
timings = auto_sync_lyrics(audio_path, lyrics)

# Resultado: {'Hola': 0.5, 'how': 1.2, 'are': 1.8, 'u': 2.3, 'tomodachi': 2.9}
```

---

## 📚 Recursos Adicionales

### Documentación Oficial

- [PyQt6 Documentation](https://www.riverbankcomputing.com/static/Docs/PyQt6/)
- [MoviePy Documentation](https://zulko.github.io/moviepy/)
- [Librosa Documentation](https://librosa.org/doc/latest/index.html)
- [Librosa Onset Detection](https://librosa.org/doc/latest/generated/librosa.onset.onset_detect.html)
- [Vosk API](https://alphacephei.com/vosk/) (Opcional)
- [FFmpeg Documentation](https://ffmpeg.org/documentation.html)

### Tutoriales Recomendados

1. **PyQt6 Basics**: [Real Python - PyQt Tutorial](https://realpython.com/python-pyqt-gui-calculator/)
2. **MoviePy**: [MoviePy Tutorials](https://zulko.github.io/moviepy/getting_started/videoclip.html)
3. **Audio Processing**: [Librosa Tutorial](https://librosa.org/doc/latest/tutorial.html)
4. **Timeline Widget**: Busca "PyQt timeline widget" en GitHub

### Repositorios de Inspiración

- [python-lyrics-transcriber](https://github.com/search?q=python+lyrics+transcriber)
- [karaoke-video-generator](https://github.com/search?q=karaoke+video+generator)
- [PyQt media player examples](https://github.com/search?q=pyqt+media+player)

### Comunidades

- [PyQt Discord](https://discord.gg/pyqt)
- [Stack Overflow - PyQt tag](https://stackoverflow.com/questions/tagged/pyqt)
- [Reddit r/Python](https://www.reddit.com/r/Python/)

### Herramientas Útiles

- **Qt Designer**: Diseña UI visualmente (opcional)
- **Qt Linguist**: Para traducir la aplicación (Fase 16)
- **PyInstaller**: Para empaquetar la aplicación (Fase 17)
- **Inno Setup**: Para crear instalador Windows (Fase 17)
- **QSS Editor**: Editores de texto con syntax highlighting para QSS (opcional)
- **Audacity**: Para editar audio de prueba
- **FFmpeg GUI**: Para entender comandos FFmpeg (opcional)

---

## 🎯 Próximos Pasos Inmediatos

### Paso 1: Setup del Entorno
1. Instala Python 3.12+ y FFmpeg (ver sección "Configuración del Entorno")
2. Crea el entorno virtual: `python -m venv venv`
3. Activa el entorno: `venv\Scripts\activate` (Windows) o `source venv/bin/activate` (macOS/Linux)
4. Instala dependencias: `pip install -r requirements.txt`

### Paso 2: Empezar con Fase 1
1. Crea `src/main.py` (puedes pedirle a Cursor que te ayude)
2. Crea `src/ui/main_window.py` (puedes pedirle a Cursor que te ayude)
3. Ejecuta: `python src/main.py`
4. Verifica que se abra una ventana básica

### Paso 3: Ir Paso a Paso
- Completa Fase 1 antes de pasar a Fase 2
- Usa Cursor para generar código según lo necesites
- Prueba cada feature antes de agregar la siguiente
- No tengas miedo de refactorizar si algo no queda bien

**Recuerda**: Construye poco a poco. No intentes hacer todo de una vez.

### Paso 4: Preparación para Distribución (Fases 16-17)
- **Fase 16**: Implementa multiidioma cuando la UI esté estable
- **Fase 17**: Empaqueta la aplicación cuando todo funcione correctamente
- Prueba los instaladores en sistemas limpios (sin Python instalado)

---

## 📝 Notas Finales

- **Paciencia**: El desarrollo de software de media es complejo. Tómalo paso a paso.
- **Iteración**: Construye MVP primero, luego agrega features.
- **Testing**: Prueba con archivos pequeños primero (30s-1min).
- **Backup**: Guarda versiones de tu código frecuentemente (Git).
- **Documentación**: Documenta decisiones importantes y funciones complejas.

### ¿Necesitas Ayuda?

- Revisa la documentación oficial primero
- Busca en Stack Overflow con tags específicos
- Examina código de proyectos similares en GitHub
- Usa Cursor AI para generar código base y explicaciones

---

**¡Buena suerte con tu proyecto EasyKaraoke! 🎤🎬**

