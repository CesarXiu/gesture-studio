"""Well-known locations used by the engine."""

import os
import sys
from pathlib import Path

# True inside the packaged app (PyInstaller); data files then live next to the
# bundled modules (sys._MEIPASS) instead of the repository root.
FROZEN = bool(getattr(sys, "frozen", False))
# repo root: src/gesture_studio/paths.py -> parents[2]
ROOT = Path(sys._MEIPASS) if FROZEN else Path(__file__).resolve().parents[2]
MODELS = ROOT / "models"
MEMES = ROOT / "memes"
ASSETS = ROOT / "assets"
LOGO = ASSETS / "logo.png"

HAND_MODEL = MODELS / "hand_landmarker.task"
FACE_MODEL = MODELS / "face_landmarker.task"


def user_data_dir() -> Path:
    """Per-user data directory (``%LOCALAPPDATA%\\GestureStudio`` on Windows)."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "GestureStudio"
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "gesture-studio"


def default_settings_path() -> Path:
    return user_data_dir() / "settings.json"
