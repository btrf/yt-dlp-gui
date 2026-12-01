"""In-process yt-dlp runner used by the Android build.

Android apps cannot rely on a bundled ``yt-dlp`` executable (Qt's QProcess is
not available there and modern Android forbids executing files from the app's
data directory), so the APK ships yt-dlp as a Python package and this runner
drives it through its public API on a worker thread.

The public surface mirrors :class:`core.runner.DownloadRunner`, so the window
code does not care which one it gets.
"""

from __future__ import annotations

import time

from qtcompat.QtCore import QObject, QThread, pyqtSignal

from .file_log import FileLog
from .progress import progress_from_hook

# Flags that only make sense when yt-dlp writes to a console. The API has
# native equivalents (hooks and a logger), so they are dropped from the argv.
_FLAGS_WITH_VALUE = ("--encoding", "--progress-template")
_FLAGS_WITHOUT_VALUE = ("--newline", "--no-color")

_EMIT_INTERVAL_S = 0.1


class _Cancelled(Exception):
    """Raised inside a progress hook to abort a download."""


def split_parsed_options(parsed: object) -> tuple[dict, list[str]]:
    """Split a ``yt_dlp.parse_options`` result into options and URLs.

    yt-dlp 2026.10 changed the return value from a ``(parser, opts, urls)``
    tuple to a ``ParsedOptions`` namedtuple that also carries ``ydl_opts``, the
    mapping ``YoutubeDL`` expects (``opts`` itself is now only a namespace for
    the command-line side). Both shapes are accepted so the APK keeps working
    when the bundled yt-dlp moves in either direction.
    """
    urls = getattr(parsed, "urls", None)
    ydl_opts = getattr(parsed, "ydl_opts", None)
    if isinstance(ydl_opts, dict):
        return dict(ydl_opts), [str(url) for url in (urls or [])]
    if urls is not None:
        return _as_options_dict(getattr(parsed, "options", None)), [
            str(url) for url in urls or []
        ]
    _parser, opts, legacy_urls = parsed  # type: ignore[misc]
    return _as_options_dict(opts), [str(url) for url in legacy_urls or []]


def _as_options_dict(opts: object) -> dict:
    if isinstance(opts, dict):
        return dict(opts)
    return dict(vars(opts))


def strip_process_flags(argv: list[str]) -> list[str]:
    """Drop console-only flags from a command built by ``build_command``."""
    result: list[str] = []
    skip_value = False
    for arg in argv:
        if skip_value:
            skip_value = False
            continue
        if arg in _FLAGS_WITH_VALUE:
            skip_value = True
            continue
        if arg in _FLAGS_WITHOUT_VALUE:
            continue
        result.append(arg)
    return result


# Post-processing that needs an ffmpeg binary: merging separate video/audio
# streams, extracting audio, embedding metadata/thumbnails, SponsorBlock cuts.
_FFMPEG_FLAGS_WITH_VALUE = (
    "--merge-output-format",
    "--audio-format",
    "--remux-video",
    "--recode-video",
    "--convert-subs",
    "--convert-thumbnails",
    "--sponsorblock-remove",
    "--postprocessor-args",
    "--ppa",
)
_FFMPEG_FLAGS_WITHOUT_VALUE = (
    "-x",
    "--extract-audio",
    "--embed-metadata",
    "--embed-subs",
    "--embed-thumbnail",
    "--add-metadata",
)

# Progressive ("muxed") streams need no ffmpeg. MP4 first so phones can play
# the result without extra codecs.
_PROGRESSIVE_FORMAT = "b[ext=mp4]/b"

# Without a JavaScript runtime YouTube serves only separate video and audio
# streams to its default clients, so ``b`` matches nothing. The ``android``
# client still returns the muxed 360p ``18`` format over plain https, which is
# the only complete download available without ffmpeg (``android_vr`` has the
# same format but needs a PO token and answers 403).
_ANDROID_CLIENT_ARGS = "youtube:player_client=android"


def adapt_for_missing_ffmpeg(argv: list[str]) -> list[str]:
    """Remove post-processing that cannot work without an ffmpeg binary.

    High-resolution YouTube videos are served as separate video and audio
    streams, which yt-dlp can only join with ffmpeg. Without it the download
    falls back to a single progressive stream instead of failing at the merge
    step.
    """
    wants_video = not any(arg in ("-x", "--extract-audio") for arg in argv)
    result: list[str] = []
    skip_value = False
    for arg in argv:
        if skip_value:
            skip_value = False
            continue
        if arg in _FFMPEG_FLAGS_WITH_VALUE:
            skip_value = True
            continue
        if arg in _FFMPEG_FLAGS_WITHOUT_VALUE:
            continue
        result.append(arg)
    # ``-S``/``-f`` decide which streams are picked. Sorting prefers separate
    # streams, so replace the format selection with a progressive one.
    cleaned: list[str] = []
    index = 0
    while index < len(result):
        arg = result[index]
        if arg in ("-S", "--format-sort", "-f", "--format"):
            index += 2
            continue
        cleaned.append(arg)
        index += 1
    if wants_video:
        cleaned.extend(["-f", _PROGRESSIVE_FORMAT])
        if not any(arg == "--extractor-args" for arg in cleaned):
            cleaned.extend(["--extractor-args", _ANDROID_CLIENT_ARGS])
    return cleaned


def parse_command(yt_dlp_module: object, argv: list[str]) -> tuple[dict, list[str]]:
    """Run ``yt_dlp.parse_options`` on an argv built by ``build_command``.

    ``build_command`` starts the list with the executable name. yt-dlp 2026.10
    switched ``parse_options`` to accept arguments only (earlier releases
    dropped the program name themselves), so the first entry is trimmed here
    and older releases get the untrimmed command line back.
    """
    has_executable = bool(argv) and not argv[0].startswith("-")
    args = argv[1:] if has_executable else list(argv)
    parsed = yt_dlp_module.parse_options(args)
    if hasattr(parsed, "ydl_opts"):
        return split_parsed_options(parsed)
    return split_parsed_options(yt_dlp_module.parse_options(list(argv)))


