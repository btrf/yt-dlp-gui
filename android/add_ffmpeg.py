"""Add the bundle-able ffmpeg/ffprobe binaries to a built APK.

The tools are shipped as ``lib<name>.so`` inside the APK's native library
folder: Android only allows executing files that the installer unpacked there
(``extractNativeLibs`` is on), while the app's data directory is off limits
since Android 10. ``core/config.py`` symlinks them back into the private
directory and passes ``--ffmpeg-location`` to yt-dlp.

Usage:
    add_ffmpeg.py <apk> <abi> [--out <path>] [--tool name=path ...]

The archive is rewritten in place (or to ``--out``) keeping every other entry
byte for byte; the APK has to be re-signed afterwards.
"""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path


def add_tools(apk: Path, abi: str, tools: dict[str, Path], out: Path) -> int:
    """Return a copy of ``apk`` with ``tools`` stored as ``lib/<abi>/lib*.so``."""
    missing = [name for name, path in tools.items() if not path.is_file()]
    if missing:
        raise SystemExit(f"error: missing binaries: {', '.join(sorted(missing))}")
    with zipfile.ZipFile(apk) as source:
        entries = [(info, source.read(info)) for info in source.infolist()]

    payloads = {f"lib/{abi}/lib{name}.so": path.read_bytes() for name, path in tools.items()}
    written = set()
    with zipfile.ZipFile(out, "w") as target:
        for info, data in entries:
            name = info.filename
            if name in payloads:
                data = payloads[name]
                written.add(name)
            new_info = zipfile.ZipInfo(name, date_time=info.date_time)
            new_info.compress_type = info.compress_type
            new_info.external_attr = info.external_attr
            new_info.internal_attr = info.internal_attr
            new_info.create_system = info.create_system
            target.writestr(new_info, data)
        for name, data in payloads.items():
            if name in written:
                continue
            new_info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            new_info.compress_type = zipfile.ZIP_DEFLATED
            new_info.external_attr = 0o644 << 16
            target.writestr(new_info, data)
    return len(payloads)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("abi", help="native library folder, e.g. arm64-v8a")
    parser.add_argument(
        "--tool",
        action="append",
        default=[],
        metavar="NAME=PATH",
        help="binary to bundle as lib<NAME>.so (repeatable)",
    )
    parser.add_argument("--out", type=Path, help="output APK (default: in place)")
    args = parser.parse_args(argv)

    tools: dict[str, Path] = {}
    for item in args.tool:
        name, _, path = item.partition("=")
        if not name or not path:
            raise SystemExit(f"error: expected NAME=PATH, got {item!r}")
        tools[name] = Path(path)
    if not tools:
        raise SystemExit("error: nothing to add, pass --tool at least once")

    out = args.out or args.apk
    count = add_tools(args.apk, args.abi, tools, out)
    print(f"==> Added {count} binaries to {out} (lib/{args.abi})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
