#!/usr/bin/env python3
"""
fetch_product_images.py
-----------------------
Searches Unsplash for a photo for every product whose image_path is missing
or is not a valid UUID, downloads it, uploads it to the Rust image server,
and updates the database row.

Usage
-----
    python fetch_product_images.py [--dry-run] [--server URL] [--delay SECONDS]

Options
-------
    --dry-run        Print what would happen; make no changes.
    --server         Rust image server URL
                     (default: $IMAGE_SERVER_URL or http://127.0.0.1:3001).
    --delay          Seconds to wait between Unsplash requests (default: 1.5).

Environment
-----------
    UNSPLASH_ACCESS_KEY   Required.
    DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD, DB_SSLMODE
    IMAGE_SERVER_URL
"""

import argparse
import os
import re
import sys
import time

import psycopg2
import psycopg2.extras
import requests
from dotenv import load_dotenv

load_dotenv()

UUID_RE = re.compile(
    r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
)


def _is_valid_uuid(value: str) -> bool:
    return bool(value and UUID_RE.match(value.strip()))


def _needs_image(image_path: str | None) -> bool:
    """True if the stored path is missing, a bare filename, or a legacy static path."""
    if not image_path:
        return True
    return not _is_valid_uuid(image_path)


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


def _unsplash_search(query: str, access_key: str) -> dict | None:
    """Return the first Unsplash result for query, or None."""
    resp = requests.get(
        "https://api.unsplash.com/search/photos",
        params={"query": query, "per_page": 1, "orientation": "squarish"},
        headers={"Authorization": f"Client-ID {access_key}"},
        timeout=10,
    )
    resp.raise_for_status()
    results = resp.json().get("results", [])
    return results[0] if results else None


def _download_unsplash(photo: dict, access_key: str) -> tuple[bytes, str] | None:
    """Hit the download endpoint (required by Unsplash ToS) and return (bytes, content_type)."""
    dl_resp = requests.get(
        photo["links"]["download_location"],
        headers={"Authorization": f"Client-ID {access_key}"},
        timeout=10,
    )
    dl_resp.raise_for_status()
    url = dl_resp.json().get("url")
    if not url:
        return None

    img_resp = requests.get(url, timeout=30)
    img_resp.raise_for_status()
    content_type = img_resp.headers.get("Content-Type", "image/jpeg").split(";")[0].strip()
    return img_resp.content, content_type


def _upload(server: str, data: bytes, filename: str, content_type: str,
            tags: list[str]) -> str:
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

    requests.post(f"{server}/dirs", json={"name": "products"}, timeout=10)
    requests.post(f"{server}/dirs/products/images/{image_id}", timeout=10).raise_for_status()

    return image_id


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--server",
                        default=os.getenv("IMAGE_SERVER_URL", "http://127.0.0.1:3001"))
    parser.add_argument("--delay", type=float, default=1.5,
                        help="Seconds between Unsplash API calls")
    args = parser.parse_args()

    access_key = os.getenv("UNSPLASH_ACCESS_KEY", "")
    if not access_key:
        sys.exit("ERROR: UNSPLASH_ACCESS_KEY is not set in the environment.")

    server = args.server.rstrip("/")
    dry = args.dry_run

    if dry:
        print("[DRY RUN] No changes will be made.\n")

    # Verify image server is up
    try:
        requests.get(f"{server}/dirs", timeout=5).raise_for_status()
    except Exception as exc:
        sys.exit(f"ERROR: Cannot reach image server at {server}: {exc}")

    conn = _connect()

    with conn.cursor() as cur:
        cur.execute("SELECT id::TEXT AS id, name, image_path FROM products")
        products = [dict(r) for r in cur.fetchall()]

    to_fix = [p for p in products if _needs_image(p["image_path"])]
    print(f"{len(to_fix)} product(s) need an image.\n")

    ok, failed = 0, 0

    for product in to_fix:
        name = product["name"]
        product_id = product["id"]
        query = f"{name} food ireland"

        print(f"  {name!r} (current: {product['image_path'] or 'none'})")

        if dry:
            print(f"    WOULD search Unsplash for: {query!r}\n")
            continue

        try:
            photo = _unsplash_search(query, access_key)
            if not photo:
                print(f"    SKIP — no Unsplash results for {query!r}")
                failed += 1
                time.sleep(args.delay)
                continue

            result = _download_unsplash(photo, access_key)
            if not result:
                print(f"    SKIP — download failed")
                failed += 1
                time.sleep(args.delay)
                continue

            data, content_type = result
            ext = content_type.split("/")[-1] or "jpg"
            filename = f"{name.lower().replace(' ', '_')}.{ext}"
            tags = name.lower().split() + ["products", "unsplash"]

            image_id = _upload(server, data, filename, content_type, tags)

            with conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE products SET image_path = %s WHERE id = %s::UUID",
                        (image_id, product_id),
                    )

            print(f"    OK — {image_id}  ({photo['urls']['small']})")
            ok += 1

        except Exception as exc:
            print(f"    FAIL — {exc}")
            failed += 1

        time.sleep(args.delay)

    print(f"\nDone. {ok} updated, {failed} failed.")
    conn.close()


if __name__ == "__main__":
    main()
