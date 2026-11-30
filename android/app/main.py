"""Android entry point for the yt-dlp GUI.

python-for-android starts ``main.py`` from the packaged source directory. The
desktop entry point stays in ``yt_dlp_gui_qt.py`` so Windows builds are
unaffected; ``android/build.sh`` copies the shared packages next to this file
and vendors the pure-Python dependencies into ``vendor/``.
"""

from __future__ import annotations

import os
import sys


def _add_vendored_packages() -> None:
    """Make ``vendor/`` importable before the application modules are loaded."""
    here = os.path.dirname(os.path.abspath(__file__))
    for name in ("vendor", "vendor/lib"):
        path = os.path.join(here, name)
        if os.path.isdir(path) and path not in sys.path:
            sys.path.insert(0, path)


def main() -> int:
    _add_vendored_packages()

    from yt_dlp_gui_qt import main as run_app

    return run_app()


if __name__ == "__main__":
    sys.exit(main())
