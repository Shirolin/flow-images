import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_image  # noqa: E402


def make_png(width=16, height=16, color_type=2):
    ihdr = (
        width.to_bytes(4, "big")
        + height.to_bytes(4, "big")
        + bytes([8, color_type, 0, 0, 0])
    )
    return b"\x89PNG\r\n\x1a\n" + len(ihdr).to_bytes(4, "big") + b"IHDR" + ihdr + b"\x00" * 4


def make_jpeg(width=32, height=24, sof=0xC0):
    seg = bytes([8]) + height.to_bytes(2, "big") + width.to_bytes(2, "big") + b"\x01\x01\x11\x00"
    return b"\xff\xd8\xff\xc0" + (8 + len(seg)).to_bytes(2, "big") + seg if sof == 0xC0 else (
        b"\xff\xd8\xff" + bytes([sof]) + (8 + len(seg)).to_bytes(2, "big") + seg + b"\xff\xd9"
    )


def make_gif(width=2, height=3, packed=0x00, gce_packed=None):
    out = b"GIF89a" + width.to_bytes(2, "little") + height.to_bytes(2, "little") + bytes([packed, 0, 0])
    if packed & 0x80:
        size = 3 * (1 << ((packed & 0x07) + 1))
        out += b"\x00" * size
    if gce_packed is not None:
        out += b"\x21\xf9\x04" + bytes([gce_packed, 0, 0, 0, 0])
    return out + b"\x3b"


def make_webp_vp8x(width=100, height=50, alpha=False):
    flags = 0x10 if alpha else 0x00
    body = (
        b"VP8X"
        + (10).to_bytes(4, "little")
        + bytes([flags, 0, 0, 0])
        + (width - 1).to_bytes(3, "little")
        + (height - 1).to_bytes(3, "little")
    )
    return b"RIFF" + (len(body) + 4).to_bytes(4, "little") + b"WEBP" + body


def make_webp_vp8l(width=100, height=50, alpha=False):
    bits = (width - 1) | ((height - 1) << 14) | (int(alpha) << 28)
    body = b"VP8L" + (5).to_bytes(4, "little") + b"\x2f" + bits.to_bytes(4, "little")
    return b"RIFF" + (len(body) + 4).to_bytes(4, "little") + b"WEBP" + body


def make_png_with_trns(color_type=3):
    chunk = (1).to_bytes(4, "big") + b"tRNS" + b"\x00" + b"\x00" * 4
    return make_png(color_type=color_type) + chunk


