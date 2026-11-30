"""Detect the yt-dlp package bundled into the Android APK.

On desktop yt-dlp is an executable next to the app and its version is read by
running ``yt-dlp --version``. On Android it is imported as a Python package,
so the version comes from the package metadata instead.
"""

from __future__ import annotations


def ytdlp_available() -> bool:
    try:
        import yt_dlp  # noqa: F401
    except ImportError:
        return False
    return True


def ytdlp_version() -> str:
    try:
        from yt_dlp.version import __version__
    except ImportError:
        return ""
    return str(__version__ or "")
