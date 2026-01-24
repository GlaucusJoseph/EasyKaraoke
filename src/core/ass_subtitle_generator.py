"""Generador de subtítulos ASS desde LyricsModel.

Fase 4 Extensions:
- Efectos karaoke avanzados (highlight, fill, bounce, typewriter, glow, zoom, outline)
- Generador especializado ASS_KaraokeGenerator
- Sistema de configuración de efectos palabra-por-palabra
- Soporte completo para WordTiming
"""

import os
import tempfile
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from src.models.lyrics import LyricBlock, LyricsModel
from src.utils.ass_utils import (
    create_ass_dialogue,
    create_ass_style,
    create_fade_effect,
    create_karaoke_fill_effect,
    create_karaoke_highlight_effect,
    create_karaoke_outline_effect,
    create_movement_effect,
    escape_ass_text,
    format_time,
    generate_ass_header,
    hex_color_to_ass,
    position_to_ass_coordinates,
    standard_position_to_alignment,
)


@dataclass
class ASS_StyleConfig:
    """Configuración de un estilo ASS."""

    name: str
    font_name: str = "Arial"
    font_size: int = 60
    primary_color: str = "&HFFFFFF"  # Blanco
    secondary_color: str = "&HFFFFFF"
    outline_color: str = "&H000000"  # Negro
    back_color: str = "&H80000000"  # Semi-transparente
    bold: int = 0
    italic: int = 0
    underline: int = 0
    strike_out: int = 0
    scale_x: int = 100
    scale_y: int = 100
    spacing: int = 0
    angle: int = 0
    border_style: int = 1
    outline: int = 2
    shadow: int = 0
    alignment: int = 2  # Bottom center
    margin_l: int = 10
    margin_r: int = 10
    margin_v: int = 10
    encoding: int = 1


class ASS_GenerationError(Exception):
    """Errores específicos de generación ASS."""

    ERROR_INVALID_LYRICS_MODEL = "INVALID_LYRICS_MODEL"
    ERROR_ASS_WRITE_FAILED = "ASS_WRITE_FAILED"
    ERROR_FFMPEG_FAILED = "FFMPEG_FAILED"
    ERROR_INVALID_EFFECTS = "INVALID_EFFECTS"


