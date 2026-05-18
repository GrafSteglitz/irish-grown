"""
Tests for coupon creation, validation, and auto-apply at checkout.
"""

import pytest
import psycopg2.extras
from db import get_db


def _create_coupon(client, **kwargs):
    defaults = {
        "code":       "SAVE10",
        "type":       "percent",
        "amount":     10,
        "min_order":  0,
        "max_uses":   None,
        "expiry":     None,
        "auto_apply": False,
    }
    defaults.update(kwargs)
    return client.post("/api/coupons/create", json=defaults)


def _checkout(client, product_id, coupon_code=None):
    """Add a product to cart and submit a minimal checkout."""
    client.post("/api/cart/add", json={"product_id": product_id, "qty": 1})
    payload = {
        "name":            "Test Buyer",
        "email":           "buyer@test.com",
        "delivery_method": "collect_in_person",
        "coupon_code":     coupon_code or "",
    }
    return client.post("/api/checkout/submit", json=payload)


class TestCouponCreate:

    def test_create_percent_coupon(self, producer_client):
        res = _create_coupon(producer_client, code="PCT10", type="percent", amount=10)
        assert res.get_json()["status"] == "success"

    def test_create_fixed_coupon(self, producer_client):
        res = _create_coupon(producer_client, code="FIXED2", type="fixed", amount=2)
        assert res.get_json()["status"] == "success"

    def test_create_auto_apply_coupon(self, producer_client):
        res = _create_coupon(producer_client, code="AUTO5", auto_apply=True)
        assert res.get_json()["status"] == "success"

    def test_auto_apply_stored_in_db(self, producer_client):
        _create_coupon(producer_client, code="AUTODB", auto_apply=True)
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute("SELECT auto_apply FROM coupons WHERE code = %s", ("AUTODB",))
                assert cur.fetchone()["auto_apply"] is True

    def test_percent_over_100_rejected(self, producer_client):
        res = _create_coupon(producer_client, code="BAD101", type="percent", amount=101)
        assert res.get_json()["status"] == "error"

    def test_zero_amount_rejected(self, producer_client):
        res = _create_coupon(producer_client, code="ZERO", amount=0)
        assert res.get_json()["status"] == "error"

    def test_short_code_rejected(self, producer_client):
        res = _create_coupon(producer_client, code="AB", amount=5)
        assert res.get_json()["status"] == "error"

    def test_duplicate_code_rejected(self, producer_client):
        _create_coupon(producer_client, code="DUP")
        res = _create_coupon(producer_client, code="DUP")
        assert res.get_json()["status"] == "error"

    def test_requires_producer_auth(self, client):
        res = _create_coupon(client, code="UNAUTH")
        assert res.status_code in (401, 302, 403)

    def test_coupon_appears_in_listing(self, producer_client):
        _create_coupon(producer_client, code="LISTED")
        res = producer_client.get("/api/coupons")
        codes = [c["code"] for c in res.get_json()["coupons"]]
        assert "LISTED" in codes

    def test_listing_includes_auto_apply_field(self, producer_client):
        _create_coupon(producer_client, code="CHKFLD", auto_apply=True)
        coupons = producer_client.get("/api/coupons").get_json()["coupons"]
        match = next(c for c in coupons if c["code"] == "CHKFLD")
        assert match["auto_apply"] is True


class TestCouponValidate:

    def test_valid_coupon(self, producer_client):
        _create_coupon(producer_client, code="VALID20", type="percent", amount=20)
        res = producer_client.get("/api/coupons/validate?code=VALID20&total=50")
        data = res.get_json()
        assert data["status"] == "success"
        assert data["discount"] == 10.0

    def test_invalid_code(self, client):
        res = client.get("/api/coupons/validate?code=NOSUCHCODE&total=50")
        assert res.get_json()["status"] == "error"

    def test_min_order_not_met(self, producer_client):
        _create_coupon(producer_client, code="MINORDER", min_order=100)
        res = producer_client.get("/api/coupons/validate?code=MINORDER&total=10")
        data = res.get_json()
        assert data["status"] == "error"
        assert "minimum" in data["message"].lower()

    def test_expired_coupon(self, producer_client):
        _create_coupon(producer_client, code="EXPIRED", expiry="2000-01-01")
        res = producer_client.get("/api/coupons/validate?code=EXPIRED&total=50")
        assert res.get_json()["status"] == "error"

    def test_max_uses_exhausted(self, producer_client):
        _create_coupon(producer_client, code="MAXUSED", max_uses=1)
        # Exhaust the coupon directly in the DB
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE coupons SET uses_so_far = 1 WHERE code = %s", ("MAXUSED",)
                )
        res = producer_client.get("/api/coupons/validate?code=MAXUSED&total=50")
        assert res.get_json()["status"] == "error"


class TestCouponDelete:

    def test_delete_own_coupon(self, producer_client):
        _create_coupon(producer_client, code="TODELETE")
        res = producer_client.post("/api/coupons/delete", json={"code": "TODELETE"})
        assert res.get_json()["status"] == "success"
        coupons = producer_client.get("/api/coupons").get_json()["coupons"]
        assert not any(c["code"] == "TODELETE" for c in coupons)

    def test_cannot_delete_other_producers_coupon(self, app, producer_client, producer):
        import conftest
        _create_coupon(producer_client, code="PROTECTED")
        c2 = app.test_client()
        conftest._register_producer(c2, username="thief", password="SecureP@ss1")
        c2.post("/api/auth/producer/login", json={"username": "thief", "password": "SecureP@ss1"})
        c2.post("/api/coupons/delete", json={"code": "PROTECTED"})
        # Original coupon should still exist
        coupons = producer_client.get("/api/coupons").get_json()["coupons"]
        assert any(c["code"] == "PROTECTED" for c in coupons)


class TestAutoApplyAtCheckout:

    def test_auto_apply_coupon_applied_without_code(self, client, producer_client, product):
        """An auto-apply coupon should silently discount the order."""
        _create_coupon(producer_client, code="AUTOAPPLY", type="percent",
                       amount=10, auto_apply=True)
        res = _checkout(client, product["id"], coupon_code=None)
        data = res.get_json()
        assert res.status_code == 200
        assert data["status"] == "success"
        expected_discount = round(product["price"] * 0.10, 2)
        assert data.get("discount", 0) == expected_discount

    def test_manual_code_takes_precedence_over_auto_apply(
        self, client, producer_client, product
    ):
        """If customer enters a manual code, that is used instead."""
        _create_coupon(producer_client, code="MANUAL15", type="percent",
                       amount=15, auto_apply=False)
        _create_coupon(producer_client, code="AUTOLOW",  type="percent",
                       amount=5,  auto_apply=True)
        res = _checkout(client, product["id"], coupon_code="MANUAL15")
        data = res.get_json()
        assert data["status"] == "success"
        expected = round(product["price"] * 0.15, 2)
        assert data.get("discount", 0) == expected

    def test_auto_apply_not_applied_below_min_order(
        self, client, producer_client, product
    ):
        """Auto-apply coupon with min_order above cart total should not fire."""
        _create_coupon(producer_client, code="HIGHMIN", type="fixed",
                       amount=2, min_order=500, auto_apply=True)
        res = _checkout(client, product["id"])
        data = res.get_json()
        assert data.get("discount", 0) == 0

    def test_expired_auto_apply_not_applied(self, client, producer_client, product):
        _create_coupon(producer_client, code="EXPRAUTO", type="percent",
                       amount=20, expiry="2000-01-01", auto_apply=True)
        res = _checkout(client, product["id"])
        data = res.get_json()
        assert data.get("discount", 0) == 0
