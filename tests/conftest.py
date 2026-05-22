"""
Shared fixtures for all backend (non-E2E) tests.

Setup
-----
Requires a PostgreSQL database named irish_grown_test. Create it with:

    createdb irish_grown_test
    psql -d irish_grown_test -c "CREATE ROLE irishgrown_app LOGIN PASSWORD 'yourpassword';"
    psql -d irish_grown_test -c "GRANT ALL ON DATABASE irish_grown_test TO irishgrown_app;"

Then run tests with:

    DB_NAME=irish_grown_test DB_PASSWORD=yourpassword pytest

Or add these to a .env.test file and source it first.
"""

import io
import os
import uuid

import psycopg2.extras
import pytest

# ── Environment must be set before the app is imported ───────────────────────
os.environ.setdefault("DB_NAME", "irish_grown_test")
os.environ.setdefault("APP_KEY", "test-secret-key-not-for-production")
os.environ.setdefault("WTF_CSRF_ENABLED", "False")
os.environ.setdefault("RATELIMIT_ENABLED", "False")
os.environ.setdefault("IMAGE_SERVER_URL", "http://localhost:3001")

from app import app as flask_app  # noqa: E402 – must come after env setup
from db import get_db  # noqa: E402

# Tables to truncate between tests, ordered to respect FK constraints.
_TRUNCATE = (
    "order_items",
    "orders",
    "coupons",
    "product_delivery_methods",
    "products",
    "producer_categories",
    "producer_settings",
    "producers",
    "customers",
)

# Minimal valid PDF bytes accepted by _validate_pdf().
FAKE_PDF = (
    b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    b"2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n"
    b"xref\n0 3\n0000000000 65535 f \n0000000009 00000 n \n"
    b"0000000058 00000 n \ntrailer\n<< /Size 3 /Root 1 0 R >>\n"
    b"startxref\n110\n%%EOF"
)

# Minimal valid PNG bytes (1×1 transparent pixel).
FAKE_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


# ── Session-scoped: create schema once ───────────────────────────────────────

@pytest.fixture(scope="session")
def app():
    flask_app.config.update({
        "TESTING": True,
        "WTF_CSRF_ENABLED": False,
        "SECRET_KEY": "test-secret-key-not-for-production",
        "RATELIMIT_ENABLED": False,
    })
    yield flask_app


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    schema_path = os.path.join(os.path.dirname(__file__), "..", "schema.sql")
    with open(schema_path) as fh:
        schema_sql = fh.read()
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(schema_sql)


# ── Function-scoped: wipe data before every test ─────────────────────────────

@pytest.fixture(autouse=True)
def clean_db():
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(f"TRUNCATE {', '.join(_TRUNCATE)} RESTART IDENTITY CASCADE")
    yield


# ── Basic client ─────────────────────────────────────────────────────────────

@pytest.fixture
def client(app):
    return app.test_client()


# ── Seeded entities ───────────────────────────────────────────────────────────

def _register_customer(client, username="testcustomer", password="TestPass1!"):
    client.post("/api/auth/customer/register", json={
        "name": "Test Customer",
        "email": f"{username}@test.com",
        "username": username,
        "password": password,
    })
    return {"username": username, "password": password, "email": f"{username}@test.com"}


def _register_producer(client, username="testproducer", password="TestPass1!"):
    client.post("/api/auth/producer/onboarding/complete", data={
        "username": username,
        "password": password,
        "name": "Test Farm",
        "address": "1 Farm Lane, Wicklow",
        "eircode": "A67 XY12",
        "county": "Wicklow",
        "phone": "0851234567",
        "description": "A lovely test farm.",
        "is_organic": "0",
        "categories": '["Dairy & Eggs"]',
        "fsai_cert": (io.BytesIO(FAKE_PDF), "cert.pdf", "application/pdf"),
    }, content_type="multipart/form-data")
    return {"username": username, "password": password}


@pytest.fixture
def customer(client):
    return _register_customer(client)


@pytest.fixture
def producer(client):
    return _register_producer(client)


@pytest.fixture
def producer_client(app, producer):
    c = app.test_client()
    c.post("/api/auth/producer/login", json={
        "username": producer["username"],
        "password": producer["password"],
    })
    return c


@pytest.fixture
def customer_client(app, customer):
    c = app.test_client()
    c.post("/api/auth/customer/login", json={
        "username": customer["username"],
        "password": customer["password"],
    })
    return c


@pytest.fixture
def product(producer):
    """Insert a product directly into the DB and return its id."""
    row = None
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """INSERT INTO products
                       (producer_id, name, description, price, stock, category, image_path)
                   SELECT p.id, 'Test Eggs', 'Fresh free-range eggs.', 3.50, 20,
                          'Dairy & Eggs', %s
                   FROM producers p WHERE p.username = %s
                   RETURNING id::TEXT AS id""",
                (str(uuid.uuid4()), producer["username"]),
            )
            row = dict(cur.fetchone())
    return {"id": row["id"], "name": "Test Eggs", "price": 3.50, "stock": 20}
