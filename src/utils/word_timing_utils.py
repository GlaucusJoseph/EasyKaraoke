"""Utilidades para timing palabra-por-palabra y efectos karaoke.

Fase 4 (PLAN_FFMPEG_ASS_SYSTEM.md):
- Auto-detección de palabras en texto
- Algoritmos de sincronización automática
- Import/export de archivos LRC, SRT con word timing
- Análisis de timing para distribución automática
- Utilidades para efectos karaoke avanzados
"""

import logging
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)


@dataclass
class WordTimingData:
    """Datos de timing para una palabra específica."""

    word: str
    start_offset: float  # Offset desde inicio del bloque (segundos)
    duration: float  # Duración de la palabra (segundos)
    confidence: float = 1.0  # Confianza del timing (0.0-1.0)

    @property
    def end_offset(self) -> float:
        """Calcula el offset final de la palabra."""
        return self.start_offset + self.duration

    def to_dict(self) -> Dict:
        """Convierte a diccionario para serialización."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict) -> "WordTimingData":
        """Crea instancia desde diccionario."""
        return cls(**data)


@dataclass
class LRCLine:
    """Línea de archivo LRC con timing."""

    timestamp: float  # Tiempo en segundos
    text: str
    word_timings: Optional[List[WordTimingData]] = None


@dataclass
class SRTEntry:
    """Entrada de archivo SRT."""

    index: int
    start_time: float
    end_time: float
    text: str
    word_timings: Optional[List[WordTimingData]] = None


class WordDetectionEngine:
    """Motor de detección automática de palabras."""

    def __init__(self):
        """Initialize word detection engine."""
        # Patrones de separación de palabras
        self.word_separator_patterns = [
            r"\s+",  # Espacios
            r"[,;:.!?]+\s*",  # Puntuación + espacios opcionales
            r"\n+",  # Saltos de línea
        ]

        # Caracteres a ignorar en timing
        self.ignore_chars = set(' \t\n\r.,;:!?()[]{}"""')

    def detect_words(self, text: str) -> List[str]:
        """
        Detecta palabras individuales en un texto.

        Args:
            text: Texto a analizar

        Returns:
            Lista de palabras detectadas
        """
        if not text or not text.strip():
            return []

        # Normalizar texto
        normalized = text.strip()

        # Dividir por patrones de separación
        words = []
        current_text = normalized

        for pattern in self.word_separator_patterns:
            # Dividir por patrón actual
            parts = re.split(pattern, current_text)
            if len(parts) > 1:
                # Tomar todas las partes no vacías
                words.extend([part.strip() for part in parts if part.strip()])
                break
        else:
            # Si no hay separadores, considerar todo como una palabra
            words = [normalized]

        # Filtrar palabras vacías o solo caracteres a ignorar
        filtered_words = []
        for word in words:
            clean_word = "".join(c for c in word if c not in self.ignore_chars)
            if clean_word:  # Solo añadir si queda contenido
                filtered_words.append(word)

        return filtered_words

    def detect_syllables(self, word: str) -> int:
        """
        Estima número de sílabas en una palabra (heurística simple).

        Args:
            word: Palabra a analizar

        Returns:
            Número estimado de sílabas
        """
        if not word:
            return 0

        # Normalizar palabra
        clean_word = re.sub(r"[^a-zA-ZáéíóúüñÁÉÍÓÚÜÑ]", "", word.lower())
        if not clean_word:
            return 1

        # Contar vocales consecutivas como una sílaba
        vowels = "aeiouáéíóúü"
        syllable_count = 0
        prev_was_vowel = False

        for char in clean_word:
            is_vowel = char in vowels
            if is_vowel and not prev_was_vowel:
                syllable_count += 1
            prev_was_vowel = is_vowel

        # Mínimo una sílaba por palabra
        return max(1, syllable_count)


