"""Patch the installed pyside6-android-deploy for this project.

The deploy tool hard-codes a few values that the project cannot express
through ``pysidedeploy.spec``:

* Android permissions are derived only from Qt's own dependency manifests,
  so the app would not be allowed to use the network;
* the buildozer package name is copied from the window title, but a launcher
  label with spaces and a dash is not a valid Java package name;
* buildozer does not accept the SDK licenses, so sdkmanager skips the
  build-tools packages and the build dies with "Aidl not found".

The patch is applied to the installed copy inside the build environment, is
idempotent, and fails loudly when the upstream source changes, so a PySide6
upgrade cannot silently produce a broken APK.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

# INTERNET is needed to reach the video sites; the storage permissions let the
# app write into the shared Download folder on Android 10 and older. On newer
# Android the user must grant "All files access" manually, otherwise the app
# falls back to its private folder (see core/config.py).
PERMISSIONS = {
    "android.permission.INTERNET",
    "android.permission.ACCESS_NETWORK_STATE",
    "android.permission.READ_EXTERNAL_STORAGE",
    "android.permission.WRITE_EXTERNAL_STORAGE",
}

PACKAGE_NAME = "ytdlpgui"

# ``permissions`` is a set of strings at this point and is joined into the
# comma separated list buildozer expects, so the extra entries are merged in
# before the join.
PERMISSIONS_MARKER = 'permissions = ", ".join(permissions)'
PERMISSIONS_PATCH = (
    'permissions = ", ".join(sorted(set(permissions) | ' + repr(PERMISSIONS) + "))"
)
NAME_MARKER = 'self.set_value("app", "package.name", pysidedeploy_config.title)'
NAME_PATCH = f'self.set_value("app", "package.name", "{PACKAGE_NAME}")'

# The tool derives the package domain from the title as well, which would give
# "org.yt-dlp GUI" - not a valid Java package.
DOMAIN_MARKER = 'f"org.{pysidedeploy_config.title}"'
DOMAIN_PATCH = '"org.ytdlp"'

# buildozer only packages a fixed set of file extensions, which would drop
# certifi's CA bundle (``cacert.pem``) and the license/readme files.
EXTENSIONS_MARKER = 'include_exts = f"{include_exts},qml,js"'
EXTENSIONS_PATCH = 'include_exts = f"{include_exts},qml,js,pem,txt,md"'

# buildozer installs the SDK build-tools through sdkmanager. Unless the
# licenses are auto-accepted it leaves every prompt unanswered and silently
# skips the packages, which later fails with "Aidl not found". The option is
# commented out in buildozer's default.spec, so ``set_value`` would ignore it
# and the parser has to be written to directly.
ARCH_MARKER = 'self.set_value("app", "android.archs", pysidedeploy_config.arch)'
ARCH_PATCH = (
    ARCH_MARKER
    + "\n"
    + '        self.parser.set("app", "android.accept_sdk_license", "True")'
)


def buildozer_source() -> Path:
    spec = importlib.util.find_spec("PySide6.scripts.android_deploy")
    if spec is None or not spec.origin:
        raise SystemExit(
            "error: pyside6-android-deploy is not installed "
            "(it is only shipped in the Linux PySide6 wheel)"
        )
    return Path(spec.origin).parent / "deploy_lib" / "android" / "buildozer.py"


def patch_source(source: str) -> str:
    """Apply the replacements to the deploy tool's source (idempotent)."""
    replacements = (
        (PERMISSIONS_MARKER, PERMISSIONS_PATCH),
        (NAME_MARKER, NAME_PATCH),
        (DOMAIN_MARKER, DOMAIN_PATCH),
        (EXTENSIONS_MARKER, EXTENSIONS_PATCH),
        (ARCH_MARKER, ARCH_PATCH),
    )
    for marker, replacement in replacements:
        if replacement in source:
            continue
        count = source.count(marker)
        if count != 1:
            raise SystemExit(
                "error: the pyside6-android-deploy source no longer matches the "
                f"expected layout ({count} occurrences of {marker!r}); "
                "update android/patch_deploy.py for this PySide6 version"
            )
        source = source.replace(marker, replacement)
    return source


def main() -> int:
    path = buildozer_source()
    path.write_text(patch_source(path.read_text(encoding="utf-8")), encoding="utf-8")
    print(f"==> Patched {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
