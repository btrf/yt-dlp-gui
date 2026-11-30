"""Thin Qt binding compatibility layer.

Import Qt classes from here instead of ``PyQt6`` so the same code runs on
desktop (PyQt6) and Android (PySide6)::

    from qtcompat.QtWidgets import QApplication, QPushButton
    from qtcompat.QtCore import QObject, pyqtSignal

The submodules mirror Qt's own module layout. ``BINDING`` tells which binding
is active, which is useful for the rare places where the two differ.
"""

from ._binding import BINDING, BINDING_ENV, is_android

__all__ = ["BINDING", "BINDING_ENV", "is_android"]
