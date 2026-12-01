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
    fmt_index = adapted.index("-f")
    assert adapted[fmt_index + 1] == "b[ext=mp4]/b"
    args_index = adapted.index("--extractor-args")
    assert adapted[args_index + 1] == "youtube:player_client=android"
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
    assert "--extractor-args" not in adapted


def test_split_parsed_options_accepts_ytdlp_2026_namedtuple():
    from collections import namedtuple

    from core.android_runner import split_parsed_options

    # yt-dlp >= 2026.10: (parser, options, urls, ydl_opts)
    parsed = namedtuple("ParsedOptions", "parser options urls ydl_opts")(
        object(), object(), ["https://example.com/video"], {"format": "b"}
    )
    opts, urls = split_parsed_options(parsed)
    assert opts == {"format": "b"}
    assert urls == ["https://example.com/video"]
    # A copy is returned so adding hooks cannot leak into the parsed record.
    opts["logger"] = "hook"
    assert parsed.ydl_opts == {"format": "b"}


def test_split_parsed_options_accepts_legacy_tuple():
    from types import SimpleNamespace

    from core.android_runner import split_parsed_options

    # Older yt-dlp: (parser, opts, urls), where opts is already the dict.
    opts, urls = split_parsed_options(
        (object(), {"format": "b"}, ("https://example.com/video",))
    )
    assert opts == {"format": "b"}
    assert urls == ["https://example.com/video"]

    # A namespace is accepted too, in case a wrapper returns one.
    opts, urls = split_parsed_options((object(), SimpleNamespace(format="b"), []))
    assert opts == {"format": "b"}
    assert urls == []


def test_parse_command_drops_the_executable_for_new_ytdlp():
    from collections import namedtuple

    from core.android_runner import parse_command

    class Module:
        def __init__(self):
            self.calls = []

        def parse_options(self, argv):
            self.calls.append(list(argv))
            return namedtuple("ParsedOptions", "parser options urls ydl_opts")(
                object(), object(), ["URL"], {"format": "b"}
            )

    module = Module()
    opts, urls = parse_command(module, ["yt-dlp", "-o", "out.%(ext)s", "URL"])
    assert module.calls == [["-o", "out.%(ext)s", "URL"]]
    assert urls == ["URL"]
    assert opts == {"format": "b"}


def test_parse_command_keeps_the_executable_for_legacy_ytdlp():
    from core.android_runner import parse_command

    class Module:
        def __init__(self):
            self.calls = []

        def parse_options(self, argv):
            self.calls.append(list(argv))
            return object(), {"format": "b"}, ["URL"]

    module = Module()
    opts, urls = parse_command(module, ["yt-dlp", "-o", "out.%(ext)s", "URL"])
    # The legacy call is retried with the untrimmed line, which it handles.
    assert module.calls == [
        ["-o", "out.%(ext)s", "URL"],
        ["yt-dlp", "-o", "out.%(ext)s", "URL"],
    ]
    assert urls == ["URL"]
    assert opts == {"format": "b"}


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


def test_android_executable_is_probed_once(monkeypatch, tmp_path):
    # A bundled ffmpeg that starts is linked into the private dir. Probing it
    # costs a process launch, so the result is cached for the whole run.
    calls: list[str] = []
    monkeypatch.setattr(config, "_ANDROID_EXECUTABLES", {})
    monkeypatch.setattr(config, "_link_android_executable", lambda name: str(tmp_path / name))
    monkeypatch.setattr(
        config, "_executable_starts", lambda path: calls.append(path) or True
    )
    assert config.android_executable("ffmpeg") == str(tmp_path / "ffmpeg")
    assert config.android_executable("ffmpeg") == str(tmp_path / "ffmpeg")
    assert calls == [str(tmp_path / "ffmpeg")]


def test_android_executable_rejects_a_broken_bundle(monkeypatch):
    # Android may refuse to exec the file (wrong page size, corrupted lib), in
    # which case the app must fall back to the progressive download path
    # instead of handing a dead binary to yt-dlp.
    monkeypatch.setattr(config, "_ANDROID_EXECUTABLES", {})
    monkeypatch.setattr(config, "_link_android_executable", lambda name: "/data/app/bin/" + name)
    monkeypatch.setattr(config, "_executable_starts", lambda path: False)
    assert config.android_executable("ffmpeg") == ""
    assert config.android_executable("ffmpeg") == ""


def test_executable_starts_survives_a_missing_file(tmp_path):
    assert config._executable_starts(str(tmp_path / "missing")) is False


def test_bundled_ytdlp_helpers_are_import_safe():
    # yt-dlp is not installed in the desktop test environment; the helpers must
    # simply report that instead of raising.
    assert isinstance(ytdlp_available(), bool)
    assert isinstance(ytdlp_version(), str)


def _load_script(name: str):
    import importlib.util
    import pathlib

    path = pathlib.Path(__file__).resolve().parent.parent / "android" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"ytdlp_gui_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _patch_deploy_module():
    return _load_script("patch_deploy")


def test_add_ffmpeg_bundles_tools_without_touching_other_entries(tmp_path):
    import zipfile

    module = _load_script("add_ffmpeg")
    apk = tmp_path / "in.apk"
    with zipfile.ZipFile(apk, "w") as archive:
        archive.writestr("AndroidManifest.xml", b"manifest")
        archive.writestr("lib/arm64-v8a/libpython3.10.so", b"python")

    ffmpeg = tmp_path / "ffmpeg"
    ffmpeg.write_bytes(b"\x7fELF-ffmpeg")
    ffprobe = tmp_path / "ffprobe"
    ffprobe.write_bytes(b"\x7fELF-ffprobe")
    out = tmp_path / "out.apk"

    count = module.add_tools(apk, "arm64-v8a", {"ffmpeg": ffmpeg, "ffprobe": ffprobe}, out)
    assert count == 2
    with zipfile.ZipFile(out) as archive:
        names = set(archive.namelist())
        assert "AndroidManifest.xml" in names
        assert "lib/arm64-v8a/libpython3.10.so" in names
        assert archive.read("lib/arm64-v8a/libffmpeg.so") == b"\x7fELF-ffmpeg"
        assert archive.read("lib/arm64-v8a/libffprobe.so") == b"\x7fELF-ffprobe"


def test_patch_deploy_adds_permissions_package_name_and_extensions():
    module = _patch_deploy_module()
    source = "\n".join(
        [
            '        include_exts = f"{include_exts},qml,js"',
            '        self.set_value("app", "package.name", pysidedeploy_config.title)',
            '        self.set_value("app", "package.domain",',
            '                       f"org.{pysidedeploy_config.title}")',
            '        permissions = ", ".join(permissions)',
            '        self.set_value("app", "android.permissions", permissions)',
            '        self.set_value("app", "android.archs", pysidedeploy_config.arch)',
        ]
    )
    patched = module.patch_source(source)
    assert "android.permission.INTERNET" in patched
    assert '"ytdlpgui"' in patched
    assert '"org.ytdlp"' in patched
    assert "pem,txt,md" in patched
    assert 'self.parser.set("app", "android.accept_sdk_license", "True")' in patched
    # Running the patch twice must not duplicate anything.
    assert module.patch_source(patched) == patched
