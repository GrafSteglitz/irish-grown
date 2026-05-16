#!/usr/bin/env python3
"""
migrate_images.py
-----------------
One-shot migration: uploads every legacy static image referenced in the
database to the Rust image server and replaces the stored path with the
returned UUID.

Also handles the two hardcoded UI assets (background, fallback) and prints
the env vars you need to set so Flask can resolve their URLs.

Usage
-----
    python migrate_images.py [--dry-run] [--static-dir PATH] [--server URL]

Options
-------
    --dry-run      Print what would happen; make no changes.
    --static-dir   Flask static root (default: static).
    --server       Rust image server URL
                   (default: $IMAGE_SERVER_URL or http://localhost:3001).

Environment
-----------
    DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD, DB_SSLMODE
    IMAGE_SERVER_URL
"""

import argparse
import os
import sys
from pathlib import Path

import psycopg2
import psycopg2.extras
import requests
from dotenv import load_dotenv

load_dotenv()

MIME_MAP = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".tiff": "image/tiff",
}

# Non-product UI assets also migrated so Flask can reference them by UUID.
UI_ASSETS = [
    # (relative path under static/, tags, virtual directory)
    ("img/background.jpg",       ["background", "misc"],           "misc"),
    ("img/eggs.png",             ["eggs", "misc"],                  "misc"),
    ("img/blackberry_honey.png", ["blackberry", "honey", "misc"],   "misc"),
    ("img/wholemeal_bread.png",  ["wholemeal", "bread", "misc"],    "misc"),
]


# ── DB connection ──────────────────────────────────────────────────────────────

def _connect():
    return psycopg2.connect(
        host=os.getenv("DB_HOST") or os.getenv("HOST", "localhost"),
        port=int(os.getenv("DB_PORT") or os.getenv("PORT", 5432)),
        dbname=os.getenv("DB_NAME") or os.getenv("DBNAME", "irish_grown"),
        user=os.getenv("DB_USER") or os.getenv("USERNAME", "irishgrown_app"),
        password=os.getenv("DB_PASSWORD") or os.getenv("PASSWORD", ""),
        sslmode=os.getenv("DB_SSLMODE", "prefer"),
        connect_timeout=10,
        cursor_factory=psycopg2.extras.RealDictCursor,
    )


# ── Image server helpers ───────────────────────────────────────────────────────

def _upload(server: str, data: bytes, filename: str, content_type: str,
            tags: list[str], directory: str) -> str:
    resp = requests.post(
        f"{server}/images",
        files={"image": (filename, data, content_type)},
        timeout=30,
    )
    resp.raise_for_status()
    image_id = resp.json()["id"]

    requests.post(
        f"{server}/images/{image_id}/tags",
        json={"tags": tags},
        timeout=10,
    ).raise_for_status()

    # create_dir is idempotent
    requests.post(f"{server}/dirs", json={"name": directory}, timeout=10)
    requests.post(f"{server}/dirs/{directory}/images/{image_id}", timeout=10).raise_for_status()

    return image_id


def _is_legacy(path: str) -> bool:
    """Legacy paths contain a slash; new UUIDs don't."""
    return bool(path) and "/" in path


