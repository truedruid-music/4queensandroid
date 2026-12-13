"""Phase 1 check: the rules run with no Kivy widgets.

Two parts:

1. In this process: install the headless stubs, import the rules, and prove that
   no widget module and no window was ever loaded.
2. In a child process: play one full AI-vs-AI match through the same stubs and
   prove it reaches an end state.

Run from the fork root:

    KIVY_NO_ARGS=1 PYTHONPATH=engine python tests/phase1_no_widgets.py
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def part_one() -> None:
    from engine import headless_modals

    modals = headless_modals.install()

    import ingame_context  # noqa: F401  imports the rules chain
    import card  # noqa: F401
    import ai_opponent  # noqa: F401
    import modal_example

    assert modal_example.Modal_Helper is headless_modals.HeadlessModals, \
        "modal_example was not replaced"
    assert "kivy.uix.widget" not in sys.modules, \
        "a Kivy widget module was imported"
    assert type(sys.modules["kivy.core.window"].Window).__name__ == "_FakeWindow", \
        "the real Kivy window was imported"

    from engine import facade

    match = facade.start_match("200", "201", seed=11)
    state = match.state()
    assert state["phase"] != "", "state() returned no phase"
    assert state["prompts"] == 0, "prompts arrived before the match started"
    print(f"[part 1] rules imported with no widgets; state={state['phase']}")
    print(f"[part 1] modal helper is {modal_example.Modal_Helper.__name__}")
    del modals


def part_two() -> None:
    code = (
        "from engine import headless_modals; headless_modals.install();"
        "import runpy; runpy.run_path('tests/ai_sim_runner.py', run_name='__main__')"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = "engine"
    env["KIVY_NO_ARGS"] = "1"
    cmd = [
        sys.executable, "-u", "-c", code,
        "--deck-a", "200", "--deck-b", "201", "--games", "1",
    ]
    result = subprocess.run(
        cmd, cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=600,
    )
    out = (result.stdout or "") + (result.stderr or "")
    if result.returncode != 0:
        print(out[-2000:])
        raise SystemExit(f"[part 2] harness exited with {result.returncode}")
    if "ended" not in out.lower():
        print(out[-2000:])
        raise SystemExit("[part 2] no match end reported")
    if "Kivy" in out and "No event listeners" in out:
        raise SystemExit("[part 2] a Kivy window was created")
    for line in out.splitlines():
        if "Match ended" in line or "winner" in line.lower():
            print(f"[part 2] {line.strip()}")
            break


if __name__ == "__main__":
    part_one()
    part_two()
    print("PHASE 1 OK: a full match ran with no Kivy widgets")