class WordTimingGenerator:
    """Generador automático de timing palabra-por-palabra."""

    def __init__(self):
        """Initialize timing generator."""
        self.detection_engine = WordDetectionEngine()

    def generate_even_distribution(
        self,
        text: str,
        total_duration: float,
        padding_start: float = 0.0,
        padding_end: float = 0.0,
    ) -> List[WordTimingData]:
        """
        Genera timing uniforme para palabras en un texto.

        Args:
            text: Texto para generar timing
            total_duration: Duración total disponible
            padding_start: Padding al inicio (segundos)
            padding_end: Padding al final (segundos)

        Returns:
            Lista de WordTimingData con timing uniforme
        """
        words = self.detection_engine.detect_words(text)
        if not words:
            return []

        # Calcular duración disponible para palabras
        available_duration = total_duration - padding_start - padding_end
        if available_duration <= 0:
            logger.warning(
                f"No hay duración disponible para palabras: {available_duration}s"
            )
            available_duration = total_duration  # Usar toda la duración disponible
            padding_start = 0.0

        # Distribución uniforme
        word_duration = available_duration / len(words)

        word_timings = []
        current_offset = padding_start

        for word in words:
            word_timing = WordTimingData(
                word=word,
                start_offset=current_offset,
                duration=word_duration,
                confidence=0.8,  # Confianza media para distribución uniforme
            )
            word_timings.append(word_timing)
            current_offset += word_duration

        return word_timings

    def generate_syllable_based(
        self,
        text: str,
        total_duration: float,
        padding_start: float = 0.0,
        padding_end: float = 0.0,
    ) -> List[WordTimingData]:
        """
        Genera timing basado en número de sílabas por palabra.

        Args:
            text: Texto para generar timing
            total_duration: Duración total disponible
            padding_start: Padding al inicio
            padding_end: Padding al final

        Returns:
            Lista de WordTimingData con timing basado en sílabas
        """
        words = self.detection_engine.detect_words(text)
        if not words:
            return []

        # Calcular duración disponible
        available_duration = total_duration - padding_start - padding_end
        if available_duration <= 0:
            available_duration = total_duration
            padding_start = 0.0

        # Contar sílabas totales
        word_syllables = []
        total_syllables = 0

        for word in words:
            syllables = self.detection_engine.detect_syllables(word)
            word_syllables.append(syllables)
            total_syllables += syllables

        if total_syllables == 0:
            # Fallback a distribución uniforme
            return self.generate_even_distribution(
                text, total_duration, padding_start, padding_end
            )

        # Generar timing proporcional a sílabas
        word_timings = []
        current_offset = padding_start

        for word, syllables in zip(words, word_syllables):
            # Duración proporcional al número de sílabas
            word_duration = (syllables / total_syllables) * available_duration

            word_timing = WordTimingData(
                word=word,
                start_offset=current_offset,
                duration=word_duration,
                confidence=0.9,  # Mayor confianza para timing basado en sílabas
            )
            word_timings.append(word_timing)
            current_offset += word_duration

        return word_timings

    def generate_adaptive_timing(
        self,
        text: str,
        total_duration: float,
        rhythm_hints: Optional[List[float]] = None,
        padding_start: float = 0.0,
        padding_end: float = 0.0,
    ) -> List[WordTimingData]:
        """
        Genera timing adaptativo considerando longitud y complejidad de palabras.

        Args:
            text: Texto para generar timing
            total_duration: Duración total disponible
            rhythm_hints: Hints de ritmo (puntos de énfasis)
            padding_start: Padding al inicio
            padding_end: Padding al final

        Returns:
            Lista de WordTimingData con timing adaptativo
        """
        words = self.detection_engine.detect_words(text)
        if not words:
            return []

        available_duration = total_duration - padding_start - padding_end
        if available_duration <= 0:
            available_duration = total_duration
            padding_start = 0.0

        # Calcular pesos para cada palabra basado en:
        # - Longitud de la palabra
        # - Número de sílabas
        # - Complejidad (presencia de caracteres especiales)
        word_weights = []
        total_weight = 0

        for word in words:
            syllables = self.detection_engine.detect_syllables(word)
            char_count = len(word)

            # Peso base: combinación de sílabas y longitud
            base_weight = (syllables * 0.7) + (char_count * 0.3)

            # Factor de complejidad por caracteres especiales
            complexity_factor = 1.0
            if any(c in '.,;:!?()[]{}"""' for c in word):
                complexity_factor = 1.2  # Palabras con puntuación necesitan más tiempo

            # Factor por longitud extrema
            if char_count > 10:
                complexity_factor *= 1.1  # Palabras muy largas
            elif char_count <= 2:
                complexity_factor *= 0.8  # Palabras muy cortas

            weight = base_weight * complexity_factor
            word_weights.append(weight)
            total_weight += weight

        if total_weight == 0:
            return self.generate_even_distribution(
                text, total_duration, padding_start, padding_end
            )

        # Generar timing proporcional a pesos
        word_timings = []
        current_offset = padding_start

        for word, weight in zip(words, word_weights):
            word_duration = (weight / total_weight) * available_duration

            word_timing = WordTimingData(
                word=word,
                start_offset=current_offset,
                duration=word_duration,
                confidence=0.95,  # Alta confianza para timing adaptativo
            )
            word_timings.append(word_timing)
            current_offset += word_duration

        return word_timings