class ASS_SubtitleGenerator:
    """Convierte LyricsModel a formato ASS con efectos avanzados."""

    def __init__(self, canvas_size: Tuple[int, int] = (1920, 1080)):
        """
        Initialize the ASS subtitle generator.

        Args:
            canvas_size: Canvas dimensions (width, height)
        """
        self.canvas_size = canvas_size
        self.default_styles = self._create_default_styles()

    def _create_default_styles(self) -> Dict[str, ASS_StyleConfig]:
        """Crea estilos por defecto."""
        return {
            "Default": ASS_StyleConfig(
                name="Default",
                font_name="Arial",
                font_size=60,
                primary_color="&HFFFFFF",
                outline_color="&H000000",
                alignment=2,  # Bottom center
                margin_v=50,
            ),
            "Highlight": ASS_StyleConfig(
                name="Highlight",
                font_name="Arial",
                font_size=60,
                primary_color="&H00FFFF",  # Amarillo
                outline_color="&H000000",
                bold=1,
                alignment=2,
                margin_v=50,
            ),
        }

    def generate_ass_file(
        self,
        lyrics_model: LyricsModel,
        output_path: str,
        canvas_size: Optional[Tuple[int, int]] = None,
    ) -> str:
        """
        Genera archivo .ass desde LyricsModel.

        Args:
            lyrics_model: Modelo de letras
            output_path: Ruta del archivo ASS de salida
            canvas_size: Tamaño del canvas (opcional)

        Returns:
            Ruta del archivo ASS generado

        Raises:
            ASS_GenerationError: Si falla la generación
        """
        if canvas_size:
            self.canvas_size = canvas_size

        try:
            # Validar modelo
            if not lyrics_model or not lyrics_model.get_positioned_blocks():
                raise ASS_GenerationError("No hay bloques posicionados en el modelo")

            # Generar contenido ASS
            ass_content = self._generate_ass_content(lyrics_model)

            # Escribir archivo
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(ass_content)

            return output_path

        except Exception as e:
            raise ASS_GenerationError(f"Error generando ASS: {str(e)}")

    def generate_temp_ass_file(
        self, lyrics_model: LyricsModel, canvas_size: Optional[Tuple[int, int]] = None
    ) -> str:
        """
        Genera archivo ASS temporal.

        Returns:
            Ruta del archivo ASS temporal
        """
        temp_dir = tempfile.gettempdir()
        temp_path = os.path.join(temp_dir, f"easykaraoke_temp_{os.getpid()}.ass")

        return self.generate_ass_file(lyrics_model, temp_path, canvas_size)

    def _generate_ass_content(self, lyrics_model: LyricsModel) -> str:
        """Genera el contenido completo del archivo ASS."""
        # Header
        header = generate_ass_header(
            title="EasyKaraoke Generated Subtitles",
            play_res_x=self.canvas_size[0],
            play_res_y=self.canvas_size[1],
        )

        # Estilos
        styles = self._generate_styles(lyrics_model)

        # Diálogos
        dialogues = self._generate_dialogues(lyrics_model)

        return header + styles + dialogues

    def _generate_styles(self, lyrics_model: LyricsModel) -> str:
        """Genera las definiciones de estilos ASS."""
        used_styles = {}

        # Estilo global
        if lyrics_model.global_styles:
            global_style = self._convert_style_to_ass(
                "Global", lyrics_model.global_styles
            )
            used_styles["Global"] = global_style

        # Estilos de grupo
        for group_name in lyrics_model.get_groups():
            group_styles = lyrics_model.get_group_styles(group_name)
            if group_styles:
                merged_styles = {**lyrics_model.global_styles, **group_styles}
                group_ass_style = self._convert_style_to_ass(
                    f"Group_{group_name}", merged_styles
                )
                used_styles[f"Group_{group_name}"] = group_ass_style

        # Estilos individuales únicos
        for block in lyrics_model.get_positioned_blocks():
            if block.style_mode == "individual" and block.styles:
                resolved_styles = lyrics_model.resolve_block_styles(block)
                individual_style = self._convert_style_to_ass(
                    f"Block_{block.id}", resolved_styles
                )
                used_styles[f"Block_{block.id}"] = individual_style

        # Si no hay estilos, usar default
        if not used_styles:
            used_styles["Default"] = self.default_styles["Default"]

        # Generar líneas de estilo
        style_lines = []
        for style_name, style_config in used_styles.items():
            style_line = create_ass_style(
                name=style_config.name,
                font_name=style_config.font_name,
                font_size=style_config.font_size,
                primary_color=style_config.primary_color,
                secondary_color=style_config.secondary_color,
                outline_color=style_config.outline_color,
                back_color=style_config.back_color,
                bold=style_config.bold,
                italic=style_config.italic,
                underline=style_config.underline,
                strike_out=style_config.strike_out,
                scale_x=style_config.scale_x,
                scale_y=style_config.scale_y,
                spacing=style_config.spacing,
                angle=style_config.angle,
                border_style=style_config.border_style,
                outline=style_config.outline,
                shadow=style_config.shadow,
                alignment=style_config.alignment,
                margin_l=style_config.margin_l,
                margin_r=style_config.margin_r,
                margin_v=style_config.margin_v,
                encoding=style_config.encoding,
            )
            style_lines.append(style_line)

        return "\n".join(style_lines) + "\n\n"

    def _generate_dialogues(self, lyrics_model: LyricsModel) -> str:
        """Genera las líneas de diálogo ASS."""
        dialogue_lines = []

        for block in lyrics_model.get_positioned_blocks():
            if block.enable_word_effects and block.word_timings:
                # Generar diálogos con efectos palabra por palabra
                word_dialogues = self._generate_word_level_dialogues(
                    lyrics_model, block
                )
                dialogue_lines.extend(word_dialogues)
            else:
                # Generar diálogo normal del bloque
                dialogue = self._generate_block_dialogue(lyrics_model, block)
                dialogue_lines.append(dialogue)

        return "\n".join(dialogue_lines)

    def _generate_block_dialogue(
        self, lyrics_model: LyricsModel, block: LyricBlock
    ) -> str:
        """Genera diálogo para un bloque completo."""
        # Determinar estilo a usar
        style_name = self._get_style_name_for_block(block)

        # Formatear tiempos
        start_time = format_time(block.start_time)
        end_time = format_time(block.end_time)

        # Escapar texto
        text = escape_ass_text(block.text)

        # Añadir efectos si están definidos
        effects_text = self._apply_block_effects(block, text)

        return create_ass_dialogue(
            layer=0,
            start_time=start_time,
            end_time=end_time,
            style=style_name,
            text=effects_text,
        )

    def _generate_word_level_dialogues(
        self, lyrics_model: LyricsModel, block: LyricBlock
    ) -> List[str]:
        """Genera diálogos a nivel de palabra con efectos karaoke."""
        dialogues = []

        # Obtener estilo del bloque
        resolved_styles = lyrics_model.resolve_block_styles(block)
        karaoke_style = resolved_styles.get("effects", {}).get(
            "karaoke_style", "highlight"
        )

        if karaoke_style in ["highlight", "fill", "outline"]:
            # Generar línea única con efectos karaoke
            dialogue = self._generate_karaoke_dialogue(
                lyrics_model, block, karaoke_style
            )
            dialogues.append(dialogue)
        else:
            # Generar líneas separadas por palabra (typewriter, bounce, etc.)
            word_blocks = block.split_into_word_blocks()
            for word_block in word_blocks:
                word_dialogue = self._generate_block_dialogue(lyrics_model, word_block)
                dialogues.append(word_dialogue)

        return dialogues

    def _generate_karaoke_dialogue(
        self, lyrics_model: LyricsModel, block: LyricBlock, karaoke_style: str
    ) -> str:
        """Genera diálogo con efectos karaoke integrados."""
        style_name = self._get_style_name_for_block(block)
        start_time = format_time(block.start_time)
        end_time = format_time(block.end_time)

        # Generar texto con efectos karaoke
        karaoke_parts = []
        for word_timing in block.word_timings:
            duration_cs = int(word_timing.duration() * 100)  # Convertir a centésimas
            word = escape_ass_text(word_timing.word)

            if karaoke_style == "highlight":
                highlight_color = word_timing.effects.get("highlight_color", "&H00FFFF")
                karaoke_part = create_karaoke_highlight_effect(
                    word, duration_cs, highlight_color
                )
            elif karaoke_style == "fill":
                fill_color = word_timing.effects.get("fill_color", "&HFF6600")
                karaoke_part = create_karaoke_fill_effect(word, duration_cs, fill_color)
            elif karaoke_style == "outline":
                outline_color = word_timing.effects.get("outline_color", "&H0000FF")
                karaoke_part = create_karaoke_outline_effect(
                    word, duration_cs, outline_color
                )
            else:
                karaoke_part = f"{{\\k{duration_cs}}}{word}"

            karaoke_parts.append(karaoke_part)

        karaoke_text = " ".join(karaoke_parts)

        return create_ass_dialogue(
            layer=0,
            start_time=start_time,
            end_time=end_time,
            style=style_name,
            text=karaoke_text,
        )

    def _get_style_name_for_block(self, block: LyricBlock) -> str:
        """Determina qué estilo usar para un bloque."""
        if block.style_mode == "individual" and block.styles:
            return f"Block_{block.id}"
        elif block.style_mode == "group" and block.group:
            return f"Group_{block.group}"
        elif block.style_mode == "global":
            return "Global"
        else:
            return "Default"

    def _apply_block_effects(self, block: LyricBlock, text: str) -> str:
        """Aplica efectos ASS a un bloque de texto."""
        effects = block.styles.get("effects", {})
        if not effects:
            return text

        effect_tags = []

        # Fade effects
        if "fade_in" in effects or "fade_out" in effects:
            fade_in_ms = int(effects.get("fade_in", 0) * 1000)
            fade_out_ms = int(effects.get("fade_out", 0) * 1000)
            fade_tag = create_fade_effect(fade_in_ms, fade_out_ms)
            if fade_tag:
                effect_tags.append(fade_tag)

        # Movement effects
        if "slide" in effects:
            slide_direction = effects["slide"]
            slide_distance = effects.get("slide_distance_px", 100)

            # Calcular posiciones de movimiento
            start_x, end_x = self._calculate_slide_positions(
                slide_direction, slide_distance
            )
            y_pos = int(self.canvas_size[1] * 0.8)  # 80% de altura (parte baja)

            move_tag = create_movement_effect(start_x, y_pos, end_x, y_pos)
            effect_tags.append(move_tag)

        # Position override
        position = block.styles.get("position")
        if isinstance(position, dict) and "x" in position and "y" in position:
            x, y = position_to_ass_coordinates(position, self.canvas_size)
            effect_tags.append(f"\\pos({x},{y})")

        # Color effects
        if "text_color" in block.styles:
            color = hex_color_to_ass(block.styles["text_color"])
            effect_tags.append(f"\\c{color}")

        # Combinar tags con texto
        if effect_tags:
            tags_str = "".join(effect_tags)
            return f"{{{tags_str}}}{text}"

        return text

    def _calculate_slide_positions(
        self, direction: str, distance: int
    ) -> Tuple[int, int]:
        """Calcula posiciones de inicio y fin para efectos de slide."""
        center_x = self.canvas_size[0] // 2

        if direction.lower() == "left":
            return (center_x - distance, center_x)
        elif direction.lower() == "right":
            return (center_x + distance, center_x)
        else:
            return (center_x, center_x)

    def _convert_style_to_ass(
        self, name: str, styles: Dict[str, Any]
    ) -> ASS_StyleConfig:
        """Convierte diccionario de estilos a configuración ASS."""
        config = ASS_StyleConfig(name=name)

        # Font
        if "font_family" in styles:
            config.font_name = str(styles["font_family"])
        if "font_size" in styles:
            config.font_size = int(styles["font_size"])
        if "bold" in styles and styles["bold"]:
            config.bold = 1
        if "italic" in styles and styles["italic"]:
            config.italic = 1

        # Colors
        if "text_color" in styles:
            config.primary_color = hex_color_to_ass(styles["text_color"])
        if "stroke_color" in styles:
            config.outline_color = hex_color_to_ass(styles["stroke_color"])

        # Stroke/Outline
        if "stroke_width" in styles:
            config.outline = int(styles["stroke_width"])

        # Position
        if "position" in styles:
            if isinstance(styles["position"], str):
                config.alignment = standard_position_to_alignment(styles["position"])
            elif isinstance(styles["position"], dict):
                # Para posiciones custom, usar alignment center y manejar con \pos
                config.alignment = 5  # Center

        # Margins
        if "margin_bottom" in styles:
            config.margin_v = int(styles["margin_bottom"])

        return config


