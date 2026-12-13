"""Entry point for the Android build.

buildozer runs ``main.py`` from the packaged folder, so this file only forwards
to the real app. On a desktop, ``python app/main.py`` still works as before.
"""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app.main import QueensApp, _parse_shot  # noqa: E402

if __name__ == "__main__":
    QueensApp(shot=_parse_shot(sys.argv)).run()
