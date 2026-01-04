from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

from PIL import Image, ImageCms


SUPPORTED_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}


@dataclass(frozen=True)
class InputItem:
    path: Path
    base_dir: Path | None


def parse_size(value: str) -> tuple[int, int]:
    if "x" not in value:
        raise argparse.ArgumentTypeError("size must be WxH, e.g. 1600x1200")
    parts = value.lower().split("x", 1)
    try:
        width = int(parts[0])
        height = int(parts[1])
    except ValueError as exc:
        raise argparse.ArgumentTypeError("size must be WxH, e.g. 1600x1200") from exc
    if width <= 0 or height <= 0:
        raise argparse.ArgumentTypeError("size must be positive")
    return width, height


def iter_files(inputs: Iterable[str], recursive: bool) -> Iterator[InputItem]:
    for raw in inputs:
        path = Path(raw).expanduser()
        if not path.exists():
            print(f"skip: {path} does not exist", file=sys.stderr)
            continue
        if path.is_dir():
            pattern = "**/*" if recursive else "*"
            for child in path.glob(pattern):
                if child.is_file() and child.suffix.lower() in SUPPORTED_EXTS:
                    yield InputItem(child, path)
        elif path.is_file():
            if path.suffix.lower() in SUPPORTED_EXTS:
                yield InputItem(path, None)
            else:
                print(f"skip: {path} unsupported extension", file=sys.stderr)


def format_from_ext(ext: str | None) -> str | None:
    if not ext:
        return None
    norm = ext.lower().lstrip(".")
    if norm in {"jpg", "jpeg"}:
        return "JPEG"
    if norm in {"tif", "tiff"}:
        return "TIFF"
    if norm == "png":
        return "PNG"
    if norm == "bmp":
        return "BMP"
    if norm == "webp":
        return "WEBP"
    return None


def convert_to_srgb(img: Image.Image) -> tuple[Image.Image, bytes]:
    srgb_profile = ImageCms.createProfile("sRGB")
    srgb_bytes = srgb_profile.tobytes()
    in_icc = img.info.get("icc_profile")
    if not in_icc:
        return img, srgb_bytes

    in_profile = ImageCms.ImageCmsProfile(in_icc)
    if img.mode in {"RGBA", "LA"}:
        alpha = img.getchannel("A")
        rgb = img.convert("RGB")
        converted = ImageCms.profileToProfile(
            rgb, in_profile, srgb_profile, outputMode="RGB"
        )
        converted.putalpha(alpha)
        return converted, srgb_bytes

    if img.mode not in {"RGB", "L", "CMYK"}:
        img = img.convert("RGB")
    converted = ImageCms.profileToProfile(
        img, in_profile, srgb_profile, outputMode=img.mode
    )
    return converted, srgb_bytes


def normalize_image(
    img: Image.Image,
    size: tuple[int, int] | None,
    profile: str | None,
) -> tuple[Image.Image, bytes | None]:
    if size:
        img = img.copy()
        img.thumbnail(size, Image.Resampling.LANCZOS)

    icc_bytes = None
    if profile == "srgb":
        img, icc_bytes = convert_to_srgb(img)
    return img, icc_bytes


def output_path(item: InputItem, output_dir: Path | None, ext: str | None) -> Path:
    if output_dir is None:
        return item.path
    if item.base_dir is None:
        rel = Path(item.path.name)
    else:
        rel = item.path.relative_to(item.base_dir)
    out = output_dir / rel
    if ext:
        out = out.with_suffix(f".{ext.lower().lstrip('.')}")
    return out


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Normalize image size and color profile."
    )
    parser.add_argument("inputs", nargs="+", help="Files or directories to process")
    parser.add_argument("--size", type=parse_size, help="Fit within WxH")
    parser.add_argument(
        "--profile",
        choices=["srgb"],
        help="Convert to color profile and embed ICC data",
    )
    parser.add_argument("--output", type=Path, help="Output directory")
    parser.add_argument("--in-place", action="store_true", help="Overwrite inputs")
    parser.add_argument(
        "--overwrite", action="store_true", help="Overwrite existing outputs"
    )
    parser.add_argument("--recursive", action="store_true", help="Walk directories")
    parser.add_argument("--format", dest="fmt", help="Force output format (jpg, png)")
    parser.add_argument("--dry-run", action="store_true", help="No writes")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.in_place and args.output:
        parser.error("--in-place cannot be used with --output")

    output_dir = args.output
    if output_dir:
        output_dir = output_dir.expanduser()

    fmt = format_from_ext(args.fmt)
    if args.fmt and fmt is None:
        parser.error("unsupported --format value")

    items = list(iter_files(args.inputs, args.recursive))
    if not items:
        print("no files found", file=sys.stderr)
        return 1

    for item in items:
        out_path = output_path(item, output_dir, args.fmt)
        if out_path.exists() and not args.overwrite and not args.in_place:
            print(f"skip: {out_path} exists", file=sys.stderr)
            continue
        if args.dry_run:
            print(f"would process: {item.path} -> {out_path}")
            continue
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(item.path) as img:
            normalized, icc_bytes = normalize_image(img, args.size, args.profile)
            save_kwargs = {}
            if icc_bytes:
                save_kwargs["icc_profile"] = icc_bytes
            out_format = fmt or img.format
            normalized.save(out_path, format=out_format, **save_kwargs)
        if args.in_place:
            print(f"processed: {item.path}")
        else:
            print(f"processed: {item.path} -> {out_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
