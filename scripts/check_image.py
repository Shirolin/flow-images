#!/usr/bin/env python3
"""Deterministic local check for a downloaded image file (exit 0 pass, 1 check failed, 2 usage/io)."""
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
SOF_MARKERS = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def detect_format(d: bytes) -> str | None:
    if d[:3] == b"\xff\xd8\xff": return "jpeg"
    if d[:8] == b"\x89PNG\r\n\x1a\n": return "png"
    if d[:4] == b"RIFF" and d[8:12] == b"WEBP": return "webp"
    return "gif" if d[:6] in (b"GIF87a", b"GIF89a") else None


def parse_jpeg(d: bytes) -> tuple[str | None, tuple[int, int] | None]:
    """Return (structure_error, (width, height))."""
    i, size = 2, None
    while i + 3 < len(d):
        i = d.find(b"\xff", i)  # jump over non-marker runs instead of scanning byte by byte
        if i < 0 or i + 3 >= len(d):
            break
        if d[i + 1] == 0xFF:  # fill byte before a marker
            i += 1
            continue
        m = d[i + 1]
        if m == 0xDA:  # SOS: entropy data runs until EOI
            return (None if d.rfind(b"\xff\xd9", i + 2) > i + 1 else "truncated JPEG (missing EOI)"), size
        if m == 0xD9: return "JPEG has no scan data", size  # EOI before any scan
        if m == 0x01 or m == 0xD8 or 0xD0 <= m <= 0xD7:  # standalone markers
            i += 2
            continue
        if i + 4 > len(d): return "truncated JPEG segment header", size
        seg_len = struct.unpack(">H", d[i + 2 : i + 4])[0]
        if seg_len < 2: return "invalid JPEG segment length", size
        seg_end = i + 2 + seg_len
        if m in SOF_MARKERS:
            if seg_len < 8: return "invalid JPEG SOF segment length", size
            if size is None:
                if seg_end > len(d): return "truncated JPEG SOF segment", size
                h, w = struct.unpack(">HH", d[i + 5 : i + 9])
                size = (w, h)
        i = seg_end
    return "truncated JPEG (missing SOS)", size


def parse_webp(d: bytes) -> tuple[str | None, tuple[int, int] | None]:
    """Return (structure_error, (width, height))."""
    chunk, size = d[12:16], None
    if chunk == b"VP8X" and len(d) >= 30:
        size = (1 + int.from_bytes(d[24:27], "little"), 1 + int.from_bytes(d[27:30], "little"))
    elif chunk == b"VP8 " and len(d) >= 30:
        size = (struct.unpack("<H", d[26:28])[0] & 0x3FFF, struct.unpack("<H", d[28:30])[0] & 0x3FFF)
    elif chunk == b"VP8L" and len(d) >= 25:
        v = int.from_bytes(d[21:25], "little")
        size = ((v & 0x3FFF) + 1, ((v >> 14) & 0x3FFF) + 1)
    if len(d) < 12: return "truncated WebP header", size
    if int.from_bytes(d[4:8], "little") + 8 != len(d):
        return "WebP RIFF size mismatch (truncated or trailing data)", size
    pos = 12
    while pos < len(d):
        if pos + 8 > len(d): return "truncated WebP chunk", size
        n = int.from_bytes(d[pos + 4 : pos + 8], "little")
        pos += 8 + n + (n & 1)
    return ("truncated WebP chunk" if pos != len(d) else None), size


def image_size(fmt: str, d: bytes) -> tuple[int, int] | None:
    if fmt == "png" and len(d) >= 24 and d[8:16] == b"\x00\x00\x00\x0dIHDR":
        return struct.unpack(">II", d[16:24])
    if fmt == "gif" and len(d) >= 10: return struct.unpack("<HH", d[6:10])
    if fmt == "jpeg": return parse_jpeg(d)[1]
    return parse_webp(d)[1] if fmt == "webp" else None