class LRCParser:
    """Parser para archivos LRC (Lyrics with timestamps)."""

    def parse_file(self, file_path: Union[str, Path]) -> List[LRCLine]:
        """
        Parsea archivo LRC.

        Args:
            file_path: Ruta al archivo LRC

        Returns:
            Lista de líneas LRC parseadas
        """
        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"LRC file not found: {file_path}")

        lines = []

        try:
            content = file_path.read_text(encoding="utf-8")
            for line_num, line in enumerate(content.splitlines(), 1):
                line = line.strip()
                if not line:
                    continue

                # Parse LRC line format: [mm:ss.xx]text
                match = re.match(r"\[(\d+):(\d+)\.?(\d*)\](.*)", line)
                if match:
                    minutes = int(match.group(1))
                    seconds = int(match.group(2))
                    centiseconds = int(match.group(3) or 0)
                    text = match.group(4).strip()

                    # Convert to total seconds
                    timestamp = minutes * 60 + seconds + (centiseconds / 100)

                    lrc_line = LRCLine(timestamp=timestamp, text=text)
                    lines.append(lrc_line)

        except Exception as e:
            logger.error(f"Error parsing LRC file {file_path}: {e}")
            raise

        # Sort by timestamp
        lines.sort(key=lambda x: x.timestamp)
        return lines

    def generate_word_timings_from_lrc(
        self,
        lrc_lines: List[LRCLine],
        timing_generator: Optional[WordTimingGenerator] = None,
    ) -> List[LRCLine]:
        """
        Genera word timings para líneas LRC.

        Args:
            lrc_lines: Líneas LRC parseadas
            timing_generator: Generador de timing (opcional)

        Returns:
            Líneas LRC con word timings generados
        """
        if timing_generator is None:
            timing_generator = WordTimingGenerator()

        enhanced_lines = []

        for i, line in enumerate(lrc_lines):
            # Calcular duración hasta siguiente línea o final
            if i + 1 < len(lrc_lines):
                duration = lrc_lines[i + 1].timestamp - line.timestamp
            else:
                # Para la última línea, usar duración estimada basada en texto
                estimated_duration = max(2.0, len(line.text.split()) * 0.5)
                duration = estimated_duration

            # Generar word timings usando método adaptativo
            word_timings = timing_generator.generate_adaptive_timing(
                line.text, duration, padding_start=0.1, padding_end=0.1
            )

            enhanced_line = LRCLine(
                timestamp=line.timestamp, text=line.text, word_timings=word_timings
            )
            enhanced_lines.append(enhanced_line)

        return enhanced_lines


class SRTParser:
    """Parser para archivos SRT (SubRip)."""

    def parse_file(self, file_path: Union[str, Path]) -> List[SRTEntry]:
        """
        Parsea archivo SRT.

        Args:
            file_path: Ruta al archivo SRT

        Returns:
            Lista de entradas SRT parseadas
        """
        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"SRT file not found: {file_path}")

        entries = []

        try:
            content = file_path.read_text(encoding="utf-8")

            # Split into subtitle blocks
            blocks = re.split(r"\n\s*\n", content.strip())

            for block in blocks:
                lines = block.strip().split("\n")
                if len(lines) < 3:
                    continue

                # Parse index
                try:
                    index = int(lines[0])
                except ValueError:
                    continue

                # Parse timestamp line: 00:00:01,000 --> 00:00:04,000
                timestamp_match = re.match(
                    r"(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})",
                    lines[1],
                )

                if not timestamp_match:
                    continue

                # Convert start time
                start_h, start_m, start_s, start_ms = map(
                    int, timestamp_match.groups()[:4]
                )
                start_time = start_h * 3600 + start_m * 60 + start_s + start_ms / 1000

                # Convert end time
                end_h, end_m, end_s, end_ms = map(int, timestamp_match.groups()[4:])
                end_time = end_h * 3600 + end_m * 60 + end_s + end_ms / 1000

                # Join text lines
                text = "\n".join(lines[2:]).strip()

                entry = SRTEntry(
                    index=index, start_time=start_time, end_time=end_time, text=text
                )
                entries.append(entry)

        except Exception as e:
            logger.error(f"Error parsing SRT file {file_path}: {e}")
            raise

        # Sort by start time
        entries.sort(key=lambda x: x.start_time)
        return entries

    def generate_word_timings_from_srt(
        self,
        srt_entries: List[SRTEntry],
        timing_generator: Optional[WordTimingGenerator] = None,
    ) -> List[SRTEntry]:
        """
        Genera word timings para entradas SRT.

        Args:
            srt_entries: Entradas SRT parseadas
            timing_generator: Generador de timing (opcional)

        Returns:
            Entradas SRT con word timings generados
        """
        if timing_generator is None:
            timing_generator = WordTimingGenerator()

        enhanced_entries = []

        for entry in srt_entries:
            duration = entry.end_time - entry.start_time

            # Generar word timings usando método adaptativo
            word_timings = timing_generator.generate_adaptive_timing(
                entry.text, duration, padding_start=0.05, padding_end=0.05
            )

            enhanced_entry = SRTEntry(
                index=entry.index,
                start_time=entry.start_time,
                end_time=entry.end_time,
                text=entry.text,
                word_timings=word_timings,
            )
            enhanced_entries.append(enhanced_entry)

        return enhanced_entries


