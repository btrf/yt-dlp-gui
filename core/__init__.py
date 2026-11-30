"""Framework-agnostic core of yt-dlp GUI.

Nothing in this package imports Qt except :mod:`core.runner`, which uses
``QProcess`` to drive the downloader without blocking the UI thread, and
:mod:`core.android_runner`, which runs yt-dlp in-process on Android. Both get
Qt through :mod:`qtcompat`.
"""