def validate_png(d: bytes) -> str | None:
    pos, first, seen, mv = 8, True, set(), memoryview(d)
    while pos + 8 <= len(d):
        length = int.from_bytes(d[pos : pos + 4], "big")
        ctype = d[pos + 4 : pos + 8]
        end = pos + 12 + length
        if end > len(d): return "truncated PNG chunk"
        if zlib.crc32(mv[pos + 4 : pos + 8 + length]) & 0xFFFFFFFF != int.from_bytes(d[pos + 8 + length : end], "big"):
            return "PNG chunk CRC mismatch"
        if first:
            if ctype != b"IHDR" or length != 13: return "PNG missing IHDR"
            first = False
        if ctype == b"IEND":
            if length: return "invalid PNG IEND chunk"
            seen.add(b"IEND")
            pos = end
            break
        seen.add(ctype)
        pos = end
    for tag, msg in ((b"IHDR", "truncated PNG (missing IHDR)"), (b"IDAT", "truncated PNG (missing IDAT)"), (b"IEND", "truncated PNG (missing IEND)")):
        if tag not in seen: return msg
    return "trailing data after PNG IEND" if pos != len(d) else None


def parse_gif(d: bytes) -> tuple[bool, bool]:
    """Return (complete, has_transparency) walking blocks to the trailer."""
    if len(d) < 13: return False, False
    pos = 13 + (3 * (1 << ((d[10] & 7) + 1)) if d[10] & 0x80 else 0)  # skip global color table
    transparent = False
    while pos < len(d):
        b = d[pos]
        if b == 0x3B: return True, transparent  # trailer
        if b == 0x21:  # extension; GCE block size >= 4 and packed bit 0 = transparent flag
            if pos + 1 >= len(d): return False, transparent
            if d[pos + 1] == 0xF9 and pos + 3 < len(d) and d[pos + 2] >= 4 and d[pos + 3] & 1:
                transparent = True
            pos += 2
        elif b == 0x2C:  # image descriptor; optional local color table then LZW min code size
            if pos + 10 > len(d): return False, transparent
            packed = d[pos + 9]
            pos += 10
            if packed & 0x80: pos += 3 * (1 << ((packed & 7) + 1))
            pos += 1
        else: return False, transparent
        while pos < len(d):  # skip sub-blocks to the zero-length terminator
            n = d[pos]
            pos += 1
            if not n: break
            pos += n
        else: return False, transparent
    return False, transparent


def has_alpha(fmt: str, d: bytes) -> bool | None:
    if fmt == "png":
        if len(d) < 26: return None
        ct = d[25]  # IHDR color type
        if ct in (4, 6): return True
        if ct not in (0, 2, 3): return False
        pos = 8  # PNG palette/low-bit depth transparency needs a tRNS chunk
        while pos + 8 <= len(d):
            n = int.from_bytes(d[pos : pos + 4], "big")
            c = d[pos + 4 : pos + 8]
            if c == b"tRNS": return True
            if c in (b"IDAT", b"IEND"): return False
            pos += 12 + n
        return False
    if fmt == "webp":
        if len(d) < 21: return None
        c = d[12:16]
        if c == b"VP8X": return bool(d[20] & 0x10)  # VP8X feature flags: alpha bit
        if c == b"VP8L" and len(d) >= 25:
            return bool((int.from_bytes(d[21:25], "little") >> 28) & 1)  # alpha_is_used
        return False
    if fmt == "gif": return parse_gif(d)[1]
    return False if fmt == "jpeg" else None


def validate_structure(fmt: str, d: bytes) -> str | None:
    if fmt in ("jpeg", "webp"): return (parse_jpeg if fmt == "jpeg" else parse_webp)(d)[0]
    if fmt == "png": return validate_png(d)
    if fmt == "gif": return None if parse_gif(d)[0] else "truncated GIF (missing trailer)"
    return "unknown format"


