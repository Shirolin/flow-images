#!/usr/bin/env python3
"""Deterministic local check for a downloaded image file.

Verifies, using only the standard library:
- file exists and is non-empty
- magic bytes identify JPEG/PNG/WebP/GIF (format comes from bytes, not name)
- extension agrees with the detected format
- pixel dimensions parsed from the image header (JPEG SOF / PNG IHDR /
  GIF LSD / WebP VP8X, VP8, VP8L) when --expect-ratio / --min-width /
  --min-height are given
- pixel dimensions must parse from the header (truncated/corrupt headers fail
  even without dimension flags)
- file structure must be complete: PNG chunks with valid CRC through IEND,
  JPEG scan data through EOI, GIF blocks through the trailer, WebP RIFF and
  chunk sizes matching the file length
- optional --expect-alpha: require an alpha channel (PNG color type 4/6 or a
  tRNS chunk, WebP VP8X/VP8L alpha flag, or a GIF Graphic Control Extension
  transparent-color flag; JPEG never has alpha)
- optional --rename-to TARGET: rename in place with dedupe (never overwrites:
  appends -1, -2, ...), fixing the extension to match the detected format;
  only applied when the other checks pass

Prints one JSON object; exit 0 = pass, 1 = check failed, 2 = usage/io error.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import struct
import sys
import zlib
from pathlib import Path

EXT_BY_FORMAT = {"jpeg": ".jpg", "png": ".png", "webp": ".webp", "gif": ".gif"}
FORMAT_BY_EXT = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".webp": "webp", ".gif": "gif"}
# All Start-Of-Frame markers (C4 DHT, C8 JPG and CC DAC are not SOF).
SOF_MARKERS = {
    0xC0, 0xC1, 0xC2, 0xC3,
    0xC5, 0xC6, 0xC7,
    0xC9, 0xCA, 0xCB,
    0xCD, 0xCE, 0xCF,
}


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
    while i + 3 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker == 0xFF:  # fill byte before a marker
            i += 1
            continue
        if marker in SOF_MARKERS:
            if i + 9 > len(data):
                return None
            h, w = struct.unpack(">HH", data[i + 5 : i + 9])
            return w, h
        if marker in (0xD9, 0xDA):  # EOI / SOS: stop before entropy data
            return None
        if marker in (0x01, 0xD8) or 0xD0 <= marker <= 0xD7:  # standalone markers
            i += 2
            continue
        if i + 4 > len(data):
            return None
        seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
        if seg_len < 2:
            return None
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
        if data[8:12] != b"\x00\x00\x00\x0d" or data[12:16] != b"IHDR":
            return None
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


def validate_jpeg(data: bytes) -> str | None:
    i = 2
    while i + 3 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker == 0xFF:  # fill byte
            i += 1
            continue
        if marker == 0xDA:  # SOS: entropy-coded data follows until EOI
            if data.rfind(b"\xff\xd9", i + 2) > i + 1:
                return None
            return "truncated JPEG (missing EOI)"
        if marker == 0xD9:  # EOI before any scan
            return "JPEG has no scan data"
        if marker in (0x01, 0xD8) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        if i + 4 > len(data):
            return "truncated JPEG segment header"
        seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
        if seg_len < 2:
            return "invalid JPEG segment length"
        i += 2 + seg_len
    return "truncated JPEG (missing SOS)"


def validate_png(data: bytes) -> str | None:
    pos = 8
    seen_ihdr = seen_idat = seen_iend = False
    first = True
    while pos + 8 <= len(data):
        length = int.from_bytes(data[pos : pos + 4], "big")
        ctype = data[pos + 4 : pos + 8]
        end = pos + 12 + length
        if end > len(data):
            return "truncated PNG chunk"
        crc = int.from_bytes(data[pos + 8 + length : end], "big")
        if zlib.crc32(ctype + data[pos + 8 : pos + 8 + length]) & 0xFFFFFFFF != crc:
            return "PNG chunk CRC mismatch"
        if first:
            if ctype != b"IHDR" or length != 13:
                return "PNG missing IHDR"
            first = False
            seen_ihdr = True
        elif ctype == b"IDAT":
            seen_idat = True
        elif ctype == b"IEND":
            if length != 0:
                return "invalid PNG IEND chunk"
            seen_iend = True
            pos = end
            break
        pos = end
    if not seen_ihdr:
        return "truncated PNG (missing IHDR)"
    if not seen_idat:
        return "truncated PNG (missing IDAT)"
    if not seen_iend:
        return "truncated PNG (missing IEND)"
    if pos != len(data):
        return "trailing data after PNG IEND"
    return None


def validate_webp(data: bytes) -> str | None:
    if len(data) < 12:
        return "truncated WebP header"
    riff_size = int.from_bytes(data[4:8], "little")
    if riff_size + 8 != len(data):
        return "WebP RIFF size mismatch (truncated or trailing data)"
    pos = 12
    while pos + 8 <= len(data):
        size = int.from_bytes(data[pos + 4 : pos + 8], "little")
        pos += 8 + size + (size & 1)
        if pos > len(data):
            return "truncated WebP chunk"
    if pos != len(data):
        return "truncated WebP chunk"
    return None


def parse_gif(data: bytes) -> tuple[bool, bool]:
    """Return (complete, has_transparency) by walking GIF blocks to the trailer."""
    if len(data) < 13:
        return False, False
    packed = data[10]
    pos = 13
    if packed & 0x80:  # Global Color Table present
        pos += 3 * (1 << ((packed & 0x07) + 1))
    transparent = False
    while pos < len(data):
        block = data[pos]
        if block == 0x3B:  # trailer
            return True, transparent
        if block == 0x21:  # extension introducer
            if pos + 1 >= len(data):
                return False, transparent
            label = data[pos + 1]
            pos += 2
            if label == 0xF9 and pos + 1 < len(data) and data[pos] >= 4:
                # GCE packed field: bit 0 = transparent color flag
                if data[pos + 1] & 0x01:
                    transparent = True
        elif block == 0x2C:  # image descriptor
            if pos + 10 > len(data):
                return False, transparent
            img_packed = data[pos + 9]
            pos += 10
            if img_packed & 0x80:  # Local Color Table present
                pos += 3 * (1 << ((img_packed & 0x07) + 1))
            pos += 1  # LZW minimum code size
        else:
            return False, transparent
        terminated = False
        while pos < len(data):  # skip sub-blocks to the zero-length terminator
            size = data[pos]
            pos += 1
            if size == 0:
                terminated = True
                break
            pos += size
        if not terminated:
            return False, transparent
    return False, transparent


def gif_has_transparency(data: bytes) -> bool:
    """True if any GIF Graphic Control Extension sets the transparent-color flag."""
    return parse_gif(data)[1]


def validate_structure(fmt: str, data: bytes) -> str | None:
    if fmt == "jpeg":
        return validate_jpeg(data)
    if fmt == "png":
        return validate_png(data)
    if fmt == "webp":
        return validate_webp(data)
    if fmt == "gif":
        complete, _ = parse_gif(data)
        return None if complete else "truncated GIF (missing trailer)"
    return "unknown format"


def png_has_trns(data: bytes) -> bool:
    """True if a tRNS chunk appears before IDAT/IEND."""
    pos = 8
    while pos + 8 <= len(data):
        length = int.from_bytes(data[pos : pos + 4], "big")
        ctype = data[pos + 4 : pos + 8]
        if ctype == b"tRNS":
            return True
        if ctype in (b"IDAT", b"IEND"):
            return False
        pos += 12 + length
    return False


def has_alpha(fmt: str, data: bytes) -> bool | None:
    if fmt == "png" and len(data) >= 26:
        color_type = data[25]  # IHDR color type: 4=gray+alpha, 6=RGBA
        if color_type in (4, 6):
            return True
        if color_type in (0, 2, 3):
            return png_has_trns(data)
        return False
    if fmt == "webp" and len(data) >= 21:
        chunk = data[12:16]
        if chunk == b"VP8X":
            return bool(data[20] & 0x10)  # VP8X feature flags: alpha bit
        if chunk == b"VP8L" and len(data) >= 25:
            bits = int.from_bytes(data[21:25], "little")
            return bool((bits >> 28) & 1)  # VP8L header alpha_is_used
        return False
    if fmt == "gif":
        return gif_has_transparency(data)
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
    rw, rh = int(m.group(1)), int(m.group(2))
    if rw == 0 or rh == 0:
        raise ValueError(f"bad ratio {spec!r}: sides must be positive")
    return rw, rh


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("image", help="image file to check")
    ap.add_argument("--expect-ratio", help="e.g. 1:1, 16:9 (exact reduced ratio)")
    ap.add_argument("--min-width", type=int, default=0)
    ap.add_argument("--min-height", type=int, default=0)
    ap.add_argument("--expect-alpha", action="store_true", help="require an alpha channel (transparent-capable format)")
    ap.add_argument("--rename-to", help="rename file to this basename (deduped, extension fixed to detected format)")
    args = ap.parse_args(argv)
    if args.min_width < 0 or args.min_height < 0:
        ap.error("--min-width and --min-height must be non-negative")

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
        structure_error = validate_structure(fmt, data)
        if structure_error:
            report["errors"].append(structure_error)

        alpha = has_alpha(fmt, data)
        report["alpha"] = alpha
        if args.expect_alpha and not alpha:
            report["errors"].append("expected alpha channel, none present (transparent output required)")
        size = image_size(fmt, data)
        report["width"], report["height"] = size if size else (None, None)
        if size is None or size[0] <= 0 or size[1] <= 0:
            report["errors"].append("could not parse pixel dimensions from header")
        else:
            w, h = size
            if args.expect_ratio:
                try:
                    rw, rh = parse_ratio(args.expect_ratio)
                except ValueError as exc:
                    report["errors"].append(str(exc))
                else:
                    g = math.gcd(w, h)
                    if (w // g, h // g) != (rw, rh):
                        report["errors"].append(f"size {w}x{h} is not {args.expect_ratio}")
            if w < args.min_width:
                report["errors"].append(f"width {w} < min-width {args.min_width}")
            if h < args.min_height:
                report["errors"].append(f"height {h} < min-height {args.min_height}")

    if args.rename_to is not None:
        if not args.rename_to or Path(args.rename_to).name != args.rename_to:
            report["errors"].append("--rename-to must be a non-empty basename without path separators")
        elif fmt and not [e for e in report["errors"] if not e.startswith("extension ")]:
            target = dedupe(src.parent / (args.rename_to + EXT_BY_FORMAT[fmt]))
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
