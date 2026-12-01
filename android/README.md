# Android build

The APK runs the same `core/` and `ui/` code as the desktop build. Two things
differ on Android:

| | Desktop | Android |
|---|---|---|
| Qt binding | PyQt6 | PySide6 (`qtcompat/` hides the difference) |
| yt-dlp | bundled `yt-dlp.exe` started with `QProcess` | Python package, driven in-process by `core/android_runner.py` |
| ffmpeg | bundled `ffmpeg.exe` | bundled as `libffmpeg.so` (arm64), see below |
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
4. ffmpeg and ffprobe are added to the arm64 APK as `lib*.so` (see below) and
   the APK is aligned and signed with a debug key, because adding files
   invalidates the signature of the deployed one.
5. The finished APK is copied to `dist/`.

## Storage

Downloads go to `/storage/emulated/0/Download` when the folder is writable.
That needs "All files access" (Android 11+) or the storage permission
(Android 10 and older), granted in the system settings. Without it the app
falls back to its private `Downloads` folder; the log tells which path is used.

## ffmpeg

Merging separate video/audio streams, audio conversion and SponsorBlock cuts
need an ffmpeg binary. `android/build.sh` bundles one for the arm64 build: the
prebuilt static aarch64 binaries (ffmpeg 9.0, LGPL, NDK r28, 16 KB page size)
are downloaded with their sha256 pinned and added by `android/add_ffmpeg.py` as
`lib/arm64-v8a/libffmpeg.so` and `libffprobe.so`. They are stored as `lib*.so`
because Android only executes files that the installer unpacked into the app's
native library folder; `core/config.py` symlinks them back into the private
directory and passes `--ffmpeg-location` to yt-dlp.

`core/config.py` starts each bundled tool once (`-version`) before using it. If
that fails — for example when the APK was built without the binaries — the app
falls back to the old behaviour: `core/android_runner.py` removes the
post-processing flags and downloads a single progressive stream instead.

The APK carries no JavaScript runtime, so YouTube serves only separate video
and audio streams to its default clients. With ffmpeg those are merged, which
restores the selected quality (verified: 1080p AVC1 video plus opus audio over
plain https, no PO tokens). In the fallback path the format selector would find
nothing, so the runner pins `youtube:player_client=android`, whose muxed 360p
MP4 (`format 18`) works without ffmpeg; `android_vr` has the same format but
needs a PO token and answers 403.

## Tests

The Android-specific helpers are covered by `tests/test_android_port.py` and
run on the desktop as well:

```bash
python -m pytest -q tests/test_android_port.py
```
