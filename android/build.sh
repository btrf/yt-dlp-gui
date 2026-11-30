#!/usr/bin/env bash
# Build the Android APK with pyside6-android-deploy.
#
# The build host must be Linux x86_64 (WSL or Docker on Windows, a Linux CI
# runner otherwise) with Python 3.10+ and JDK 17. The Android SDK, the NDK and
# the PySide6 Android wheels are downloaded on the first run (~4 GB).
#
# Usage:
#   android/build.sh                       # arm64 APK for phones
#   ANDROID_ARCH=x86_64 android/build.sh   # x86_64 APK for the emulator
#
# Everything is built in android/build/app so the repository stays clean; only
# the finished APK is copied to dist/.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "$here/.." && pwd)"
app="$here/build/app"
dist="$repo/dist"

PYSIDE_VERSION="${PYSIDE_VERSION:-6.12.0}"
ANDROID_ARCH="${ANDROID_ARCH:-aarch64}"
WHEEL_TAG="${WHEEL_TAG:-cp310-abi3}"
QT_BASE="${QT_BASE:-https://download.qt.io/official_releases/QtForPython}"
PYTHON="${PYTHON:-python3}"

if [ "$(uname -s)" != "Linux" ]; then
    echo "error: pyside6-android-deploy only runs on Linux hosts (use WSL or Docker)" >&2
    exit 1
fi

echo "==> Staging sources into $app"
rm -rf "$app"
mkdir -p "$app"
# android/app holds the tracked entry point and the launcher icon.
cp -R "$here/app/." "$app/"
for item in core ui qtcompat version.py yt_dlp_gui_qt.py LICENSE; do
    rm -rf "$app/$(basename "$item")"
    cp -R "$repo/$item" "$app/"
done
find "$app" -type d -name __pycache__ -prune -exec rm -rf {} +

# python-for-android only installs its own requirements list, so the pure
# Python dependencies are vendored into the source tree instead. yt-dlp and
# certifi have no C extensions, which makes this safe on any architecture.
echo "==> Vendoring yt-dlp"
"$PYTHON" -m pip install --quiet --disable-pip-version-check \
    --target "$app/vendor" --upgrade yt-dlp certifi
rm -rf "$app/vendor/bin"
find "$app/vendor" -type d \( -name "*.dist-info" -o -name "__pycache__" \) \
    -prune -exec rm -rf {} +

mkdir -p "$here/build/wheels" "$dist"
wheel_dir="$here/build/wheels"
pyside_wheel="$wheel_dir/pyside6-$PYSIDE_VERSION-$PYSIDE_VERSION-$WHEEL_TAG-android_$ANDROID_ARCH.whl"
shiboken_wheel="$wheel_dir/shiboken6-$PYSIDE_VERSION-$PYSIDE_VERSION-$WHEEL_TAG-android_$ANDROID_ARCH.whl"

for wheel in "$pyside_wheel" "$shiboken_wheel"; do
    if [ ! -f "$wheel" ]; then
        package="$(basename "$wheel" | cut -d- -f1)"
        echo "==> Downloading $(basename "$wheel")"
        curl -fL --retry 5 --retry-delay 5 --continue-at - --progress-bar \
            -o "$wheel" "$QT_BASE/$package/$(basename "$wheel")"
    fi
done

echo "==> Installing the build toolchain (PySide6 $PYSIDE_VERSION)"
venv="$here/build/venv"
if [ ! -x "$venv/bin/python" ]; then
    "$PYTHON" -m venv "$venv"
fi
py="$venv/bin/python"
"$py" -m pip install --quiet --upgrade pip
"$py" -m pip install --quiet --disable-pip-version-check \
    "PySide6==$PYSIDE_VERSION" jinja2 pkginfo tqdm "packaging==24.1"
"$py" "$here/patch_deploy.py"

echo "==> Writing pysidedeploy.spec"
sed -e "s|@WHEEL_PYSIDE@|$pyside_wheel|" \
    -e "s|@WHEEL_SHIBOKEN@|$shiboken_wheel|" \
    -e "s|@ARCH@|$ANDROID_ARCH|" \
    "$here/pysidedeploy.spec.template" > "$app/pysidedeploy.spec"

echo "==> Building the APK ($ANDROID_ARCH)"
cd "$app"
# The deploy tool asks for confirmation unless VIRTUAL_ENV is set, and it
# installs buildozer into the active interpreter.
export VIRTUAL_ENV="$venv"
export PATH="$venv/bin:$PATH"
# The tool swallows build errors, so the APK is verified below instead of
# relying on its exit code.
pyside6-android-deploy \
    --wheel-pyside="$pyside_wheel" \
    --wheel-shiboken="$shiboken_wheel" \
    ${NDK_PATH:+--ndk-path="$NDK_PATH"} \
    ${SDK_PATH:+--sdk-path="$SDK_PATH"} \
    --extra-ignore-dirs=".buildozer,build,__pycache__" \
    --keep-deployment-files \
    -v || true

apk="$(find "$app" -name '*.apk' -newer "$app/main.py" -print -quit 2>/dev/null || true)"
if [ -z "$apk" ]; then
    echo "error: the APK was not produced, see the build log above" >&2
    echo "       deployment files are kept in $app for inspection" >&2
    exit 1
fi

target="$dist/yt-dlp-gui-$ANDROID_ARCH.apk"
cp "$apk" "$target"
echo "==> APK: $target"
