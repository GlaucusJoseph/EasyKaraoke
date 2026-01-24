"""Utilidades para formato ASS (Advanced SubStation Alpha)."""

import re
from typing import Any, Dict, List, Optional, Tuple


def format_time(seconds: float) -> str:
    """
    Convierte segundos a formato ASS time (H:MM:SS.CC).

    Args:
        seconds: Tiempo en segundos (puede incluir decimales)

    Returns:
        Tiempo formateado para ASS (ej: "0:01:23.45")
    """
    if seconds < 0:
        seconds = 0

    # Convertir a horas, minutos, segundos y centésimas
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    centiseconds = int((seconds % 1) * 100)

    return f"{hours}:{minutes:02d}:{secs:02d}.{centiseconds:02d}"


def parse_time(time_str: str) -> float:
    """
    Convierte formato ASS time a segundos.

    Args:
        time_str: Tiempo en formato ASS (ej: "0:01:23.45")

    Returns:
        Tiempo en segundos
    """
    # Pattern: H:MM:SS.CC
    match = re.match(r"(\d+):(\d{2}):(\d{2})\.(\d{2})", time_str)
    if not match:
        return 0.0

    hours, minutes, seconds, centiseconds = map(int, match.groups())
    return hours * 3600 + minutes * 60 + seconds + centiseconds / 100.0


def hex_color_to_ass(hex_color: str) -> str:
    """
    Convierte color hexadecimal a formato ASS (&HBBGGRR).

    Args:
        hex_color: Color en formato hex (#RRGGBB o RRGGBB)

    Returns:
        Color en formato ASS (&HBBGGRR)
    """
    # Remover # si existe
    hex_color = hex_color.lstrip("#")

    # Validar formato
    if len(hex_color) != 6:
        hex_color = "FFFFFF"  # Default: blanco

    try:
        # Convertir RGB a BGR para ASS
        r = hex_color[0:2]
        g = hex_color[2:4]
        b = hex_color[4:6]

        return f"&H{b}{g}{r}"
    except ValueError:
        return "&HFFFFFF"  # Default: blanco


def ass_color_to_hex(ass_color: str) -> str:
    """
    Convierte color ASS a formato hexadecimal.

    Args:
        ass_color: Color en formato ASS (&HBBGGRR)

    Returns:
        Color en formato hex (#RRGGBB)
    """
    # Remover prefijos
    color = ass_color.replace("&H", "").replace("&h", "")

    if len(color) != 6:
        return "#FFFFFF"  # Default: blanco

    try:
        # Convertir BGR a RGB
        b = color[0:2]
        g = color[2:4]
        r = color[4:6]

        return f"#{r}{g}{b}".upper()
    except ValueError:
        return "#FFFFFF"  # Default: blanco


def escape_ass_text(text: str) -> str:
    """
    Escapa texto para uso seguro en ASS.

    Args:
        text: Texto a escapar

    Returns:
        Texto escapado para ASS
    """
    # Reemplazar caracteres especiales
    text = text.replace("\\", "\\\\")  # Backslash
    text = text.replace("{", "\\{")  # Llaves izquierda
    text = text.replace("}", "\\}")  # Llaves derecha
    text = text.replace("\n", "\\N")  # Nueva línea
    text = text.replace("\r", "")  # Carriage return

    return text


def unescape_ass_text(text: str) -> str:
    """
    Desescapa texto ASS para mostrar al usuario.

    Args:
        text: Texto escapado en ASS

    Returns:
        Texto normal
    """
    text = text.replace("\\N", "\n")  # Nueva línea
    text = text.replace("\\}", "}")  # Llaves derecha
    text = text.replace("\\{", "{")  # Llaves izquierda
    text = text.replace("\\\\", "\\")  # Backslash

    return text


