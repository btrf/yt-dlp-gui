"""Re-export ``QtCore`` from the active binding.

Both imports are written out explicitly (instead of using ``importlib``) so
that PyInstaller sees them and bundles the Qt modules into the desktop exe.
Only one branch runs: :data:`BINDING` is fixed at import time.
"""

from ._binding import BINDING

if BINDING == "PySide6":  # pragma: no cover - exercised by the Android build
    from PySide6 import QtCore as _qt
    from PySide6.QtCore import Property as pyqtProperty
    from PySide6.QtCore import Signal as pyqtSignal
    from PySide6.QtCore import Slot as pyqtSlot
else:  # pragma: no cover - default desktop build
    from PyQt6 import QtCore as _qt
    from PyQt6.QtCore import pyqtProperty, pyqtSignal, pyqtSlot

globals().update({name: getattr(_qt, name) for name in dir(_qt) if not name.startswith("_")})
