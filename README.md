# erasemtdt

Remove metadata from images — EXIF, GPS coordinates, XMP, ICC profiles,
comments, embedded thumbnails and other hidden data — without ever touching
your original files.

`erasemtdt` copies each image to an output folder while re-encoding it, so the
cleaned copy contains only pixels and the bare minimum needed to render it.

## Features

- Removes EXIF, GPS, XMP, IPTC/Photoshop blocks, comments and thumbnails.
- Removes the embedded ICC colour profile (keep it with `--keep-icc`).
- Supports JPEG, PNG, WebP, TIFF, BMP and GIF; HEIC/HEIF with an extra.
- Preserves transparency and animations (GIF/WebP/APNG).
- Applies the EXIF orientation before stripping it, so photos are not rotated.
- Never modifies the source files; writes to a separate output folder.
- Verifies every cleaned file and warns if metadata is still present.
- Same command and behaviour on Linux, macOS and Windows.

## Supported formats

| Format | Extensions |
| --- | --- |
| JPEG | `.jpg`, `.jpeg`, `.jpe`, `.jfif` |
| PNG | `.png` |
| WebP | `.webp` |
| TIFF | `.tif`, `.tiff` |
| BMP | `.bmp` |
| GIF | `.gif` |
| HEIC/HEIF | `.heic`, `.heif` (needs `pillow-heif`) |

RAW formats (`.cr2`, `.nef`, `.arw`, `.dng`, ...), AVIF and JXL are not
supported; they are detected and reported as ignored.

## Installation

Requires Python 3.9 or newer.

### pipx (recommended)

[pipx](https://pipx.pypa.io/) installs command-line tools in an isolated
environment and puts the `erasemtdt` command on your `PATH`:

```bash
pipx install .
```

Run this inside the project folder. To install directly from a repository
URL, use `pipx install "git+https://your-host/your-repo.git"`.

### pip

```bash
python -m pip install .
```

With HEIC/HEIF (iPhone) support:

```bash
python -m pip install ".[heic]"
```

> If the `erasemtdt` command is not found after installation, add your Python
> scripts directory to `PATH`:
>
> - Windows: the `Scripts` folder next to `python.exe`, for example
>   `%LOCALAPPDATA%\Programs\Python\Python312\Scripts`.
> - Linux/macOS: `~/.local/bin` (already on `PATH` on most systems).

### Without installing

The script also runs directly from the project folder:

```bash
python erasemtdt.py ./photos
```

On Linux/macOS you can additionally make it executable:

```bash
chmod +x erasemtdt.py
./erasemtdt.py ./photos
```

> On Windows, `py` can replace `python` in the commands above.

## Usage

```
erasemtdt SOURCE [-o DIR] [-r] [-q 1-100]
                 [--skip-existing] [--keep-icc] [--no-verify]
                 [--dry-run] [--quiet] [--version]
```

`SOURCE` is an image file or a folder. By default the cleaned copies go to
`SOURCE/output` (or `SOURCE/../output` for a single file).

### Examples

Clean a folder:

```bash
erasemtdt ./photos
```

PowerShell:

```powershell
erasemtdt "C:\Users\me\Pictures" -o "C:\Users\me\Pictures-clean" -r
```

Recurse into subfolders:

```bash
erasemtdt ./photos -r
```

Clean a single image:

```bash
erasemtdt holiday.jpg -o ./clean
```

Preview without writing anything:

```bash
erasemtdt ./photos -r --dry-run
```

Keep an existing output folder and skip files that are already there:

```bash
erasemtdt ./photos -o ./clean --skip-existing
```

Lower the JPEG quality (smaller files, default is 95):

```bash
erasemtdt ./photos -o ./clean -q 85
```

## Options

| Option | Description |
| --- | --- |
| `SOURCE` | Image file or folder to process (required). |
| `-o, --output DIR` | Output folder. Default: `<source>/output`. |
| `-r, --recursive` | Also process subfolders. |
| `-q, --quality N` | Quality for JPEG/WebP/HEIF, from 1 to 100. Default: `95`. |
| `--skip-existing` | Keep files already present in the output folder. |
| `--keep-icc` | Keep the ICC colour profile (removed by default). |
| `--no-verify` | Skip the post-write metadata verification. |
| `--dry-run` | List what would be processed, write nothing. |
| `--quiet` | Only print errors and warnings. |
| `--version` | Show the version and exit. |
| `-h, --help` | Show help and exit. |

## Safety

- **Originals are never modified.** Everything is written to the output folder.
- The output folder is excluded from the scan, so a previous run cannot be
  processed again by accident.
- Re-encoding is lossy for JPEG/WebP/HEIF. Use `-q 100` if you want to minimise
  quality loss, and keep your originals as the reference.
- Removing the ICC profile can slightly change colours in some viewers. Use
  `--keep-icc` if colour fidelity matters more than a minimal file.
- Animated GIF/WebP and transparent PNG keep their animation/transparency.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Success (warnings, if any, are printed). |
| `1` | One or more files failed, or invalid arguments/paths. |
| `130` | Interrupted with `Ctrl+C`. |

## Development

Run the tests with the standard library (no extra dependency needed):

```bash
python -m unittest discover -s tests -v
```

Or with pytest:

```bash
python -m pip install ".[dev]"
pytest
```

Install the package in editable mode while working on it:

```bash
python -m pip install -e .
```

## License

MIT — see [LICENSE](LICENSE).
