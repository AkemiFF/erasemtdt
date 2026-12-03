# -*- coding: utf-8 -*-
"""Tests for erasemtdt (runnable with ``python -m unittest`` or pytest)."""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import erasemtdt  # noqa: E402


def make_jpeg(path: Path, color=(120, 30, 200)) -> None:
    """Write a small JPEG carrying EXIF metadata."""
    image = Image.new("RGB", (40, 30), color)
    exif = Image.Exif()
    exif[0x010E] = "secret description"  # ImageDescription
    exif[0x013B] = "Jane Doe"            # Artist
    exif[0x0131] = "erasemtdt test"      # Software
    image.save(path, format="JPEG", exif=exif)


def run_main(argv: list[str]) -> tuple[int, str, str]:
    """Run ``erasemtdt.main`` and capture its output."""
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = erasemtdt.main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class EraseMetadataTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.source = self.root / "src"
        self.source.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_strips_exif(self) -> None:
        photo = self.source / "photo.jpg"
        make_jpeg(photo)
        with Image.open(photo) as image:
            self.assertTrue(image.info.get("exif"))

        code, _out, _err = run_main([str(self.source)])

        self.assertEqual(code, 0)
        cleaned = self.source / "output" / "photo.jpg"
        self.assertTrue(cleaned.exists())
        with Image.open(cleaned) as image:
            self.assertFalse(image.info.get("exif"))

    def test_dry_run_writes_nothing(self) -> None:
        make_jpeg(self.source / "photo.jpg")

        code, out, _err = run_main([str(self.source), "--dry-run"])

        self.assertEqual(code, 0)
        self.assertFalse((self.source / "output").exists())
        self.assertIn("dry-run", out)

    def test_refuses_output_equal_source(self) -> None:
        make_jpeg(self.source / "photo.jpg")

        code, _out, err = run_main([str(self.source), "-o", str(self.source)])

        self.assertEqual(code, 1)
        self.assertIn("must differ", err)

    def test_single_file_input(self) -> None:
        photo = self.source / "photo.jpg"
        make_jpeg(photo)

        code, _out, _err = run_main([str(photo)])

        self.assertEqual(code, 0)
        self.assertTrue((self.source / "output" / "photo.jpg").exists())

    def test_skip_existing(self) -> None:
        make_jpeg(self.source / "photo.jpg")
        output = self.root / "clean"

        code, _out, _err = run_main([str(self.source), "-o", str(output)])
        self.assertEqual(code, 0)

        code, out, _err = run_main(
            [str(self.source), "-o", str(output), "--skip-existing"]
        )
        self.assertEqual(code, 0)
        self.assertIn("skip (exists)", out)

    def test_recursive(self) -> None:
        nested = self.source / "nested"
        nested.mkdir()
        make_jpeg(nested / "photo.jpg")

        code, _out, _err = run_main([str(self.source), "-r"])

        self.assertEqual(code, 0)
        self.assertTrue(
            (self.source / "output" / "nested" / "photo.jpg").exists()
        )


if __name__ == "__main__":
    unittest.main()
