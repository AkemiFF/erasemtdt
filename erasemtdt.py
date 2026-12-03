#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""erasemtdt -- remove metadata from images.

Copies an image (or every image in a folder) to an output folder while
re-encoding it, so that EXIF, GPS, XMP, ICC profiles, comments, embedded
thumbnails and other metadata are removed. Original files are never modified.

Examples:
    erasemtdt ./photos
    erasemtdt ./photos -o ./photos-clean -r
    erasemtdt photo.jpg -o ./clean
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    from PIL import Image, ImageOps, UnidentifiedImageError
except ImportError:  # pragma: no cover - depends on the environment
    sys.exit("Pillow is required. Install it with: pip install Pillow")

__version__ = "1.0.0"
__all__ = ["main"]

# Supported extension -> Pillow format name.
EXTENSIONS = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".jpe": "JPEG",
    ".jfif": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
    ".tif": "TIFF",
    ".tiff": "TIFF",
    ".bmp": "BMP",
    ".gif": "GIF",
}

# Optional HEIC/HEIF support (iPhone and recent cameras).
try:
    import pillow_heif

    pillow_heif.register_heif_opener()
    EXTENSIONS.update({".heic": "HEIF", ".heif": "HEIF"})
except ImportError:
    pass

# Known image formats that need an extra library to be handled.
UNSUPPORTED_IMAGE_EXTENSIONS = {
    ".heic", ".heif", ".avif", ".jxl", ".raw", ".cr2", ".cr3", ".nef",
    ".arw", ".dng", ".orf", ".rw2", ".pef", ".srw",
}

# Keys of ``info`` that are not personal metadata and are needed for rendering
# (transparency, animation).
INFO_TO_KEEP = {"transparency", "background", "disposal", "duration", "loop"}