class ASS_KaraokeGenerator(ASS_SubtitleGenerator):
    """Generador especializado para efectos karaoke palabra-por-palabra."""

    def __init__(self, canvas_size: Tuple[int, int] = (1920, 1080)):
        super().__init__(canvas_size)
        self.karaoke_presets = self._create_karaoke_presets()

    def _create_karaoke_presets(self) -> Dict[str, Dict[str, Any]]:
        """Crea presets de efectos karaoke."""
        return {
            "karaoke_classic": {
                "type": "highlight",
                "active_color": "#FFFF00",  # Amarillo
                "inactive_color": "#FFFFFF",  # Blanco
                "transition_duration": 0.1,
            },
            "karaoke_fill": {
                "type": "fill",
                "fill_color": "#FF6600",  # Naranja
                "base_color": "#FFFFFF",  # Blanco
            },
            "typewriter": {
                "type": "typewriter",
                "appear_effect": "fade_in",
                "appear_duration": 0.2,
            },
            "bouncy_karaoke": {
                "type": "bounce",
                "bounce_height": 20,
                "bounce_duration": 0.3,
                "highlight_color": "#FF0066",  # Rosa
            },
        }

    def generate_karaoke_ass(
        self, lyric_block: LyricBlock, karaoke_style: str = "highlight"
    ) -> str:
        """
        Genera ASS con efectos karaoke por palabra.

        Args:
            lyric_block: Bloque de letra con word timings
            karaoke_style: Tipo de efecto karaoke

        Returns:
            Línea de diálogo ASS con efectos karaoke
        """
        if not lyric_block.word_timings:
            # Sin word timings, generar diálogo básico
            start_time = format_time(lyric_block.start_time)
            end_time = format_time(lyric_block.end_time)
            text = escape_ass_text(lyric_block.text)

            return create_ass_dialogue(
                layer=0,
                start_time=start_time,
                end_time=end_time,
                style="Default",
                text=text,
            )

        # Generar con efectos karaoke
        if karaoke_style == "highlight":
            return self._generate_highlight_karaoke(lyric_block)
        elif karaoke_style == "fill":
            return self._generate_fill_karaoke(lyric_block)
        elif karaoke_style == "outline":
            return self._generate_outline_karaoke(lyric_block)
        elif karaoke_style == "typewriter":
            return self._generate_typewriter_karaoke(lyric_block)
        else:
            return self._generate_custom_karaoke(lyric_block, karaoke_style)

    def _generate_highlight_karaoke(self, block: LyricBlock) -> str:
        """Genera karaoke con highlight de palabras."""
        start_time = format_time(block.start_time)
        end_time = format_time(block.end_time)

        karaoke_parts = []
        for word_timing in block.word_timings:
            duration_cs = int(word_timing.duration() * 100)
            word = escape_ass_text(word_timing.word)
            highlight_color = word_timing.effects.get("highlight_color", "&H00FFFF")

            karaoke_part = f"{{\\k{duration_cs}\\c{highlight_color}}}{word}"
            karaoke_parts.append(karaoke_part)

        karaoke_text = " ".join(karaoke_parts)

        return create_ass_dialogue(
            layer=0,
            start_time=start_time,
            end_time=end_time,
            style="Default",
            text=karaoke_text,
        )

    def _generate_fill_karaoke(self, block: LyricBlock) -> str:
        """Genera karaoke con relleno progresivo."""
        start_time = format_time(block.start_time)
        end_time = format_time(block.end_time)

        karaoke_parts = []
        for word_timing in block.word_timings:
            duration_cs = int(word_timing.duration() * 100)
            word = escape_ass_text(word_timing.word)

            karaoke_part = f"{{\\kf{duration_cs}}}{word}"
            karaoke_parts.append(karaoke_part)

        karaoke_text = " ".join(karaoke_parts)

        return create_ass_dialogue(
            layer=0,
            start_time=start_time,
            end_time=end_time,
            style="Default",
            text=karaoke_text,
        )

    def _generate_outline_karaoke(self, block: LyricBlock) -> str:
        """Genera karaoke con outline parpadeante."""
        start_time = format_time(block.start_time)
        end_time = format_time(block.end_time)

        karaoke_parts = []
        for word_timing in block.word_timings:
            duration_cs = int(word_timing.duration() * 100)
            word = escape_ass_text(word_timing.word)
            outline_color = word_timing.effects.get("outline_color", "&H0000FF")

            karaoke_part = f"{{\\ko{duration_cs}\\3c{outline_color}}}{word}"
            karaoke_parts.append(karaoke_part)

        karaoke_text = " ".join(karaoke_parts)

        return create_ass_dialogue(
            layer=0,
            start_time=start_time,
            end_time=end_time,
            style="Default",
            text=karaoke_text,
        )

    def _generate_typewriter_karaoke(self, block: LyricBlock) -> str:
        """Genera karaoke con aparición secuencial (typewriter)."""
        # Para typewriter, cada palabra aparece individualmente
        # Retornamos solo la primera palabra, las demás se generarían por separado
        if not block.word_timings:
            return ""

        # En una implementación completa, esto generaría múltiples líneas
        # Por simplicidad, generamos una línea con la primera palabra
        first_word = block.word_timings[0]
        start_time = format_time(block.start_time + first_word.start_time)
        end_time = format_time(block.start_time + first_word.end_time)
        word = escape_ass_text(first_word.word)

        # Efecto de aparición
        fade_in = "\\fad(200,0)"  # 200ms fade in

        return create_ass_dialogue(
            layer=0,
            start_time=start_time,
            end_time=end_time,
            style="Default",
            text=f"{{{fade_in}}}{word}",
        )