class _Worker(QThread):
    """Runs one ``yt_dlp.YoutubeDL`` session and reports through signals."""

    progress = pyqtSignal(object)  # ProgressUpdate
    log = pyqtSignal(str)
    title = pyqtSignal(str)
    done = pyqtSignal(int, bool)  # exit code, cancelled

    def __init__(self, argv: list[str], file_log: FileLog | None, parent=None) -> None:
        super().__init__(parent)
        argv = strip_process_flags(argv)
        # ``build_command`` only passes ``--ffmpeg-location`` when an ffmpeg
        # binary was found, so its absence means post-processing must go.
        self._no_ffmpeg = not any(arg == "--ffmpeg-location" for arg in argv)
        if self._no_ffmpeg:
            argv = adapt_for_missing_ffmpeg(argv)
        self._argv = argv
        self._file_log = file_log
        self._cancelled = False
        self._last_title = ""
        self._last_emit = 0.0

    # --- called from the UI thread --------------------------------------
    def cancel(self) -> None:
        self._cancelled = True

    # --- worker thread ---------------------------------------------------
    def run(self) -> None:  # noqa: D401 - QThread API
        code = 0
        cancelled = False
        try:
            import yt_dlp

            if self._no_ffmpeg:
                self._emit_log(
                    "ffmpeg not found: using a single progressive stream "
                    "(no merging, no audio conversion)"
                )
            opts, urls = parse_command(yt_dlp, self._argv)
            opts["logger"] = _Logger(self)
            opts["progress_hooks"] = [self._on_progress]
            opts["noprogress"] = True
            if not urls:
                self._emit_log("yt-dlp: no URL given")
                self.done.emit(1, False)
                return
            with yt_dlp.YoutubeDL(opts) as ydl:
                code = int(ydl.download(urls) or 0)
        except _Cancelled:
            cancelled = True
            code = 1
        except BaseException as exc:  # noqa: BLE001 - report anything to the UI
            if self._cancelled:
                cancelled = True
            code = 1
            self._emit_log(f"{type(exc).__name__}: {exc}")
        finally:
            self.done.emit(code, cancelled)

    def _on_progress(self, data: dict) -> None:
        if self._cancelled:
            raise _Cancelled()
        update = progress_from_hook(data)
        if update.title and update.title != self._last_title:
            self._last_title = update.title
            self.title.emit(update.title)
        now = time.monotonic()
        if update.stage != "Finished" and now - self._last_emit < _EMIT_INTERVAL_S:
            return
        self._last_emit = now
        self.progress.emit(update)

    def _emit_log(self, message: str) -> None:
        text = str(message).rstrip()
        if not text:
            return
        if self._file_log is not None:
            self._file_log.write(text)
        self.log.emit(text)


class _Logger:
    """yt-dlp logger adapter (see ``YoutubeDL``'s ``logger`` parameter)."""

    def __init__(self, worker: _Worker) -> None:
        self._worker = worker

    def debug(self, message: str) -> None:
        # yt-dlp prefixes real debug output with "[debug] "; the rest is the
        # ordinary console output users expect to see in the log panel.
        if str(message).startswith("[debug] "):
            return
        self._worker._emit_log(message)

    def info(self, message: str) -> None:
        self._worker._emit_log(message)

    def warning(self, message: str) -> None:
        self._worker._emit_log(f"WARNING: {message}")

    def error(self, message: str) -> None:
        self._worker._emit_log(f"ERROR: {message}")


class AndroidRunner(QObject):
    """Drop-in replacement for ``DownloadRunner`` on Android."""

    progress = pyqtSignal(object)
    log = pyqtSignal(str)
    title = pyqtSignal(str)
    finished = pyqtSignal(int, bool)

    def __init__(self, file_log: FileLog | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._file_log = file_log
        self._worker: _Worker | None = None
        self._cancelled = False

    @property
    def is_running(self) -> bool:
        return self._worker is not None and self._worker.isRunning()

    @property
    def cancelled(self) -> bool:
        return self._cancelled

    def start(self, command: list[str]) -> bool:
        if not command or self.is_running:
            return False
        try:
            import yt_dlp  # noqa: F401 - fail fast when the package is missing
        except ImportError as exc:
            self.log.emit(f"yt-dlp is not available: {exc}")
            self.finished.emit(-1, False)
            return False

        self._cancelled = False
        worker = _Worker(command[1:], self._file_log, self)
        worker.progress.connect(self.progress)
        worker.log.connect(self.log)
        worker.title.connect(self.title)
        worker.done.connect(self._on_done)
        self._worker = worker
        worker.start()
        return True

    def cancel(self) -> None:
        if not self.is_running or self._cancelled:
            return
        self._cancelled = True
        self.log.emit("Stopping download...")
        if self._worker is not None:
            self._worker.cancel()

    def stop_and_wait(self, timeout_ms: int = 3000) -> None:
        worker = self._worker
        if worker is None:
            return
        self._cancelled = True
        worker.cancel()
        if worker.wait(timeout_ms):
            # The queued ``done`` signal is ignored by ``_on_done``.
            self._worker = None

    def _on_done(self, exit_code: int, cancelled: bool) -> None:
        worker = self._worker
        if worker is None:
            # ``stop_and_wait`` already finished this session; the queued
            # signal must not report it twice.
            return
        self._worker = None
        self._cancelled = self._cancelled or cancelled
        worker.deleteLater()
        self.finished.emit(exit_code, self._cancelled)
