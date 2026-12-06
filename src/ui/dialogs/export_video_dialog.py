"""Export video dialog for EasyKaraoke application."""

import logging
import re
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QT_TRANSLATE_NOOP, QCoreApplication, QEvent, QTimer
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.background_effects import BackgroundEffects
from src.core.subtitle_generator import (
    LYRICS_DISPLAY_ALT,
    LYRICS_DISPLAY_BOTH,
    LYRICS_DISPLAY_FURIGANA,
    LYRICS_DISPLAY_PRIMARY,
)
from src.core.video_generator import VideoGenerationError, VideoGenerator
from src.services.subtitles import subtitle_settings_from_project

# Export lyrics choices that also fix the row order.
_BOTH_ALT_TOP = "both_alt_top"
_BOTH_PRIMARY_TOP = "both_primary_top"
from src.ui.components.progress_manager import ProgressManager
from src.ui.job_status_messages import (
    translate_encode_status,
    translate_export_finished,
)
from src.utils.config import get_export_defaults, save_export_defaults
from src.utils.theme import get_color
from src.workers import VideoExportWorker
from src.workers.video_export_worker import (
    EXPORT_MODE_ASS,
    EXPORT_MODE_VIDEO,
    EXPORT_MODE_VIDEO_ASS,
    sidecar_ass_path,
)

logger = logging.getLogger(__name__)

# Characters Windows (and most file systems) refuse in a file name.
_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_file_stem(text: str, fallback: str = "karaoke") -> str:
    """``text`` made usable as a file name (no extension)."""
    cleaned = _INVALID_FILENAME_CHARS.sub("", text or "").strip().rstrip(". ")
    return cleaned or fallback


def unique_file_stem(folder: Path, stem: str, ext: str) -> str:
    """``stem``, or ``stem (2)``, ``stem (3)``... so no existing file is reused."""
    candidate, number = stem, 2
    while (folder / f"{candidate}{ext}").exists():
        candidate = f"{stem} ({number})"
        number += 1
    return candidate


def _translate_option(key: str) -> str:
    """Display text for an option key marked with QT_TRANSLATE_NOOP below."""
    return QCoreApplication.translate("ExportVideoDialog", key)

# Audio track used for video / audio exports
AUDIO_SOURCE_ORIGINAL = "original"  # the media's own audio (with vocals)
AUDIO_SOURCE_MUSIC = "music"  # the project's music-only stem (karaoke)