def run_cli(*argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = check_image.main([str(a) for a in argv])
    return rc, json.loads(buf.getvalue())


class HeaderParsingTests(unittest.TestCase):
    def test_detect_format_by_magic_bytes(self):
        self.assertEqual(check_image.detect_format(make_jpeg()), "jpeg")
        self.assertEqual(check_image.detect_format(make_png()), "png")
        self.assertEqual(check_image.detect_format(make_gif()), "gif")
        self.assertEqual(check_image.detect_format(make_webp_vp8x()), "webp")
        self.assertIsNone(check_image.detect_format(b"not an image"))

    def test_jpeg_size_all_sof_markers_and_fill_bytes(self):
        self.assertEqual(check_image.image_size("jpeg", make_jpeg(32, 24)), (32, 24))
        self.assertEqual(check_image.image_size("jpeg", make_jpeg(64, 48, sof=0xC2)), (64, 48))
        self.assertEqual(check_image.image_size("jpeg", make_jpeg(80, 60, sof=0xC3)), (80, 60))
        base = make_jpeg(10, 20)
        with_fill = base[:2] + b"\xff" + base[2:]
        self.assertEqual(check_image.image_size("jpeg", with_fill), (10, 20))

    def test_png_size_and_alpha_color_types(self):
        self.assertEqual(check_image.image_size("png", make_png(128, 64, 6)), (128, 64))
        self.assertTrue(check_image.has_alpha("png", make_png(color_type=6)))
        self.assertTrue(check_image.has_alpha("png", make_png(color_type=4)))
        self.assertFalse(check_image.has_alpha("png", make_png(color_type=2)))
        self.assertTrue(check_image.has_alpha("png", make_png_with_trns(3)))
        self.assertFalse(check_image.has_alpha("png", make_png(color_type=3)))
        # Truncated/garbled header must not yield dimensions.
        self.assertIsNone(check_image.image_size("png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 20))
        self.assertIsNone(check_image.image_size("jpeg", b"\xff\xd8\xff"))

    def test_gif_alpha_uses_gce_not_palette_bits(self):
        # packed=0x81 sets GCT flag and a size bit; it must NOT imply transparency.
        self.assertFalse(check_image.has_alpha("gif", make_gif(packed=0x81)))
        self.assertFalse(check_image.has_alpha("gif", make_gif(gce_packed=0x00)))
        self.assertTrue(check_image.has_alpha("gif", make_gif(packed=0x81, gce_packed=0x01)))

    def test_webp_vp8x_size_and_alpha(self):
        data = make_webp_vp8x(320, 200, alpha=True)
        self.assertEqual(check_image.image_size("webp", data), (320, 200))
        self.assertTrue(check_image.has_alpha("webp", data))
        self.assertFalse(check_image.has_alpha("webp", make_webp_vp8x(8, 8, alpha=False)))

    def test_webp_vp8l_size_and_alpha(self):
        data = make_webp_vp8l(640, 480, alpha=True)
        self.assertEqual(check_image.image_size("webp", data), (640, 480))
        self.assertTrue(check_image.has_alpha("webp", data))
        self.assertFalse(check_image.has_alpha("webp", make_webp_vp8l(64, 48, alpha=False)))


class CliTests(unittest.TestCase):
    def test_pass_with_ratio_and_min_width(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "ok.png"
            p.write_bytes(make_png(2048, 2048, 6))
            rc, rep = run_cli(p, "--expect-ratio", "1:1", "--min-width", "1024", "--expect-alpha")
            self.assertEqual(rc, 0)
            self.assertTrue(rep["ok"])
            self.assertEqual((rep["width"], rep["height"]), (2048, 2048))
            self.assertTrue(rep["alpha"])

    def test_ratio_mismatch_and_min_width_fail(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "wide.png"
            p.write_bytes(make_png(1600, 900, 2))
            rc, rep = run_cli(p, "--expect-ratio", "1:1", "--min-width", "2000")
            self.assertEqual(rc, 1)
            self.assertFalse(rep["ok"])
            self.assertTrue(any("is not 1:1" in e for e in rep["errors"]))
            self.assertTrue(any("min-width 2000" in e for e in rep["errors"]))

    def test_bad_ratio_is_reported_not_traceback(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.png"
            p.write_bytes(make_png(16, 16, 2))
            rc, rep = run_cli(p, "--expect-ratio", "0:0")
            self.assertEqual(rc, 1)
            self.assertTrue(any("bad ratio" in e for e in rep["errors"]))

    def test_expect_alpha_rejects_jpeg_and_accepts_rgba_png(self):
        with tempfile.TemporaryDirectory() as d:
            jpg = Path(d) / "a.jpg"
            jpg.write_bytes(make_jpeg())
            rc, rep = run_cli(jpg, "--expect-alpha")
            self.assertEqual(rc, 1)
            self.assertFalse(rep["alpha"])
            png = Path(d) / "b.png"
            png.write_bytes(make_png(8, 8, 6))
            rc, rep = run_cli(png, "--expect-alpha")
            self.assertEqual(rc, 0)

    def test_rename_fixes_extension_and_dedupes(self):
        with tempfile.TemporaryDirectory() as d:
            first = Path(d) / "raw1.jpg"
            first.write_bytes(make_png(8, 8, 2))
            rc, rep = run_cli(first, "--rename-to", "deliverable")
            self.assertEqual(rc, 0)
            self.assertFalse(first.exists())
            self.assertEqual(Path(rep["renamed_to"]).name, "deliverable.png")

            second = Path(d) / "raw2.jpg"
            second.write_bytes(make_png(8, 8, 2))
            rc, rep = run_cli(second, "--rename-to", "deliverable")
            self.assertEqual(rc, 0)
            self.assertEqual(Path(rep["renamed_to"]).name, "deliverable-1.png")

    def test_truncated_or_corrupt_header_fails_without_dimension_flags(self):
        with tempfile.TemporaryDirectory() as d:
            jpg = Path(d) / "broken.jpg"
            jpg.write_bytes(b"\xff\xd8\xff")
            rc, rep = run_cli(jpg)
            self.assertEqual(rc, 1)
            self.assertFalse(rep["ok"])
            self.assertIn("could not parse pixel dimensions from header", rep["errors"])
            png = Path(d) / "broken.png"
            png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)
            rc, rep = run_cli(png)
            self.assertEqual(rc, 1)
            self.assertIn("could not parse pixel dimensions from header", rep["errors"])

    def test_valid_image_passes_basic_check_without_flags(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "ok.png"
            p.write_bytes(make_png(32, 24, 2))
            rc, rep = run_cli(p)
            self.assertEqual(rc, 0)
            self.assertTrue(rep["ok"])
            self.assertEqual((rep["width"], rep["height"]), (32, 24))

    def test_missing_and_empty_files(self):
        with tempfile.TemporaryDirectory() as d:
            rc, rep = run_cli(Path(d) / "missing.png")
            self.assertEqual(rc, 2)
            self.assertFalse(rep["ok"])
            empty = Path(d) / "empty.png"
            empty.write_bytes(b"")
            rc, rep = run_cli(empty)
            self.assertEqual(rc, 1)
            self.assertIn("empty file", rep["errors"])


if __name__ == "__main__":
    unittest.main()
