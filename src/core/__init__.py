"""Core functionality for EasyKaraoke - ASS System Only (Fase 5)"""

# ASS System imports (Fase 5: Solo sistema ASS)
from .ass_subtitle_generator import (
    ASS_SubtitleGenerator,
    ASS_GenerationError,
    ASS_StyleConfig,
    ASS_KaraokeGenerator,
    WordEffectConfig,
    KaraokeEffectType,
    generate_karaoke_ass_from_model,
)
from .ass_sync_manager import (
    ASS_SyncManager,
    ASS_FileInfo,
    get_global_sync_manager,
)
from .ffmpeg_ass_video_generator import (
    FFmpeg_ASS_VideoGenerator,
    FFmpegConfig,
    FFmpegError,
)
from .preview_generator_ass import (
    PreviewGenerator_ASS,
    PreviewGeneratorError,
    create_preview_generator,
)
from .video_component_renderer import (
    VideoComponentRenderer,
    VideoComponentRendererError,
)

__all__ = [
    # ASS Subtitle Generation
    "ASS_SubtitleGenerator",
    "ASS_GenerationError", 
    "ASS_StyleConfig",
    "ASS_KaraokeGenerator",
    "WordEffectConfig",
    "KaraokeEffectType",
    "generate_karaoke_ass_from_model",
    
    # ASS Sync Management
    "ASS_SyncManager",
    "ASS_FileInfo", 
    "get_global_sync_manager",
    
    # FFmpeg ASS Video Generation
    "FFmpeg_ASS_VideoGenerator",
    "FFmpegConfig",
    "FFmpegError",
    
    # ASS Preview Generation
    "PreviewGenerator_ASS",
    "PreviewGeneratorError",
    "create_preview_generator",
    
    # Video Component (legacy support)
    "VideoComponentRenderer",
    "VideoComponentRendererError",
]
