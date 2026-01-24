"""Core functionality for EasyKaraoke"""

from .opengl_renderer import OpenGLRendererError, OpenGLTextRenderer

__all__ = [
    "OpenGLTextRenderer",
    "OpenGLRendererError",
]
