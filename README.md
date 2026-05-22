# Irish Grown

A marketplace connecting consumers with small Irish food producers. Producers list products, manage stock, create discount codes, and receive orders. Customers browse by location, add to cart, and check out.

---

## Architecture

| Component | Technology |
|---|---|
| Web server | Flask 3 + Gunicorn |
| Database | PostgreSQL |
| Image server | Rust (Axum 0.7 + Tokio) |
| Frontend | Jinja2 templates, vanilla JS, Leaflet maps |

The Flask app and the Rust image server run as separate processes. Nginx proxies both — `/images/*` goes to the image server on port 3001, everything else goes to Gunicorn on port 8000.

---

## Project structure

```
irish-grown-flask/
├── app.py                      # Flask app, page routes, auth guards
├── api.py                      # All /api/* endpoints (Blueprint)
├── db.py                       # PostgreSQL connection pool helpers
├── extensions.py               # Flask-Limiter, Flask-WTF shared instances
├── validators.py               # Password / username validation
├── schema.sql                  # Full idempotent DB schema (run to create or reset)
├── seed.sql                    # Optional sample data
├── start.sh                    # Gunicorn launcher (prod + dev modes)
├── migrate_images.py           # Migrate legacy static image paths → image server UUIDs
├── fetch_product_images.py     # Auto-download missing product images from Unsplash
├── image-server/               # Rust image server (see image-server/README.md)
├── static/
│   ├── scripts/                # Client-side JS modules
│   └── styles/                 # CSS
├── templates/                  # Jinja2 HTML templates
└── tests/                      # Automated test suite (pytest + Playwright)
```

---

## Local development setup

### Prerequisites

