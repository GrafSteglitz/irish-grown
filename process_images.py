#!/usr/bin/env python3
"""
process_images.py — Resize and convert product images to WebP for web delivery.

For each source image two WebP variants are written alongside it:
  {stem}.webp     800 × 600  (4:3)  — product cards on browse / detail pages
  {stem}_sm.webp  320 × 320  (1:1)  — featured-carousel thumbnails

Already-processed files ({stem}.webp / {stem}_sm.webp) are skipped unless
--force is passed.

Usage (run from the project root):
  python process_images.py                  # all images in static/img/products/
  python process_images.py path/to/img.jpg  # specific file(s)
  python process_images.py --dry-run        # preview without writing
  python process_images.py --force          # reprocess even if .webp exists
"""

import argparse
import sys
from pathlib import Path

from PIL import Image

IMG_DIR    = Path("static/img/products")
CARD_W     = 800
CARD_H     = 600
THUMB_SIZE = 320
QUALITY    = 85
SOURCE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff", ".webp"}


def crop(img: Image.Image, w: int, h: int) -> Image.Image:
    sw, sh = img.size
    scale  = max(w / sw, h / sh)
    nw, nh = round(sw * scale), round(sh * scale)
    img    = img.resize((nw, nh), Image.LANCZOS)
    left   = (nw - w) // 2
    top    = (nh - h) // 2
    return img.crop((left, top, left + w, top + h))


def process(src: Path, dry_run: bool, force: bool) -> None:
    card_dst  = src.with_suffix(".webp") if src.suffix.lower() != ".webp" else src.parent / f"{src.stem}.webp"
    thumb_dst = src.parent / f"{src.stem}_sm.webp"

    # Skip _sm files passed directly
    if src.stem.endswith("_sm"):
        return

    skip_card  = card_dst.exists()  and not force
    skip_thumb = thumb_dst.exists() and not force

    if skip_card and skip_thumb:
        print(f"  skip  {src.name} (already processed; use --force to redo)")
        return

    print(f"  {src.name}")

    if dry_run:
        print(f"    → {card_dst.name}  ({CARD_W}×{CARD_H})")
        print(f"    → {thumb_dst.name} ({THUMB_SIZE}×{THUMB_SIZE})")
        return

    with Image.open(src) as img:
        img = img.convert("RGB")
        if not skip_card:
            crop(img, CARD_W, CARD_H).save(card_dst, "WEBP", quality=QUALITY, method=6)
        if not skip_thumb:
            crop(img, THUMB_SIZE, THUMB_SIZE).save(thumb_dst, "WEBP", quality=QUALITY, method=6)

    if not skip_card:
        print(f"    → {card_dst.name}  ({card_dst.stat().st_size // 1024} KB)")
    if not skip_thumb:
        print(f"    → {thumb_dst.name} ({thumb_dst.stat().st_size // 1024} KB)")


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("images", nargs="*", help="Specific image files to process")
    ap.add_argument("--dry-run", action="store_true", help="Show what would be done without writing")
    ap.add_argument("--force",   action="store_true", help="Reprocess even if output files already exist")
    args = ap.parse_args()

    if args.images:
        sources = [Path(p) for p in args.images]
    else:
        if not IMG_DIR.is_dir():
            print(f"Directory not found: {IMG_DIR}", file=sys.stderr)
            sys.exit(1)
        sources = sorted(
            p for p in IMG_DIR.iterdir()
            if p.suffix.lower() in SOURCE_EXT and not p.stem.endswith("_sm")
        )

    if not sources:
        print("No images to process.")
        return

    label = " (dry run)" if args.dry_run else ""
    print(f"Processing {len(sources)} image(s){label}…")
    for src in sources:
        try:
            process(src, dry_run=args.dry_run, force=args.force)
        except Exception as exc:
            print(f"  ERROR {src.name}: {exc}", file=sys.stderr)

    print("Done.")


if __name__ == "__main__":
    main()
