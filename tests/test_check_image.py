import contextlib
import io
import json
import sys
import tempfile
import unittest
from unittest import mock
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_image  # noqa: E402


def png_chunk(ctype, payload):
    crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
    return len(payload).to_bytes(4, "big") + ctype + payload + crc.to_bytes(4, "big")


def make_png(width=16, height=16, color_type=2, trns=None):
    ihdr = (
        width.to_bytes(4, "big")
        + height.to_bytes(4, "big")
        + bytes([8, color_type, 0, 0, 0])
    )
    out = b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", ihdr)
    if trns is not None:
        out += png_chunk(b"tRNS", trns)
    return out + png_chunk(b"IDAT", zlib.compress(b"")) + png_chunk(b"IEND", b"")


def make_jpeg(width=32, height=24, sof=0xC0):
    seg = bytes([8]) + height.to_bytes(2, "big") + width.to_bytes(2, "big") + b"\x01\x01\x11\x00"
    sos = b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00"
    return b"\xff\xd8\xff" + bytes([sof]) + (2 + len(seg)).to_bytes(2, "big") + seg + sos + b"\x00\xff\xd9"


def make_gif(width=2, height=3, packed=0x00, gce_packed=None):
    out = b"GIF89a" + width.to_bytes(2, "little") + height.to_bytes(2, "little") + bytes([packed, 0, 0])
    if packed & 0x80:
        size = 3 * (1 << ((packed & 0x07) + 1))
        out += b"\x00" * size
    if gce_packed is not None:
        out += b"\x21\xf9\x04" + bytes([gce_packed, 0, 0, 0]) + b"\x00"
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
    return make_png(color_type=color_type, trns=b"\x00")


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

    def test_structure_validation_detects_truncation_and_bad_crc(self):
        self.assertIsNone(check_image.validate_structure("png", make_png()))
        self.assertIn("truncated PNG", check_image.validate_structure("png", make_png()[:40]))
        bad_crc = bytearray(make_png())
        bad_crc[-1] ^= 0xFF
        self.assertIn("CRC mismatch", check_image.validate_structure("png", bytes(bad_crc)))
        self.assertIsNone(check_image.validate_structure("jpeg", make_jpeg()))
        self.assertIn("missing EOI", check_image.validate_structure("jpeg", make_jpeg()[:-2]))
        self.assertIsNone(check_image.validate_structure("gif", make_gif()))
        self.assertIn("missing trailer", check_image.validate_structure("gif", make_gif()[:-1]))
        self.assertIsNone(check_image.validate_structure("webp", make_webp_vp8x()))
        self.assertIn("RIFF size", check_image.validate_structure("webp", make_webp_vp8x()[:-1]))

    def test_jpeg_sof_segment_length_is_validated(self):
        bad_short = b"\xff\xd8\xff\xc0\x00\x02" + b"\x00" * 8
        self.assertIn("SOF segment length", check_image.validate_structure("jpeg", bad_short))
        truncated = b"\xff\xd8\xff\xc0\x00\x0a\x08\x00"
        self.assertIn("truncated JPEG SOF", check_image.validate_structure("jpeg", truncated))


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

    def test_min_height_constraint_fails(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "short.png"
            p.write_bytes(make_png(100, 50, 2))
            rc, rep = run_cli(p, "--min-height", "80")
            self.assertEqual(rc, 1)
            self.assertTrue(any("height 50 < min-height 80" in e for e in rep["errors"]))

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
            self.assertEqual(rep["extension"], ".png")
            self.assertEqual(Path(rep["path"]).suffix, ".png")

            second = Path(d) / "raw2.jpg"
            second.write_bytes(make_png(8, 8, 2))
            rc, rep = run_cli(second, "--rename-to", "deliverable")
            self.assertEqual(rc, 0)
            self.assertEqual(Path(rep["renamed_to"]).name, "deliverable-1.png")

    def test_rename_only_applies_when_checks_pass_and_name_is_basename(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "wide.png"
            p.write_bytes(make_png(160, 90, 2))
            rc, rep = run_cli(p, "--expect-ratio", "1:1", "--rename-to", "deliverable")
            self.assertEqual(rc, 1)
            self.assertTrue(p.exists())
            self.assertNotIn("renamed_to", rep)
            ok = Path(d) / "ok.png"
            ok.write_bytes(make_png(8, 8, 2))
            rc, rep = run_cli(ok, "--rename-to", "sub/deliverable")
            self.assertEqual(rc, 1)
            self.assertTrue(ok.exists())
            self.assertTrue(any("--rename-to" in e for e in rep["errors"]))

    def test_negative_min_size_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "ok.png"
            p.write_bytes(make_png(8, 8, 2))
            err = io.StringIO()
            with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as cm:
                run_cli(p, "--min-width", "-1")
            self.assertEqual(cm.exception.code, 2)
            with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as cm:
                run_cli(p, "--min-height", "-1")
            self.assertEqual(cm.exception.code, 2)

    def test_io_errors_return_exit_code_2_with_json(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "ok.png"
            p.write_bytes(make_png(8, 8, 2))
            with mock.patch.object(check_image.Path, "read_bytes", side_effect=PermissionError("denied")):
                rc, rep = run_cli(p)
            self.assertEqual(rc, 2)
            self.assertFalse(rep["ok"])
            self.assertTrue(any("could not read file" in e for e in rep["errors"]))

            with mock.patch.object(check_image.Path, "rename", side_effect=PermissionError("denied")):
                rc, rep = run_cli(p, "--rename-to", "renamed")
            self.assertEqual(rc, 2)
            self.assertFalse(rep["ok"])
            self.assertTrue(any("could not rename file" in e for e in rep["errors"]))
            self.assertNotIn("renamed_to", rep)

    def test_gif_cli_scans_blocks_once(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.gif"
            p.write_bytes(make_gif(packed=0x81, gce_packed=0x01))
            with mock.patch.object(check_image, "parse_gif", wraps=check_image.parse_gif) as pg:
                rc, rep = run_cli(p, "--expect-alpha")
            self.assertEqual(rc, 0)
            self.assertTrue(rep["alpha"])
            self.assertEqual(pg.call_count, 1)

    def test_truncated_body_fails_even_with_valid_header(self):
        with tempfile.TemporaryDirectory() as d:
            png = Path(d) / "truncated.png"
            png.write_bytes(make_png(2048, 2048, 6)[:40])
            rc, rep = run_cli(png, "--expect-alpha")
            self.assertEqual(rc, 1)
            self.assertTrue(any("truncated PNG" in e for e in rep["errors"]))
            jpg = Path(d) / "truncated.jpg"
            jpg.write_bytes(make_jpeg(2048, 2048)[:-2])
            rc, rep = run_cli(jpg)
            self.assertEqual(rc, 1)
            self.assertTrue(any("missing EOI" in e for e in rep["errors"]))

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
