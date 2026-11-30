"""Choose the Qt for Python binding used by the application.

Desktop builds keep using PyQt6. Android builds use PySide6 because it is the
only Qt for Python binding that ships wheels for Android. The choice can be
forced with ``YTDLP_GUI_QT_BINDING=PySide6`` (used by the Android build and by
the test suite when it runs on a machine without PyQt6).
"""

from __future__ import annotations

import importlib
import os
import sys

DESKTOP_BINDING = "PyQt6"
ANDROID_BINDING = "PySide6"
BINDING_ENV = "YTDLP_GUI_QT_BINDING"


def is_android() -> bool:
    """True when running inside an Android APK (python-for-android)."""
    return sys.platform == "android" or "ANDROID_ARGUMENT" in os.environ


def selected_binding() -> str:
    requested = os.environ.get(BINDING_ENV, "").strip()
    if requested:
        return requested
    if is_android():
        return ANDROID_BINDING
    try:
        importlib.import_module(DESKTOP_BINDING)
    except ImportError:
        return ANDROID_BINDING
    return DESKTOP_BINDING


BINDING = selected_binding()


def reexport(module_name: str) -> dict[str, object]:
    """Return every public name of ``<binding>.<module_name>``."""
    module = importlib.import_module(f"{BINDING}.{module_name}")
    return {name: getattr(module, name) for name in dir(module) if not name.startswith("_")}
