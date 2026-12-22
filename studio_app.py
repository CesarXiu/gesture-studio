"""Gesture Studio desktop application launcher.

    .\\.venv\\Scripts\\pythonw.exe studio_app.py     (without a console window)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from gesture_studio.ui.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
