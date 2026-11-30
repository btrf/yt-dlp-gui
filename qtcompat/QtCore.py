"""Re-export ``QtCore`` from the active binding."""

from ._binding import BINDING, reexport

globals().update(reexport("QtCore"))

if BINDING == "PySide6":  # pragma: no cover - exercised by the Android build
    from PySide6.QtCore import Property as pyqtProperty
    from PySide6.QtCore import Signal as pyqtSignal
    from PySide6.QtCore import Slot as pyqtSlot
else:  # pragma: no cover - default desktop build
    from PyQt6.QtCore import pyqtProperty, pyqtSignal, pyqtSlot
