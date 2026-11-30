"""Tests for the Android-specific parts: runner flags, progress hooks, config."""

from __future__ import annotations

import os
import sys

from core import config
from core.android_runner import adapt_for_missing_ffmpeg, strip_process_flags
from core.progress import progress_from_hook
from core.runner import DownloadRunner, create_runner
from core.ytdlp_env import ytdlp_available, ytdlp_version


def test_strip_process_flags_drops_console_only_options():
    argv = [
        "yt-dlp",
        "--newline",
        "--no-color",
        "--encoding",
        "utf-8",
        "--progress-template",
        "download:__YTDLP_PROGRESS__%(progress)j",
        "-o",
        "%(title)s.%(ext)s",
        "https://example.com/video",
    ]
    assert strip_process_flags(argv) == [
        "yt-dlp",
        "-o",
        "%(title)s.%(ext)s",
        "https://example.com/video",
    ]


def test_adapt_without_ffmpeg_uses_a_progressive_stream():
    argv = [
        "--newline",
        "-o",
        "/tmp/%(title)s.%(ext)s",
        "-S",
        "res:1080",
        "--merge-output-format",
        "mkv",
        "--embed-metadata",
        "--sponsorblock-remove",
        "sponsor",
        "--no-playlist",
        "https://example.com/video",
    ]
    adapted = adapt_for_missing_ffmpeg(argv)
    assert adapted[-2:] == ["-f", "b[ext=mp4]/b"]
    assert "--merge-output-format" not in adapted
    assert "--embed-metadata" not in adapted
    assert "--sponsorblock-remove" not in adapted
    assert "res:1080" not in adapted
    assert "--no-playlist" in adapted
    assert "https://example.com/video" in adapted


def test_adapt_without_ffmpeg_keeps_audio_download_as_is():
    argv = ["-x", "--audio-format", "mp3", "-f", "bestaudio/best", "URL"]
    adapted = adapt_for_missing_ffmpeg(argv)
    assert "-x" not in adapted
    assert "--audio-format" not in adapted
    assert "mp3" not in adapted
    # No video format is forced: yt-dlp keeps the best audio-only stream.
    assert "-f" not in adapted


def test_progress_from_hook_reports_percent_and_speed():
    update = progress_from_hook(
        {
            "status": "downloading",
            "downloaded_bytes": 50,
            "total_bytes": 200,
            "speed": 1024 * 1024,
            "eta": 90,
            "filename": "/tmp/video.webm",
            "info_dict": {"title": "Demo"},
        }
    )
    assert update.percent == 25.0
    assert update.speed == "1.0 MiB/s"
    assert update.eta == "01:30"
    assert update.total == "200 B"
    assert update.filename == "/tmp/video.webm"
    assert update.title == "Demo"
    assert update.stage == "Downloading"


def test_progress_from_hook_finished_is_complete():
    update = progress_from_hook({"status": "finished", "info_dict": {"title": "T"}})
    assert update.percent == 100.0
    assert update.stage == "Finished"
    assert update.title == "T"


def test_progress_from_hook_tolerates_garbage():
    assert progress_from_hook(None).percent is None
    assert progress_from_hook({"total_bytes": 0, "downloaded_bytes": 10}).percent is None


def test_desktop_runner_is_used_off_android():
    runner = create_runner()
    assert isinstance(runner, DownloadRunner)


def test_android_runner_is_used_on_android(monkeypatch):
    from core.android_runner import AndroidRunner

    monkeypatch.setattr("core.runner.is_android", lambda: True)
    runner = create_runner()
    assert isinstance(runner, AndroidRunner)
    assert runner.is_running is False
    assert runner.cancelled is False


def test_android_detection_is_false_on_desktop():
    if sys.platform == "android":
        return
    assert config.is_android() is False
    assert config.android_native_lib_dir() == ""


def test_android_private_dir_falls_back_to_home(monkeypatch):
    monkeypatch.delenv("ANDROID_PRIVATE", raising=False)
    monkeypatch.delenv("ANDROID_APP_PATH", raising=False)
    assert config.android_private_dir() == os.path.expanduser("~")


def test_android_private_dir_prefers_p4a_variable(monkeypatch, tmp_path):
    monkeypatch.setenv("ANDROID_PRIVATE", str(tmp_path))
    assert config.android_private_dir() == str(tmp_path)


def test_bundled_ytdlp_helpers_are_import_safe():
    # yt-dlp is not installed in the desktop test environment; the helpers must
    # simply report that instead of raising.
    assert isinstance(ytdlp_available(), bool)
    assert isinstance(ytdlp_version(), str)
