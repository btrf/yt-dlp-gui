# Android build

The APK runs the same `core/` and `ui/` code as the desktop build. Two things
differ on Android:

| | Desktop | Android |
|---|---|---|
| Qt binding | PyQt6 | PySide6 (`qtcompat/` hides the difference) |
| yt-dlp | bundled `yt-dlp.exe` started with `QProcess` | Python package, driven in-process by `core/android_runner.py` |
| ffmpeg | bundled `ffmpeg.exe` | optional, see below |
| settings | next to the executable | app-private directory |

## Requirements

`pyside6-android-deploy` only runs on a **Linux x86_64** host with Python
3.10+ and JDK 17. On Windows use Docker or WSL; the GitHub workflow
`.github/workflows/android.yml` builds the APK on every `v*` tag and can be
started by hand from the Actions tab (Android APK → Run workflow) once the
workflow is on the default branch.

The first build downloads the Android SDK, the NDK and the PySide6 Android
wheels (several GB), so it takes a long time. Later builds reuse
`android/build/`.

## Build

Docker (recommended on Windows):

```powershell
powershell -File android/build-docker.ps1              # arm64, for phones
powershell -File android/build-docker.ps1 -Arch x86_64 # for the emulator
```

Linux/WSL:

```bash
sudo apt-get install -y python3 python3-venv openjdk-17-jdk-headless \
    build-essential git zip unzip curl autoconf automake libtool pkg-config \
    zlib1g-dev libncurses5-dev libncursesw5-dev libtinfo5 cmake libffi-dev \
    libssl-dev ccache libltdl-dev rsync
bash android/build.sh
```

The APK is written to `dist/yt-dlp-gui-<arch>.apk` and can be installed with
`adb install -r dist/yt-dlp-gui-aarch64.apk`.

## How the build works

1. `android/build.sh` stages the sources into `android/build/app` together
   with `android/app/main.py` (the entry point python-for-android expects).
2. Pure-Python dependencies (`yt-dlp`, `certifi`) are vendored into
   `android/build/app/vendor`, because python-for-android only installs its
   own requirement list. `main.py` adds that directory to `sys.path`.
3. `android/patch_deploy.py` patches the installed deploy tool so the APK gets
   the network and storage permissions, a valid package name
   (`org.ytdlp.ytdlpgui`) and the `.pem`/`.txt` extensions certifi needs.
4. The generated APK is copied to `dist/`.

## Storage

Downloads go to `/storage/emulated/0/Download` when the folder is writable.
That needs "All files access" (Android 11+) or the storage permission
(Android 10 and older), granted in the system settings. Without it the app
falls back to its private `Downloads` folder; the log tells which path is used.

## ffmpeg

Merging separate video/audio streams, audio conversion and SponsorBlock cuts
need an ffmpeg binary, which is not bundled yet. Without it the app downloads
a single progressive stream and skips those post-processing steps —
`core/android_runner.py` removes the flags automatically.

There is no JavaScript runtime in the APK either, so YouTube only serves
separate video and audio streams to its default clients and the progressive
format would be missing. The adaptation therefore pins
`youtube:player_client=android`, which still returns the muxed 360p MP4
(`format 18`) over plain https. That is the quality limit until ffmpeg or a JS
runtime ships with the app; `android_vr` also has this format but needs a PO
token and answers 403.

To bundle ffmpeg, place static arm64 builds in the APK's native library folder
as `libffmpeg.so` and `libffprobe.so` (Android only executes files unpacked
from the APK) and add them through buildozer's `android.add_libs_arm64_v8a`.
`core/config.py` then creates the symlinks yt-dlp needs and passes
`--ffmpeg-location` automatically.

## Tests

The Android-specific helpers are covered by `tests/test_android_port.py` and
run on the desktop as well:

```bash
python -m pytest -q tests/test_android_port.py
```
