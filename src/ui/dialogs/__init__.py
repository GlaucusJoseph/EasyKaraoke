"""Dialogs module for EasyKaraoke."""

from .export_video_dialog import ExportVideoDialog
from .bulk_apply_styles_dialog import BulkApplyStylesDialog
from .manual_sync_dialog import ManualSyncDialog
from .manual_sync_info_dialog import ManualSyncInfoDialog
from .subtitle_settings_dialog import SubtitleSettingsDialog
from .word_sync_dialog import WordSyncDialog

__all__ = [
    "ExportVideoDialog",
    "BulkApplyStylesDialog",
    "ManualSyncDialog",
    "ManualSyncInfoDialog",
    "SubtitleSettingsDialog",
    "WordSyncDialog",
]
