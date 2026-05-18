"""Tests for the review submission endpoint."""

import uuid
import psycopg2.extras
import pytest
from db import get_db


def _place_delivered_order(customer_username, product_id):
    """Insert an order and order_item directly, set status to 'delivered'."""
    order_id = None
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """INSERT INTO orders
                       (customer_id, delivery_method, subtotal, delivery_fee,
                        discount, total, status)
                   SELECT c.id, 'collect_in_person', 3.50, 0, 0, 3.50, 'delivered'
                   FROM customers c WHERE c.username = %s
                   RETURNING id""",
                (customer_username,),
            )
            order_id = cur.fetchone()["id"]
            cur.execute(
                """INSERT INTO order_items (order_id, product_id, name, price, qty, image_path)
                   VALUES (%s, %s::UUID, 'Test Eggs', 3.50, 1, '')""",
                (order_id, product_id),
            )
    return str(order_id)


class TestReviews:

    def test_submit_review_on_delivered_order(self, customer_client, customer, product):
        _place_delivered_order(customer["username"], product["id"])
        res = customer_client.post("/api/reviews", json={
            "product_id": product["id"],
            "rating":     5,
            "body":       "Excellent eggs!",
            "is_anonymous": False,
        })
        data = res.get_json()
        assert res.status_code == 200
        assert data["status"] == "success"

    def test_cannot_review_without_purchase(self, customer_client, product):
        res = customer_client.post("/api/reviews", json={
            "product_id": product["id"],
            "rating":     4,
        })
        assert res.status_code in (400, 403)

    def test_cannot_review_same_product_twice(self, customer_client, customer, product):
        _place_delivered_order(customer["username"], product["id"])
        customer_client.post("/api/reviews", json={
            "product_id": product["id"],
            "rating":     5,
        })
        res = customer_client.post("/api/reviews", json={
            "product_id": product["id"],
            "rating":     3,
        })
        assert res.status_code in (400, 409)

    def test_rating_must_be_1_to_5(self, customer_client, customer, product):
        _place_delivered_order(customer["username"], product["id"])
        for bad_rating in (0, 6, -1):
            res = customer_client.post("/api/reviews", json={
                "product_id": product["id"],
                "rating":     bad_rating,
            })
            assert res.status_code in (400, 422), f"Expected error for rating={bad_rating}"

    def test_review_requires_login(self, client, product):
        res = client.post("/api/reviews", json={
            "product_id": product["id"],
            "rating":     5,
        })
        assert res.status_code in (401, 302, 403)

    def test_anonymous_review(self, customer_client, customer, product):
        _place_delivered_order(customer["username"], product["id"])
        res = customer_client.post("/api/reviews", json={
            "product_id":   product["id"],
            "rating":       4,
            "is_anonymous": True,
        })
        assert res.get_json()["status"] == "success"