def _configure_console() -> None:
    """Make stdout/stderr UTF-8 safe, including when redirected on Windows."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass


def _quality(value: str) -> int:
    try:
        quality = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("quality must be an integer") from exc
    if not 1 <= quality <= 100:
        raise argparse.ArgumentTypeError("quality must be between 1 and 100")
    return quality


def collect_images(source: Path, output: Path, recursive: bool) -> list[Path]:
    """List the images to process, skipping anything inside the output folder."""
    if source.is_file():
        return [source] if source.suffix.lower() in EXTENSIONS else []

    pattern = source.rglob("*") if recursive else source.glob("*")
    images: list[Path] = []
    for path in sorted(pattern):
        if not path.is_file():
            continue
        if path.suffix.lower() not in EXTENSIONS:
            continue
        # Never re-process files that already live in the output folder.
        try:
            path.resolve().relative_to(output.resolve())
            continue
        except ValueError:
            pass
        images.append(path)
    return images


def find_unsupported(source: Path, recursive: bool) -> list[Path]:
    """List known image formats that need an extra library to be handled."""
    if source.is_file():
        candidates = [source]
    else:
        candidates = source.rglob("*") if recursive else source.glob("*")
    return [
        path
        for path in candidates
        if path.is_file()
        and path.suffix.lower() in UNSUPPORTED_IMAGE_EXTENSIONS
        and path.suffix.lower() not in EXTENSIONS
    ]


def prepare_mode(image: Image.Image, fmt: str, transparency) -> Image.Image:
    """Adapt the colour mode to the output format (keeping transparency)."""
    has_alpha = image.mode in ("RGBA", "LA") or transparency is not None

    if fmt in ("JPEG", "BMP"):
        # JPEG/BMP cannot store transparency: flatten on a white background.
        if has_alpha:
            rgba = image.convert("RGBA")
            background = Image.new("RGB", rgba.size, (255, 255, 255))
            background.paste(rgba, mask=rgba.getchannel("A"))
            return background
        if image.mode not in ("RGB", "L", "CMYK", "P"):
            return image.convert("RGB")
        if fmt == "JPEG" and image.mode == "P":
            return image.convert("RGB")
        return image

    if fmt in ("PNG", "WEBP"):
        if image.mode == "CMYK":
            return image.convert("RGB")
        return image

    if fmt == "GIF":
        if image.mode not in ("P", "L", "RGB"):
            return image.convert("RGB")
        return image

    if fmt == "HEIF":
        if image.mode not in ("RGB", "RGBA", "L", "LA"):
            return image.convert("RGB")
        return image

    return image


def process_image(
    source: Path,
    destination: Path,
    quality: int,
    keep_icc: bool = False,
) -> None:
    """Write a cleaned copy of ``source`` to ``destination``."""
    fmt = EXTENSIONS[source.suffix.lower()]
    destination.parent.mkdir(parents=True, exist_ok=True)
    keep_info = INFO_TO_KEEP | ({"icc_profile"} if keep_icc else set())

    with Image.open(source) as image:
        frame_count = getattr(image, "n_frames", 1)
        frames: list[Image.Image] = []
        durations: list[int] = []
        transparency = None
        loop = 0

        for index in range(frame_count):
            image.seek(index)
            if index == 0:
                transparency = image.info.get("transparency")
                loop = int(image.info.get("loop", 0) or 0)
            durations.append(int(image.info.get("duration", 100) or 100))

            frame = image.copy()
            frame.load()

            # Fix the orientation physically before stripping EXIF, otherwise
            # the photo may appear rotated after cleaning.
            if frame_count == 1:
                frame = ImageOps.exif_transpose(frame)

            frame = prepare_mode(frame, fmt, transparency)

            # Strip metadata: only keep what is required for rendering
            # (transparency, animation, and optionally the ICC profile).
            frame.info = {
                key: value
                for key, value in frame.info.items()
                if key in keep_info
            }

            # Multi-page TIFF keeps its tags (description, software, ...)
            # separately from ``info``: clear those too.
            if fmt == "TIFF" and hasattr(frame, "tag_v2"):
                frame.tag_v2.clear()

            frames.append(frame)

        first = frames[0]
        options: dict = {}
        if fmt == "JPEG":
            options.update(quality=quality, optimize=True)
        elif fmt == "PNG":
            options.update(optimize=True)
        elif fmt == "WEBP":
            options.update(quality=quality, method=6)
        elif fmt == "TIFF":
            options.update(compression="tiff_deflate")
        elif fmt == "GIF":
            options.update(optimize=False)
        elif fmt == "HEIF":
            options.update(quality=quality)

        if (
            transparency is not None
            and fmt in ("PNG", "GIF")
            and first.mode in ("P", "L", "RGB")
        ):
            options["transparency"] = transparency

        if frame_count > 1:
            options["save_all"] = True
            options["append_images"] = frames[1:]
            if fmt in ("PNG", "GIF", "WEBP"):
                options.update(duration=durations, loop=loop)

        first.save(destination, format=fmt, **options)


def remaining_metadata(path: Path, keep_icc: bool = False) -> list[str]:
    """Check the produced file for obvious metadata that is still present."""
    remaining: list[str] = []
    try:
        with Image.open(path) as image:
            if image.info.get("exif"):
                remaining.append("EXIF")
            if not keep_icc and image.info.get("icc_profile"):
                remaining.append("ICC profile")
            if image.info.get("xmp") or image.info.get("XML:com.adobe.xmp"):
                remaining.append("XMP")
            if image.info.get("comment"):
                remaining.append("comment")
            if image.info.get("photoshop"):
                remaining.append("Photoshop block")
    except Exception:
        return ["verification failed"]
    return remaining


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="erasemtdt",
        description=(
            "Remove metadata (EXIF, GPS, XMP, ICC, comments, thumbnails...) "
            "from images by writing cleaned copies. Originals are never modified."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  erasemtdt ./photos\n"
            "  erasemtdt ./photos -o ./photos-clean -r\n"
            "  erasemtdt photo.jpg -o ./clean --skip-existing\n"
            "\n"
            "Windows PowerShell:\n"
            '  erasemtdt "C:\\Users\\me\\Pictures" '
            '-o "C:\\Users\\me\\Pictures-clean" -r\n'
        ),
    )
    parser.add_argument("source", help="image file or folder to process")
    parser.add_argument(
        "-o", "--output",
        help="output folder (default: <source>/output)",
    )
    parser.add_argument(
        "-r", "--recursive",
        action="store_true",
        help="also process subfolders",
    )
    parser.add_argument(
        "-q", "--quality",
        type=_quality,
        default=95,
        help="JPEG/WebP/HEIF quality, 1-100 (default: 95)",
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="keep files already present in the output folder instead of overwriting them",
    )
    parser.add_argument(
        "--keep-icc",
        action="store_true",
        help="keep the embedded ICC colour profile",
    )
    parser.add_argument(
        "--no-verify",
        action="store_true",
        help="skip the post-write metadata check",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="list the files that would be processed without writing anything",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="only print errors and warnings",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_console()
    parser = build_parser()
    args = parser.parse_args(argv)

    source = Path(args.source).expanduser().resolve()
    if not source.exists():
        print(f"error: source does not exist: {source}", file=sys.stderr)
        return 1
    if not source.is_file() and not source.is_dir():
        print(f"error: source is neither a file nor a folder: {source}", file=sys.stderr)
        return 1
    if source.is_file() and source.suffix.lower() not in EXTENSIONS:
        print(
            f"error: unsupported image format: {source.name} "
            "(see --help for supported formats)",
            file=sys.stderr,
        )
        return 1

    if args.output:
        output = Path(args.output).expanduser().resolve()
    elif source.is_file():
        output = source.parent / "output"
    else:
        output = source / "output"

    if output == source:
        print(
            "error: the output folder must differ from the source folder "
            "so the originals are not overwritten.",
            file=sys.stderr,
        )
        return 1
    if output.exists() and not output.is_dir():
        print(
            f"error: output path exists and is not a folder: {output}",
            file=sys.stderr,
        )
        return 1

    base = source.parent if source.is_file() else source
    images = collect_images(source, output, args.recursive)
    unsupported = find_unsupported(source, args.recursive)

    if not args.quiet:
        print(f"Source           : {source}")
        print(f"Output           : {output}")
        print(f"Images found     : {len(images)}")
        if unsupported:
            print(
                f"Unsupported files: {len(unsupported)} ignored "
                "(install pillow-heif for HEIC/HEIF)"
            )
        print()

    if args.dry_run:
        for path in images:
            print(f"  [dry-run] {path.relative_to(base)}")
        if not args.quiet:
            print("\nNothing written (--dry-run).")
        return 0

    if not images:
        if not args.quiet:
            print("No images to process.")
        return 0

    processed = 0
    skipped = 0
    errors = 0
    warnings = 0
    total = len(images)

    try:
        for index, path in enumerate(images, 1):
            relative = path.relative_to(base)
            destination = output / relative

            if args.skip_existing and destination.exists():
                skipped += 1
                if not args.quiet:
                    print(f"  [{index}/{total}] skip (exists) {relative}")
                continue

            try:
                process_image(path, destination, args.quality, args.keep_icc)
            except (
                UnidentifiedImageError,
                Image.DecompressionBombError,
                OSError,
                ValueError,
            ) as exc:
                errors += 1
                print(f"  [ERROR] {relative}: {exc}", file=sys.stderr)
                continue

            processed += 1
            if args.no_verify:
                if not args.quiet:
                    print(f"  [{index}/{total}] OK {relative}")
                continue

            remaining = remaining_metadata(destination, args.keep_icc)
            if remaining:
                warnings += 1
                print(
                    f"  [{index}/{total}] WARNING {relative}: "
                    f"metadata still present: {', '.join(remaining)}",
                    file=sys.stderr,
                )
            elif not args.quiet:
                print(f"  [{index}/{total}] OK {relative}")
    except KeyboardInterrupt:
        print("\ninterrupted.", file=sys.stderr)
        return 130

    if not args.quiet or errors or warnings:
        print()
        print(
            f"Done: {processed} cleaned, {skipped} skipped, "
            f"{errors} error(s)."
        )
        if warnings:
            print(f"Warnings: {warnings} file(s) still contain metadata.")
        if processed and not args.quiet:
            print(f"Output: {output}")

    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