def create_ass_style(
    name: str,
    font_name: str = "Arial",
    font_size: int = 60,
    primary_color: str = "&HFFFFFF",
    secondary_color: str = "&HFFFFFF",
    outline_color: str = "&H000000",
    back_color: str = "&H80000000",
    bold: int = 0,
    italic: int = 0,
    underline: int = 0,
    strike_out: int = 0,
    scale_x: int = 100,
    scale_y: int = 100,
    spacing: int = 0,
    angle: int = 0,
    border_style: int = 1,
    outline: int = 2,
    shadow: int = 0,
    alignment: int = 2,
    margin_l: int = 10,
    margin_r: int = 10,
    margin_v: int = 10,
    encoding: int = 1,
) -> str:
    """
    Crea una línea de estilo ASS.

    Returns:
        Línea de estilo formateada para ASS
    """
    return (
        f"Style: {name},{font_name},{font_size},{primary_color},{secondary_color},"
        f"{outline_color},{back_color},{bold},{italic},{underline},{strike_out},"
        f"{scale_x},{scale_y},{spacing},{angle},{border_style},{outline},{shadow},"
        f"{alignment},{margin_l},{margin_r},{margin_v},{encoding}"
    )


def create_ass_dialogue(
    layer: int,
    start_time: str,
    end_time: str,
    style: str,
    name: str = "",
    margin_l: int = 0,
    margin_r: int = 0,
    margin_v: int = 0,
    effect: str = "",
    text: str = "",
) -> str:
    """
    Crea una línea de diálogo ASS.

    Returns:
        Línea de diálogo formateada para ASS
    """
    return (
        f"Dialogue: {layer},{start_time},{end_time},{style},{name},"
        f"{margin_l},{margin_r},{margin_v},{effect},{text}"
    )


def position_to_ass_coordinates(
    position: Dict[str, Any], canvas_size: Tuple[int, int] = (1920, 1080)
) -> Tuple[int, int]:
    """
    Convierte posición porcentual a coordenadas ASS.

    Args:
        position: Dict con 'x' e 'y' en porcentaje (0-100)
        canvas_size: Tamaño del canvas (ancho, alto)

    Returns:
        Tupla (x, y) en píxeles para ASS
    """
    width, height = canvas_size

    x_percent = float(position.get("x", 50))  # Default: centro horizontal
    y_percent = float(position.get("y", 80))  # Default: parte baja

    # Convertir porcentajes a píxeles
    x_pixels = int((x_percent / 100.0) * width)
    y_pixels = int((y_percent / 100.0) * height)

    return (x_pixels, y_pixels)


def standard_position_to_alignment(position: str) -> int:
    """
    Convierte posición estándar a código de alignment ASS.

    Args:
        position: Posición ("Arriba", "Centro", "Abajo", etc.)

    Returns:
        Código de alignment para ASS (1-9)
    """
    position_map = {
        "arriba": 8,  # Top center
        "centro": 5,  # Middle center
        "abajo": 2,  # Bottom center
        "arriba_izquierda": 7,  # Top left
        "arriba_derecha": 9,  # Top right
        "centro_izquierda": 4,  # Middle left
        "centro_derecha": 6,  # Middle right
        "abajo_izquierda": 1,  # Bottom left
        "abajo_derecha": 3,  # Bottom right
    }

    return position_map.get(position.lower(), 2)  # Default: bottom center


def create_karaoke_highlight_effect(
    word: str,
    duration_cs: int,
    highlight_color: str = "&HFFFF00",
    base_color: str = "&HFFFFFF",
) -> str:
    """
    Crea efecto de karaoke con highlight para una palabra.

    Args:
        word: Palabra a resaltar
        duration_cs: Duración en centésimas de segundo
        highlight_color: Color del highlight
        base_color: Color base del texto

    Returns:
        Texto con tags ASS para efecto karaoke
    """
    return f"{{\\k{duration_cs}\\c{highlight_color}}}{word}"


def create_karaoke_fill_effect(
    word: str, duration_cs: int, fill_color: str = "&HFF6600"
) -> str:
    """
    Crea efecto de karaoke con relleno progresivo.

    Args:
        word: Palabra a rellenar
        duration_cs: Duración en centésimas de segundo
        fill_color: Color del relleno

    Returns:
        Texto con tags ASS para efecto karaoke fill
    """
    return f"{{\\kf{duration_cs}}}{word}"


