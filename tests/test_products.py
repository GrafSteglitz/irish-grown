"""Tests for product add, edit, and stock-update endpoints."""

import io
import uuid
from unittest.mock import patch

import psycopg2.extras
import pytest
from conftest import FAKE_PNG
from db import get_db

# _upload_to_image_server is mocked for all upload tests so no image server
# is needed. It returns a fake UUID that the DB will store.
_FAKE_IMAGE_UUID = str(uuid.uuid4())


def _mock_upload(*args, **kwargs):
    return _FAKE_IMAGE_UUID


class TestAddProduct:

    def test_requires_authentication(self, client):
        res = client.post("/api/products/add", data={
            "name": "Cheese",
            "category": "Dairy & Eggs",
            "stock": "5",
            "price": "4.00",
            "image": (io.BytesIO(FAKE_PNG), "cheese.png", "image/png"),
        }, content_type="multipart/form-data")
        assert res.status_code in (401, 302, 403)

    @patch("api._upload_to_image_server", side_effect=_mock_upload)
    def test_happy_path(self, _mock, producer_client):
        res = producer_client.post("/api/products/add", data={
            "name":        "Happy Eggs",
            "category":    "Dairy & Eggs",
            "description": "Lovely eggs.",
            "stock":       "12",
            "price":       "3.50",
            "image":       (io.BytesIO(FAKE_PNG), "eggs.png", "image/png"),
        }, content_type="multipart/form-data")
        data = res.get_json()
        assert res.status_code == 200
        assert data["status"] == "success"
        assert "product_id" in data

    @patch("api._upload_to_image_server", side_effect=_mock_upload)
    def test_product_appears_in_listing(self, _mock, producer_client):
        producer_client.post("/api/products/add", data={
            "name":     "Listing Test",
            "category": "Baked Goods",
            "stock":    "5",
            "price":    "2.00",
            "image":    (io.BytesIO(FAKE_PNG), "bread.png", "image/png"),
        }, content_type="multipart/form-data")
        res = producer_client.get("/api/producer/products")
        names = [p["name"] for p in res.get_json()]
        assert "Listing Test" in names

    def test_missing_image_rejected(self, producer_client):
        res = producer_client.post("/api/products/add", data={
            "name":     "No Image",
            "category": "Other",
            "stock":    "1",
            "price":    "1.00",
        }, content_type="multipart/form-data")
        data = res.get_json()
        assert data["status"] == "error"
        assert "photo" in data["message"].lower()

    def test_missing_category_rejected(self, producer_client):
        res = producer_client.post("/api/products/add", data={
            "name":  "No Category",
            "stock": "1",
            "price": "1.00",
            "image": (io.BytesIO(FAKE_PNG), "x.png", "image/png"),
        }, content_type="multipart/form-data")
        assert res.get_json()["status"] == "error"

    def test_allergens_stored(self, producer_client):
        with patch("api._upload_to_image_server", side_effect=_mock_upload):
            res = producer_client.post("/api/products/add", data={
                "name":      "Almond Cake",
                "category":  "Baked Goods",
                "stock":     "5",
                "price":     "6.00",
                "allergens": ["nuts", "gluten"],
                "image":     (io.BytesIO(FAKE_PNG), "cake.png", "image/png"),
            }, content_type="multipart/form-data")
        pid = res.get_json()["product_id"]
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute("SELECT allergens FROM products WHERE id = %s::UUID", (pid,))
                row = cur.fetchone()
        assert "nuts" in row["allergens"]
        assert "gluten" in row["allergens"]


class TestEditProduct:

    def test_edit_own_product(self, producer_client, product):
        res = producer_client.post("/api/products/edit", data={
            "product_id":  product["id"],
            "name":        "Edited Eggs",
            "category":    "Dairy & Eggs",
            "description": "Even better eggs.",
            "stock":       "8",
            "price":       "4.00",
        }, content_type="multipart/form-data")
        assert res.get_json()["status"] == "success"

    def test_edit_updates_name_in_db(self, producer_client, product):
        producer_client.post("/api/products/edit", data={
            "product_id": product["id"],
            "name":       "Renamed Product",
            "category":   "Dairy & Eggs",
            "stock":      "5",
            "price":      "3.50",
        }, content_type="multipart/form-data")
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute("SELECT name FROM products WHERE id = %s::UUID", (product["id"],))
                assert cur.fetchone()["name"] == "Renamed Product"

    def test_cannot_edit_other_producers_product(self, app, product, producer):
        # Register a second producer and try to edit the first's product
        import conftest
        c2 = app.test_client()
        conftest._register_producer(c2, username="otherproducer", password="SecureP@ss1")
        c2.post("/api/auth/producer/login", json={
            "username": "otherproducer", "password": "SecureP@ss1"
        })
        res = c2.post("/api/products/edit", data={
            "product_id": product["id"],
            "name":       "Hijacked",
            "category":   "Other",
            "stock":      "0",
            "price":      "0.01",
        }, content_type="multipart/form-data")
        data = res.get_json()
        assert data["status"] == "error"

    def test_edit_requires_authentication(self, client, product):
        res = client.post("/api/products/edit", data={
            "product_id": product["id"],
            "name":       "Anon Edit",
            "category":   "Other",
            "stock":      "1",
            "price":      "1.00",
        }, content_type="multipart/form-data")
        assert res.status_code in (401, 302, 403)

    @patch("api._upload_to_image_server", side_effect=_mock_upload)
    def test_edit_with_new_image(self, _mock, producer_client, product):
        res = producer_client.post("/api/products/edit", data={
            "product_id": product["id"],
            "name":       "Updated Image",
            "category":   "Dairy & Eggs",
            "stock":      "5",
            "price":      "3.50",
            "image":      (io.BytesIO(FAKE_PNG), "new.png", "image/png"),
        }, content_type="multipart/form-data")
        assert res.get_json()["status"] == "success"


class TestUpdateStock:

    def test_update_stock_success(self, producer_client, product):
        res = producer_client.post("/api/products/update-stock", json={
            "id":    product["id"],
            "stock": "99",
        })
        assert res.get_json()["status"] == "success"

    def test_stock_reflected_in_db(self, producer_client, product):
        producer_client.post("/api/products/update-stock", json={
            "id": product["id"], "stock": "42"
        })
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute("SELECT stock FROM products WHERE id = %s::UUID", (product["id"],))
                assert cur.fetchone()["stock"] == 42

    def test_cannot_update_other_producers_stock(self, app, product, producer):
        import conftest
        c2 = app.test_client()
        conftest._register_producer(c2, username="attacker", password="SecureP@ss1")
        c2.post("/api/auth/producer/login", json={
            "username": "attacker", "password": "SecureP@ss1"
        })
        res = c2.post("/api/products/update-stock", json={
            "id": product["id"], "stock": "0"
        })
        # Should return 404 (ownership check fails — product not found for this producer)
        assert res.status_code == 404

    def test_update_stock_requires_auth(self, client, product):
        res = client.post("/api/products/update-stock", json={
            "id": product["id"], "stock": "5"
        })
        assert res.status_code in (401, 302, 403)
