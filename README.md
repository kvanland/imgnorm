# imgnorm

Normalize image size and color profile from the command line.

## Install

```bash
python -m pip install -e .
```

## Usage

```bash
imgnorm --size 1600x1200 --profile srgb --output out photos/
```

Options:

- `--size WxH` Fit images within the given size while preserving aspect ratio.
- `--profile srgb` Convert to sRGB and embed the ICC profile.
- `--output DIR` Write normalized images to this directory.
- `--in-place` Overwrite inputs instead of writing to `--output`.
- `--overwrite` Allow clobbering existing files.
- `--recursive` Walk directories recursively.
- `--format EXT` Force output format (e.g., jpg, png).
- `--dry-run` Show what would be processed without writing files.

## Notes

- If an image has no embedded ICC profile, it is treated as sRGB.
- Transparency is preserved when possible; some formats may drop alpha.