class WordTimingExporter:
    """Exportador de word timing a diferentes formatos."""

    def export_to_lrc(
        self,
        word_timings_data: List[Tuple[float, str, List[WordTimingData]]],
        output_path: Union[str, Path],
    ) -> None:
        """
        Exporta word timing data a formato LRC.

        Args:
            word_timings_data: Lista de (timestamp, text, word_timings)
            output_path: Ruta del archivo de salida
        """
        output_path = Path(output_path)

        lines = []

        for timestamp, text, word_timings in word_timings_data:
            # Formato LRC básico
            minutes = int(timestamp // 60)
            seconds = timestamp % 60
            lrc_line = f"[{minutes:02d}:{seconds:05.2f}]{text}"
            lines.append(lrc_line)

        # Write to file
        try:
            output_path.write_text("\n".join(lines), encoding="utf-8")
            logger.info(f"Exported LRC to: {output_path}")
        except Exception as e:
            logger.error(f"Error exporting LRC to {output_path}: {e}")
            raise

    def export_to_srt(
        self,
        word_timings_data: List[Tuple[float, float, str, List[WordTimingData]]],
        output_path: Union[str, Path],
    ) -> None:
        """
        Exporta word timing data a formato SRT.

        Args:
            word_timings_data: Lista de (start_time, end_time, text, word_timings)
            output_path: Ruta del archivo de salida
        """
        output_path = Path(output_path)

        lines = []

        for index, (start_time, end_time, text, word_timings) in enumerate(
            word_timings_data, 1
        ):
            # Format timestamps
            start_h = int(start_time // 3600)
            start_m = int((start_time % 3600) // 60)
            start_s = int(start_time % 60)
            start_ms = int((start_time % 1) * 1000)

            end_h = int(end_time // 3600)
            end_m = int((end_time % 3600) // 60)
            end_s = int(end_time % 60)
            end_ms = int((end_time % 1) * 1000)

            # SRT entry format
            srt_entry = (
                f"{index}\n"
                f"{start_h:02d}:{start_m:02d}:{start_s:02d},{start_ms:03d} --> "
                f"{end_h:02d}:{end_m:02d}:{end_s:02d},{end_ms:03d}\n"
                f"{text}\n"
            )
            lines.append(srt_entry)

        # Write to file
        try:
            output_path.write_text("\n\n".join(lines), encoding="utf-8")
            logger.info(f"Exported SRT to: {output_path}")
        except Exception as e:
            logger.error(f"Error exporting SRT to {output_path}: {e}")
            raise


# Factory functions for easy usage
def create_word_timing_generator() -> WordTimingGenerator:
    """Crea instancia del generador de word timing."""
    return WordTimingGenerator()


def auto_generate_word_timings(
    text: str, total_duration: float, method: str = "adaptive", **kwargs
) -> List[WordTimingData]:
    """
    Genera automáticamente word timings para un texto.

    Args:
        text: Texto para procesar
        total_duration: Duración total disponible
        method: Método de timing ("even", "syllable", "adaptive")
        **kwargs: Parámetros adicionales

    Returns:
        Lista de WordTimingData generados
    """
    generator = WordTimingGenerator()

    if method == "even":
        return generator.generate_even_distribution(text, total_duration, **kwargs)
    elif method == "syllable":
        return generator.generate_syllable_based(text, total_duration, **kwargs)
    elif method == "adaptive":
        return generator.generate_adaptive_timing(text, total_duration, **kwargs)
    else:
        raise ValueError(f"Unknown timing method: {method}")


def detect_words_in_text(text: str) -> List[str]:
    """Detecta palabras en texto usando el motor de detección."""
    engine = WordDetectionEngine()
    return engine.detect_words(text)
