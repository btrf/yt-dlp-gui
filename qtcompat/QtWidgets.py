"""Re-export ``QtWidgets`` from the active binding (see :mod:`qtcompat.QtCore`)."""

from ._binding import BINDING

if BINDING == "PySide6":  # pragma: no cover - exercised by the Android build
    from PySide6 import QtWidgets as _qt
else:  # pragma: no cover - default desktop build
    from PyQt6 import QtWidgets as _qt

globals().update({name: getattr(_qt, name) for name in dir(_qt) if not name.startswith("_")})
