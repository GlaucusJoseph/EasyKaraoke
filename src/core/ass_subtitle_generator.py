"""Generador de subtítulos ASS desde LyricsModel."""

import os
import tempfile
from dataclasses import dataclass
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

    def _generate_custom_karaoke(self, block: LyricBlock, karaoke_style: str) -> str:
        """Genera karaoke con estilo personalizado."""
        # Implementación base para estilos custom
        return self._generate_highlight_karaoke(block)