# =============================================================================
# FASE 4: KARAOKE EFFECTS SYSTEM (PLAN_FFMPEG_ASS_SYSTEM.md)
# =============================================================================


class KaraokeEffectType(Enum):
    """Tipos de efectos karaoke soportados."""

    HIGHLIGHT = "highlight"  # Color highlight palabra activa
    FILL = "fill"  # Relleno progresivo palabra
    BOUNCE = "bounce"  # Rebote en palabra activa
    TYPEWRITER = "typewriter"  # Aparición secuencial
    GLOW = "glow"  # Brillo en palabra activa
    ZOOM = "zoom"  # Zoom in palabra activa
    OUTLINE = "outline"  # Outline parpadeante


@dataclass
class WordEffectConfig:
    """Configuración de efectos a nivel de palabra."""

    effect_type: KaraokeEffectType = KaraokeEffectType.HIGHLIGHT

    # Colores
    active_color: str = "#FFFF00"  # Amarillo para palabra activa
    inactive_color: str = "#FFFFFF"  # Blanco para palabras inactivas
    fill_color: str = "#FF6600"  # Naranja para efecto fill
    outline_color: str = "#000000"  # Negro para outline
    glow_color: str = "#FFFF00"  # Amarillo para glow

    # Timing
    transition_duration: float = 0.1  # Duración de transiciones (segundos)
    appear_duration: float = 0.2  # Duración de aparición

    # Animaciones
    bounce_height: int = 20  # Altura del rebote (píxeles)
    bounce_duration: float = 0.3  # Duración del rebote
    zoom_scale: float = 1.2  # Factor de zoom (1.0 = normal)
    glow_intensity: int = 3  # Intensidad del glow
    outline_width: int = 2  # Ancho del outline

    # Efectos especiales
    fade_in: bool = True  # Fade in al aparecer
    fade_out: bool = True  # Fade out al desaparecer

    @classmethod
    def get_preset(cls, preset_name: str) -> "WordEffectConfig":
        """
        Obtiene configuración predefinida de efectos.

        Args:
            preset_name: Nombre del preset

        Returns:
            Configuración de efectos
        """
        presets = {
            "karaoke_classic": cls(
                effect_type=KaraokeEffectType.HIGHLIGHT,
                active_color="#FFFF00",
                inactive_color="#FFFFFF",
                transition_duration=0.1,
            ),
            "karaoke_fill": cls(
                effect_type=KaraokeEffectType.FILL,
                fill_color="#FF6600",
                inactive_color="#FFFFFF",
            ),
            "typewriter": cls(
                effect_type=KaraokeEffectType.TYPEWRITER,
                appear_duration=0.2,
                fade_in=True,
            ),
            "bouncy_karaoke": cls(
                effect_type=KaraokeEffectType.BOUNCE,
                bounce_height=20,
                bounce_duration=0.3,
                active_color="#FF0066",
            ),
            "glowing_karaoke": cls(
                effect_type=KaraokeEffectType.GLOW,
                glow_color="#FFFF00",
                glow_intensity=3,
                active_color="#FFFFFF",
            ),
            "zoom_karaoke": cls(
                effect_type=KaraokeEffectType.ZOOM,
                zoom_scale=1.3,
                active_color="#FF6600",
                transition_duration=0.15,
            ),
        }

        return presets.get(preset_name, cls())


