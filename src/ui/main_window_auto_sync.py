"""Auto-sync and per-block re-sync for :class:`MainWindow`.

``AutoSyncMixin`` owns starting the auto-sync / re-sync workers, their
progress dialogs, applying results through the undo stack, the quality
summary and the dubious-word review navigation. It relies on the
widgets and helpers that ``MainWindow`` sets up (``timeline_widget``,
``control_panel``, ``project_manager``, ``undo_stack``, ...).

Strings use the ``MainWindow`` translation context so the existing
catalogs keep matching.
"""

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QCoreApplication, Qt
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import (
    QMessageBox,
    QProgressDialog,
    QToolTip,
)

from src.core.layout import fill_missing_slots
from src.core.timing_ops import BlockTiming, timing_from_block
from src.ui.core_error_messages import core_error_text
from src.ui.undo_commands import (
    ResyncBlockCommand,
    SetWordTimingsCommand,
)
from src.utils.config import (
    get_auto_sync_align_engine,
    get_auto_sync_quality_mode,
    get_whisper_model,
)
from src.workers import AutoSyncWorker, BlockResyncWorker
from src.workers.auto_sync_status import AutoSyncStatus

logger = logging.getLogger(__name__)
translate = QCoreApplication.translate


class AutoSyncMixin:
    """Auto-sync behaviour mixed into ``MainWindow``."""

    def _on_auto_sync_requested(self):
        """Run Whisper auto-sync in a worker; show progress and refresh on done."""
        blocks_model = self.timeline_widget.get_blocks_model()
        if not blocks_model:
            QMessageBox.warning(
                self,
                translate("MainWindow", "Auto-sync"),
                translate("MainWindow", "There are no lyric blocks. Parse the lyrics first."),
            )
            return
        blocks = blocks_model.get_blocks()
        if not blocks:
            QMessageBox.warning(
                self,
                translate("MainWindow", "Auto-sync"),
                translate("MainWindow", "There are no lyric blocks. Parse the lyrics first."),
            )
            return
        if not any((b.text or "").strip() for b in blocks):
            QMessageBox.warning(
                self,
                translate("MainWindow", "Auto-sync"),
                translate("MainWindow", "The blocks have no text. Add the lyrics to the blocks."),
            )
            return
        audio_file = self.control_panel.get_current_file_path()
        if not audio_file:
            QMessageBox.warning(
                self,
                translate("MainWindow", "Auto-sync"),
                translate("MainWindow", "No audio or video file loaded."),
            )
            return

        # Also a phrase re-sync: two runs would load the alignment models twice.
        if self._sync_running():
            QMessageBox.warning(
                self,
                translate("MainWindow", "Auto-sync"),
                translate("MainWindow", "A sync is already in progress."),
            )
            return

        sync_label = translate("MainWindow", "Preparing Auto-sync...")
        # Cancel = discard result when align finishes (lib has no mid-run abort).
        self._auto_sync_progress_dialog = QProgressDialog(
            sync_label,
            translate("MainWindow", "Discard when done"),
            0,
            0,
            self,
        )
        self._auto_sync_progress_dialog.setWindowModality(Qt.WindowModality.WindowModal)
        self._auto_sync_progress_dialog.setMinimumDuration(0)
        self._auto_sync_progress_dialog.setValue(0)
        self._auto_sync_progress_dialog.setRange(0, 0)  # Indeterminate
        self._auto_sync_progress_dialog.setAutoClose(False)
        self._auto_sync_progress_dialog.setAutoReset(False)
        # Prevent closing with X so the thread is not abandoned
        flags = self._auto_sync_progress_dialog.windowFlags()
        self._auto_sync_progress_dialog.setWindowFlags(
            flags & ~Qt.WindowType.WindowCloseButtonHint
        )

        from src.core.stems import VocalsRequiredError, resolve_stems_for_alignment

        stems = self._current_stem_set(audio_file)
        has_vocals = bool(stems.vocals and os.path.isfile(stems.vocals))
        align_engine = get_auto_sync_align_engine(has_vocals=has_vocals)
        try:
            choice = resolve_stems_for_alignment(stems, align_engine=align_engine)
        except VocalsRequiredError:
            reply = QMessageBox.question(
                self,
                translate("MainWindow", "Vocals track not found"),
                translate("MainWindow", 
                    "The IPA phonetic engine requires a separate vocals track.\n"
                    "\n"
                    "Do you want to continue syncing using the mix with the fallback graphemic "
                    "engine?"
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Yes:
                align_engine = "grapheme"
                choice = resolve_stems_for_alignment(stems, align_engine=align_engine)
            else:
                return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(
                self,
                translate("MainWindow", "Auto-sync"),
                translate("MainWindow", "Could not resolve the sync audio: {err}").format(
                    err=core_error_text(exc)
                ),
            )
            return

        whisper_lang = self._sync_language(blocks_model.get_blocks(), align_engine)
        audio_meta = choice.to_report()
        if align_engine == "karaoke":
            audio_meta.update(self._karaoke_audio_meta(stems, choice))
        self._auto_sync_worker = AutoSyncWorker(
            lyrics_model=blocks_model,
            audio_path=choice.path,
            language=whisper_lang,
            model_name=get_whisper_model() or "base",
            quality_mode=get_auto_sync_quality_mode(),
            audio_source=choice.audio_source,
            audio_meta=audio_meta,
            align_engine=align_engine,
        )
        self._keep_worker_until_finished(self._auto_sync_worker)
        self._auto_sync_worker.progress_updated.connect(self._on_auto_sync_progress)
        self._auto_sync_worker.sync_finished.connect(self._on_auto_sync_finished)
        self._auto_sync_progress_dialog.canceled.connect(
            self._on_auto_sync_cancel_requested
        )
        self._auto_sync_worker.start()
        self._auto_sync_progress_dialog.show()

    def _current_stem_set(self, audio_file: str):
        """Mix / vocals / music the user loaded, for the sync engines."""
        from src.core.stems import StemSet

        if hasattr(self.control_panel, "get_stem_set"):
            return self.control_panel.get_stem_set()
        return StemSet(
            mix=audio_file,
            vocals=(
                self.control_panel.get_vocals_file_path()
                if hasattr(self.control_panel, "get_vocals_file_path")
                else None
            ),
            music=(
                self.control_panel.get_music_file_path()
                if hasattr(self.control_panel, "get_music_file_path")
                else None
            ),
        )

    def _karaoke_audio_meta(self, stems, choice) -> dict:
        """Mix + validated vocals for the hybrid engine; cache dir for separation."""
        mix = stems.mix if stems.mix and os.path.isfile(stems.mix) else None
        vocals = stems.vocals if choice.stem_role_used == "vocals" else None
        project_dir = getattr(self.project_manager, "current_project_path", None)
        if isinstance(project_dir, (str, Path)):
            cache_dir = Path(project_dir) / "files-used" / "autosync_stems"
        else:
            cache_dir = Path.home() / ".easykaraoke" / "autosync_stems"
        return {
            "mix_path": mix,
            "vocals_path": vocals,
            "separation_cache_dir": str(cache_dir),
        }

    def _on_auto_sync_progress(self, status_code: str):
        """Translate AutoSyncWorker status codes into progress dialog text."""
        dialog = self._auto_sync_progress_dialog
        if dialog is None:
            return
        dialog.setLabelText(self._auto_sync_status_label(status_code))

    def _auto_sync_status_label(self, status_code: str) -> str:
        """Progress text for an AutoSyncStatus code."""
        labels = {
            AutoSyncStatus.LOADING_MODEL: translate("MainWindow", "Loading alignment models..."),
            AutoSyncStatus.SEPARATING: translate("MainWindow", "Separating vocals from the mix..."),
            AutoSyncStatus.ESTIMATING_SPEECH: translate("MainWindow", 
                "Estimating vocal timeline..."
            ),
            AutoSyncStatus.ALIGNING: translate("MainWindow", "Aligning lyrics to audio..."),
            AutoSyncStatus.MAPPING: translate("MainWindow", "Applying timings to blocks..."),
            # Legacy aliases (same tokens as LOADING_MODEL / ALIGNING)
            AutoSyncStatus.LOADING_WHISPER: translate("MainWindow", "Loading alignment models..."),
            AutoSyncStatus.TRANSCRIBING: translate("MainWindow", "Aligning lyrics to audio..."),
        }
        return labels.get(status_code, status_code)

    @staticmethod
    def _mark_auto_sync_provenance(blocks_model) -> None:
        """Mark positioned non-manual results as auto-synchronized."""
        for block in blocks_model.get_blocks():
            if block.is_positioned() and block.timing_source != "manual":
                block.mark_timing_source("auto")

    def _on_auto_sync_cancel_requested(self):
        """User asked to discard the sync result; align may still finish running."""
        if self._auto_sync_worker:
            self._auto_sync_worker.cancel()
        dialog = self._auto_sync_progress_dialog
        if dialog is not None:
            dialog.setLabelText(
                translate("MainWindow", 
                    "Discarding result… the aligner cannot be interrupted; when it finishes, no "
                    "changes will be applied."
                )
            )
            dialog.setCancelButton(None)

    def _show_auto_sync_quality_summary(self, quality_report: object) -> None:
        """Show post-sync quality counts; optionally jump to first dubious block."""
        counts = {"exact": 0, "partial": 0, "failed": 0}
        dubious: list = []
        if isinstance(quality_report, dict):
            counts = quality_report.get("counts") or counts
            dubious = list(quality_report.get("dubious_block_ids") or [])

        msg = translate("MainWindow", 
            "Alignment complete.\n"
            "\n"
            "Exact: {exact}\n"
            "Partial / dubious: {partial}\n"
            "Failed: {failed}\n"
            "Low-confidence words: {low_conf}\n"
            "Audio used: {audio_source}\n"
            "\n"
            "{tip}\n"
            "You can refine by dragging phrases on the timeline."
        ).format(
            tip=(
                translate("MainWindow", 
                    "Tip: review the dubious words. If you pin a phrase as an anchor and run "
                    "Auto-sync again, the rest is realigned around it."
                )
                if isinstance(quality_report, dict)
                and quality_report.get("align_engine") == "karaoke"
                else translate("MainWindow", 
                    "Tip: a vocals track and manually marking the 1st and last phrase usually "
                    "improve the intro/outro."
                )
            ),
            exact=counts.get("exact", 0),
            partial=counts.get("partial", 0),
            failed=counts.get("failed", 0),
            low_conf=(
                quality_report.get("low_conf_word_count")
                if isinstance(quality_report, dict)
                else None
            )
            or 0,
            audio_source=(
                quality_report.get("audio_source")
                if isinstance(quality_report, dict)
                else None
            )
            or "main",
        )

        if isinstance(quality_report, dict) and quality_report.get("vocals_separated"):
            msg += "\n\n" + translate("MainWindow", 
                "The vocals were automatically separated from the mix (saved in "
                "files-used/autosync_stems for next time)."
            )
        if isinstance(quality_report, dict) and quality_report.get("windows_fallback"):
            msg += "\n\n" + translate("MainWindow", 
                "Warning: fallback equal-split was used (no clear vocal intervals). Review the "
                "dubious blocks."
            )
        if isinstance(quality_report, dict):
            step = quality_report.get("degradation_step")
            if step == "no_anchors":
                msg += "\n\n" + translate("MainWindow", 
                    "Warning: there were no 1st/last phrase anchors; the window fallback was "
                    "used and the result is dubious. Mark those phrases for a guaranteed order."
                )
            elif step == "global_failed":
                msg += "\n\n" + translate("MainWindow", 
                    "Warning: a global alignment segment failed and fell back to windows. Review "
                    "the dubious blocks."
                )
            elif step == "phonetic_unavailable":
                msg += "\n\n" + translate("MainWindow", 
                    "Warning: the phonetic aligner failed or was unavailable; fell back to the "
                    "usual graphemic aligner."
                )
        if (
            isinstance(quality_report, dict)
            and quality_report.get("vocals_reject_reason") == "duration_mismatch"
        ):
            msg += "\n\n" + translate("MainWindow", 
                "Warning: the vocals track was discarded because its duration doesn't match the "
                "mix. Aligned against the mix."
            )
        if (
            isinstance(quality_report, dict)
            and quality_report.get("vocals_offset_applied")
        ):
            offset = quality_report.get("vocals_offset_estimated_s")
            msg += "\n\n" + translate("MainWindow", 
                "Warning: the vocals track offset ({offset:.3f} s) was corrected automatically "
                "and the timings are on the mix clock."
            ).format(offset=float(offset or 0.0))
        if isinstance(quality_report, dict) and quality_report.get(
            "vocals_reject_reason"
        ) in {
            "duration_probe_failed",
            "offset_unreliable",
            "offset_out_of_range",
        }:
            msg += "\n\n" + translate("MainWindow", 
                "Warning: the vocals track was discarded because its offset couldn't be reliably "
                "validated. Aligned against the mix."
            )

        if dubious:
            box = QMessageBox(self)
            box.setWindowTitle(translate("MainWindow", "Auto-sync"))
            box.setIcon(QMessageBox.Icon.Information)
            box.setText(msg)
            word_targets = (
                list(quality_report.get("dubious_word_targets") or [])
                if isinstance(quality_report, dict)
                else []
            )
            go_btn = box.addButton(
                translate("MainWindow", "Go to first dubious word")
                if word_targets
                else translate("MainWindow", "Go to first dubious block"),
                QMessageBox.ButtonRole.AcceptRole,
            )
            box.addButton(QMessageBox.StandardButton.Ok)
            box.exec()
            if box.clickedButton() is go_btn:
                self._jump_to_dubious_review(
                    quality_report if isinstance(quality_report, dict) else {},
                    dubious,
                )
        else:
            QMessageBox.information(self, translate("MainWindow", "Auto-sync"), msg)

    def _jump_to_dubious_review(
        self, quality_report: dict, dubious_block_ids: list
    ) -> None:
        """Select the first dubious word (or block) and seek the playhead there."""
        targets = list(quality_report.get("dubious_word_targets") or [])
        word_index = None
        if targets:
            block_id = int(targets[0]["block_id"])
            word_index = int(targets[0]["word_index"])
        elif dubious_block_ids:
            block_id = int(dubious_block_ids[0])
        else:
            return
        self._focus_word(block_id, word_index)

    def _jump_to_next_dubious(self) -> None:
        """F8 / panel button: next dubious word after the playhead (wraps)."""
        from src.core.review import next_dubious_target

        model = self.timeline_widget.get_blocks_model()
        if not model:
            return
        target = next_dubious_target(model.get_blocks(), self.playback.position())
        if target is None:
            # A passing hint: the save-status slot must keep showing unsaved work.
            QToolTip.showText(
                QCursor.pos(), translate("MainWindow", "No dubious words left"), self
            )
            return
        self._focus_word(target.block_id, target.word_index)

    def _focus_word(self, block_id: int, word_index: Optional[int]) -> None:
        """Select a block, open the word panel on ``word_index`` and seek there."""
        self.timeline_widget.select_block(block_id)
        model = self.timeline_widget.get_blocks_model()
        block = model.get_block(block_id) if model else None
        if block is None or not block.is_positioned():
            return
        seek_to = float(block.start_time)
        if (
            word_index is not None
            and block.word_timings
            and 0 <= word_index < len(block.word_timings)
        ):
            seek_to = float(block.word_timings[word_index].start_time)
            panel = self.__dict__.get("word_timings_panel")
            dock = self.__dict__.get("word_timings_dock")
            if panel is not None and dock is not None:
                panel.open_for_block(
                    block,
                    media_duration=self.playback.duration(),
                    focus_word_index=word_index,
                )
                dock.show()
        self.playback.seek(seek_to)

    def _on_auto_sync_finished(
        self, success: bool, message: str, blocks_data: object = None
    ):
        """Handle auto-sync worker completion; apply result on the GUI thread."""
        worker = self._auto_sync_worker
        discarded = bool(worker and worker.was_cancelled)
        quality_report = worker.quality_report if worker is not None else None

        dialog = self._auto_sync_progress_dialog
        if dialog is not None:
            try:
                dialog.close()
            except (AttributeError, RuntimeError):
                pass
            self._auto_sync_progress_dialog = None

        if self._auto_sync_worker:
            self._auto_sync_worker = None

        # Contrato 2.2: never apply if cancel was requested (even if data slipped through).
        if success and isinstance(blocks_data, list) and not discarded:
            blocks_model = self.timeline_widget.get_blocks_model()
            if blocks_model:
                # Apply synced timings only on the GUI thread (never from QThread).
                blocks_model.from_dict_list(blocks_data)
                # A full sync is not undoable yet: older timing commands would
                # write their pre-sync snapshots over the new result.
                self.undo_stack.clear()
                self._mark_auto_sync_provenance(blocks_model)
                # New phrases get a line; positions chosen before are kept.
                fill_missing_slots(
                    blocks_model.get_blocks(),
                    self._get_subtitle_settings()["timing_offset_seconds"],
                )
                blocks_data_saved = blocks_model.to_dict_list()
                self.project_manager.update_project_data({"blocks": blocks_data_saved})
                from src.core.lyrics_hydrate import apply_project_styles_to_lyrics_model

                project_data = self.project_manager.get_project_data() or {}
                apply_project_styles_to_lyrics_model(blocks_model, project_data)
                self.timeline_widget.update_blocks(blocks_model)
                self.style_panel.set_blocks_model(blocks_model)
                self.lyrics_editor.blocks_view.set_model(blocks_model)
            self._show_auto_sync_quality_summary(quality_report)
            project_dir = getattr(self.project_manager, "current_project_path", None)
            self._write_sync_report(quality_report, project_dir)
        elif discarded or message == AutoSyncStatus.CANCELLED:
            QMessageBox.information(
                self,
                translate("MainWindow", "Auto-sync"),
                translate("MainWindow", 
                    "Sync cancelled. No changes were applied.\n"
                    "\n"
                    "Note: the aligner cannot be cancelled mid-run; the result is only discarded "
                    "when it finishes."
                ),
            )
        else:
            failed_detail = AutoSyncStatus.parse_failed(message)
            detail = core_error_text(failed_detail if failed_detail is not None else message)
            QMessageBox.warning(
                self,
                translate("MainWindow", "Auto-sync"),
                translate("MainWindow", "Sync error: ") + detail,
            )

    def _write_sync_report(self, report: object, project_dir: Optional[Path]) -> None:
        """Persiste el reporte de la corrida de auto-sync como sidecar JSON."""
        if not isinstance(report, dict):
            return
        if not isinstance(project_dir, (str, Path)):
            logger.warning(
                "Auto-sync report not persisted: project has no saved directory"
            )
            return
        try:
            reports_dir = Path(project_dir) / "sync_reports"
            reports_dir.mkdir(parents=True, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            engine = report.get("align_engine", "unknown")
            lang = report.get("align_language", "unknown")
            source = report.get("align_language_source", "unknown")
            fname = f"{ts}_{engine}_{lang}_{source}.json"
            (reports_dir / fname).write_text(
                json.dumps(report, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError as exc:
            logger.warning("Failed to persist auto-sync report: %s", exc)

    def _keep_worker_until_finished(self, worker) -> None:
        """Hold a sync worker until its thread really ends, then delete it.

        The result slots drop ``self._*_worker`` as soon as the result signal
        arrives, which is emitted from inside ``run()``: without another
        reference the QThread could be destroyed while still running.
        """
        keep = self.__dict__.setdefault("_finishing_workers", set())
        keep.add(worker)

        def _finished() -> None:
            keep.discard(worker)
            worker.deleteLater()

        worker.finished.connect(_finished)

    def _sync_running(self) -> bool:
        workers = (self._auto_sync_worker, self.__dict__.get("_block_resync_worker"))
        return any(w is not None and w.isRunning() for w in workers)

    def _on_block_resync_requested(self, block_id: int) -> None:
        """Auto-Sync one phrase inside its current start/end (undoable)."""
        self._start_resync(block_id)

    def _on_word_syllables_resync_requested(self, block_id: int, word_index: int) -> None:
        """Auto-Sync one word's syllables inside its current start/end (undoable)."""
        self._start_resync(block_id, word_index)

    def _resync_title(self, word_index: Optional[int]) -> str:
        if word_index is None:
            return translate("MainWindow", "Re-sync phrase")
        return translate("MainWindow", "Re-sync word syllables")

    def _start_resync(self, block_id: int, word_index: Optional[int] = None) -> None:
        title = self._resync_title(word_index)
        blocks_model = self.timeline_widget.get_blocks_model()
        block = blocks_model.get_block(block_id) if blocks_model else None
        if block is None or not (block.text or "").strip():
            return
        if not block.is_positioned():
            QMessageBox.warning(
                self,
                title,
                translate("MainWindow", "The phrase must have timings before it can be re-synced."),
            )
            return
        audio_file = self.control_panel.get_current_file_path()
        if not audio_file:
            QMessageBox.warning(self, title, translate("MainWindow", "No audio or video file loaded."))
            return
        if self._sync_running():
            QMessageBox.warning(self, title, translate("MainWindow", "A sync is already in progress."))
            return

        from src.core.stems import resolve_stems_for_alignment

        stems = self._current_stem_set(audio_file)
        has_vocals = bool(stems.vocals and os.path.isfile(stems.vocals))
        if get_auto_sync_align_engine(has_vocals=has_vocals) != "karaoke":
            QMessageBox.information(
                self,
                title,
                translate("MainWindow", 
                    "Re-syncing a single phrase needs the karaoke Auto-Sync engine. "
                    "Choose it in Preferences to use this option."
                ),
            )
            return
        try:
            choice = resolve_stems_for_alignment(stems, align_engine="karaoke")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(
                self,
                title,
                translate("MainWindow", "Could not resolve the sync audio: {err}").format(
                    err=core_error_text(exc)
                ),
            )
            return
        audio_meta = choice.to_report()
        audio_meta.update(self._karaoke_audio_meta(stems, choice))
        blocks_model = self.timeline_widget.get_blocks_model()
        language = self._sync_language(
            blocks_model.get_blocks() if blocks_model else [block], "karaoke", resync=True
        )

        dialog = QProgressDialog(
            translate("MainWindow", "Preparing Auto-sync..."), translate("MainWindow", "Discard when done"), 0, 0, self
        )
        dialog.setWindowTitle(title)
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.setMinimumDuration(0)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)
        dialog.setWindowFlags(dialog.windowFlags() & ~Qt.WindowType.WindowCloseButtonHint)
        self._block_resync_dialog = dialog

        worker = BlockResyncWorker(
            block,
            choice.path,
            language=language,
            audio_source=choice.audio_source,
            audio_meta=audio_meta,
            word_index=word_index,
        )
        self._block_resync_worker = worker
        self._keep_worker_until_finished(worker)
        worker.progress_updated.connect(
            lambda code: dialog.setLabelText(self._auto_sync_status_label(code))
        )
        worker.resync_finished.connect(self._on_block_resync_finished)
        dialog.canceled.connect(self._on_block_resync_cancel_requested)
        worker.start()
        dialog.show()

    def _song_language(self) -> str:
        """Project song language: auto (default), ja or multi."""
        from src.core.alignment.karaoke_language import normalize_song_language

        data = self.project_manager.get_project_data() or {}
        return normalize_song_language(data.get("song_language"))

    def _sync_language(self, blocks, align_engine: str, *, resync: bool = False):
        """Language handed to the sync worker for the project's song language.

        The karaoke engine gets the project value (it reads the lyrics itself).
        A phrase re-sync gets the language resolved from the whole song, so one
        phrase is aligned like in the full sync. Fallback engines get a code.
        """
        from src.core.alignment.karaoke_language import (
            SONG_LANGUAGE_MULTI,
            alignment_language_for,
            resolve_karaoke_language,
        )

        song_language = self._song_language()
        if align_engine != "karaoke":
            return alignment_language_for(blocks, song_language)
        if not resync:
            return song_language
        lang, _source = resolve_karaoke_language(blocks, song_language)
        return SONG_LANGUAGE_MULTI if lang == "auto" else lang

    def _on_block_resync_cancel_requested(self) -> None:
        worker = self._block_resync_worker
        if worker is not None:
            worker.cancel()
        dialog = self._block_resync_dialog
        if dialog is not None:
            dialog.setLabelText(
                translate("MainWindow", 
                    "Discarding result… the aligner cannot be interrupted; when it finishes, no "
                    "changes will be applied."
                )
            )
            dialog.setCancelButton(None)

    def _on_block_resync_finished(
        self, success: bool, message: str, block_id: int, word_timings: object
    ) -> None:
        """Apply a phrase re-sync as one undo step (GUI thread)."""
        worker = self._block_resync_worker
        discarded = bool(worker is not None and worker.was_cancelled)
        word_index = worker.word_index if worker is not None else None
        self._block_resync_worker = None
        dialog = self._block_resync_dialog
        self._block_resync_dialog = None
        if dialog is not None:
            try:
                dialog.close()
            except (AttributeError, RuntimeError):
                pass

        title = self._resync_title(word_index)
        if discarded or message == AutoSyncStatus.CANCELLED:
            return
        if not success or not isinstance(word_timings, tuple) or not word_timings:
            failed_detail = AutoSyncStatus.parse_failed(message)
            detail = core_error_text(failed_detail if failed_detail is not None else message)
            QMessageBox.warning(self, title, translate("MainWindow", "Sync error: ") + detail)
            return

        blocks_model = self.timeline_widget.get_blocks_model()
        block = blocks_model.get_block(block_id) if blocks_model else None
        if block is None or not block.is_positioned():
            return
        if word_index is not None:
            self.undo_stack.push(
                SetWordTimingsCommand(
                    model=blocks_model,
                    block_id=block_id,
                    before=tuple(block.word_timings),
                    after=word_timings,
                    on_applied=lambda: self._on_word_timing_command_applied(block_id),
                    text=title,
                )
            )
            return
        before = timing_from_block(block)
        after = BlockTiming(block.start_time, block.end_time, word_timings)
        self.undo_stack.push(
            ResyncBlockCommand(
                model=blocks_model,
                block_id=block_id,
                before=before,
                after=after,
                source_before=block.timing_source,
                on_applied=lambda: self._on_timing_command_applied(
                    block_id, mark_manual=False
                ),
                text=title,
            )
        )
