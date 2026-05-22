"""Tests for cart add, remove, update, and contents endpoints."""

import pytest


class TestCartAdd:

    def test_add_valid_product(self, client, product):
        res = client.post("/api/cart/add", json={
            "product_id": product["id"],
            "qty": 1,
        })
        data = res.get_json()
        assert res.status_code == 200
        assert data["status"] == "success"
        assert data["cart_count"] == 1

    def test_add_increments_existing_item(self, client, product):
        client.post("/api/cart/add", json={"product_id": product["id"], "qty": 1})
        client.post("/api/cart/add", json={"product_id": product["id"], "qty": 2})
        res = client.get("/api/cart/contents")
        items = res.get_json()["items"]
        assert items[0]["qty"] == 3

    def test_add_nonexistent_product(self, client):
        res = client.post("/api/cart/add", json={
            "product_id": "00000000-0000-0000-0000-000000000000",
            "qty": 1,
        })
        assert res.status_code == 404

    def test_add_out_of_stock_product(self, client, producer):
        import psycopg2.extras
        import uuid
        from db import get_db
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """INSERT INTO products
                           (producer_id, name, price, stock, category, image_path)
                       SELECT p.id, 'Empty Jar', 1.00, 0, 'Other', %s
                       FROM producers p WHERE p.username = %s
                       RETURNING id::TEXT AS id""",
                    (str(uuid.uuid4()), producer["username"]),
                )
                pid = cur.fetchone()["id"]
        res = client.post("/api/cart/add", json={"product_id": pid, "qty": 1})
        assert res.status_code == 409

    def test_add_requires_no_auth(self, client, product):
        # Cart add is allowed for guests
        res = client.post("/api/cart/add", json={"product_id": product["id"], "qty": 1})
        assert res.status_code == 200


class TestCartContents:

    def test_empty_cart(self, client):
        res = client.get("/api/cart/contents")
        data = res.get_json()
        assert data["items"] == []
        assert data["subtotal"] == 0.0

    def test_subtotal_calculated(self, client, product):
        client.post("/api/cart/add", json={"product_id": product["id"], "qty": 2})
        res = client.get("/api/cart/contents")
        data = res.get_json()
        expected = round(product["price"] * 2, 2)
        assert data["subtotal"] == expected

    def test_items_contain_product_fields(self, client, product):
        client.post("/api/cart/add", json={"product_id": product["id"], "qty": 1})
        items = client.get("/api/cart/contents").get_json()["items"]
        assert items[0]["name"] == product["name"]
        assert items[0]["price"] == product["price"]


class TestCartRemove:

    def test_remove_item(self, client, product):
        client.post("/api/cart/add", json={"product_id": product["id"], "qty": 1})
        client.post("/api/cart/remove", json={"product_id": product["id"]})
        items = client.get("/api/cart/contents").get_json()["items"]
        assert items == []

    def test_remove_nonexistent_item_is_safe(self, client):
        res = client.post("/api/cart/remove", json={
            "product_id": "00000000-0000-0000-0000-000000000000"
        })
        assert res.status_code == 200


class TestCartUpdate:

    def test_update_quantity(self, client, product):
        client.post("/api/cart/add", json={"product_id": product["id"], "qty": 1})
        client.post("/api/cart/update", json={
            "product_id": product["id"],
            "qty": 5,
        })
        items = client.get("/api/cart/contents").get_json()["items"]
        assert items[0]["qty"] == 5