- Python 3.13+
- PostgreSQL 14+
- Rust toolchain (for the image server)
- [uv](https://github.com/astral-sh/uv) (recommended) or pip

### 1. Clone and install dependencies

```bash
git clone https://github.com/GrafSteglitz/irish-grown.git
cd irish-grown-flask
uv sync
```

Or with pip:
```bash
pip install -e .
```

### 2. Configure environment

Copy the example and fill in your values:

```bash
cp .env.example .env
```

Required variables:

```env
APP_KEY=your-secret-key-here

# Database
DB_HOST=localhost
DB_PORT=5432
DB_NAME=irish_grown
DB_USER=irishgrown_app
DB_PASSWORD=yourpassword

# Image server
IMAGE_SERVER_URL=http://localhost:3001

# Optional: set after running migrate_images.py
BACKGROUND_IMAGE_ID=
FALLBACK_IMAGE_ID=
```

### 3. Create the database

```bash
createdb irish_grown
psql -d irish_grown -c "CREATE ROLE irishgrown_app LOGIN PASSWORD 'yourpassword';"
psql -d irish_grown -c "GRANT ALL ON DATABASE irish_grown TO irishgrown_app;"
psql -d irish_grown -f schema.sql
```

Optionally load sample data:
```bash
psql -d irish_grown -f seed.sql
```

### 4. Start the image server

```bash
cd image-server
cargo build --release
DATA_DIR=./data BIND=127.0.0.1:3001 ./target/release/image-server
```

See [image-server/README.md](image-server/README.md) for full details.

### 5. Start the Flask app

```bash
./start.sh --dev
```

The app will be available at `http://localhost:8000`.

---

## Running in production

### Gunicorn

```bash
./start.sh                  # 4 workers on 0.0.0.0:8000
PORT=9000 WORKERS=8 ./start.sh   # custom port / worker count
```

### Nginx

Add to your site config:

```nginx
server {
    listen 443 ssl;
    server_name www.irishgrown.ie;

    client_max_body_size 10m;

    # Flask app
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    # Image server
    location /images/ {
        proxy_pass http://127.0.0.1:3001/images/;
        proxy_set_header Host $host;
    }
}
```

### Image server as a systemd service

```bash
sudo cp image-server/image-server.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now image-server
```

Edit the service file to set `WorkingDirectory`, `DATA_DIR`, and `User` to match your deployment before enabling.

---

## Database migrations

The schema is fully idempotent — `schema.sql` can be re-run safely at any time to add missing tables and columns.

For specific one-off migrations:

| Script | Purpose |
|---|---|
| `migrate_add_allergens.sql` | Add allergens column to products |
| `migrate_add_accreditation.sql` | Add FSAI / organic cert columns to producers |
| `migrate_add_reviews.sql` | Add reviews table |
| `migrate_images.py` | Migrate legacy static image paths to image server UUIDs |

After adding the `auto_apply` coupon feature, run on the live database:
```bash
sudo -u postgres psql -d irish_grown -c \
  "ALTER TABLE coupons ADD COLUMN IF NOT EXISTS auto_apply BOOLEAN NOT NULL DEFAULT FALSE;"
```

---

## Image migration

After the Rust image server is running, migrate all existing product images from `/static/img/` into it:

```bash
python migrate_images.py --server http://localhost:3001
```

This prints `BACKGROUND_IMAGE_ID` and `FALLBACK_IMAGE_ID` values — add them to your `.env`.

To auto-download images for products that have no image yet (uses Unsplash):

```bash
UNSPLASH_ACCESS_KEY=your_key python fetch_product_images.py
```

---

## Running tests

### Install test dependencies

```bash
pip install -r requirements-test.txt
playwright install chromium
```

### Backend tests (no browser needed)

Create a test database first:

```bash
createdb irish_grown_test
psql -d irish_grown_test -c "GRANT ALL ON DATABASE irish_grown_test TO irishgrown_app;"
```

Then run:

```bash
DB_NAME=irish_grown_test DB_PASSWORD=yourpassword pytest tests/ --ignore=tests/e2e
```

### E2E browser tests (Playwright)

Start the app pointing at the test database in one terminal:

```bash
DB_NAME=irish_grown_test RATELIMIT_ENABLED=False flask --app app run --port 5001
```

Then run the E2E suite:

```bash
pytest tests/e2e --base-url http://localhost:5001
```

### Full run with HTML report

```bash
DB_NAME=irish_grown_test DB_PASSWORD=yourpassword pytest
# Report saved to tests/report.html
```

---

## Key API endpoints

### Auth
| Method | Path | Description |
|---|---|---|
| `POST` | `/api/auth/customer/login` | Customer login |
| `POST` | `/api/auth/customer/register` | Customer registration |
| `POST` | `/api/auth/producer/login` | Producer login |
| `POST` | `/api/auth/producer/onboarding/account` | Validate producer credentials (step 1) |
| `POST` | `/api/auth/producer/onboarding/complete` | Complete producer onboarding (step 2) |
| `POST` | `/api/auth/logout` | Log out |

### Products & cart
| Method | Path | Description |
|---|---|---|
| `GET` | `/api/products` | List all products |
| `GET` | `/api/search?q=` | Search products |
| `POST` | `/api/products/add` | Add a product (producer) |
| `POST` | `/api/products/edit` | Edit a product (producer, owner only) |
| `POST` | `/api/products/update-stock` | Update stock level |
| `POST` | `/api/cart/add` | Add item to cart |
| `GET` | `/api/cart/contents` | Get cart contents |
| `POST` | `/api/cart/remove` | Remove item from cart |
| `POST` | `/api/checkout/submit` | Submit an order |

### Coupons
| Method | Path | Description |
|---|---|---|
| `GET` | `/api/coupons` | List producer's coupons |
| `POST` | `/api/coupons/create` | Create a coupon |
| `POST` | `/api/coupons/delete` | Delete a coupon |
| `GET` | `/api/coupons/validate?code=&total=` | Validate a coupon code |

### Producer dashboard
| Method | Path | Description |
|---|---|---|
| `GET` | `/api/producer/products` | List producer's own products |
| `GET` | `/api/producer/orders` | List producer's orders |
| `GET` | `/api/producer/settings` | Get producer settings |
| `POST` | `/api/producer/settings` | Save producer settings |

---

## Test mode

When `TEST_MODE=true` is set in `.env`, the app requires a password to access any page. This is useful for staging environments. The test-mode login page is at `/test-login`.

A built-in test producer account (`testproducer123` / `password`) bypasses the full onboarding flow for UI testing.
