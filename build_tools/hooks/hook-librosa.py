# PyInstaller hook for librosa
# This hook ensures all librosa dependencies are included

from PyInstaller.utils.hooks import collect_all, collect_data_files

datas, binaries, hiddenimports = collect_all("librosa")

# Collect data files from librosa
datas += collect_data_files("librosa")

# Additional hidden imports
hiddenimports += [
    "librosa.core",
    "librosa.feature",
    "librosa.onset",
    "librosa.util",
    "scipy.signal",
    "scipy.ndimage",
    "numba",
    "soundfile",
]
