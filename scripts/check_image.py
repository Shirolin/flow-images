#!/usr/bin/env python3
"""Deterministic local check for a downloaded image file.

Verifies, using only the standard library:
- file exists and is non-empty
- magic bytes identify JPEG/PNG/WebP/GIF (format comes from bytes, not name)
- extension agrees with the detected format
- pixel dimensions parsed from the image header (JPEG SOF / PNG IHDR /
  GIF LSD / WebP VP8X, VP8, VP8L) when --expect-ratio / --min-width /
  --min-height are given
- optional --expect-alpha: require an alpha channel (PNG color type 4/6,
  WebP VP8X alpha flag, or GIF transparent-color flag; JPEG never has alpha)
- optional --rename-to TARGET: rename in place with dedupe (never overwrites:
  appends -1, -2, ...), fixing the extension to match the detected format

Prints one JSON object; exit 0 = pass, 1 = check failed, 2 = usage/io error.
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import sys
from pathlib import Path

EXT_BY_FORMAT = {"jpeg": ".jpg", "png": ".png", "webp": ".webp", "gif": ".gif"}
FORMAT_BY_EXT = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".webp": "webp", ".gif": "gif"}


def detect_format(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    return None


def jpeg_size(data: bytes) -> tuple[int, int] | None:
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):  # SOF0/1/2
            h, w = struct.unpack(">HH", data[i + 5 : i + 9])
            return w, h
        if marker == 0xD9 or marker == 0xDA:  # EOI / SOS: stop before entropy data
            return None
        seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
        i += 2 + seg_len
    return None


def webp_size(data: bytes) -> tuple[int, int] | None:
    chunk = data[12:16]
    if chunk == b"VP8X" and len(data) >= 30:
        w = 1 + int.from_bytes(data[24:27], "little")
        h = 1 + int.from_bytes(data[27:30], "little")
        return w, h
    if chunk == b"VP8 " and len(data) >= 30:
        w = struct.unpack("<H", data[26:28])[0] & 0x3FFF
        h = struct.unpack("<H", data[28:30])[0] & 0x3FFF
        return w, h
    if chunk == b"VP8L" and len(data) >= 25:
        v = int.from_bytes(data[21:25], "little")
        return (v & 0x3FFF) + 1, ((v >> 14) & 0x3FFF) + 1
    return None


def image_size(fmt: str, data: bytes) -> tuple[int, int] | None:
    if fmt == "png" and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return w, h
    if fmt == "gif" and len(data) >= 10:
        w, h = struct.unpack("<HH", data[6:10])
        return w, h
    if fmt == "jpeg":
        return jpeg_size(data)
    if fmt == "webp":
        return webp_size(data)
    return None


def has_alpha(fmt: str, data: bytes) -> bool | None:
    if fmt == "png" and len(data) >= 26:
        return data[25] in (4, 6)  # IHDR color type: 4=gray+alpha, 6=RGBA
    if fmt == "webp" and data[12:16] == b"VP8X" and len(data) >= 21:
        return bool(data[20] & 0x10)  # VP8X feature flags: alpha bit
    if fmt == "gif" and len(data) >= 11:
        return bool(data[10] & 0x01)  # LSD packed field: transparent color flag
    if fmt == "jpeg":
        return False
    return None
def dedupe(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix, parent = path.stem, path.suffix, path.parent
    n = 1
    while True:
        cand = parent / f"{stem}-{n}{suffix}"
        if not cand.exists():
            return cand
        n += 1


def parse_ratio(spec: str) -> tuple[int, int]:
    m = re.fullmatch(r"(\d+):(\d+)", spec)
    if not m:
        raise ValueError(f"bad ratio {spec!r}, expected e.g. 1:1 or 16:9")
    return int(m.group(1)), int(m.group(2))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("image", help="image file to check")
    ap.add_argument("--expect-ratio", help="e.g. 1:1, 16:9 (exact reduced ratio)")
    ap.add_argument("--min-width", type=int, default=0)
    ap.add_argument("--min-height", type=int, default=0)
    ap.add_argument("--expect-alpha", action="store_true", help="require an alpha channel (transparent-capable format)")
    ap.add_argument("--rename-to", help="rename file to this basename (deduped, extension fixed to detected format)")
    args = ap.parse_args(argv)

    src = Path(args.image)
    report: dict = {"path": str(src), "ok": False, "errors": []}
    if not src.is_file():
        report["errors"].append("not a file")
        print(json.dumps(report, ensure_ascii=False))
        return 2

    data = src.read_bytes()
    report["bytes"] = len(data)
    if not data:
        report["errors"].append("empty file")

    fmt = detect_format(data)
    report["format"] = fmt
    if fmt is None:
        report["errors"].append("unrecognized image magic bytes")
    else:
        expected_ext = EXT_BY_FORMAT[fmt]
        ext = src.suffix.lower()
        report["extension"] = ext
        if FORMAT_BY_EXT.get(ext) != fmt:
            report["errors"].append(f"extension {ext or '(none)'} disagrees with format {fmt} (expected {expected_ext})")
        if ".jpeg" in (ext,) and fmt == "jpeg":
            report["errors"] = [e for e in report["errors"] if "disagrees" not in e]

        alpha = has_alpha(fmt, data)
        report["alpha"] = alpha
        if args.expect_alpha and not alpha:
            report["errors"].append("expected alpha channel, none present (transparent output required)")
        size = image_size(fmt, data)
        report["width"], report["height"] = size if size else (None, None)
        if size is None:
            if args.expect_ratio or args.min_width or args.min_height:
                report["errors"].append("could not parse pixel dimensions from header")
        else:
            w, h = size
            if args.expect_ratio:
                rw, rh = parse_ratio(args.expect_ratio)
                import math

                g = math.gcd(w, h)
                if (w // g, h // g) != (rw, rh):
                    report["errors"].append(f"size {w}x{h} is not {args.expect_ratio}")
            if w < args.min_width:
                report["errors"].append(f"width {w} < min-width {args.min_width}")
            if h < args.min_height:
                report["errors"].append(f"height {h} < min-height {args.min_height}")

    if args.rename_to and fmt:
        target = dedupe(src.parent / (Path(args.rename_to).stem + EXT_BY_FORMAT[fmt]))
        if target != src:
            src.rename(target)
            report["renamed_to"] = str(target)
            # a pure extension/numbering fix is not a check failure on its own
            report["errors"] = [e for e in report["errors"] if "disagrees" not in e]
        report["path"] = str(target)

    report["ok"] = not report["errors"]
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
