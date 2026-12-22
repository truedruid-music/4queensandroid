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

DURATIONS = {"tap": 16, "back": 28, "claim": 36}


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
        Context = autoclass("android.content.Context")
        Build = autoclass("android.os.Build")
        vibrator = cast(
            "android.os.Vibrator",
            activity.getSystemService(Context.VIBRATOR_SERVICE),
        )
        if vibrator is None or not vibrator.hasVibrator():
            _CACHE = False
            return _CACHE
        effect_cls = None
        if int(Build.VERSION.SDK_INT) >= 26:
            effect_cls = autoclass("android.os.VibrationEffect")
        _CACHE = (vibrator, effect_cls)
    except Exception as exc:
        print(f"[haptics] vibrator unavailable: {exc}")
        _CACHE = False
    return _CACHE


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
            # API 26+ needs a VibrationEffect; -1 is the default strength.
            vibrator.vibrate(effect_cls.createOneShot(milliseconds, -1))
        else:
            vibrator.vibrate(milliseconds)
    except Exception as exc:
        print(f"[haptics] vibrate failed: {exc}")


def tap() -> None:
    """A light tick for a button press."""
    vibrate("tap")


def back() -> None:
    """A slightly firmer tick for the back key."""
    vibrate("back")
