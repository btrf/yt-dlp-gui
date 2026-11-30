"""Re-export ``QtTest`` from the active binding (test helper only)."""

from ._binding import BINDING

if BINDING == "PySide6":  # pragma: no cover - exercised by the Android build
    from PySide6 import QtTest as _qt
else:  # pragma: no cover - default desktop build
    from PyQt6 import QtTest as _qt

globals().update({name: getattr(_qt, name) for name in dir(_qt) if not name.startswith("_")})
