# image-server

Async, multi-threaded image server built with Axum + Tokio. Runs alongside the Irish Grown Flask app and is proxied through Nginx at `/images/*`.

## Features

- On-the-fly resize / format conversion with a Triangle (bilinear) filter
- WebP output via `Accept: image/webp` header negotiation
- Two-level cache: in-memory LRU (default 500 entries) backed by a disk cache
- Resize work runs on Tokio's `spawn_blocking` thread pool, never blocking the async executor
- `Cache-Control: public, max-age=31536000, immutable` on every image response (put a CDN in front for production)
- EXIF metadata extraction from JPEGs
- Virtual directories for organising images into named groups
- Tag-based image search

## Quick start

```bash
cd image-server
cargo build --release
DATA_DIR=./data BIND=0.0.0.0:3001 ./target/release/image-server
```

Environment variables:

| Variable | Default | Description |
|---|---|---|
| `DATA_DIR` | `data` | Where originals, cache, and metadata are stored |
| `BIND` | `0.0.0.0:3001` | TCP address to listen on |
| `LRU_CAPACITY` | `500` | Number of processed images held in RAM |
| `RUST_LOG` | `image_server=debug` | Log filter |

## API

### Upload an image

```
POST /images
Content-Type: multipart/form-data

field name: "image" (or "file")
```

Response `201`:
```json
{ "id": "uuid", "filename": "uuid.jpg", "content_type": "image/jpeg", "size": 123456 }
```

---

### Serve an image

```
GET /images/{id}?w=800&h=600&fit=cover
Accept: image/webp
```

Query params (all optional):

| Param | Values | Default |
|---|---|---|
| `w` | width in pixels | — (original) |
| `h` | height in pixels | — (original) |
| `fit` | `cover` · `contain` · `fill` · `scale-down` | `contain` |

Send `Accept: image/webp` to receive WebP; `Accept: image/png` for PNG; otherwise JPEG.

---

### Image metadata / EXIF

```
GET /images/{id}/meta
```

Response:
```json
{
  "id": "...",
  "content_type": "image/jpeg",
  "size": 123456,
  "tags": ["organic", "local"],
  "meta": {
    "width": 3024,
    "height": 4032,
    "format": "Jpeg",
    "color_type": "Rgb8",
    "exif": {
      "fields": [
        { "tag": "ImageDescription", "value": "..." },
        { "tag": "DateTime", "value": "2024-06-01 12:00:00" }
      ]
    }
  }
}
```

---

### List all images

```
GET /images
```

---

### Tags

```
# Add tags
POST /images/{id}/tags
Content-Type: application/json
{ "tags": ["organic", "local", "vegetable"] }

# Remove a tag
DELETE /images/{id}/tags/{tag}
```

---

### Search by tags

Returns images that have **all** specified tags.

```
GET /search?tags=organic,local
```

---

### Virtual directories

```
# Create a directory
POST /dirs
{ "name": "featured" }

# Add an image to a directory
POST /dirs/{dir}/images/{id}

# List images in a directory
GET /dirs/{dir}

# List all directories
GET /dirs
```

## Production deployment

A systemd service file is provided at `image-server/image-server.service`. Edit it to set `User`, `WorkingDirectory`, `ExecStart`, and `DATA_DIR` to match your server paths, then:

```bash
sudo cp image-server.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now image-server
sudo systemctl status image-server
```

Nginx should proxy `/images/` to the image server so browsers can reach it via the public domain:

```nginx
location /images/ {
    proxy_pass http://127.0.0.1:3001/images/;
    proxy_set_header Host $host;
}
```

Set `IMAGE_SERVER_URL=https://yourdomain.com` in the Flask `.env` so API responses return publicly reachable image URLs.

## Architecture

```
src/
├── main.rs       — Axum router, env config, AppState wiring
├── cache.rs      — LRU (parking_lot::Mutex) + disk cache (SHA-256 key)
├── storage.rs    — Image registry, tags, virtual dirs (JSON persistence)
├── metadata.rs   — EXIF reading via kamadak-exif + image dimensions
├── handlers.rs   — All HTTP handlers
└── error.rs      — AppError → HTTP response mapping
```

Key crates: `axum 0.7`, `tokio`, `image 0.25` (JPEG/PNG/WebP/GIF/BMP/TIFF + rayon),
`kamadak-exif`, `lru`, `parking_lot`, `sha2`.
