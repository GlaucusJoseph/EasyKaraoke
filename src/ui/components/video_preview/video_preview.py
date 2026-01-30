"""Video preview component for the EasyKaraoke application."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtMultimediaWidgets import QGraphicsVideoItem
from PyQt6.QtWidgets import (
    QGraphicsProxyWidget,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

if TYPE_CHECKING:
    from src.models import LyricsModel

# Configure logging for this module
logger = logging.getLogger(__name__)


class SubtitleGraphicsItem(QGraphicsTextItem):
    """Custom graphics item for rendering subtitles with background.

    DEPRECATED: This class is no longer used when preview video is generated.
    Subtitles are now embedded in the preview video file using FFmpeg.
    This class is kept for backward compatibility but should not be used
    in new code when using the preview generation system.
    """

    # Video resolution reference (same as VideoGenerator.DEFAULT_VIDEO_SIZE)
    VIDEO_REFERENCE_WIDTH = 1920
    VIDEO_REFERENCE_HEIGHT = 1080

    def __init__(self, parent=None):
        """Initialize subtitle graphics item."""
        super().__init__(parent)

        # Set default font and color (will be updated based on block styles)
        self._base_font_family = "Arial"
        self._base_font_size = 48
        self._text_color = QColor(255, 255, 255)  # Default white text
        self._stroke_color = QColor(0, 0, 0)
        self._stroke_width = 2
        self._position = "Centro"  # Default position
        self._highlight_color = QColor(255, 255, 0)  # Default yellow highlight
        self._highlight_progress = 0.0  # 0.0 to 1.0, how much text is highlighted

        font = QFont(self._base_font_family, 32, QFont.Weight.Bold)
        self.setFont(font)
        self.setDefaultTextColor(self._text_color)

        # High z-value to ensure it's on top
        self.setZValue(1000)

        # Disable automatic word wrap - only respect explicit line breaks
        # This matches MoviePy's TextClip behavior
        self.setTextWidth(-1)

        # Set document margins to accommodate stroke
        # The stroke is 2px, so we need enough margin to prevent clipping
        doc = self.document()
        if doc:
            doc.setDocumentMargin(6)  # Default; updated in apply_block_styles

    def apply_block_styles(self, block_styles: dict):
        """
        Apply styles from a lyric block.

        Args:
            block_styles: Dictionary containing style information from the block
        """
        # Get style values with defaults
        self._text_color = QColor(block_styles.get("text_color", "#FFFFFF"))
        self._stroke_color = QColor(block_styles.get("stroke_color", "#000000"))
        try:
            self._stroke_width = max(0, int(block_styles.get("stroke_width", 2)))
        except (ValueError, TypeError):
            self._stroke_width = 2
        self._base_font_family = block_styles.get("font_family", "Arial")
        self._base_font_size = block_styles.get("font_size", 48)
        self._position = block_styles.get("position", 50)  # Default to 50% (center)

        # Only log on DEBUG - this is called frequently
        # print(f"🎨 [SubtitleItem] Applying block styles - Position: {self._position}, Font: {self._base_font_family}, Size: {self._base_font_size}")

        # Apply text color
        self.setDefaultTextColor(self._text_color)

        # Update font with new family and base size (actual size is finalized in update_font_size)
        font = self.font()
        font.setFamily(self._base_font_family)
        # Keep weight consistent (bold by default for karaoke readability)
        font.setWeight(QFont.Weight.Bold)
        self.setFont(font)

        # Update document margin to accommodate configured stroke width (plus buffer)
        doc = self.document()
        if doc:
            doc.setDocumentMargin(max(2, (self._stroke_width * 2) + 4))

    def get_position(self) -> str:
        """Get the desired position for the subtitle."""
        # Silenced - called very frequently
        # print(f"📍 [SubtitleItem] get_position() returning: {self._position}")
        return self._position

    def boundingRect(self):
        """
        Return bounding rectangle with extra padding for stroke/outline.

        This prevents text from being clipped at edges due to the 2px stroke.
        """
        # Get the original bounding rect from parent
        rect = super().boundingRect()

        # Add extra padding for the stroke (2px) plus a buffer
        # This ensures the stroke is never clipped even at edges
        stroke_padding = max(6, (self._stroke_width * 2) + 4)

        return rect.adjusted(
            -stroke_padding, -stroke_padding, stroke_padding, stroke_padding
        )

    def update_font_size(
        self,
        view_width: int,
        view_height: int,
        video_width: int = None,
        video_height: int = None,
    ):
        """
        Update font size proportionally to match video output.

        The font size is calculated to match exactly how it will appear in the
        generated video, regardless of preview window size. This ensures WYSIWYG
        (What You See Is What You Get).

        Args:
            view_width: Width of the view in pixels
            view_height: Height of the view in pixels
            video_width: Video resolution width (defaults to reference resolution)
            video_height: Video resolution height (defaults to reference resolution)
        """
        if view_width <= 0 or view_height <= 0:
            # Fallback to base size if dimensions are invalid
            font = self.font()
            font.setPointSize(self._base_font_size)
            self.setFont(font)
            return

        # Use provided video resolution or fall back to reference resolution
        ref_width = (
            video_width
            if video_width and video_width > 0
            else self.VIDEO_REFERENCE_WIDTH
        )
        ref_height = (
            video_height
            if video_height and video_height > 0
            else self.VIDEO_REFERENCE_HEIGHT
        )

        # Calculate scale factor based on video reference resolution
        # This ensures the preview always shows text at the correct relative size
        # The scale factor represents how much smaller/larger the preview is compared
        # to the reference video resolution
        scale_x = float(view_width) / ref_width
        scale_y = float(view_height) / ref_height

        # Use the smaller scale to maintain aspect ratio and ensure text fits
        scale = min(scale_x, scale_y)

        # Apply scale to base font size
        # This makes the preview text size match what will appear in the final video
        font_size = int(max(8, min(200, round(self._base_font_size * scale))))

        font = self.font()
        font.setPointSize(font_size)
        self.setFont(font)

    def set_highlight(self, color: QColor, progress: float):
        """
        Set highlight color and progress for text highlighting effect.

        Args:
            color: Color to use for highlighted text
            progress: Progress from 0.0 to 1.0 indicating how much text to highlight
        """
        self._highlight_color = color
        self._highlight_progress = max(0.0, min(1.0, progress))
        self.update()  # Trigger repaint

    def paint(self, painter, option, widget):
        """Paint subtitle with text outline (matching video generator output)."""
        if not self.toPlainText():
            return

        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        # Draw text with optional highlight effect
        if self._highlight_progress > 0.0:
            self._paint_text_with_highlight(painter, option, widget)
        else:
            # Draw text with outline (stroke) to match video generator
            self._paint_text_with_outline(painter, option, widget)

    def _paint_text_with_outline(self, painter, option, widget):
        """
        Paint text with black outline to match video generator output.

        This matches the stroke_color="black" and stroke_width=2 from MoviePy's TextClip.
        Only respects explicit line breaks (\n), no automatic word wrapping.
        """
        text = self.toPlainText()
        if not text:
            return

        # Get document info
        doc = self.document()
        if not doc:
            super().paint(painter, option, widget)
            return

        # Get font
        font = self.font()
        painter.setFont(font)

        # Create text path for outline
        path = QPainterPath()

        # Get document margin and font metrics
        margin = doc.documentMargin()
        fm = painter.fontMetrics()
        line_height = fm.lineSpacing()

        # Split text by explicit newlines only (no automatic word wrap)
        lines = text.split("\n")

        # Draw each line with outline
        y = margin + fm.ascent()

        for line in lines:
            if line:  # Skip empty lines
                # Add this line to the path
                path.addText(margin, y, font, line)
            y += line_height

        # Draw outline (stroke)
        painter.setPen(
            QPen(
                self._stroke_color,
                max(0, int(self._stroke_width)),
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

        # Draw fill (text color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(self._text_color))
        painter.drawPath(path)

    def _paint_text_with_highlight(self, painter, option, widget):
        """Paint text with progressive highlight effect and outline.

        Only respects explicit line breaks (\n), no automatic word wrapping.
        """
        text = self.toPlainText()
        if not text:
            return

        # Get font metrics
        font = self.font()
        fm = painter.fontMetrics()

        # Get document info
        doc = self.document()
        margin = doc.documentMargin() if doc else 0
        line_height = fm.lineSpacing()

        # Split text by explicit newlines only (no automatic word wrap)
        lines = text.split("\n")

        # Calculate total character count for highlight progress
        total_chars = len(text.replace("\n", ""))
        highlight_chars = int(total_chars * self._highlight_progress)

        # Draw each line word by word with highlight
        char_count = 0
        y = margin + fm.ascent()

        for line in lines:
            if not line:  # Skip empty lines
                y += line_height
                continue

            # Split line into words (preserving spaces)
            words = re.findall(r"\S+|\s+", line)

            x = margin
            for word in words:
                word_char_count = len(word)

                # Determine word color based on highlight progress
                if char_count + word_char_count <= highlight_chars:
                    # Fully highlighted word
                    word_color = self._highlight_color
                elif char_count < highlight_chars:
                    # Partially highlighted word
                    # For simplicity, use highlight color if more than half is highlighted
                    if (highlight_chars - char_count) > (word_char_count / 2):
                        word_color = self._highlight_color
                    else:
                        word_color = self._text_color
                else:
                    # Normal color word
                    word_color = self._text_color

                # Create path for this word
                path = QPainterPath()
                path.addText(x, y, font, word)

                # Draw outline (stroke)
                painter.setPen(
                    QPen(
                        self._stroke_color,
                        max(0, int(self._stroke_width)),
                        Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap,
                        Qt.PenJoinStyle.RoundJoin,
                    )
                )
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(path)

                # Draw fill (word color)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QBrush(word_color))
                painter.drawPath(path)

                x += fm.horizontalAdvance(word)
                char_count += word_char_count

            y += line_height


class VideoGraphicsView(QGraphicsView):
    """Graphics view for video with subtitle overlay."""

    def __init__(self, parent=None):
        """Initialize graphics view."""
        super().__init__(parent)

        # Create scene
        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)

        # Configure view
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameStyle(0)
        self.setStyleSheet("background: black;")

        # Video and subtitle items
        self.video_item: Optional[QGraphicsVideoItem] = None
        self.subtitle_item: Optional[SubtitleGraphicsItem] = None
        self._subtitle_base_pos: Optional[QPointF] = None

        # Track last subtitle text to avoid redundant logging
        self._last_subtitle_text = ""

        # Video resolution for scaling reference (default 1920x1080)
        self._video_resolution = (1920, 1080)

    def set_video_item(self, video_item: QGraphicsVideoItem):
        """Set video item in scene."""
        if self.video_item:
            self.scene.removeItem(self.video_item)

        self.video_item = video_item
        self.scene.addItem(video_item)
        video_item.setZValue(0)  # Video in background

    def set_video_resolution(self, width: int, height: int):
        """Set the video resolution for subtitle scaling reference.

        Args:
            width: Video width in pixels
            height: Video height in pixels
        """
        if width > 0 and height > 0:
            self._video_resolution = (width, height)

    def create_subtitle_item(self):
        """Create subtitle graphics item."""
        if self.subtitle_item:
            self.scene.removeItem(self.subtitle_item)

        self.subtitle_item = SubtitleGraphicsItem()
        self.scene.addItem(self.subtitle_item)
        self.subtitle_item.hide()

    def update_subtitle(self, text: str, block_styles: dict = None):
        """Update subtitle text, styles, and position.

        DEPRECATED: This method is no longer used when preview video is generated.
        Subtitles are now embedded in the preview video file.
        """
        if not self.subtitle_item:
            return

        if text:
            # Only log when the subtitle text changes (not on every effect update)
            text_changed = text != self._last_subtitle_text

            if text_changed:
                print("\n" + "=" * 60)
                print("🔄 [VideoGraphicsView] Subtitle TEXT CHANGED")
                print(f"   New text: '{text[:50]}...'")
                print(f"   block_styles provided: {block_styles is not None}")

                if block_styles:
                    print(f"   Applying block_styles: {block_styles}")

                self._last_subtitle_text = text

            # Apply block styles if provided
            if block_styles:
                self.subtitle_item.apply_block_styles(block_styles)

            # Set text first
            self.subtitle_item.setPlainText(text)

            # Update font size based on current view dimensions and video resolution
            video_width, video_height = self._video_resolution
            self.subtitle_item.update_font_size(
                self.width(), self.height(), video_width, video_height
            )

            # Position subtitle based on current styles
            if text_changed:
                print("   📍 Calling _position_subtitle()")
            self._position_subtitle()
            self.subtitle_item.show()

            if text_changed:
                print("=" * 60 + "\n")
        else:
            if self._last_subtitle_text:
                self._last_subtitle_text = ""
            self._subtitle_base_pos = None
            self.subtitle_item.hide()

    def _position_subtitle(self):
        """Position subtitle based on block style preferences."""
        if not self.subtitle_item:
            return

        # Get subtitle dimensions (includes stroke padding from boundingRect override)
        subtitle_rect = self.subtitle_item.boundingRect()

        # Get scene dimensions
        scene_rect = self.sceneRect()
        if scene_rect.isEmpty():
            scene_rect = QRectF(0, 0, self.width(), self.height())

        # Get position preference from subtitle
        position = self.subtitle_item.get_position()

        # Normalize position to dict format with x and y percentages
        if isinstance(position, dict):
            # New format: dict with 'x' and 'y' keys
            x_percent = max(0, min(100, position.get("x", 50)))
            y_percent = max(0, min(100, position.get("y", 50)))
        elif isinstance(position, (int, float)):
            # Legacy format: single percentage (vertical only, horizontal centered)
            x_percent = 50
            y_percent = max(0, min(100, position))
        else:
            # Legacy preset-based positioning (for backward compatibility)
            position_normalized = str(position).lower()
            x_percent = 50  # Always centered horizontally for presets

            if position_normalized in ("arriba", "top"):
                y_percent = 15
            elif position_normalized in ("abajo", "bottom"):
                y_percent = 85
            else:  # Centro/Center (default)
                y_percent = 50

        # Calculate position from percentage
        # Percentages represent where the CENTER of the text should be
        # 0% = left/top edge, 50% = center, 100% = right/bottom edge
        center_x = scene_rect.width() * x_percent / 100
        center_y = scene_rect.height() * y_percent / 100

        # Convert from center position to top-left corner (what Qt/MoviePy use)
        x = center_x - (subtitle_rect.width() / 2)
        y = center_y - (subtitle_rect.height() / 2)

        # Ensure subtitle fits in scene
        x = max(0, min(x, scene_rect.width() - subtitle_rect.width()))
        y = max(0, min(y, scene_rect.height() - subtitle_rect.height()))

        base_pos = QPointF(x, y)
        self._subtitle_base_pos = base_pos
        self.subtitle_item.setPos(base_pos)

    def apply_block_effects(
        self,
        current_time: float,
        block_start: float,
        block_end: float,
        block_styles: dict,
    ):
        """Apply simple visual effects (fade/slide) based on current playback time.

        DEPRECATED: This method is no longer used when preview video is generated.
        Effects are now applied in the ASS file and rendered by FFmpeg.
        """
        if not self.subtitle_item or not self._subtitle_base_pos:
            return

        effects = (block_styles or {}).get("effects", {}) or {}

        # --- Opacity (fade in/out) ---
        opacity = 1.0

        fade_in = effects.get("fade_in", {}) or {}
        if fade_in.get("enabled"):
            dur = float(fade_in.get("duration", 0.5) or 0.5)
            if dur > 0:
                t = (current_time - block_start) / dur
                opacity *= max(0.0, min(1.0, t))

        fade_out = effects.get("fade_out", {}) or {}
        if fade_out.get("enabled"):
            dur = float(fade_out.get("duration", 0.5) or 0.5)
            if dur > 0:
                t = (block_end - current_time) / dur
                opacity *= max(0.0, min(1.0, t))

        self.subtitle_item.setOpacity(opacity)

        # --- Slide-in (entry) ---
        slide = effects.get("slide", {}) or {}
        if slide.get("enabled"):
            direction = slide.get("direction", "Izquierda")
            dur = float(slide.get("duration", 0.5) or 0.5)
            progress = 1.0
            if dur > 0:
                progress = max(0.0, min(1.0, (current_time - block_start) / dur))

            # Offset amount relative to preview size
            offset_x = self.width() * 0.25
            offset_y = self.height() * 0.25
            dx, dy = 0.0, 0.0
            if direction == "Izquierda":
                dx = -offset_x
            elif direction == "Derecha":
                dx = offset_x
            elif direction == "Arriba":
                dy = -offset_y
            elif direction == "Abajo":
                dy = offset_y

            # Ease out
            eased = 1.0 - (1.0 - progress) * (1.0 - progress)
            pos = QPointF(
                self._subtitle_base_pos.x() + dx * (1.0 - eased),
                self._subtitle_base_pos.y() + dy * (1.0 - eased),
            )
            self.subtitle_item.setPos(pos)
        else:
            # Ensure position returns to base when slide is disabled
            self.subtitle_item.setPos(self._subtitle_base_pos)

        # --- Highlight effect ---
        highlight = effects.get("highlight", {}) or {}
        if highlight.get("enabled"):
            # Get highlight color from effect config
            highlight_color_str = highlight.get("color", "#FFFF00")
            highlight_color = QColor(highlight_color_str)

            # Calculate progress through the block (0.0 to 1.0)
            block_duration = block_end - block_start
            if block_duration > 0:
                progress = (current_time - block_start) / block_duration
                progress = max(0.0, min(1.0, progress))
            else:
                progress = 1.0

            # Apply highlight
            self.subtitle_item.set_highlight(highlight_color, progress)
        else:
            # Disable highlight
            self.subtitle_item.set_highlight(QColor(255, 255, 0), 0.0)

    def resizeEvent(self, event):
        """Handle resize to update scene and video size."""
        super().resizeEvent(event)

        # Update scene rect to match view
        self.setSceneRect(0, 0, self.width(), self.height())

        # Resize video to fit
        if self.video_item:
            self.video_item.setSize(self.sceneRect().size())

        # Resize all proxy widgets (waveform, etc.)
        for item in self.scene.items():
            if isinstance(item, QGraphicsProxyWidget) and item.widget():
                item.widget().setGeometry(0, 0, self.width(), self.height())

        # Update subtitle font size and position if visible
        if self.subtitle_item:
            if self.subtitle_item.isVisible():
                video_width, video_height = self._video_resolution
                self.subtitle_item.update_font_size(
                    self.width(), self.height(), video_width, video_height
                )
                self._position_subtitle()


try:
    import pyqtgraph as pg

    PYQTGRAPH_AVAILABLE = True
except ImportError:
    PYQTGRAPH_AVAILABLE = False

try:
    # MoviePy 2.x uses different import path
    from moviepy import VideoFileClip  # type: ignore

    MOVIEPY_AVAILABLE = True
except ImportError:
    # Fallback for older versions
    try:
        from moviepy.editor import VideoFileClip  # type: ignore

        MOVIEPY_AVAILABLE = True
    except ImportError:
        VideoFileClip = None
        MOVIEPY_AVAILABLE = False

try:
    import librosa
    import numpy as np

    LIBROSA_AVAILABLE = True
except ImportError:
    LIBROSA_AVAILABLE = False
    np = None


class WaveformLoaderThread(QThread):
    """Thread for loading waveform data without blocking the UI."""

    # Signals
    waveform_loaded = pyqtSignal(
        object, float, object
    )  # waveform_data, duration, time_axis
    loading_failed = pyqtSignal(str)  # error_message

    def __init__(self, file_path: str, parent=None):
        """Initialize the waveform loader thread."""
        super().__init__(parent)
        self.file_path = file_path

    def run(self):
        """Load waveform data in background."""
        if not LIBROSA_AVAILABLE:
            self.loading_failed.emit("librosa no está disponible")
            return

        try:
            # Load audio file (downsample to reduce processing time)
            y, sr = librosa.load(self.file_path, sr=22050, mono=True)

            # Calculate duration and time axis
            duration = len(y) / sr
            time_axis = np.linspace(0, duration, len(y))

            # Emit the loaded data
            self.waveform_loaded.emit(y, duration, time_axis)
        except Exception as e:
            self.loading_failed.emit(str(e))


class VideoPreview(QWidget):
    """Widget for video/audio preview with playback capabilities."""

    # Signal emitted when playback position changes
    position_changed = pyqtSignal(float)  # Emits position in seconds
    # Signal emitted when duration is available
    duration_changed = pyqtSignal(float)  # Emits duration in seconds
    # Signal emitted when preview needs to be regenerated
    preview_needs_regeneration = pyqtSignal()

    def __init__(self, parent=None):
        """Initialize the video preview widget."""
        super().__init__(parent)
        self.current_file_path: Optional[str] = None
        self.is_video: bool = False
        self.duration: float = 0.0

        # Video resolution (width, height) - defaults to 1920x1080
        self.video_resolution: tuple[int, int] = (1920, 1080)

        # Media player for video playback
        self.media_player: Optional[QMediaPlayer] = None
        self.video_item: Optional[QGraphicsVideoItem] = None
        self.audio_output: Optional[QAudioOutput] = None

        # Audio waveform widget
        self.waveform_widget: Optional[pg.PlotWidget] = None
        self.waveform_data: Optional[np.ndarray] = None

        # Time indicator label
        self.time_label: Optional[QLabel] = None

        # Playback controls
        self.play_button: Optional[QPushButton] = None
        self.pause_button: Optional[QPushButton] = None
        self.stop_button: Optional[QPushButton] = None
        self.position_slider: Optional[QSlider] = None
        self._is_seeking = False  # Flag to prevent feedback loop during seek

        # Speed control buttons
        self.speed_decrease_button: Optional[QPushButton] = None
        self.speed_label: Optional[QLabel] = None
        self.speed_increase_button: Optional[QPushButton] = None

        # Timer for updating time indicator
        self.time_timer = QTimer()
        self.time_timer.timeout.connect(self._update_time_indicator)
        self.time_timer.setInterval(100)  # Update every 100ms

        # Waveform loader thread
        self._waveform_loader: Optional[WaveformLoaderThread] = None

        # Lyrics model for subtitle display (deprecated - subtitles now in video)
        self.blocks_model = None
        # Cached sorted blocks for faster lookup (deprecated)
        self._sorted_blocks: list = []

        # Graphics view for video/subtitle stacking
        self.graphics_view: Optional[VideoGraphicsView] = None

        # Subtitle visibility toggle (deprecated - subtitles now in video)
        self._subtitles_visible = True  # Default: show subtitles

        # Playback speed control
        self._playback_speed = 1.0  # Default speed: 1x (normal)
        self._available_speeds = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]

        # Track last active block to avoid redundant logging (deprecated)
        self._last_logged_block_id = None

        # Project directory for preview loading
        self._project_dir: Optional[Path] = None

        self._setup_ui()

    def _setup_ui(self):
        """Set up the UI."""
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(layout)

        # Placeholder label (shown when no file is loaded)
        self.placeholder_label = QLabel(
            "Video Preview\n\nCarga un archivo para comenzar"
        )
        self.placeholder_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.placeholder_label.setStyleSheet(
            "color: gray; font-size: 14px; padding: 20px;"
        )
        layout.addWidget(self.placeholder_label)

    def set_project_dir(self, project_dir: Optional[Path]):
        """Set the project directory for preview loading.

        Args:
            project_dir: Path to the project directory
        """
        new_project_dir = Path(project_dir) if project_dir else None

        # If the project directory is changing, clear the current video first
        if self._project_dir != new_project_dir:
            # Clear current video and file path
            if self.media_player:
                self.media_player.stop()
                self.media_player.setSource(QUrl())
            self.current_file_path = None

            # Clear widgets to remove old video display
            self._clear_widgets()

        self._project_dir = new_project_dir

        # Try to load preview if project directory is set
        if self._project_dir:
            self.load_preview_from_project()
        else:
            # No project directory, show black background
            self._show_black_background()

    def load_preview_from_project(self):
        """Load preview video from project directory if available."""
        if not self._project_dir:
            return

        preview_path = self._project_dir / "preview.mp4"
        if preview_path.exists():
            logger.info(f"Loading preview video from: {preview_path}")
            self.load_file(str(preview_path))
        else:
            logger.info("Preview video not found, showing black background")
            # Show black background instead of placeholder message
            self._show_black_background()
            # Emit signal to indicate preview needs regeneration
            self.preview_needs_regeneration.emit()

    def _show_black_background(self):
        """Show black background when no preview is available."""
        # Clear current file path
        self.current_file_path = None

        # Clear existing widgets
        self._clear_widgets()

        layout = self.layout()

        # Create graphics view with black background
        self.graphics_view = VideoGraphicsView()
        self.graphics_view.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.graphics_view.setStyleSheet("background-color: black;")
        layout.addWidget(self.graphics_view)

        # Create playback controls (disabled) for consistency
        self._create_playback_controls(layout)
        self._enable_playback_controls(False)

    def load_file(self, file_path: str):
        """Load a media file for preview.

        Note: This method is primarily used to load the generated preview video.
        Real-time subtitle rendering is disabled - subtitles must be in the video file.
        """
        if not file_path or not Path(file_path).exists():
            self._show_black_background()
            return

        self.current_file_path = file_path
        self._detect_media_type(file_path)

        if self.is_video:
            self._setup_video_preview(file_path)
        else:
            self._setup_audio_preview(file_path)

    def _detect_media_type(self, file_path: str):
        """Detect if the file is video or audio-only."""
        file_ext = Path(file_path).suffix.lower()

        # Video extensions
        video_extensions = {".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm"}
        # Audio extensions
        audio_extensions = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}

        if file_ext in video_extensions:
            # Check if it actually has video track using MoviePy
            if MOVIEPY_AVAILABLE and VideoFileClip:
                try:
                    clip = VideoFileClip(file_path)
                    has_video = clip.video is not None
                    self.duration = clip.duration
                    # Capture video resolution
                    if has_video and clip.size:
                        self.video_resolution = clip.size  # (width, height)
                    clip.close()
                    self.is_video = has_video
                    return
                except Exception:
                    # If MoviePy fails, assume it's video based on extension
                    self.is_video = True
                    # Keep default resolution (1920x1080)
            else:
                self.is_video = True
                # Keep default resolution (1920x1080)
        elif file_ext in audio_extensions:
            self.is_video = False
            # Get duration for audio files
            if MOVIEPY_AVAILABLE and VideoFileClip:
                try:
                    clip = VideoFileClip(file_path)
                    self.duration = clip.duration
                    clip.close()
                except Exception:
                    self.duration = 0.0
        else:
            # Unknown extension, try to detect with MoviePy
            if MOVIEPY_AVAILABLE and VideoFileClip:
                try:
                    clip = VideoFileClip(file_path)
                    has_video = clip.video is not None
                    self.duration = clip.duration
                    # Capture video resolution
                    if has_video and clip.size:
                        self.video_resolution = clip.size  # (width, height)
                    clip.close()
                    self.is_video = has_video
                except Exception:
                    self.is_video = False
                    self.duration = 0.0
                    # Keep default resolution for audio (1920x1080)
            else:
                self.is_video = False
                self.duration = 0.0
                # Keep default resolution for audio (1920x1080)

    def _setup_video_preview(self, file_path: str):
        """Set up video preview with QGraphicsVideoItem."""
        # Clear existing widgets
        self._clear_widgets()

        layout = self.layout()

        # Create graphics view
        self.graphics_view = VideoGraphicsView()
        self.graphics_view.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )

        # Set video resolution for subtitle scaling
        self.graphics_view.set_video_resolution(*self.video_resolution)

        # Create video item for graphics scene
        self.video_item = QGraphicsVideoItem()
        self.video_item.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)

        # Add video item to graphics view
        self.graphics_view.set_video_item(self.video_item)

        # Do NOT create subtitle item - subtitles are always embedded in the video
        # Real-time subtitle rendering is completely disabled

        # Create media player
        self.audio_output = QAudioOutput()
        self.media_player = QMediaPlayer()
        self.media_player.setAudioOutput(self.audio_output)
        self.media_player.setVideoOutput(self.video_item)

        # Connect signals
        self.media_player.positionChanged.connect(self._on_position_changed)
        self.media_player.durationChanged.connect(self._on_duration_changed)
        self.media_player.errorOccurred.connect(self._on_media_error)

        # Load media
        url = QUrl.fromLocalFile(file_path)
        self.media_player.setSource(url)

        # Add graphics view to main layout
        layout.addWidget(self.graphics_view)

        # Create playback controls
        self._create_playback_controls(layout)

        # Initialize playback speed
        self.set_playback_speed(self._playback_speed)

        # Emit duration if available
        if self.duration > 0:
            self.duration_changed.emit(self.duration)

    def _setup_audio_preview(self, file_path: str):
        """Set up audio preview with waveform.

        Note: Audio preview is only used when loading audio files directly.
        For preview generation, we always use video preview.
        """
        # Clear existing widgets
        self._clear_widgets()

        layout = self.layout()

        # Create graphics view
        self.graphics_view = VideoGraphicsView()
        self.graphics_view.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )

        # Set video resolution for subtitle scaling (uses default 1920x1080 for audio)
        self.graphics_view.set_video_resolution(*self.video_resolution)

        # Create waveform widget
        if PYQTGRAPH_AVAILABLE:
            self.waveform_widget = pg.PlotWidget()
            self.waveform_widget.setLabel("left", "Amplitud")
            self.waveform_widget.setLabel("bottom", "Tiempo (s)")
            self.waveform_widget.setBackground("white")
            self.waveform_widget.showGrid(x=True, y=True, alpha=0.3)

            # Load and display waveform
            self._load_waveform(file_path)

            # Add waveform to scene as proxy widget
            waveform_proxy = self.graphics_view.scene.addWidget(self.waveform_widget)
            waveform_proxy.setZValue(0)  # Behind subtitles
        else:
            # Fallback: show placeholder if PyQtGraph is not available
            placeholder = QLabel("Waveform no disponible\n(PyQtGraph no instalado)")
            placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
            placeholder.setStyleSheet("color: gray; padding: 20px;")
            placeholder_proxy = self.graphics_view.scene.addWidget(placeholder)
            placeholder_proxy.setZValue(0)

        # Do NOT create subtitle item - subtitles are always embedded in the video
        # Real-time subtitle rendering is completely disabled

        # Add graphics view to main layout
        layout.addWidget(self.graphics_view)

        # Create media player for audio playback (without video output)
        self.audio_output = QAudioOutput()
        self.media_player = QMediaPlayer()
        self.media_player.setAudioOutput(self.audio_output)

        # Connect signals
        self.media_player.positionChanged.connect(self._on_position_changed)
        self.media_player.durationChanged.connect(self._on_duration_changed)
        self.media_player.errorOccurred.connect(self._on_media_error)

        # Load media
        url = QUrl.fromLocalFile(file_path)
        self.media_player.setSource(url)

        # Create playback controls
        self._create_playback_controls(layout)

        # Initialize playback speed
        self.set_playback_speed(self._playback_speed)

        # Emit duration if available
        if self.duration > 0:
            self.duration_changed.emit(self.duration)

    def _load_waveform(self, file_path: str):
        """Load audio waveform data using librosa in background thread."""
        # Cancel any existing loader thread
        if self._waveform_loader and self._waveform_loader.isRunning():
            self._waveform_loader.quit()
            self._waveform_loader.wait()
            self._waveform_loader = None

        if not LIBROSA_AVAILABLE or not self.waveform_widget:
            return

        # Show loading message
        self.waveform_widget.clear()
        loading_text = pg.TextItem("Cargando waveform...", color=(100, 150, 200))
        self.waveform_widget.addItem(loading_text)

        # Load waveform in background thread
        self._waveform_loader = WaveformLoaderThread(file_path)
        self._waveform_loader.waveform_loaded.connect(self._on_waveform_loaded)
        self._waveform_loader.loading_failed.connect(self._on_waveform_failed)
        self._waveform_loader.start()

    def _on_waveform_loaded(self, waveform_data, duration: float, time_axis):
        """Handle waveform data loaded successfully."""
        if not self.waveform_widget:
            return

        # Store waveform data
        self.waveform_data = waveform_data

        # Plot waveform
        self.waveform_widget.clear()
        self.waveform_widget.plot(
            time_axis, waveform_data, pen=pg.mkPen(color="b", width=1)
        )

        # Update duration
        self.duration = duration
        self.duration_changed.emit(duration)

        # Clean up thread - disconnect signals first to prevent segfaults
        if self._waveform_loader:
            try:
                self._waveform_loader.waveform_loaded.disconnect()
                self._waveform_loader.loading_failed.disconnect()
            except (TypeError, RuntimeError):
                # Signals may already be disconnected, ignore errors
                pass
            self._waveform_loader.deleteLater()
            self._waveform_loader = None

    def _on_waveform_failed(self, error_message: str):
        """Handle waveform loading failure."""
        print(f"Error loading waveform: {error_message}")

        if self.waveform_widget:
            # Show error message
            self.waveform_widget.clear()
            error_text = pg.TextItem("Error al cargar waveform", color="r")
            self.waveform_widget.addItem(error_text)

        # Clean up thread - disconnect signals first to prevent segfaults
        if self._waveform_loader:
            try:
                self._waveform_loader.waveform_loaded.disconnect()
                self._waveform_loader.loading_failed.disconnect()
            except (TypeError, RuntimeError):
                # Signals may already be disconnected, ignore errors
                pass
            self._waveform_loader.deleteLater()
            self._waveform_loader = None

    def _create_playback_controls(self, parent_layout: QVBoxLayout):
        """Create playback control widgets."""
        # Don't create controls if they already exist
        if self.play_button is not None:
            return

        # Playback buttons
        buttons_layout = QHBoxLayout()
        buttons_layout.setContentsMargins(5, 5, 5, 5)

        # Single play/pause toggle button
        self.play_button = QPushButton("▶ " + self.tr("Play"))
        self.play_button.setCheckable(False)  # Not checkable, we'll change text/icon
        self.play_button.clicked.connect(self._on_play_pause_clicked)
        self.play_button.setEnabled(False)
        buttons_layout.addWidget(self.play_button)

        # Keep pause_button reference for backward compatibility, but don't create it
        self.pause_button = None

        self.stop_button = QPushButton("⏹ " + self.tr("Stop"))
        self.stop_button.clicked.connect(self.stop)
        self.stop_button.setEnabled(False)
        buttons_layout.addWidget(self.stop_button)

        # Playback speed control (replaces subtitle toggle button)
        self.speed_decrease_button = QPushButton("◀")
        self.speed_decrease_button.setToolTip(self.tr("Decrease playback speed"))
        self.speed_decrease_button.clicked.connect(self._decrease_speed)
        self.speed_decrease_button.setEnabled(False)
        buttons_layout.addWidget(self.speed_decrease_button)

        self.speed_label = QLabel("1.0x")
        self.speed_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.speed_label.setStyleSheet(
            "background-color: rgba(0, 0, 0, 0.3); "
            "color: white; padding: 5px; font-weight: bold; min-width: 50px;"
        )
        self.speed_label.setToolTip(self.tr("Current playback speed"))
        buttons_layout.addWidget(self.speed_label)

        self.speed_increase_button = QPushButton("▶")
        self.speed_increase_button.setToolTip(self.tr("Increase playback speed"))
        self.speed_increase_button.clicked.connect(self._increase_speed)
        self.speed_increase_button.setEnabled(False)
        buttons_layout.addWidget(self.speed_increase_button)

        # Create a container widget for the buttons layout
        buttons_widget = QWidget()
        buttons_widget.setLayout(buttons_layout)
        parent_layout.addWidget(buttons_widget)

        # Position slider (seek)
        self.position_slider = QSlider(Qt.Orientation.Horizontal)
        self.position_slider.setMinimum(0)
        self.position_slider.setMaximum(1000)  # Will be updated based on duration
        self.position_slider.setValue(0)
        self.position_slider.setEnabled(False)
        self.position_slider.sliderPressed.connect(self._on_slider_pressed)
        self.position_slider.sliderReleased.connect(self._on_slider_released)
        self.position_slider.valueChanged.connect(self._on_slider_value_changed)
        parent_layout.addWidget(self.position_slider)

        # Time label
        self.time_label = QLabel("00:00 / 00:00")
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.time_label.setStyleSheet(
            "background-color: rgba(0, 0, 0, 0.7); "
            "color: white; padding: 5px; font-weight: bold;"
        )
        parent_layout.addWidget(self.time_label)

        # Enable controls if we have a file
        if self.current_file_path:
            self._enable_playback_controls(True)

        self.time_timer.start()

    def _update_time_indicator(self):
        """Update time indicator during playback."""
        if not self.time_label or not self.media_player:
            return

        current_pos = self.media_player.position() / 1000.0  # Convert to seconds
        duration = (
            self.media_player.duration() / 1000.0
            if self.media_player.duration() > 0
            else self.duration
        )

        # Check if video has reached the end
        if duration > 0 and current_pos >= duration - 0.1:  # Small tolerance for timing
            # Video has ended, reset to play state
            if (
                self.media_player.playbackState()
                == QMediaPlayer.PlaybackState.PlayingState
            ):
                self.media_player.pause()
            self._set_play_button_state(True)  # Show play button
            # Reset position to beginning
            self.media_player.setPosition(0)

        current_str = self._format_time(current_pos)
        duration_str = self._format_time(duration)

        self.time_label.setText(f"{current_str} / {duration_str}")

        # Update slider position (if not seeking)
        if not self._is_seeking and self.position_slider and duration > 0:
            position_ratio = current_pos / duration
            slider_value = int(position_ratio * 1000)
            self.position_slider.setValue(slider_value)

        # Subtitles are now embedded in the preview video, no need to update display

    def _format_time(self, seconds: float) -> str:
        """Format time in seconds to MM:SS format."""
        if seconds < 0:
            seconds = 0
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{minutes:02d}:{secs:02d}"

    def _on_position_changed(self, position: int):
        """Handle media player position changes."""
        position_seconds = position / 1000.0
        self.position_changed.emit(position_seconds)

        # Subtitles are now embedded in the preview video, no need to update display

    def _on_slider_pressed(self):
        """Handle slider press (user starts seeking)."""
        self._is_seeking = True

    def _on_slider_released(self):
        """Handle slider release (user finishes seeking)."""
        if self._is_seeking and self.media_player:
            # Calculate position in seconds
            position_ratio = self.position_slider.value() / 1000.0
            position_seconds = position_ratio * self.duration
            # Seek to position
            self.set_position(position_seconds)
        self._is_seeking = False

    def _on_slider_value_changed(self, value: int):
        """Handle slider value change during drag."""
        if self._is_seeking and self.time_label:
            # Update time display while dragging
            position_ratio = value / 1000.0
            position_seconds = position_ratio * self.duration
            current_str = self._format_time(position_seconds)
            duration_str = self._format_time(self.duration)
            self.time_label.setText(f"{current_str} / {duration_str}")
            # Subtitles are now embedded in the preview video, no need to update display

    def _on_duration_changed(self, duration: int):
        """Handle media player duration changes."""
        duration_seconds = duration / 1000.0
        if duration_seconds > 0:
            self.duration = duration_seconds
            self.duration_changed.emit(duration_seconds)
            # Enable controls if we have a valid file
            if self.current_file_path:
                self._enable_playback_controls(True)

    def _on_media_error(self, error, error_string):
        """Handle media player errors."""
        print(f"Media player error: {error_string}")
        self._show_placeholder(self.tr("Error loading file:") + "\n" + error_string)

    def _clear_widgets(self):
        """Clear all preview widgets."""
        # Cancel any running waveform loader - disconnect signals first
        if self._waveform_loader:
            try:
                self._waveform_loader.waveform_loaded.disconnect()
                self._waveform_loader.loading_failed.disconnect()
            except (TypeError, RuntimeError):
                # Signals may already be disconnected, ignore errors
                pass

            if self._waveform_loader.isRunning():
                self._waveform_loader.quit()
                if not self._waveform_loader.wait(1000):  # Wait up to 1 second
                    # Thread didn't finish in time, terminate it
                    self._waveform_loader.terminate()
                    self._waveform_loader.wait(500)  # Wait a bit more after termination

            self._waveform_loader.deleteLater()
            self._waveform_loader = None

        layout = self.layout()

        # Remove video item
        if self.video_item:
            self.video_item = None

        # Remove waveform widget
        if self.waveform_widget:
            self.waveform_widget.setParent(None)
            self.waveform_widget = None

        # Remove graphics view
        if self.graphics_view:
            layout.removeWidget(self.graphics_view)
            self.graphics_view.setParent(None)
            self.graphics_view = None

        # Remove playback controls
        # Find and remove the buttons layout container
        if self.play_button:
            # Get the parent widget (the container with the buttons layout)
            buttons_parent = self.play_button.parent()
            if buttons_parent and buttons_parent != self:
                # Remove the widget from layout
                layout.removeWidget(buttons_parent)
                buttons_parent.setParent(None)
                buttons_parent.deleteLater()

        # Remove position slider
        if self.position_slider:
            layout.removeWidget(self.position_slider)
            self.position_slider.setParent(None)
            self.position_slider.deleteLater()

        # Remove time label
        if self.time_label:
            layout.removeWidget(self.time_label)
            self.time_label.setParent(None)
            self.time_label.deleteLater()

        # Clear all references BEFORE creating new controls
        self.play_button = None
        self.pause_button = None
        self.stop_button = None
        self.position_slider = None
        self.time_label = None
        self.speed_decrease_button = None
        self.speed_label = None
        self.speed_increase_button = None

        # Remove placeholder
        if self.placeholder_label:
            layout.removeWidget(self.placeholder_label)
            self.placeholder_label.setParent(None)
            self.placeholder_label = None

        # Stop and cleanup media player - disconnect signals first to prevent segfaults
        if self.media_player:
            try:
                # Disconnect all signals before cleanup
                self.media_player.positionChanged.disconnect()
                self.media_player.durationChanged.disconnect()
                self.media_player.errorOccurred.disconnect()
            except (TypeError, RuntimeError):
                # Signals may already be disconnected, ignore errors
                pass

            # Stop playback and clear source
            try:
                self.media_player.stop()
                self.media_player.setSource(QUrl())
            except (RuntimeError, AttributeError):
                # Media player may already be destroyed, ignore errors
                pass

            self.media_player = None

        if self.audio_output:
            self.audio_output = None

        # Stop timer (no desconectamos la señal para que siga funcionando
        # cuando se creen de nuevo los controles de reproducción)
        if self.time_timer:
            self.time_timer.stop()

        # Clear waveform data
        self.waveform_data = None

    def _show_placeholder(self, message: str = None):
        """Show placeholder message."""
        self._clear_widgets()
        layout = self.layout()
        if message is None:
            message = self.tr("Video Preview")

        self.placeholder_label = QLabel(message)
        self.placeholder_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.placeholder_label.setStyleSheet(
            "color: gray; font-size: 14px; padding: 20px;"
        )
        layout.addWidget(self.placeholder_label)

    def set_project_state(self, has_project: bool):
        """Update widget state based on project status."""
        if not has_project:
            # Stop and clear media player
            if self.media_player:
                self.media_player.stop()
                self.media_player.setSource(QUrl())
            self.current_file_path = None
            self._show_black_background()
            self._enable_playback_controls(False)

    def _on_play_pause_clicked(self):
        """Handle play/pause button click (toggle)."""
        if not self.media_player:
            return

        # If video is at the end, restart from beginning
        duration = (
            self.media_player.duration() / 1000.0
            if self.media_player.duration() > 0
            else self.duration
        )
        current_pos = self.media_player.position() / 1000.0

        if duration > 0 and current_pos >= duration - 0.1:
            # Video has ended, restart from beginning
            self.media_player.setPosition(0)
            self.media_player.play()
            self._set_play_button_state(False)  # Show pause
        elif (
            self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        ):
            # Currently playing, pause it
            self.media_player.pause()
            self._set_play_button_state(True)  # Show play
        else:
            # Currently paused/stopped, play it
            self.media_player.play()
            self._set_play_button_state(False)  # Show pause

    def _set_play_button_state(self, show_play: bool):
        """Update play button to show play or pause state.

        Args:
            show_play: If True, show play button. If False, show pause button.
        """
        if not self.play_button:
            return

        if show_play:
            self.play_button.setText("▶ " + self.tr("Play"))
        else:
            self.play_button.setText("⏸ " + self.tr("Pause"))

    def changeEvent(self, event: QEvent):
        """Handle language change events."""
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self):
        """Retranslate UI elements when language changes."""
        if self.play_button:
            is_playing = (
                self.media_player
                and self.media_player.playbackState()
                == QMediaPlayer.PlaybackState.PlayingState
            )
            self._set_play_button_state(not is_playing)
        if self.stop_button:
            self.stop_button.setText("⏹ " + self.tr("Stop"))
        if self.speed_decrease_button:
            self.speed_decrease_button.setToolTip(self.tr("Decrease playback speed"))
        if self.speed_increase_button:
            self.speed_increase_button.setToolTip(self.tr("Increase playback speed"))
        if self.speed_label:
            self.speed_label.setToolTip(self.tr("Current playback speed"))

    def play(self):
        """Start playback."""
        if self.media_player:
            self.media_player.play()
            self._set_play_button_state(False)  # Show pause

    def pause(self):
        """Pause playback."""
        if self.media_player:
            self.media_player.pause()
            self._set_play_button_state(True)  # Show play

    def stop(self):
        """Stop playback."""
        if self.media_player:
            self.media_player.stop()
            self._set_play_button_state(True)  # Show play
            # Reset position
            if self.position_slider:
                self.position_slider.setValue(0)
            if self.time_label:
                self.time_label.setText("00:00 / " + self._format_time(self.duration))
            # Hide subtitles when stopped
            if self.graphics_view:
                self.graphics_view.update_subtitle("")

    def _enable_playback_controls(self, enabled: bool):
        """Enable or disable playback controls."""
        if self.play_button:
            self.play_button.setEnabled(enabled and self.current_file_path is not None)
        if self.stop_button:
            self.stop_button.setEnabled(enabled and self.current_file_path is not None)
        if self.position_slider:
            self.position_slider.setEnabled(
                enabled and self.current_file_path is not None
            )
        if self.speed_decrease_button:
            self.speed_decrease_button.setEnabled(
                enabled and self.current_file_path is not None
            )
        if self.speed_increase_button:
            self.speed_increase_button.setEnabled(
                enabled and self.current_file_path is not None
            )

    def set_position(self, position: float):
        """Set playback position in seconds."""
        if self.media_player:
            self.media_player.setPosition(int(position * 1000))
            # Subtitles are now embedded in the preview video, no need to update display

    def get_current_file_path(self) -> Optional[str]:
        """Get the path of the currently loaded file."""
        return self.current_file_path

    def set_playback_speed(self, speed: float):
        """
        Set playback speed.

        Args:
            speed: Playback speed multiplier (e.g., 0.5 for half speed, 2.0 for double speed)
        """
        self._playback_speed = speed
        if self.media_player:
            self.media_player.setPlaybackRate(speed)
        if self.speed_label:
            # Format speed: show 1 decimal for values like 1.0, 1.5, 2.0, or 2 decimals for others
            if speed == int(speed):
                self.speed_label.setText(f"{int(speed)}x")
            elif speed * 10 == int(speed * 10):
                self.speed_label.setText(f"{speed:.1f}x")
            else:
                self.speed_label.setText(f"{speed:.2f}x")
        # Update button states
        self._update_speed_buttons_state()

    def _increase_speed(self):
        """Increase playback speed."""
        current_idx = (
            self._available_speeds.index(self._playback_speed)
            if self._playback_speed in self._available_speeds
            else 2
        )
        if current_idx < len(self._available_speeds) - 1:
            new_speed = self._available_speeds[current_idx + 1]
            self.set_playback_speed(new_speed)

    def _decrease_speed(self):
        """Decrease playback speed."""
        current_idx = (
            self._available_speeds.index(self._playback_speed)
            if self._playback_speed in self._available_speeds
            else 2
        )
        if current_idx > 0:
            new_speed = self._available_speeds[current_idx - 1]
            self.set_playback_speed(new_speed)

    def _update_speed_buttons_state(self):
        """Update the enabled state of speed control buttons."""
        if not self.speed_decrease_button or not self.speed_increase_button:
            return

        current_idx = (
            self._available_speeds.index(self._playback_speed)
            if self._playback_speed in self._available_speeds
            else 2
        )

        # Disable decrease button if at minimum speed
        self.speed_decrease_button.setEnabled(current_idx > 0)
        # Disable increase button if at maximum speed
        self.speed_increase_button.setEnabled(
            current_idx < len(self._available_speeds) - 1
        )

    def update_blocks(self, blocks_model: LyricsModel):
        """Update the lyrics model for subtitle display.

        DEPRECATED: This method is no longer used. Subtitles are now embedded
        in the preview video file. This method is kept for backward compatibility
        but does nothing.
        """
        # Subtitles are now embedded in the preview video, no need to update blocks
        pass

    def _update_subtitle_display(self, current_time: float):
        """
        Update subtitle display based on current playback time.

        DEPRECATED: This method is completely disabled. Subtitles are now embedded
        in the preview video file. This method does nothing and is kept only for
        backward compatibility.
        """
        # Subtitles are now embedded in the preview video, no real-time rendering
        pass

    def closeEvent(self, event):
        """Handle widget close event - ensure proper cleanup to prevent segfaults."""
        # Clean up all resources before closing
        self._clear_widgets()

        # Process any pending events to ensure cleanup completes
        from PyQt6.QtWidgets import QApplication

        QApplication.processEvents()

        # Accept the close event
        event.accept()