class ASS_KaraokeGenerator:
    """Generador especializado para efectos karaoke palabra-por-palabra."""

    def __init__(self, canvas_size: Tuple[int, int] = (1920, 1080)):
        """
        Initialize karaoke generator.

        Args:
            canvas_size: Tamaño del canvas (width, height)
        """
        self.canvas_size = canvas_size
        self.base_generator = ASS_SubtitleGenerator()

    def generate_karaoke_ass(
        self,
        lyrics_model: LyricsModel,
        effect_config: WordEffectConfig,
        output_path: Optional[str] = None,
    ) -> str:
        """
        Genera archivo ASS con efectos karaoke palabra-por-palabra.

        Args:
            lyrics_model: Modelo de letras con word timings
            effect_config: Configuración de efectos karaoke
            output_path: Ruta de salida (opcional)

        Returns:
            Contenido ASS generado o ruta del archivo
        """
        # Generar estilos base
        styles = self._generate_karaoke_styles(effect_config)

        # Generar eventos de diálogo con efectos karaoke
        dialogues = []

        # Procesar solo bloques con word_timings habilitado
        for block in lyrics_model.get_positioned_blocks():
            if not block.enable_word_effects or not block.word_timings:
                # Usar generador estándar para bloques sin efectos
                standard_dialogue = self._generate_standard_dialogue(block)
                if standard_dialogue:
                    dialogues.append(standard_dialogue)
                continue

            # Generar diálogos karaoke para el bloque
            karaoke_dialogues = self._generate_karaoke_dialogues(block, effect_config)
            dialogues.extend(karaoke_dialogues)

        # Combinar todo en ASS completo
        ass_content = self._build_complete_ass(styles, dialogues)

        # Guardar archivo si se especifica ruta
        if output_path:
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(ass_content)
            return output_path

        return ass_content

    def generate_temp_karaoke_ass(
        self, lyrics_model: LyricsModel, effect_config: WordEffectConfig
    ) -> str:
        """
        Genera archivo ASS temporal con efectos karaoke.

        Args:
            lyrics_model: Modelo de letras
            effect_config: Configuración de efectos

        Returns:
            Ruta del archivo temporal generado
        """
        temp_file = tempfile.NamedTemporaryFile(
            mode="w", suffix=".ass", delete=False, encoding="utf-8"
        )

        temp_path = temp_file.name
        temp_file.close()

        self.generate_karaoke_ass(lyrics_model, effect_config, temp_path)
        return temp_path

    def _generate_karaoke_styles(self, effect_config: WordEffectConfig) -> List[str]:
        """Genera estilos ASS para efectos karaoke."""
        styles = []

        # Estilo base para palabras inactivas
        inactive_style = ASS_StyleConfig(
            name="Inactive",
            primary_color=hex_color_to_ass(effect_config.inactive_color),
            font_size=60,
            outline=2,
            shadow=0,
            alignment=2,  # Bottom center
        )
        styles.append(create_ass_style(inactive_style))

        # Estilo para palabra activa
        active_style = ASS_StyleConfig(
            name="Active",
            primary_color=hex_color_to_ass(effect_config.active_color),
            font_size=60,
            outline=2,
            shadow=0,
            alignment=2,
            bold=1,  # Palabras activas en negrita
        )
        styles.append(create_ass_style(active_style))

        # Estilos específicos por tipo de efecto
        if effect_config.effect_type == KaraokeEffectType.FILL:
            fill_style = ASS_StyleConfig(
                name="Fill",
                primary_color=hex_color_to_ass(effect_config.fill_color),
                font_size=60,
                outline=2,
                shadow=0,
                alignment=2,
            )
            styles.append(create_ass_style(fill_style))

        elif effect_config.effect_type == KaraokeEffectType.GLOW:
            glow_style = ASS_StyleConfig(
                name="Glow",
                primary_color=hex_color_to_ass(effect_config.glow_color),
                font_size=60,
                outline=effect_config.glow_intensity,
                shadow=effect_config.glow_intensity,
                alignment=2,
            )
            styles.append(create_ass_style(glow_style))

        elif effect_config.effect_type == KaraokeEffectType.OUTLINE:
            outline_style = ASS_StyleConfig(
                name="Outline",
                primary_color=hex_color_to_ass(effect_config.active_color),
                outline_color=hex_color_to_ass(effect_config.outline_color),
                font_size=60,
                outline=effect_config.outline_width,
                shadow=0,
                alignment=2,
            )
            styles.append(create_ass_style(outline_style))

        return styles

    def _generate_karaoke_dialogues(
        self, block: LyricBlock, effect_config: WordEffectConfig
    ) -> List[str]:
        """
        Genera diálogos karaoke para un bloque con word timings.

        Args:
            block: Bloque de lyrics con word timings
            effect_config: Configuración de efectos

        Returns:
            Lista de líneas de diálogo ASS
        """
        if not block.word_timings:
            return []

        dialogues = []

        # Generar según tipo de efecto
        if effect_config.effect_type == KaraokeEffectType.HIGHLIGHT:
            dialogues = self._generate_highlight_effect(block, effect_config)

        elif effect_config.effect_type == KaraokeEffectType.FILL:
            dialogues = self._generate_fill_effect(block, effect_config)

        elif effect_config.effect_type == KaraokeEffectType.BOUNCE:
            dialogues = self._generate_bounce_effect(block, effect_config)

        elif effect_config.effect_type == KaraokeEffectType.TYPEWRITER:
            dialogues = self._generate_typewriter_effect(block, effect_config)

        elif effect_config.effect_type == KaraokeEffectType.GLOW:
            dialogues = self._generate_glow_effect(block, effect_config)

        elif effect_config.effect_type == KaraokeEffectType.ZOOM:
            dialogues = self._generate_zoom_effect(block, effect_config)

        elif effect_config.effect_type == KaraokeEffectType.OUTLINE:
            dialogues = self._generate_outline_effect(block, effect_config)

        return dialogues

    def _generate_highlight_effect(
        self, block: LyricBlock, effect_config: WordEffectConfig
    ) -> List[str]:
        """Genera efecto highlight (cambio de color palabra activa)."""
        dialogues = []

        # Línea completa con timing de palabras usando tags \\k
        text_parts = []
        total_centiseconds = 0

        for word_timing in block.word_timings:
            # Convertir duración a centisegundos (ASS usa centisegundos para \\k)
            duration_cs = int(word_timing.duration * 100)

            # Tag karaoke con duración + palabra
            text_parts.append(
                f"{{\\k{duration_cs}}}{escape_ass_text(word_timing.word)}"
            )
            total_centiseconds += duration_cs

        # Crear diálogo único con efecto karaoke
        full_text = "".join(text_parts)

        # Añadir efectos de color
        color_effect = f"{{\\c{hex_color_to_ass(effect_config.inactive_color)}&}}{{\\2c{hex_color_to_ass(effect_config.active_color)}&}}"

        dialogue = create_ass_dialogue(
            layer=0,
            start_time=format_time(block.start_time),
            end_time=format_time(block.end_time),
            style="Inactive",
            text=f"{color_effect}{full_text}",
        )

        dialogues.append(dialogue)
        return dialogues

    def _generate_fill_effect(
        self, block: LyricBlock, effect_config: WordEffectConfig
    ) -> List[str]:
        """Genera efecto fill (relleno progresivo)."""
        dialogues = []

        # Usar tags \\kf para efecto de relleno
        text_parts = []

        for word_timing in block.word_timings:
            duration_cs = int(word_timing.duration * 100)
            # \\kf crea efecto de "fill" progresivo
            text_parts.append(
                f"{{\\kf{duration_cs}}}{escape_ass_text(word_timing.word)}"
            )

        full_text = "".join(text_parts)

        # Colores para efecto fill
        fill_effect = f"{{\\c{hex_color_to_ass(effect_config.inactive_color)}&}}{{\\2c{hex_color_to_ass(effect_config.fill_color)}&}}"

        dialogue = create_ass_dialogue(
            layer=0,
            start_time=format_time(block.start_time),
            end_time=format_time(block.end_time),
            style="Fill",
            text=f"{fill_effect}{full_text}",
        )

        dialogues.append(dialogue)
        return dialogues

    def _generate_bounce_effect(
        self, block: LyricBlock, effect_config: WordEffectConfig
    ) -> List[str]:
        """Genera efecto bounce (rebote en palabra activa)."""
        dialogues = []

        # Para bounce, necesitamos líneas separadas para cada palabra con animación
        for i, word_timing in enumerate(block.word_timings):
            word_start = block.start_time + word_timing.start_time
            word_end = block.start_time + word_timing.end_time

            # Posición base (centrada)
            base_y = self.canvas_size[1] - 100  # 100px desde abajo
            bounce_y = base_y - effect_config.bounce_height

            # Crear animación de rebote usando \\move
            bounce_duration_ms = int(effect_config.bounce_duration * 1000)

            # Movimiento: start -> bounce -> back
            move_effect = (
                f"{{\\move(960,{base_y},960,{bounce_y},{word_start * 1000},{word_start * 1000 + bounce_duration_ms / 2})}}"
                f"{{\\move(960,{bounce_y},960,{base_y},{word_start * 1000 + bounce_duration_ms / 2},{word_end * 1000})}}"
            )

            # Color highlight durante el rebote
            color_effect = f"{{\\c{hex_color_to_ass(effect_config.active_color)}&}}"

            dialogue = create_ass_dialogue(
                layer=1,  # Layer superior para efecto
                start_time=format_time(word_start),
                end_time=format_time(word_end),
                style="Active",
                text=f"{move_effect}{color_effect}{escape_ass_text(word_timing.word)}",
            )

            dialogues.append(dialogue)

        return dialogues

    def _generate_typewriter_effect(
        self, block: LyricBlock, effect_config: WordEffectConfig
    ) -> List[str]:
        """Genera efecto typewriter (aparición secuencial)."""
        dialogues = []

        # Cada palabra aparece secuencialmente
        for word_timing in block.word_timings:
            word_start = block.start_time + word_timing.start_time
            word_end = block.start_time + word_timing.end_time

            # Efecto de aparición
            if effect_config.fade_in:
                appear_ms = int(effect_config.appear_duration * 1000)
                fade_effect = f"{{\\fad({appear_ms},0)}}"
            else:
                fade_effect = ""

            # Efecto de entrada desde escala 0
            scale_effect = f"{{\\t(0,{int(effect_config.appear_duration * 1000)},\\fscx100\\fscy100)}}{{\\fscx0}}{{\\fscy0}}"

            dialogue = create_ass_dialogue(
                layer=0,
                start_time=format_time(word_start),
                end_time=format_time(word_end),
                style="Active",
                text=f"{fade_effect}{scale_effect}{escape_ass_text(word_timing.word)}",
            )

            dialogues.append(dialogue)

        return dialogues

    def _generate_glow_effect(
        self, block: LyricBlock, effect_config: WordEffectConfig
    ) -> List[str]:
        """Genera efecto glow (brillo en palabra activa)."""
        dialogues = []

        # Similar a highlight pero con efecto de blur/glow
        text_parts = []

        for word_timing in block.word_timings:
            duration_cs = int(word_timing.duration * 100)

            # Efecto glow usando blur y outline
            glow_tags = f"{{\\blur{effect_config.glow_intensity}}}{{\\bord{effect_config.glow_intensity}}}"

            text_parts.append(
                f"{{\\k{duration_cs}}}{glow_tags}{escape_ass_text(word_timing.word)}"
            )

        full_text = "".join(text_parts)

        # Colores para glow
        glow_colors = f"{{\\c{hex_color_to_ass(effect_config.inactive_color)}&}}{{\\2c{hex_color_to_ass(effect_config.glow_color)}&}}"

        dialogue = create_ass_dialogue(
            layer=0,
            start_time=format_time(block.start_time),
            end_time=format_time(block.end_time),
            style="Glow",
            text=f"{glow_colors}{full_text}",
        )

        dialogues.append(dialogue)
        return dialogues

    def _generate_zoom_effect(
        self, block: LyricBlock, effect_config: WordEffectConfig
    ) -> List[str]:
        """Genera efecto zoom (zoom in palabra activa)."""
        dialogues = []

        # Línea con efectos de escala para cada palabra
        text_parts = []

        for word_timing in block.word_timings:
            duration_cs = int(word_timing.duration * 100)

            # Escala normal -> zoom -> normal
            zoom_scale = int(effect_config.zoom_scale * 100)
            scale_effect = (
                f"{{\\t(0,{duration_cs // 2},\\fscx{zoom_scale}\\fscy{zoom_scale})}}"
                f"{{\\t({duration_cs // 2},{duration_cs},\\fscx100\\fscy100)}}"
            )

            text_parts.append(
                f"{{\\k{duration_cs}}}{scale_effect}{escape_ass_text(word_timing.word)}"
            )

        full_text = "".join(text_parts)

        # Color para zoom
        zoom_color = f"{{\\c{hex_color_to_ass(effect_config.active_color)}&}}"

        dialogue = create_ass_dialogue(
            layer=0,
            start_time=format_time(block.start_time),
            end_time=format_time(block.end_time),
            style="Active",
            text=f"{zoom_color}{full_text}",
        )

        dialogues.append(dialogue)
        return dialogues

    def _generate_outline_effect(
        self, block: LyricBlock, effect_config: WordEffectConfig
    ) -> List[str]:
        """Genera efecto outline (outline parpadeante)."""
        dialogues = []

        # Usar tags \\ko para outline karaoke
        text_parts = []

        for word_timing in block.word_timings:
            duration_cs = int(word_timing.duration * 100)

            # \\ko crea efecto de outline que se desvanece
            text_parts.append(
                f"{{\\ko{duration_cs}}}{escape_ass_text(word_timing.word)}"
            )

        full_text = "".join(text_parts)

        # Colores para outline
        outline_colors = f"{{\\c{hex_color_to_ass(effect_config.active_color)}&}}{{\\3c{hex_color_to_ass(effect_config.outline_color)}&}}"

        dialogue = create_ass_dialogue(
            layer=0,
            start_time=format_time(block.start_time),
            end_time=format_time(block.end_time),
            style="Outline",
            text=f"{outline_colors}{full_text}",
        )

        dialogues.append(dialogue)
        return dialogues

    def _generate_standard_dialogue(self, block: LyricBlock) -> Optional[str]:
        """Genera diálogo estándar para bloques sin efectos karaoke."""
        return self.base_generator._generate_dialogue(
            block=block, style_name="Default", layer=0
        )

    def _build_complete_ass(self, styles: List[str], dialogues: List[str]) -> str:
        """Construye contenido ASS completo."""
        header = generate_ass_header(self.canvas_size)

        # Sección de estilos
        styles_section = "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        styles_section += "\n".join(styles)

        # Sección de eventos
        events_section = "\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        events_section += "\n".join(dialogues)

        return f"{header}\n{styles_section}\n{events_section}"