def parse_ratio(spec: str) -> tuple[int, int]:
    m = re.fullmatch(r"(\d+):(\d+)", spec)
    if not m: raise ValueError(f"bad ratio {spec!r}, expected e.g. 1:1 or 16:9")
    rw, rh = int(m[1]), int(m[2])
    if rw == 0 or rh == 0: raise ValueError(f"bad ratio {spec!r}: sides must be positive")
    return rw, rh


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("image", help="image file to check")
    ap.add_argument("--expect-ratio", help="e.g. 1:1, 16:9 (exact reduced ratio)")
    ap.add_argument("--min-width", type=int, default=0)
    ap.add_argument("--min-height", type=int, default=0)
    ap.add_argument("--expect-alpha", action="store_true", help="require an alpha channel (transparent-capable format)")
    ap.add_argument("--rename-to", help="rename file to this basename (deduped, extension fixed to detected format)")
    args = ap.parse_args(argv)
    if args.min_width < 0 or args.min_height < 0: ap.error("--min-width and --min-height must be non-negative")

    src = Path(args.image)
    report = {"path": str(src), "ok": False, "errors": []}
    errs = report["errors"]
    if not src.is_file():
        errs.append("not a file")
        print(json.dumps(report, ensure_ascii=False))
        return 2
    try:
        d = src.read_bytes()
    except OSError as exc:
        errs.append(f"could not read file: {exc}")
        print(json.dumps(report, ensure_ascii=False))
        return 2
    report["bytes"] = len(d)
    if not d: errs.append("empty file")
    fmt = report["format"] = detect_format(d)
    if fmt is None:
        errs.append("unrecognized image magic bytes")
    else:
        ext = src.suffix.lower()
        report["extension"] = ext
        if FORMAT_BY_EXT.get(ext) != fmt:
            errs.append(f"extension {ext or '(none)'} disagrees with format {fmt} (expected {EXT_BY_FORMAT[fmt]})")
        if fmt == "gif":
            complete, alpha = parse_gif(d)
            structure_error = None if complete else "truncated GIF (missing trailer)"
        else:
            structure_error, alpha = validate_structure(fmt, d), has_alpha(fmt, d)
        if structure_error: errs.append(structure_error)
        report["alpha"] = alpha
        if args.expect_alpha and not alpha:
            errs.append("expected alpha channel, none present (transparent output required)")
        size = image_size(fmt, d)
        report["width"], report["height"] = size if size else (None, None)
        if not size or size[0] <= 0 or size[1] <= 0:
            errs.append("could not parse pixel dimensions from header")
        else:
            w, h = size
            if args.expect_ratio:
                try:
                    rw, rh = parse_ratio(args.expect_ratio)
                except ValueError as exc:
                    errs.append(str(exc))
                else:
                    g = math.gcd(w, h)
                    if (w // g, h // g) != (rw, rh): errs.append(f"size {w}x{h} is not {args.expect_ratio}")
            for v, minimum, name in ((w, args.min_width, "width"), (h, args.min_height, "height")):
                if v < minimum: errs.append(f"{name} {v} < min-{name} {minimum}")
    if args.rename_to is not None:
        if not args.rename_to or Path(args.rename_to).name != args.rename_to:
            errs.append("--rename-to must be a non-empty basename without path separators")
        elif fmt and not [e for e in errs if not e.startswith("extension ")]:
            target = src.parent / (args.rename_to + EXT_BY_FORMAT[fmt])
            n = 1
            while target.exists():
                target = src.parent / f"{args.rename_to}-{n}{EXT_BY_FORMAT[fmt]}"
                n += 1
            try:
                src.rename(target)
            except OSError as exc:
                errs.append(f"could not rename file: {exc}")
                print(json.dumps(report, ensure_ascii=False))
                return 2
            report["renamed_to"] = report["path"] = str(target)
            report["extension"] = EXT_BY_FORMAT[fmt]
            report["errors"] = [e for e in errs if "disagrees" not in e]
    report["ok"] = not report["errors"]
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
