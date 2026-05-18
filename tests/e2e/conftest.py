"""
Playwright E2E fixtures.

The tests require the Flask app to be running against the test database.
Start it before running the E2E suite:

    DB_NAME=irish_grown_test DB_PASSWORD=... RATELIMIT_ENABLED=False \\
        flask --app app run --port 5001

Then run:

    pytest tests/e2e --base-url http://localhost:5001
"""

import io
import os
import psycopg2
import psycopg2.extras
import pytest

BASE_URL = os.getenv("PLAYWRIGHT_BASE_URL", "http://localhost:5001")

# Shared test credentials — kept simple, recognisable in failure output.
CUSTOMER_USERNAME = "e2e_customer"
CUSTOMER_PASSWORD = "E2eTest1!"
CUSTOMER_EMAIL    = "e2ecustomer@test.com"
CUSTOMER_NAME     = "E2E Customer"

PRODUCER_USERNAME = "e2e_producer"
PRODUCER_PASSWORD = "E2eTest1!"


def _db():
    return psycopg2.connect(
        dbname=os.getenv("DB_NAME", "irish_grown_test"),
        user=os.getenv("DB_USER", "irishgrown_app"),
        password=os.getenv("DB_PASSWORD", ""),
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
    )


@pytest.fixture(scope="session", autouse=True)
def wipe_e2e_users():
    """Remove any leftover E2E users before the session starts."""
    conn = _db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM customers  WHERE username = %s", (CUSTOMER_USERNAME,)
            )
            cur.execute(
                "DELETE FROM producers  WHERE username = %s", (PRODUCER_USERNAME,)
            )
        conn.commit()
    finally:
        conn.close()
    yield
    # Optionally clean up again after the session.
    conn = _db()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM customers WHERE username = %s", (CUSTOMER_USERNAME,))
            cur.execute("DELETE FROM producers WHERE username = %s", (PRODUCER_USERNAME,))
        conn.commit()
    finally:
        conn.close()


@pytest.fixture
def base_url():
    return BASE_URL


@pytest.fixture
def page(page, base_url):
    """Playwright page pre-navigated to the base URL."""
    page.goto(base_url)
    return page
