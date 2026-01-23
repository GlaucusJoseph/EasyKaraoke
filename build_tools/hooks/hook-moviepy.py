# PyInstaller hook for moviepy
# This hook ensures all moviepy dependencies are included

from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = collect_all("moviepy")

# Additional hidden imports that might be missed
hiddenimports += [
    "moviepy.video.io.VideoFileClip",
    "moviepy.video.VideoClip",
    "moviepy.audio.AudioClip",
    "moviepy.audio.io.AudioFileClip",
    "moviepy.video.compositing.CompositeVideoClip",
    "moviepy.video.VideoClip.ColorClip",
    "moviepy.video.VideoClip.TextClip",
]
