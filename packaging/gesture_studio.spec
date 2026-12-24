# PyInstaller spec for the Gesture Studio desktop app (one folder, no console).
#   .\.venv\Scripts\python.exe -m PyInstaller packaging\gesture_studio.spec --noconfirm
# Output: dist\GestureStudio\GestureStudio.exe (+ _internal\). See tools\build_release.ps1.
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src"

datas = [
    (str(SRC / "gesture_studio" / "ui" / "qml"), "gesture_studio/ui/qml"),
    (str(ROOT / "models"), "models"),
    (str(ROOT / "assets"), "assets"),
]
datas += collect_data_files("mediapipe", excludes=["**/*.py", "**/*.pyc"])
binaries = collect_dynamic_libs("mediapipe") + collect_dynamic_libs("pyvirtualcam")

a = Analysis(
    [str(ROOT / "studio_app.py")],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=["websocket"],
    excludes=["tkinter", "IPython", "pytest", "PyQt5", "PyQt6"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="GestureStudio",
    icon=str(ROOT / "assets" / "gesture-studio.ico"),
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="GestureStudio", upx=False)