def _tags_from_stem(stem: str) -> list[str]:
    return [t for t in stem.replace("-", "_").split("_") if t]


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--static-dir", default="static")
    parser.add_argument("--server",
                        default=os.getenv("IMAGE_SERVER_URL", "http://localhost:3001"))
    args = parser.parse_args()

    static_root = Path(args.static_dir)
    server = args.server.rstrip("/")
    dry = args.dry_run

    if dry:
        print("[DRY RUN] No changes will be made.\n")

    # Verify image server is up
    try:
        requests.get(f"{server}/dirs", timeout=5).raise_for_status()
        print(f"Image server reachable at {server}")
    except Exception as exc:
        sys.exit(f"ERROR: Cannot reach image server at {server}: {exc}")

    conn = _connect()

    # ── 1. Collect legacy paths from DB ──────────────────────────────────────
    with conn.cursor() as cur:
        cur.execute(
            "SELECT DISTINCT image_path FROM products "
            "WHERE image_path IS NOT NULL AND image_path <> ''"
        )
        product_paths = {r["image_path"] for r in cur.fetchall() if _is_legacy(r["image_path"])}

        # order_items may not have image_path on all installs
        order_paths: set[str] = set()
        try:
            cur.execute(
                "SELECT DISTINCT image_path FROM order_items "
                "WHERE image_path IS NOT NULL AND image_path <> ''"
            )
            order_paths = {r["image_path"] for r in cur.fetchall() if _is_legacy(r["image_path"])}
        except psycopg2.errors.UndefinedColumn:
            conn.rollback()
            print("Note: order_items.image_path column not found — skipping order history.")

    all_paths = product_paths | order_paths
    print(f"\nFound {len(all_paths)} distinct legacy image path(s) in the database.")
    if product_paths - order_paths:
        print(f"  {len(product_paths)} in products, {len(order_paths)} in order_items "
              f"({len(product_paths | order_paths)} unique)")

    # ── 2. Upload each file ───────────────────────────────────────────────────
    path_map: dict[str, str] = {}   # old_path → new uuid
    failed: list[str] = []

    print()
    for image_path in sorted(all_paths):
        file_path = static_root / image_path
        if not file_path.exists():
            print(f"  SKIP  (file not found): {image_path}")
            failed.append(image_path)
            continue

        content_type = MIME_MAP.get(file_path.suffix.lower(), "image/jpeg")
        tags = _tags_from_stem(file_path.stem) + ["products"]

        if dry:
            print(f"  WOULD UPLOAD: {image_path}")
            path_map[image_path] = f"<uuid>"
            continue

        try:
            uid = _upload(server, file_path.read_bytes(), file_path.name,
                          content_type, tags=tags, directory="products")
            path_map[image_path] = uid
            print(f"  OK    {image_path}  →  {uid}")
        except Exception as exc:
            print(f"  FAIL  {image_path}: {exc}")
            failed.append(image_path)

    # ── 3. Update the database ────────────────────────────────────────────────
    if path_map and not dry:
        try:
            with conn:
                with conn.cursor() as cur:
                    for old, uid in path_map.items():
                        cur.execute(
                            "UPDATE products SET image_path = %s WHERE image_path = %s",
                            (uid, old),
                        )
                        try:
                            cur.execute(
                                "UPDATE order_items SET image_path = %s WHERE image_path = %s",
                                (uid, old),
                            )
                        except psycopg2.errors.UndefinedColumn:
                            conn.rollback()
            print(f"\nDatabase updated — {len(path_map)} path(s) migrated.")
        except Exception as exc:
            print(f"\nERROR: Database update failed (rolled back): {exc}", file=sys.stderr)
            sys.exit(1)
    elif dry:
        print(f"\n[DRY RUN] Would update {len(path_map)} path(s) in the database.")

    # ── 4. Migrate UI assets (background, fallback, etc.) ────────────────────
    print("\nMigrating UI assets...")
    ui_uuids: dict[str, str] = {}

    for rel_path, tags, directory in UI_ASSETS:
        file_path = static_root / rel_path
        name = Path(rel_path).stem
        if not file_path.exists():
            print(f"  SKIP  (file not found): {rel_path}")
            continue
        content_type = MIME_MAP.get(file_path.suffix.lower(), "image/jpeg")
        if dry:
            print(f"  WOULD UPLOAD: {rel_path}")
            ui_uuids[name] = "<uuid>"
            continue
        try:
            uid = _upload(server, file_path.read_bytes(), file_path.name,
                          content_type, tags=tags, directory=directory)
            ui_uuids[name] = uid
            print(f"  OK    {rel_path}  →  {uid}")
        except Exception as exc:
            print(f"  FAIL  {rel_path}: {exc}")

    # ── 5. Print env vars ─────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    if failed:
        print(f"WARNING: {len(failed)} file(s) could not be migrated (listed above).\n")

    print("Migration complete.")

    if ui_uuids and not dry:
        print("\nAdd these to your .env file (or server environment):\n")
        if "background" in ui_uuids:
            print(f"  BACKGROUND_IMAGE_ID={ui_uuids['background']}")
        if "eggs" in ui_uuids:
            print(f"  FALLBACK_IMAGE_ID={ui_uuids['eggs']}")
        print(
            "\nFlask will read these at startup to build the image_server URLs for\n"
            "the page background and the cart fallback image.\n"
            "Run 'flask run' (or restart the server) after updating .env.\n"
        )

    conn.close()


if __name__ == "__main__":
    main()