# Factory functions for easy karaoke generation
def create_karaoke_generator(
    canvas_size: Tuple[int, int] = (1920, 1080),
) -> ASS_KaraokeGenerator:
    """Crea instancia del generador de karaoke ASS."""
    return ASS_KaraokeGenerator(canvas_size)


def generate_karaoke_ass_from_model(
    lyrics_model: LyricsModel,
    effect_preset: str = "karaoke_classic",
    output_path: Optional[str] = None,
    canvas_size: Tuple[int, int] = (1920, 1080),
) -> str:
    """
    Genera archivo ASS con efectos karaoke desde LyricsModel.

    Args:
        lyrics_model: Modelo de letras con word timings
        effect_preset: Preset de efectos ("karaoke_classic", "karaoke_fill", etc.)
        output_path: Ruta de salida (opcional)
        canvas_size: Tamaño del canvas

    Returns:
        Contenido ASS o ruta del archivo generado
    """
    generator = ASS_KaraokeGenerator(canvas_size)
    effect_config = WordEffectConfig.get_preset(effect_preset)

    return generator.generate_karaoke_ass(lyrics_model, effect_config, output_path)

    def _generate_custom_karaoke(self, block: LyricBlock, karaoke_style: str) -> str:
        """Genera karaoke con estilo personalizado."""
        # Implementación base para estilos custom
        return self._generate_highlight_karaoke(block)
