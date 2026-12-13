"""Check that the rules run with no lxml, as they must on the phone.

lxml is blocked, the stand-in is installed, then the phase 4 play-through runs.
Run from the fork root:

    KIVY_NO_ARGS=1 python tests/phase5_no_lxml.py
"""

from __future__ import annotations

import importlib.abc
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class BlockLxml(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name == "lxml" or name.startswith("lxml."):
            raise ImportError("lxml is blocked for this test")
        return None


sys.meta_path.insert(0, BlockLxml())

from app import xmlcompat  # noqa: E402

assert xmlcompat.installed, "the stand-in did not install"
from lxml import etree  # noqa: E402

assert hasattr(etree.Element, "xpath"), "elements have no xpath"

runpy.run_path(str(ROOT / "tests" / "phase4_interactive.py"), run_name="__main__")