class ExportVideoDialog(QDialog):
    """Dialog for exporting the karaoke video, the ASS subtitles, or both apart."""

    # Option keys are English source strings (marked for translation); the
    # combos show ``self.tr(key)`` and keep the key as item data, so the logic
    # never depends on the displayed (translated) text.

    # Export product modes
    EXPORT_MODE_LABELS = {
        EXPORT_MODE_VIDEO: QT_TRANSLATE_NOOP("ExportVideoDialog", "Karaoke video (MP4)"),
        EXPORT_MODE_ASS: QT_TRANSLATE_NOOP("ExportVideoDialog", "ASS subtitles"),
        EXPORT_MODE_VIDEO_ASS: QT_TRANSLATE_NOOP(
            "ExportVideoDialog", "Video + separate subtitles (MP4 + ASS)"
        ),
    }

    PROFILE_CUSTOM = QT_TRANSLATE_NOOP("ExportVideoDialog", "Custom")
    ORIGINAL = QT_TRANSLATE_NOOP("ExportVideoDialog", "Original")

    # Named quality profiles (apply size/fps/bitrate/preset together)
    QUALITY_PROFILES = {
        PROFILE_CUSTOM: None,
        QT_TRANSLATE_NOOP("ExportVideoDialog", "Draft (fast)"): {
            "size": "480p (854x480)",
            "fps": "24 fps (Cinema)",
            "bitrate": "Low (3000k) - Smaller file",
            "preset": "Very fast (ultrafast) - Lower quality",
        },
        QT_TRANSLATE_NOOP("ExportVideoDialog", "Web"): {
            "size": "720p (1280x720)",
            "fps": "30 fps (NTSC/Web)",
            "bitrate": "Medium (5000k) - Recommended",
            "preset": "Fast (veryfast) - Medium quality",
        },
        QT_TRANSLATE_NOOP("ExportVideoDialog", "High quality"): {
            "size": "1080p (1920x1080)",
            "fps": "30 fps (NTSC/Web)",
            "bitrate": "High (8000k) - Best quality",
            "preset": "Medium (medium) - Recommended balance",
        },
    }

    # Preset video sizes
    VIDEO_SIZE_PRESETS = {
        "1080p (1920x1080)": (1920, 1080),
        "720p (1280x720)": (1280, 720),
        "480p (854x480)": (854, 480),
        ORIGINAL: None,  # Use original video size
    }

    # FPS presets (common values)
    FPS_PRESETS = {
        ORIGINAL: None,  # Use original video FPS
        QT_TRANSLATE_NOOP("ExportVideoDialog", "24 fps (Cinema)"): 24,
        "25 fps (PAL)": 25,
        "30 fps (NTSC/Web)": 30,
        "50 fps (PAL HD)": 50,
        "60 fps (HD/Web)": 60,
    }

    # Video bitrate presets (in kbps)
    BITRATE_PRESETS = {
        ORIGINAL: None,  # Use original video bitrate or estimate
        QT_TRANSLATE_NOOP("ExportVideoDialog", "High (8000k) - Best quality"): "8000k",
        QT_TRANSLATE_NOOP("ExportVideoDialog", "Medium (5000k) - Recommended"): "5000k",
        QT_TRANSLATE_NOOP("ExportVideoDialog", "Low (3000k) - Smaller file"): "3000k",
        QT_TRANSLATE_NOOP("ExportVideoDialog", "Very low (2000k) - Small file"): "2000k",
    }

    # Encoding preset (speed vs quality)
    ENCODING_PRESETS = {
        QT_TRANSLATE_NOOP("ExportVideoDialog", "Very fast (ultrafast) - Lower quality"): "ultrafast",
        QT_TRANSLATE_NOOP("ExportVideoDialog", "Fast (veryfast) - Medium quality"): "veryfast",
        QT_TRANSLATE_NOOP("ExportVideoDialog", "Medium (medium) - Recommended balance"): "medium",
        QT_TRANSLATE_NOOP("ExportVideoDialog", "Slow (slow) - Higher quality"): "slow",
        QT_TRANSLATE_NOOP("ExportVideoDialog", "Very slow (veryslow) - Maximum quality"): "veryslow",
    }

    # Background video effects (the lyrics are never affected)
    OFF = QT_TRANSLATE_NOOP("ExportVideoDialog", "Off")
    BG_DIM_PRESETS = {
        OFF: 0.0,
        QT_TRANSLATE_NOOP("ExportVideoDialog", "Light (20%)"): 0.2,
        QT_TRANSLATE_NOOP("ExportVideoDialog", "Medium (40%)"): 0.4,
        QT_TRANSLATE_NOOP("ExportVideoDialog", "Strong (60%)"): 0.6,
    }
    # Gaussian sigma at 1080p (scaled with the output height)
    BG_BLUR_PRESETS = {
        OFF: 0.0,
        QT_TRANSLATE_NOOP("ExportVideoDialog", "Light"): 6.0,
        QT_TRANSLATE_NOOP("ExportVideoDialog", "Strong"): 14.0,
    }
    BG_FLIP_PRESETS = {
        OFF: False,
        QT_TRANSLATE_NOOP("ExportVideoDialog", "Horizontal mirror"): True,
    }
    BG_COLOR_PRESETS = {
        ORIGINAL: False,
        QT_TRANSLATE_NOOP("ExportVideoDialog", "Black and white"): True,
    }
    BG_ZOOM_PRESETS = {
        OFF: 1.0,
        "110%": 1.1,
        "120%": 1.2,
    }

    def __init__(
        self,
        parent=None,
        lyrics_model=None,
        project_manager=None,
        media_file_path: Optional[str] = None,
        music_file_path: Optional[str] = None,
    ):
        """Initialize export video dialog.

        Args:
            parent: Parent widget
            lyrics_model: LyricsModel instance with blocks and styles
            project_manager: ProjectManager instance
            media_file_path: Path to media file (audio/video)
            music_file_path: Optional music-only stem (instrumental karaoke)
        """
        super().__init__(parent)
        self.lyrics_model = lyrics_model
        self.project_manager = project_manager
        self.media_file_path = media_file_path
        self.music_file_path = (
            music_file_path if music_file_path and Path(music_file_path).is_file() else None
        )
        self.worker: Optional[VideoExportWorker] = None
        self.progress_manager: Optional[ProgressManager] = None
        # Set once the user confirms Cancel; the worker then finishes on its own.
        self._cancel_requested = False

        self.setWindowTitle(self.tr("Export Karaoke Video"))
        self.setModal(True)
        self.resize(550, 400)

        self._setup_ui()

    def _setup_ui(self):
        """Set up the dialog UI."""
        layout = QVBoxLayout()
        self.setLayout(layout)

        # Info section
        info_label = QLabel(
            "<b>"
            + self.tr("Export Karaoke Video")
            + "</b><br>"
            + self.tr(
                "Export a karaoke video, ASS subtitles, or audio from the loaded media."
            )
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet(
            f"padding: 10px; background-color: {get_color('background_secondary')}; "
            f"border-radius: 4px; color: {get_color('text_primary')};"
        )
        layout.addWidget(info_label)

        # Project info section
        if self.lyrics_model:
            positioned_count = len(self.lyrics_model.get_positioned_blocks())
            total_count = self.lyrics_model.count()

            info_text = (
                f"<b>{self.tr('Total blocks:')}</b> {total_count}<br>"
                f"<b>{self.tr('Synced blocks:')}</b> {positioned_count}"
            )

            if positioned_count == 0:
                error_color = get_color("alert_error")
                info_text += (
                    f"<br><br><span style='color: {error_color}; font-weight: bold;'>"
                    "⚠ " + self.tr("NO SYNCED BLOCKS") + "</span><br>"
                    f"<span style='color: {error_color};'>"
                    + self.tr(
                        "Video will be generated without subtitles. Use Manual Sync to sync lyrics."
                    )
                    + "</span>"
                )
            else:
                success_color = get_color("alert_success")
                info_text += (
                    f"<br><br><span style='color: {success_color}; font-weight: bold;'>"
                    "✓ "
                    + self.tr("%1 blocks ready to export").replace(
                        "%1", str(positioned_count)
                    )
                    + "</span>"
                )

                # Show first few blocks
                blocks = self.lyrics_model.get_positioned_blocks()
                info_text += (
                    "<br><br><small><b>" + self.tr("First blocks:") + "</b></small>"
                )
                for block in blocks[:3]:
                    info_text += (
                        f"<br><small>[{block.start_time:.1f}s] "
                        f"{block.text[:40]}...</small>"
                    )
                if len(blocks) > 3:
                    info_text += (
                        "<br><small>... "
                        + self.tr("and %1 more").replace("%1", str(len(blocks) - 3))
                        + "</small>"
                    )

            project_info = QLabel(info_text)
            project_info.setWordWrap(True)
            project_info.setStyleSheet(
                f"padding: 8px; margin-top: 5px; "
                f"background-color: {get_color('background_secondary')}; "
                f"border-radius: 4px; color: {get_color('text_primary')};"
            )
            layout.addWidget(project_info)

        # Form for export settings
        form_layout = QFormLayout()

        # Export mode (video / ASS / audio)
        self.mode_combo = QComboBox()
        for mode_key, label in self.EXPORT_MODE_LABELS.items():
            self.mode_combo.addItem(_translate_option(label), mode_key)
        self.mode_combo.setCurrentIndex(0)
        self.mode_combo.currentIndexChanged.connect(self._on_export_mode_changed)
        form_layout.addRow(self.tr("Export type:"), self.mode_combo)

        # Audio track (video / audio modes)
        self.audio_combo = QComboBox()
        self.audio_combo.addItem(self.tr("Original (with vocals)"), AUDIO_SOURCE_ORIGINAL)
        self.audio_combo.addItem(self.tr("Music only (karaoke)"), AUDIO_SOURCE_MUSIC)
        if self.music_file_path:
            self.audio_combo.setCurrentIndex(1)
        else:
            self.audio_combo.model().item(1).setEnabled(False)
            self.audio_combo.setToolTip(
                self.tr("Load a music-only track in Media Files to use it here.")
            )
        form_layout.addRow(self.tr("Audio:"), self.audio_combo)

        # Bilingual lyrics: which version goes into this export (defaults to
        # the project's subtitle setting used by the preview).
        project_settings = subtitle_settings_from_project(
            self.project_manager.get_project_data()
            if self.project_manager and self.project_manager.is_project_open
            else None
        )
        self.lyrics_display_combo = QComboBox()
        self.lyrics_display_combo.addItem(self.tr("Romaji"), LYRICS_DISPLAY_PRIMARY)
        self.lyrics_display_combo.addItem(self.tr("Japanese"), LYRICS_DISPLAY_ALT)
        self.lyrics_display_combo.addItem(
            self.tr("Both (Japanese on top)"), _BOTH_ALT_TOP
        )
        self.lyrics_display_combo.addItem(
            self.tr("Both (romaji on top)"), _BOTH_PRIMARY_TOP
        )
        self.lyrics_display_combo.addItem(
            self.tr("Japanese with furigana"), LYRICS_DISPLAY_FURIGANA
        )
        current = project_settings["lyrics_display"]
        if current == LYRICS_DISPLAY_BOTH:
            current = _BOTH_ALT_TOP if project_settings["alt_on_top"] else _BOTH_PRIMARY_TOP
        self.lyrics_display_combo.setCurrentIndex(
            max(0, self.lyrics_display_combo.findData(current))
        )
        has_japanese = bool(self.lyrics_model and self.lyrics_model.has_alt_text())
        self.lyrics_display_combo.setEnabled(has_japanese)
        if not has_japanese:
            self.lyrics_display_combo.setToolTip(
                self.tr("Only for lyrics written as Japanese/romaji line pairs.")
            )
        self.lyrics_display_combo.currentIndexChanged.connect(self._refresh_auto_name)
        form_layout.addRow(self.tr("Lyrics:"), self.lyrics_display_combo)

        # Quality profile (video mode only)
        self.profile_combo = QComboBox()
        self._fill_combo(self.profile_combo, self.QUALITY_PROFILES)
        self._select_key(self.profile_combo, self.PROFILE_CUSTOM)
        self.profile_combo.currentIndexChanged.connect(self._on_quality_profile_changed)
        form_layout.addRow(self.tr("Quality profile:"), self.profile_combo)

        # Video size selection
        self.size_combo = QComboBox()
        self._fill_combo(self.size_combo, self.VIDEO_SIZE_PRESETS)
        self._select_key(self.size_combo, "1080p (1920x1080)")
        self.size_combo.currentIndexChanged.connect(self._mark_profile_custom)
        form_layout.addRow(self.tr("Resolution:"), self.size_combo)

        # Prefer "Original" fps/bitrate when the media has a video track
        has_video = False
        if self.media_file_path:
            try:
                from src.core.media import media_has_video_track

                has_video = bool(media_has_video_track(self.media_file_path))
            except Exception:  # noqa: BLE001 - media probe: assume no video track
                has_video = False

        # FPS selection (ComboBox instead of SpinBox)
        self.fps_combo = QComboBox()
        self._fill_combo(self.fps_combo, self.FPS_PRESETS)
        default_fps = self.ORIGINAL if has_video else "30 fps (NTSC/Web)"
        self._select_key(self.fps_combo, default_fps)
        self.fps_combo.currentIndexChanged.connect(self._mark_profile_custom)
        form_layout.addRow(self.tr("Frames per second:"), self.fps_combo)

        # Video bitrate selection
        self.bitrate_combo = QComboBox()
        self._fill_combo(self.bitrate_combo, self.BITRATE_PRESETS)
        default_bitrate = (
            self.ORIGINAL if has_video else "Medium (5000k) - Recommended"
        )
        self._select_key(self.bitrate_combo, default_bitrate)
        self.bitrate_combo.currentIndexChanged.connect(self._mark_profile_custom)
        form_layout.addRow(self.tr("Video quality:"), self.bitrate_combo)

        # Encoding preset selection
        self.preset_combo = QComboBox()
        self._fill_combo(self.preset_combo, self.ENCODING_PRESETS)
        self._select_key(self.preset_combo, "Medium (medium) - Recommended balance")
        self.preset_combo.currentIndexChanged.connect(self._mark_profile_custom)
        form_layout.addRow(self.tr("Encoding preset:"), self.preset_combo)

        # Output: folder and file name apart. The name follows the project
        # (and the lyrics version) until the user types their own.
        folder_layout = QHBoxLayout()
        self.output_dir_edit = QLineEdit()
        folder_layout.addWidget(self.output_dir_edit)
        self.browse_button = QPushButton(self.tr("Browse..."))
        self.browse_button.clicked.connect(self._browse_output_dir)
        folder_layout.addWidget(self.browse_button)
        form_layout.addRow(self.tr("Folder:"), folder_layout)

        name_layout = QHBoxLayout()
        self.output_name_edit = QLineEdit()
        self.output_name_edit.textEdited.connect(self._on_name_edited)
        name_layout.addWidget(self.output_name_edit)
        self.output_ext_label = QLabel()
        self.output_ext_label.setProperty("muted", True)
        name_layout.addWidget(self.output_ext_label)
        form_layout.addRow(self.tr("File name:"), name_layout)
        self._name_is_auto = True

        layout.addLayout(form_layout)

        # Background video effects (video modes with a video source only)
        self._has_video = has_video
        self.background_group = QGroupBox(self.tr("Background"))
        background_form = QFormLayout()
        self.background_group.setLayout(background_form)
        self.bg_dim_combo = QComboBox()
        self._fill_combo(self.bg_dim_combo, self.BG_DIM_PRESETS)
        background_form.addRow(self.tr("Darken:"), self.bg_dim_combo)
        self.bg_blur_combo = QComboBox()
        self._fill_combo(self.bg_blur_combo, self.BG_BLUR_PRESETS)
        background_form.addRow(self.tr("Blur:"), self.bg_blur_combo)
        self.bg_flip_combo = QComboBox()
        self._fill_combo(self.bg_flip_combo, self.BG_FLIP_PRESETS)
        background_form.addRow(self.tr("Flip:"), self.bg_flip_combo)
        self.bg_color_combo = QComboBox()
        self._fill_combo(self.bg_color_combo, self.BG_COLOR_PRESETS)
        background_form.addRow(self.tr("Color:"), self.bg_color_combo)
        self.bg_zoom_combo = QComboBox()
        self._fill_combo(self.bg_zoom_combo, self.BG_ZOOM_PRESETS)
        background_form.addRow(self.tr("Zoom:"), self.bg_zoom_combo)
        layout.addWidget(self.background_group)
        self._retranslate_background_hint()

        # Track video-setting widgets for enable/disable by mode
        self._video_setting_widgets = [
            self.profile_combo,
            self.size_combo,
            self.fps_combo,
            self.bitrate_combo,
            self.preset_combo,
        ]

        # Progress section (initially hidden)
        self.progress_widget = QWidget()
        progress_layout = QVBoxLayout()
        self.progress_widget.setLayout(progress_layout)

        self.progress_label = QLabel(self.tr("Preparing export..."))
        progress_layout.addWidget(self.progress_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        # Add CSS for pulse effect when progress stalls
        # Note: Qt doesn't support CSS animations, so we'll use a timer-based approach
        self._pulse_alpha = 255
        self._pulse_timer = None
        self.progress_bar.setStyleSheet(
            """
            QProgressBar {
                border: 2px solid grey;
                border-radius: 5px;
                text-align: center;
                background-color: %s;
            }
            QProgressBar::chunk {
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #4CAF50, stop:0.5 #45a049, stop:1 #4CAF50);
                border-radius: 3px;
            }
        """
            % get_color("background_secondary")
        )
        progress_layout.addWidget(self.progress_bar)

        self.progress_widget.setVisible(False)
        layout.addWidget(self.progress_widget)

        # Buttons
        self.button_box = QDialogButtonBox()
        self.export_button = self.button_box.addButton(
            self.tr("Export"), QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.cancel_button = self.button_box.addButton(
            QDialogButtonBox.StandardButton.Cancel
        )
        self.cancel_button.setText(self.tr("Cancel"))

        self.export_button.clicked.connect(self._start_export)
        self.cancel_button.clicked.connect(self._on_cancel_clicked)

        layout.addWidget(self.button_box)

        # Options from the last export (any project), then the output path,
        # whose extension depends on the export type.
        self._apply_saved_defaults(has_video)
        self._set_default_output_path()
        self._apply_mode_ui_state()
        self._retranslate_output_hints()

    def _option_combos(self) -> dict[str, QComboBox]:
        """Remembered options (config key → combo holding the option key as data)."""
        return {
            "mode": self.mode_combo,
            "audio": self.audio_combo,
            "profile": self.profile_combo,
            "size": self.size_combo,
            "fps": self.fps_combo,
            "bitrate": self.bitrate_combo,
            "preset": self.preset_combo,
            "bg_dim": self.bg_dim_combo,
            "bg_blur": self.bg_blur_combo,
            "bg_flip": self.bg_flip_combo,
            "bg_color": self.bg_color_combo,
            "bg_zoom": self.bg_zoom_combo,
        }

    def _apply_saved_defaults(self, has_video: bool) -> None:
        """Preselect the options of the last export, where they still apply."""
        saved = get_export_defaults()
        if not saved:
            return
        combos = self._option_combos()
        self._applying_profile = True  # restoring knobs must not reset the profile
        try:
            for key, value in saved.items():
                combo = combos[key]
                if key == "audio" and value == AUDIO_SOURCE_MUSIC and not self.music_file_path:
                    continue  # this project has no music-only track
                if key in ("fps", "bitrate") and value == self.ORIGINAL and not has_video:
                    continue  # audio-only media has no original fps / bitrate
                combo.blockSignals(True)
                self._select_key(combo, value)
                combo.blockSignals(False)
        finally:
            self._applying_profile = False

    def _save_current_defaults(self) -> None:
        options = {key: combo.currentData() for key, combo in self._option_combos().items()}
        try:
            save_export_defaults(options)
        except OSError:
            logger.warning("Could not save export defaults", exc_info=True)

    def current_background_effects(self) -> Optional[BackgroundEffects]:
        """Effects for the background video, or None when none apply."""
        if not self.background_group.isEnabled():
            return None
        effects = BackgroundEffects(
            dim=self.BG_DIM_PRESETS.get(self.bg_dim_combo.currentData(), 0.0),
            blur=self.BG_BLUR_PRESETS.get(self.bg_blur_combo.currentData(), 0.0),
            flip=self.BG_FLIP_PRESETS.get(self.bg_flip_combo.currentData(), False),
            grayscale=self.BG_COLOR_PRESETS.get(self.bg_color_combo.currentData(), False),
            zoom=self.BG_ZOOM_PRESETS.get(self.bg_zoom_combo.currentData(), 1.0),
        )
        return effects if effects.is_active else None

    def _retranslate_background_hint(self) -> None:
        self.background_group.setTitle(self.tr("Background"))
        if not self._has_video:
            hint = self.tr("Only for video files: audio files get a black background.")
        else:
            hint = self.tr(
                "Applied to the background video only; the lyrics stay sharp. "
                "Not shown in the live preview."
            )
        self.background_group.setToolTip(hint)

    def current_audio_file(self) -> Optional[str]:
        """Audio replacing the media's own track, or None for the original."""
        if self.audio_combo.currentData() == AUDIO_SOURCE_MUSIC:
            return self.music_file_path
        return None

    def current_export_mode(self) -> str:
        """Return selected export mode key (``video`` / ``ass`` / ``video_ass``)."""
        data = self.mode_combo.currentData()
        return data if isinstance(data, str) else EXPORT_MODE_VIDEO

    def _extension_for_mode(self, mode: Optional[str] = None) -> str:
        mode = mode or self.current_export_mode()
        if mode == EXPORT_MODE_ASS:
            return ".ass"
        return ".mp4"

    def _on_export_mode_changed(self, _index: int = 0):
        """Update path extension and which settings are enabled."""
        self._apply_mode_ui_state()
        self._retarget_output_extension()

    def _apply_mode_ui_state(self):
        """Enable video knobs only when a video is exported."""
        is_video = self.current_export_mode() != EXPORT_MODE_ASS
        for widget in getattr(self, "_video_setting_widgets", []):
            widget.setEnabled(is_video)
        mode = self.current_export_mode()
        self.audio_combo.setEnabled(mode != EXPORT_MODE_ASS)
        if hasattr(self, "background_group"):
            self.background_group.setEnabled(is_video and self._has_video)

    def _retarget_output_extension(self):
        """Show the extension of the current mode (the name has none)."""
        self.output_ext_label.setText(self._extension_for_mode())
        self._refresh_auto_name()

    # --- Output folder + name -------------------------------------------------

    def _lyrics_name_suffix(self) -> Optional[str]:
        """Lyrics version for the file name; None when there is no Japanese."""
        if not self.lyrics_display_combo.isEnabled():
            return None
        return {
            LYRICS_DISPLAY_PRIMARY: self.tr("Romaji"),
            LYRICS_DISPLAY_ALT: self.tr("Japanese"),
            _BOTH_ALT_TOP: self.tr("Japanese + Romaji"),
            _BOTH_PRIMARY_TOP: self.tr("Romaji + Japanese"),
            LYRICS_DISPLAY_FURIGANA: self.tr("Furigana"),
        }.get(self.lyrics_display_combo.currentData())

    def suggested_file_stem(self) -> str:
        """Project name, plus the lyrics version for Japanese projects."""
        name = None
        if self.project_manager and self.project_manager.is_project_open:
            name = self.project_manager.get_project_name()
        stem = str(name or "karaoke")
        suffix = self._lyrics_name_suffix()
        if suffix:
            stem = f"{stem} - {suffix}"
        return safe_file_stem(stem)

    def _refresh_auto_name(self, *_args) -> None:
        """Rebuild the automatic file name (kept if the user typed one)."""
        if not self._name_is_auto or not hasattr(self, "output_ext_label"):
            return
        stem = self.suggested_file_stem()
        folder = self.output_dir_edit.text().strip()
        if folder:
            stem = unique_file_stem(Path(folder), stem, self._extension_for_mode())
        self.output_name_edit.setText(stem)

    def _on_name_edited(self, text: str) -> None:
        # Emptying the name brings the automatic one back on the next change.
        self._name_is_auto = not text.strip()

    def output_path(self) -> str:
        """Full output path (folder / name + extension), or "" if incomplete."""
        folder = self.output_dir_edit.text().strip()
        name = self.output_name_edit.text().strip()
        ext = self._extension_for_mode()
        if name.lower().endswith(ext):
            name = name[: -len(ext)].rstrip()
        if not folder or not name:
            return ""
        return str(Path(folder) / f"{name}{ext}")

    def set_output_path(self, path: str) -> None:
        """Split ``path`` into folder and name (a chosen name is kept as is)."""
        if not path:
            self.output_dir_edit.clear()
            self.output_name_edit.clear()
            return
        target = Path(path)
        self.output_dir_edit.setText(str(target.parent))
        stem = target.name
        if stem.lower().endswith(self._extension_for_mode()):
            stem = target.stem
        self.output_name_edit.setText(stem)
        self._name_is_auto = False

    def _set_output_enabled(self, enabled: bool) -> None:
        for widget in (self.output_dir_edit, self.output_name_edit, self.browse_button):
            widget.setEnabled(enabled)

    def _retranslate_output_hints(self) -> None:
        self.output_dir_edit.setPlaceholderText(self.tr("Folder where the file is saved"))
        self.output_name_edit.setPlaceholderText(self.suggested_file_stem())
        self.output_name_edit.setToolTip(
            self.tr(
                "Named after the project (and the lyrics version for Japanese "
                "projects). Type your own name to keep it."
            )
        )

    def _fill_combo(self, combo: QComboBox, options) -> None:
        """Add one item per option key: translated label, key as item data."""
        for key in options:
            combo.addItem(_translate_option(key), key)

    @staticmethod
    def _select_key(combo: QComboBox, key: str) -> None:
        index = combo.findData(key)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _on_quality_profile_changed(self, _index: int = 0):
        """Apply a named quality profile to the video setting combos."""
        settings = self.QUALITY_PROFILES.get(self.profile_combo.currentData())
        if not settings:
            return
        # Block recursive "custom" marking while we apply
        self._applying_profile = True
        try:
            size = settings.get("size")
            if size and size in self.VIDEO_SIZE_PRESETS:
                self._select_key(self.size_combo, size)
            fps = settings.get("fps")
            if fps and fps in self.FPS_PRESETS:
                self._select_key(self.fps_combo, fps)
            bitrate = settings.get("bitrate")
            if bitrate and bitrate in self.BITRATE_PRESETS:
                self._select_key(self.bitrate_combo, bitrate)
            preset = settings.get("preset")
            if preset and preset in self.ENCODING_PRESETS:
                self._select_key(self.preset_combo, preset)
        finally:
            self._applying_profile = False

    def _mark_profile_custom(self, _index: int = 0):
        """When the user tweaks a video knob, fall back to the Custom profile."""
        if getattr(self, "_applying_profile", False):
            return
        if self.profile_combo.currentData() != self.PROFILE_CUSTOM:
            self.profile_combo.blockSignals(True)
            self._select_key(self.profile_combo, self.PROFILE_CUSTOM)
            self.profile_combo.blockSignals(False)

    def changeEvent(self, event: QEvent):
        """Handle language change events."""
        if event.type() == QEvent.Type.LanguageChange:
            self._retranslate_ui()
        super().changeEvent(event)

    def _retranslate_ui(self):
        """Retranslate UI elements when language changes."""
        self.setWindowTitle(self.tr("Export Karaoke Video"))
        self._retranslate_output_hints()
        self._retranslate_background_hint()
        self.progress_label.setText(self.tr("Preparing export..."))
        if hasattr(self, "export_button"):
            self.export_button.setText(self.tr("Export"))
        if hasattr(self, "cancel_button"):
            self.cancel_button.setText(self.tr("Cancel"))

    def _set_default_output_path(self):
        """Project ``output`` folder + automatic name (created on export)."""
        if self.project_manager and self.project_manager.is_project_open:
            project_path = self.project_manager.get_project_path()
            if project_path:
                self.output_dir_edit.setText(str(Path(project_path) / "output"))
        self._name_is_auto = True
        self._retarget_output_extension()

    def _browse_output_dir(self):
        """Pick the output folder."""
        folder = QFileDialog.getExistingDirectory(
            self,
            self.tr("Select output folder"),
            self.output_dir_edit.text().strip(),
        )
        if folder:
            self.output_dir_edit.setText(folder)
            self._refresh_auto_name()

    def _start_export(self):
        """Start export process for the selected mode."""
        export_mode = self.current_export_mode()

        # Validate inputs
        output_path = self.output_path()
        if not output_path:
            QMessageBox.warning(
                self,
                self.tr("Validation Error"),
                self.tr("Please choose an output folder and file name."),
            )
            return

        if export_mode != EXPORT_MODE_ASS and not self.media_file_path:
            QMessageBox.warning(
                self,
                self.tr("Validation Error"),
                self.tr("No media file loaded. Please load an audio or video file."),
            )
            return

        if export_mode != EXPORT_MODE_ASS:
            media_path = Path(self.media_file_path)
            if not media_path.exists():
                QMessageBox.warning(
                    self,
                    self.tr("Validation Error"),
                    self.tr("Media file does not exist:")
                    + "\n"
                    + self.media_file_path,
                )
                return

        if not self.lyrics_model:
            QMessageBox.warning(
                self,
                self.tr("Validation Error"),
                self.tr("No lyrics model available."),
            )
            return

        positioned_blocks = self.lyrics_model.get_positioned_blocks()
        if export_mode in (EXPORT_MODE_ASS, EXPORT_MODE_VIDEO_ASS):
            if not positioned_blocks:
                QMessageBox.warning(
                    self,
                    self.tr("Validation Error"),
                    self.tr(
                        "No synced blocks. Sync lyrics before exporting ASS subtitles."
                    ),
                )
                return
            if not (
                self.project_manager and self.project_manager.is_project_open
            ):
                QMessageBox.warning(
                    self,
                    self.tr("Validation Error"),
                    self.tr("Open a project before exporting ASS subtitles."),
                )
                return
        elif export_mode == EXPORT_MODE_VIDEO and not positioned_blocks:
            result = QMessageBox.question(
                self,
                self.tr("Validation Error"),
                self.tr("No synced blocks. Generate video without subtitles?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if result != QMessageBox.StandardButton.Yes:
                return

        if Path(output_path).exists():
            answer = QMessageBox.question(
                self,
                self.tr("File already exists"),
                self.tr("%1 already exists. Replace it?").replace(
                    "%1", Path(output_path).name
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

        # Ensure output directory exists
        output_file_path = Path(output_path)
        output_dir = output_file_path.parent
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            logger.info(f"Output directory ensured: {output_dir}")
        except OSError as e:
            QMessageBox.critical(
                self,
                self.tr("Export Error"),
                self.tr("Could not create output directory:")
                + f"\n{output_dir}\n\n"
                + self.tr("Error:")
                + f" {e}",
            )
            return

        # Get export settings
        size_preset = self.size_combo.currentData()
        video_size = self.VIDEO_SIZE_PRESETS.get(size_preset)

        fps_preset = self.fps_combo.currentData()
        fps = self.FPS_PRESETS.get(fps_preset)

        bitrate_preset = self.bitrate_combo.currentData()
        video_bitrate = self.BITRATE_PRESETS.get(bitrate_preset)

        preset_name = self.preset_combo.currentData()
        encoding_preset = self.ENCODING_PRESETS.get(preset_name, "medium")
        project_data = None
        if self.project_manager and self.project_manager.is_project_open:
            project_data = self.project_manager.get_project_data()
        subtitle_settings = subtitle_settings_from_project(project_data)
        lyrics_choice = self.lyrics_display_combo.currentData()
        if lyrics_choice in (_BOTH_ALT_TOP, _BOTH_PRIMARY_TOP):
            lyrics_display, alt_on_top = LYRICS_DISPLAY_BOTH, lyrics_choice == _BOTH_ALT_TOP
        else:
            lyrics_display, alt_on_top = lyrics_choice, subtitle_settings["alt_on_top"]

        # Valid export: these options become the defaults for the next one.
        self._save_current_defaults()

        # Show progress UI
        self.progress_widget.setVisible(True)
        self.export_button.setEnabled(False)
        self.mode_combo.setEnabled(False)
        self.audio_combo.setEnabled(False)
        background_effects = self.current_background_effects()
        for widget in self._video_setting_widgets:
            widget.setEnabled(False)
        self.background_group.setEnabled(False)
        self._set_output_enabled(False)

        # Create video generator
        try:
            logger.info("=" * 60)
            logger.info("STARTING EXPORT (%s)", export_mode)
            logger.info(f"Media file: {self.media_file_path}")
            logger.info(f"Audio track: {self.current_audio_file() or 'original'}")
            logger.info(f"Output file: {output_path}")
            logger.info(f"Video size: {video_size}")
            logger.info(f"FPS: {fps}")
            logger.info(f"Video bitrate: {video_bitrate}")
            logger.info(f"Encoding preset: {encoding_preset}")
            logger.info(f"Background effects: {background_effects}")
            logger.info(f"Total blocks: {self.lyrics_model.count()}")
            logger.info(f"Positioned blocks: {len(positioned_blocks)}")
            logger.info("=" * 60)

            export_model = self.lyrics_model.clone()
            video_generator = VideoGenerator(export_model)

            project_dir = None
            if self.project_manager and self.project_manager.is_project_open:
                project_dir = self.project_manager.get_project_path()

            ass_file_path = None

            self.worker = VideoExportWorker(
                video_generator=video_generator,
                media_file_path=self.media_file_path or "",
                output_path=output_path,
                video_size=video_size,
                fps=fps,
                video_bitrate=video_bitrate,
                encoding_preset=encoding_preset,
                lyrics_model=export_model,
                project_dir=project_dir,
                ass_file_path=ass_file_path,
                subtitle_timing_offset_seconds=subtitle_settings["timing_offset_seconds"],
                subtitle_uppercase=subtitle_settings["uppercase_subtitles"],
                subtitle_fill_lead_seconds=subtitle_settings["fill_lead_seconds"],
                subtitle_lyrics_display=lyrics_display,
                subtitle_alt_on_top=alt_on_top,
                export_mode=export_mode,
                audio_file_path=self.current_audio_file(),
                background_effects=background_effects,
            )

            estimated_duration = None
            if export_mode == EXPORT_MODE_ASS:
                estimated_duration = 3.0
            elif self.media_file_path:
                try:
                    from src.core.media import get_media_duration

                    duration = get_media_duration(self.media_file_path)
                    if duration:
                        estimated_duration = duration * 0.5
                except Exception as e:  # noqa: BLE001 - duration estimate is optional
                    logger.debug("Could not estimate duration: %s", e)

            # Progress arrives through the signal only (a callback too would
            # update the UI twice per tick).
            self.progress_manager = ProgressManager(
                estimated_duration=estimated_duration,
            )
            self.progress_manager.progress_updated.connect(self._on_progress_updated)
            self.progress_manager.start()

            self.worker.progress_updated.connect(self.progress_manager.update_progress)
            self.worker.export_finished.connect(self._on_export_finished)

            self.worker.start()

        except VideoGenerationError as e:
            QMessageBox.critical(
                self,
                self.tr("Export Error"),
                self.tr("Could not start export:") + f" {e}",
            )
            self._reset_ui()
        except Exception as e:  # noqa: BLE001 - boundary: show unexpected errors to the user
            QMessageBox.critical(
                self,
                self.tr("Unexpected Error"),
                self.tr("An unexpected error occurred:") + f" {e}",
            )
            self._reset_ui()

    def _on_progress_updated(self, progress: float, status: str):
        """Handle progress updates from worker thread or progress manager.

        Args:
            progress: Progress value from 0.0 to 1.0
            status: Status message string
        """
        progress_value = int(progress * 100)
        self.progress_bar.setValue(progress_value)
        self.progress_label.setText(translate_encode_status(status))

        # Add visual indicator when progress might be stalled
        # Check if progress manager thinks we're stalled
        if self.progress_manager:
            if (
                hasattr(self.progress_manager, "pulse_active")
                and self.progress_manager.pulse_active
            ):
                # Start pulse animation
                self._start_pulse_animation()
            else:
                # Stop pulse animation
                self._stop_pulse_animation()

    def _start_pulse_animation(self):
        """Start pulse animation effect on progress bar."""
        if self._pulse_timer is None:
            self._pulse_alpha = 255
            self._pulse_direction = -1
            self._pulse_timer = QTimer()
            self._pulse_timer.timeout.connect(self._update_pulse)
            self._pulse_timer.start(50)  # Update every 50ms for smooth animation

    def _stop_pulse_animation(self):
        """Stop pulse animation effect."""
        if self._pulse_timer:
            self._pulse_timer.stop()
            self._pulse_timer = None
            # Reset to normal color
            self.progress_bar.setStyleSheet(
                """
                QProgressBar {
                    border: 2px solid grey;
                    border-radius: 5px;
                    text-align: center;
                    background-color: %s;
                }
                QProgressBar::chunk {
                    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                        stop:0 #4CAF50, stop:0.5 #45a049, stop:1 #4CAF50);
                    border-radius: 3px;
                }
            """
                % get_color("background_secondary")
            )

    def _update_pulse(self):
        """Update pulse animation alpha value."""
        # Pulse between 180 and 255 alpha (brightness)
        self._pulse_alpha += self._pulse_direction * 15
        if self._pulse_alpha <= 180:
            self._pulse_alpha = 180
            self._pulse_direction = 1
        elif self._pulse_alpha >= 255:
            self._pulse_alpha = 255
            self._pulse_direction = -1

        # Convert alpha to color intensity (0-255 range)
        intensity = int(self._pulse_alpha)
        # Create a pulsing blue gradient
        r1, g1, b1 = 33, 150, 243  # Base blue
        r2, g2, b2 = 25, 118, 210  # Darker blue

        # Adjust intensity
        factor = intensity / 255.0
        r1_adj = int(r1 * factor)
        g1_adj = int(g1 * factor)
        b1_adj = int(b1 * factor)
        r2_adj = int(r2 * factor)
        g2_adj = int(g2 * factor)
        b2_adj = int(b2 * factor)

        self.progress_bar.setStyleSheet(
            """
            QProgressBar {
                border: 2px solid grey;
                border-radius: 5px;
                text-align: center;
                background-color: %s;
            }
            QProgressBar::chunk {
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 rgb(%d, %d, %d), stop:0.5 rgb(%d, %d, %d), stop:1 rgb(%d, %d, %d));
                border-radius: 3px;
            }
        """
            % (
                get_color("background_secondary"),
                r1_adj,
                g1_adj,
                b1_adj,
                r2_adj,
                g2_adj,
                b2_adj,
                r1_adj,
                g1_adj,
                b1_adj,
            )
        )

    def _on_export_finished(self, success: bool, message: str):
        message = translate_export_finished(message)
        """Handle export completion.

        Args:
            success: True if export succeeded
            message: Status or error message
        """
        if self._cancel_requested:
            # The user already chose to cancel: no result dialogs, just close.
            self._cancel_requested = False
            self._reset_ui()
            if self.worker is not None:
                self.worker.deleteLater()
                self.worker = None
            self.reject()
            return

        # Stop progress manager
        if self.progress_manager:
            self.progress_manager.finish(success, message)
            self.progress_manager = None

        # Stop pulse animation
        self._stop_pulse_animation()

        if success:
            output_path = self.output_path()
            output_file = Path(output_path)

            # Verify file was actually created
            if output_file.exists():
                file_size = output_file.stat().st_size
                size_mb = file_size / (1024 * 1024)

                saved_at = f"\n{output_path}"
                if self.current_export_mode() == EXPORT_MODE_VIDEO_ASS:
                    saved_at += f"\n{sidecar_ass_path(output_path)}"
                QMessageBox.information(
                    self,
                    self.tr("Export successful"),
                    f"{message}\n\n"
                    + self.tr("File saved at:")
                    + f"{saved_at}\n\n"
                    + self.tr("Size:")
                    + f" {size_mb:.2f} MB",
                )
                logger.info(
                    f"Video exported successfully: {output_path} ({size_mb:.2f} MB)"
                )
            else:
                QMessageBox.warning(
                    self,
                    self.tr("Export Error"),
                    self.tr("Export completed but file not found at:")
                    + f"\n{output_path}",
                )
                logger.warning(f"Export completed but file not found: {output_path}")

            self.accept()
        else:
            QMessageBox.critical(
                self,
                self.tr("Export Error"),
                message,
            )
            logger.error(f"Export failed: {message}")
            self._reset_ui()

        if self.worker is not None:
            self.worker.deleteLater()
            self.worker = None

    def _reset_ui(self):
        """Reset UI to initial state."""
        # Stop progress manager if active
        if self.progress_manager:
            self.progress_manager.stop()
            self.progress_manager = None

        # Stop pulse animation
        self._stop_pulse_animation()

        self.progress_widget.setVisible(False)
        self.export_button.setEnabled(True)
        self.mode_combo.setEnabled(True)
        self._set_output_enabled(True)
        self._apply_mode_ui_state()
        self.progress_bar.setValue(0)
        self.progress_label.setText(self.tr("Preparing export..."))

    def _on_cancel_clicked(self):
        """Handle cancel button click."""
        # If export is running, ask for confirmation
        if self.worker and self.worker.isRunning():
            result = QMessageBox.question(
                self,
                self.tr("Cancel Export"),
                self.tr("Are you sure you want to cancel the export in progress?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if result == QMessageBox.StandardButton.Yes:
                self._request_cancel()
        else:
            self.reject()

    def _request_cancel(self) -> None:
        """Stop the running export; the dialog closes when the worker is done.

        Waiting here would freeze the UI while FFmpeg is terminated, and
        closing before the worker ends would let the main window rewrite the
        ASS file FFmpeg is still reading.
        """
        self._cancel_requested = True
        self.cancel_button.setEnabled(False)
        self.progress_label.setText(self.tr("Cancelling export..."))
        self.worker.cancel()

    def closeEvent(self, event):
        """Handle dialog close event."""
        # Don't allow closing while export is in progress
        if self.worker and self.worker.isRunning():
            event.ignore()
            result = QMessageBox.question(
                self,
                self.tr("Export in progress"),
                self.tr("Export is in progress. Do you want to cancel?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if result == QMessageBox.StandardButton.Yes:
                self._request_cancel()
        else:
            event.accept()
