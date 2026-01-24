"""Gestor de sincronización automática entre LyricsModel y archivos ASS."""

import os
import tempfile
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from src.core.ass_subtitle_generator import ASS_SubtitleGenerator
from src.models.lyrics import LyricsModel


@dataclass
class ASS_FileInfo:
    """Información de un archivo ASS generado."""

    path: str
    model_hash: str
    created_at: float
    last_used: float = 0.0

    def mark_used(self):
        """Marca el archivo como usado recientemente."""
        self.last_used = time.time()


class ASS_SyncManager:
    """Gestiona la sincronización automática entre LyricsModel y archivos ASS."""

    def __init__(
        self,
        temp_dir: Optional[str] = None,
        cache_timeout: float = 300.0,  # 5 minutos
        debounce_delay: float = 0.5,
    ):  # 500ms
        """
        Initialize the ASS sync manager.

        Args:
            temp_dir: Directorio temporal para archivos ASS (opcional)
            cache_timeout: Tiempo en segundos antes de limpiar cache
            debounce_delay: Delay en segundos para debouncing de cambios
        """
        self.temp_dir = temp_dir or tempfile.gettempdir()
        self.cache_timeout = cache_timeout
        self.debounce_delay = debounce_delay

        # Cache de archivos ASS por hash de modelo
        self.ass_file_cache: Dict[str, ASS_FileInfo] = {}

        # Estado de seguimiento
        self.tracked_models: Dict[str, LyricsModel] = {}  # id_modelo -> modelo
        self.last_model_hashes: Dict[str, str] = {}  # id_modelo -> hash

        # Observers y callbacks
        self.observers: List[
            Callable[[str, str, Dict], None]
        ] = []  # callback(model_id, event, data)

        # Debouncing
        self.pending_regenerations: Dict[str, threading.Timer] = {}
        self._lock = threading.Lock()

        # Generador ASS
        self.ass_generator = ASS_SubtitleGenerator()

        # Cleanup timer
        self._start_cleanup_timer()

    def register_model(self, model_id: str, lyrics_model: LyricsModel) -> None:
        """
        Registra un modelo para seguimiento automático.

        Args:
            model_id: Identificador único del modelo
            lyrics_model: Modelo de letras a seguir
        """
        with self._lock:
            # Desregistrar si ya existe
            if model_id in self.tracked_models:
                self.unregister_model(model_id)

            # Registrar nuevo modelo
            self.tracked_models[model_id] = lyrics_model
            self.last_model_hashes[model_id] = lyrics_model.calculate_model_hash()

            # Agregar listener de cambios
            lyrics_model.add_change_listener(
                lambda change_type, data: self._on_model_changed(
                    model_id, change_type, data
                )
            )

            # Notificar observers
            self._notify_observers(model_id, "model_registered", {})

    def unregister_model(self, model_id: str) -> None:
        """Desregistra un modelo del seguimiento."""
        with self._lock:
            # Cancelar regeneraciones pendientes
            if model_id in self.pending_regenerations:
                self.pending_regenerations[model_id].cancel()
                del self.pending_regenerations[model_id]

            # Remover de tracking
            if model_id in self.tracked_models:
                model = self.tracked_models[model_id]
                # Note: No podemos remover el listener fácilmente sin referencia
                # En una implementación real, LyricsModel debería tener remove_change_listener
                del self.tracked_models[model_id]

            if model_id in self.last_model_hashes:
                del self.last_model_hashes[model_id]

            # Notificar observers
            self._notify_observers(model_id, "model_unregistered", {})

    def get_ass_file_for_model(
        self, model_id: str, force_regenerate: bool = False
    ) -> Optional[str]:
        """
        Obtiene el archivo ASS para un modelo, generándolo si es necesario.

        Args:
            model_id: ID del modelo
            force_regenerate: Fuerza regeneración aunque esté en cache

        Returns:
            Ruta del archivo ASS o None si falla
        """
        if model_id not in self.tracked_models:
            return None

        model = self.tracked_models[model_id]
        current_hash = model.calculate_model_hash()

        # Verificar si hay archivo en cache y está actualizado
        if not force_regenerate and current_hash in self.ass_file_cache:
            ass_file_info = self.ass_file_cache[current_hash]
            if os.path.exists(ass_file_info.path):
                ass_file_info.mark_used()
                return ass_file_info.path
            else:
                # Archivo fue eliminado externamente, remover del cache
                del self.ass_file_cache[current_hash]

        # Generar nuevo archivo ASS
        try:
            ass_file_path = self._generate_ass_file(model_id, model, current_hash)

            # Actualizar hash del modelo
            self.last_model_hashes[model_id] = current_hash

            # Notificar observers
            self._notify_observers(
                model_id,
                "ass_file_generated",
                {"path": ass_file_path, "hash": current_hash},
            )

            return ass_file_path

        except Exception as e:
            self._notify_observers(model_id, "ass_generation_error", {"error": str(e)})
            return None

    def _generate_ass_file(
        self, model_id: str, model: LyricsModel, model_hash: str
    ) -> str:
        """Genera archivo ASS y lo agrega al cache."""
        # Crear nombre de archivo temporal único
        filename = f"easykaraoke_model_{model_id}_{model_hash[:8]}.ass"
        ass_file_path = os.path.join(self.temp_dir, filename)

        # Generar archivo ASS
        self.ass_generator.generate_ass_file(model, ass_file_path)

        # Agregar al cache
        ass_file_info = ASS_FileInfo(
            path=ass_file_path, model_hash=model_hash, created_at=time.time()
        )
        ass_file_info.mark_used()

        self.ass_file_cache[model_hash] = ass_file_info

        return ass_file_path

    def _on_model_changed(self, model_id: str, change_type: str, data: Dict) -> None:
        """Callback cuando cambia un modelo registrado."""
        # Solo procesar cambios que afecten la generación ASS
        relevant_changes = [
            "style_changed",
            "text_changed",
            "timing_changed",
            "word_timing_changed",
        ]

        if change_type not in relevant_changes:
            return

        # Cancelar regeneración pendiente si existe
        with self._lock:
            if model_id in self.pending_regenerations:
                self.pending_regenerations[model_id].cancel()

            # Programar nueva regeneración con debouncing
            timer = threading.Timer(
                self.debounce_delay,
                self._debounced_regenerate,
                [model_id, change_type, data],
            )
            self.pending_regenerations[model_id] = timer
            timer.start()

        # Notificar observers inmediatamente del cambio
        self._notify_observers(
            model_id, "model_changed", {"change_type": change_type, "data": data}
        )

    def _debounced_regenerate(
        self, model_id: str, change_type: str, data: Dict
    ) -> None:
        """Regenera ASS después del delay de debouncing."""
        with self._lock:
            # Remover timer completado
            if model_id in self.pending_regenerations:
                del self.pending_regenerations[model_id]

        # Verificar si el modelo sigue registrado
        if model_id not in self.tracked_models:
            return

        model = self.tracked_models[model_id]
        current_hash = model.calculate_model_hash()

        # Verificar si realmente cambió
        if current_hash == self.last_model_hashes.get(model_id):
            return  # No hay cambios reales

        try:
            # Generar nuevo archivo ASS
            ass_file_path = self._generate_ass_file(model_id, model, current_hash)

            # Actualizar hash
            self.last_model_hashes[model_id] = current_hash

            # Notificar observers
            self._notify_observers(
                model_id,
                "ass_file_regenerated",
                {
                    "path": ass_file_path,
                    "hash": current_hash,
                    "change_type": change_type,
                    "original_data": data,
                },
            )

        except Exception as e:
            self._notify_observers(
                model_id,
                "ass_regeneration_error",
                {"error": str(e), "change_type": change_type, "original_data": data},
            )

    def add_observer(self, callback: Callable[[str, str, Dict], None]) -> None:
        """
        Agrega un observer para eventos del sync manager.

        Args:
            callback: Función callback(model_id, event_type, data)
        """
        if callback not in self.observers:
            self.observers.append(callback)

    def remove_observer(self, callback: Callable[[str, str, Dict], None]) -> None:
        """Remueve un observer."""
        if callback in self.observers:
            self.observers.remove(callback)

    def _notify_observers(self, model_id: str, event_type: str, data: Dict) -> None:
        """Notifica a todos los observers de un evento."""
        for observer in self.observers:
            try:
                observer(model_id, event_type, data)
            except Exception as e:
                print(f"Error en observer del sync manager: {e}")

    def force_regenerate_all(self) -> Dict[str, Optional[str]]:
        """
        Fuerza regeneración de ASS para todos los modelos registrados.

        Returns:
            Dict con model_id -> ass_file_path (o None si falla)
        """
        results = {}

        for model_id in list(self.tracked_models.keys()):
            ass_file_path = self.get_ass_file_for_model(model_id, force_regenerate=True)
            results[model_id] = ass_file_path

        return results

    def cleanup_cache(self, force: bool = False) -> int:
        """
        Limpia archivos ASS obsoletos del cache.

        Args:
            force: Si es True, limpia todo el cache independiente del tiempo

        Returns:
            Número de archivos eliminados
        """
        current_time = time.time()
        files_deleted = 0

        with self._lock:
            to_remove = []

            for model_hash, ass_file_info in self.ass_file_cache.items():
                should_remove = False

                if force:
                    should_remove = True
                elif current_time - ass_file_info.last_used > self.cache_timeout:
                    should_remove = True
                elif not os.path.exists(ass_file_info.path):
                    should_remove = True

                if should_remove:
                    to_remove.append(model_hash)

                    # Intentar eliminar archivo
                    try:
                        if os.path.exists(ass_file_info.path):
                            os.remove(ass_file_info.path)
                            files_deleted += 1
                    except OSError:
                        pass  # Ignorar errores de eliminación

            # Remover del cache
            for model_hash in to_remove:
                del self.ass_file_cache[model_hash]

        return files_deleted

    def _start_cleanup_timer(self) -> None:
        """Inicia timer periódico para limpieza de cache."""

        def cleanup_periodically():
            self.cleanup_cache()
            # Programar próxima limpieza
            timer = threading.Timer(self.cache_timeout, cleanup_periodically)
            timer.daemon = True
            timer.start()

        # Iniciar primera limpieza
        timer = threading.Timer(self.cache_timeout, cleanup_periodically)
        timer.daemon = True
        timer.start()

    def get_cache_info(self) -> Dict[str, Any]:
        """
        Obtiene información del estado del cache.

        Returns:
            Dict con información del cache
        """
        with self._lock:
            cache_info = {
                "total_files": len(self.ass_file_cache),
                "tracked_models": len(self.tracked_models),
                "pending_regenerations": len(self.pending_regenerations),
                "files": [],
            }

            for model_hash, ass_file_info in self.ass_file_cache.items():
                file_info = {
                    "hash": model_hash,
                    "path": ass_file_info.path,
                    "exists": os.path.exists(ass_file_info.path),
                    "created_at": ass_file_info.created_at,
                    "last_used": ass_file_info.last_used,
                    "age_seconds": time.time() - ass_file_info.created_at,
                }
                cache_info["files"].append(file_info)

        return cache_info

    def shutdown(self) -> None:
        """Cierra el sync manager y limpia recursos."""
        # Cancelar todas las regeneraciones pendientes
        with self._lock:
            for timer in self.pending_regenerations.values():
                timer.cancel()
            self.pending_regenerations.clear()

        # Desregistrar todos los modelos
        for model_id in list(self.tracked_models.keys()):
            self.unregister_model(model_id)

        # Limpiar cache completamente
        self.cleanup_cache(force=True)

        # Notificar observers del shutdown
        for observer in self.observers:
            try:
                observer("*", "sync_manager_shutdown", {})
            except Exception:
                pass

        self.observers.clear()


# Instancia global singleton (opcional)
_global_sync_manager: Optional[ASS_SyncManager] = None


def get_global_sync_manager() -> ASS_SyncManager:
    """Obtiene la instancia global del sync manager."""
    global _global_sync_manager
    if _global_sync_manager is None:
        _global_sync_manager = ASS_SyncManager()
    return _global_sync_manager


def shutdown_global_sync_manager() -> None:
    """Cierra la instancia global del sync manager."""
    global _global_sync_manager
    if _global_sync_manager is not None:
        _global_sync_manager.shutdown()
        _global_sync_manager = None