def create_karaoke_outline_effect(
    word: str, duration_cs: int, outline_color: str = "&H0000FF"
) -> str:
    """
    Crea efecto de karaoke con outline parpadeante.

    Args:
        word: Palabra con efecto outline
        duration_cs: Duración en centésimas de segundo
        outline_color: Color del outline

    Returns:
        Texto con tags ASS para efecto karaoke outline
    """
    return f"{{\\ko{duration_cs}\\3c{outline_color}}}{word}"


def create_movement_effect(
    start_x: int,
    start_y: int,
    end_x: int,
    end_y: int,
    start_time: int = 0,
    end_time: Optional[int] = None,
) -> str:
    """
    Crea efecto de movimiento ASS.

    Args:
        start_x, start_y: Posición inicial
        end_x, end_y: Posición final
        start_time: Tiempo de inicio en ms (opcional)
        end_time: Tiempo de fin en ms (opcional)

    Returns:
        Tag ASS para movimiento
    """
    if end_time is not None:
        return f"\\move({start_x},{start_y},{end_x},{end_y},{start_time},{end_time})"
    else:
        return f"\\move({start_x},{start_y},{end_x},{end_y})"


def create_fade_effect(
    fade_in_ms: int = 0,
    fade_out_ms: int = 0,
    start_alpha: int = 255,
    mid_alpha: int = 0,
    end_alpha: int = 255,
) -> str:
    """
    Crea efecto de fade ASS.

    Args:
        fade_in_ms: Duración del fade in en ms
        fade_out_ms: Duración del fade out en ms
        start_alpha: Alpha inicial (0-255)
        mid_alpha: Alpha intermedio (0-255)
        end_alpha: Alpha final (0-255)

    Returns:
        Tag ASS para fade
    """
    if fade_in_ms > 0 and fade_out_ms > 0:
        return f"\\fade({start_alpha},{mid_alpha},{end_alpha},{mid_alpha},0,{fade_in_ms},{fade_out_ms})"
    elif fade_in_ms > 0 or fade_out_ms > 0:
        return f"\\fad({fade_in_ms},{fade_out_ms})"
    else:
        return ""


def validate_ass_file(content: str) -> Tuple[bool, List[str]]:
    """
    Valida el contenido de un archivo ASS.

    Args:
        content: Contenido del archivo ASS

    Returns:
        Tupla (es_válido, lista_de_errores)
    """
    errors = []
    lines = content.split("\n")

    # Verificar secciones obligatorias
    required_sections = ["[Script Info]", "[V4+ Styles]", "[Events]"]
    found_sections = []

    for line in lines:
        line = line.strip()
        if line in required_sections:
            found_sections.append(line)

    for section in required_sections:
        if section not in found_sections:
            errors.append(f"Sección requerida no encontrada: {section}")

    # Verificar formato de líneas de diálogo
    in_events = False
    for line_num, line in enumerate(lines, 1):
        line = line.strip()

        if line == "[Events]":
            in_events = True
            continue
        elif line.startswith("[") and line.endswith("]"):
            in_events = False
            continue

        if in_events and line.startswith("Dialogue:"):
            parts = line.split(",", 9)
            if len(parts) < 10:
                errors.append(
                    f"Línea {line_num}: Formato de diálogo inválido (faltan campos)"
                )

    return len(errors) == 0, errors


def generate_ass_header(
    title: str = "EasyKaraoke Video",
    script_type: str = "v4.00+",
    wrap_style: int = 0,
    play_res_x: int = 1920,
    play_res_y: int = 1080,
) -> str:
    """
    Genera el header estándar para un archivo ASS.

    Returns:
        Header ASS formateado
    """
    return f"""[Script Info]
Title: {title}
ScriptType: {script_type}
WrapStyle: {wrap_style}
PlayResX: {play_res_x}
PlayResY: {play_res_y}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
