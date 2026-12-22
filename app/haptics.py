"""Short vibrations for taps on an Android phone.

One place triggers haptics, so any screen only calls:

    from app import haptics
    haptics.tap()

A desktop, a phone without a vibrator, or a missing VIBRATE permission gives
silence: no caller has to guard its call.
"""

from __future__ import annotations

# (vibrator, VibrationEffect class or None) once Android answers, else False.
_CACHE = None

# A 16 ms burst is below the spin-up time of many phone motors, so it can
# feel like nothing. These are short but clearly felt.
DURATIONS = {"tap": 30, "back": 42, "play": 42, "claim": 55}
# 1..255 on phones with amplitude control; ignored on the others.
AMPLITUDE = 200


def _android():
    """The vibrator of this Android phone, or False when there is none."""
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    try:
        from kivy.utils import platform

        if platform != "android":
            _CACHE = False
            return _CACHE
        from jnius import autoclass, cast

        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        vibrator = None
        # Android 12+ moved the vibrator behind VibratorManager. The old
        # service name still works on most phones; try both.
        try:
            manager = activity.getSystemService("vibrator_manager")
            if manager is not None:
                vibrator = manager.getDefaultVibrator()
        except Exception:
            vibrator = None
        if vibrator is None:
            raw = activity.getSystemService("vibrator")
            if raw is None:
                _CACHE = False
                return _CACHE
            vibrator = cast("android.os.Vibrator", raw)
        if not vibrator.hasVibrator():
            _CACHE = False
            return _CACHE
        effect_cls = None
        try:
            effect_cls = autoclass("android.os.VibrationEffect")
        except Exception:
            effect_cls = None
        _CACHE = (vibrator, effect_cls)
    except Exception as exc:
        print(f"[haptics] vibrator unavailable: {exc}")
        _CACHE = False
    return _CACHE


def _feedback() -> None:
    """Fallback: ask the window for a keyboard tap haptic."""
    try:
        from jnius import autoclass

        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        view = activity.getWindow().getDecorView()
        constants = autoclass("android.view.HapticFeedbackConstants")
        view.performHapticFeedback(constants.KEYBOARD_TAP)
    except Exception as exc:
        print(f"[haptics] feedback failed: {exc}")


def vibrate(pattern: str = "tap", duration_ms: int | None = None) -> None:
    """Vibrate for one short pattern. Never raises."""
    info = _android()
    if not info:
        return
    vibrator, effect_cls = info
    milliseconds = int(
        duration_ms
        if duration_ms is not None
        else DURATIONS.get(str(pattern), DURATIONS["tap"])
    )
    try:
        if effect_cls is not None:
            try:
                vibrator.vibrate(
                    effect_cls.createOneShot(milliseconds, AMPLITUDE)
                )
                return
            except Exception as exc:
                print(f"[haptics] effect failed, using plain vibrate: {exc}")
        vibrator.vibrate(milliseconds)
    except Exception as exc:
        print(f"[haptics] vibrate failed: {exc}")
        _feedback()


def tap() -> None:
    """A light tick for a button press."""
    vibrate("tap")


def back() -> None:
    """A slightly firmer tick for the back key."""
    vibrate("back")


def play(rarity: str = "") -> None:
    """A card-play buzz that grows with rarity: S+ strongest."""
    rank = str(rarity or "").upper()
    if rank == "S+":
        vibrate("claim", 70)
    elif rank == "S":
        vibrate("claim", 55)
    elif rank == "A":
        vibrate("play", 42)
    else:
        vibrate("tap", 30)
