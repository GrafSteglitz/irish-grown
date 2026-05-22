"""
Tests for the consumer registration and producer onboarding flows.
These cover the full happy path and every meaningful validation branch.
"""

import io
import pytest
from conftest import FAKE_PDF


# ─────────────────────────────────────────────────────────────────────────────
# Consumer registration
# ─────────────────────────────────────────────────────────────────────────────

class TestCustomerRegistration:

    VALID = {
        "name":     "Aoife Murphy",
        "email":    "aoife@example.com",
        "username": "aoife_murphy",
        "password": "SecureP@ss1",
    }

    def test_happy_path(self, client):
        res = client.post("/api/auth/customer/register", json=self.VALID)
        data = res.get_json()
        assert res.status_code == 200
        assert data["status"] == "success"
        assert "redirect" in data

    def test_session_set_after_registration(self, client):
        client.post("/api/auth/customer/register", json=self.VALID)
        me = client.get("/api/auth/me").get_json()
        assert me["username"] == self.VALID["username"]
        assert me["user_type"] == "customer"

    def test_missing_name(self, client):
        payload = {**self.VALID, "name": ""}
        res = client.post("/api/auth/customer/register", json=payload)
        assert res.get_json()["status"] == "error"

    def test_missing_email(self, client):
        payload = {**self.VALID, "email": ""}
        res = client.post("/api/auth/customer/register", json=payload)
        assert res.get_json()["status"] == "error"

    def test_invalid_email(self, client):
        payload = {**self.VALID, "email": "not-an-email"}
        res = client.post("/api/auth/customer/register", json=payload)
        data = res.get_json()
        assert data["status"] == "error"
        assert "email" in data["message"].lower()

    def test_username_too_short(self, client):
        payload = {**self.VALID, "username": "ab"}
        res = client.post("/api/auth/customer/register", json=payload)
        assert res.get_json()["status"] == "error"

    def test_username_invalid_chars(self, client):
        payload = {**self.VALID, "username": "bad username!"}
        res = client.post("/api/auth/customer/register", json=payload)
        assert res.get_json()["status"] == "error"

    def test_weak_password_no_uppercase(self, client):
        payload = {**self.VALID, "password": "weakpass1!"}
        res = client.post("/api/auth/customer/register", json=payload)
        assert res.get_json()["status"] == "error"

    def test_weak_password_no_special_char(self, client):
        payload = {**self.VALID, "password": "WeakPass12"}
        res = client.post("/api/auth/customer/register", json=payload)
        assert res.get_json()["status"] == "error"

    def test_weak_password_too_short(self, client):
        payload = {**self.VALID, "password": "Ab1!"}
        res = client.post("/api/auth/customer/register", json=payload)
        assert res.get_json()["status"] == "error"

    def test_duplicate_username(self, client):
        client.post("/api/auth/customer/register", json=self.VALID)
        # Second registration with same username, different email
        payload = {**self.VALID, "email": "other@example.com"}
        res = client.post("/api/auth/customer/register", json=payload)
        data = res.get_json()
        assert data["status"] == "error"
        assert "username" in data["message"].lower()

    def test_duplicate_email(self, client):
        client.post("/api/auth/customer/register", json=self.VALID)
        payload = {**self.VALID, "username": "other_user"}
        res = client.post("/api/auth/customer/register", json=payload)
        data = res.get_json()
        assert data["status"] == "error"
        assert "email" in data["message"].lower()

    def test_can_login_after_registration(self, app):
        c = app.test_client()
        c.post("/api/auth/customer/register", json=self.VALID)
        # Log out, then log back in
        c.post("/api/auth/logout")
        res = c.post("/api/auth/customer/login", json={
            "username": self.VALID["username"],
            "password": self.VALID["password"],
        })
        assert res.get_json()["status"] == "success"


# ─────────────────────────────────────────────────────────────────────────────
# Producer onboarding — step 1: account validation
# ─────────────────────────────────────────────────────────────────────────────

class TestProducerOnboardingAccount:

    def test_valid_credentials_accepted(self, client):
        res = client.post("/api/auth/producer/onboarding/account", json={
            "username": "newproducer",
            "password": "SecureP@ss1",
        })
        assert res.get_json()["status"] == "success"

    def test_weak_password_rejected(self, client):
        res = client.post("/api/auth/producer/onboarding/account", json={
            "username": "newproducer",
            "password": "weakpassword",
        })
        assert res.get_json()["status"] == "error"

    def test_invalid_username_rejected(self, client):
        res = client.post("/api/auth/producer/onboarding/account", json={
            "username": "no spaces!",
            "password": "SecureP@ss1",
        })
        assert res.get_json()["status"] == "error"

    def test_duplicate_username_rejected(self, client, producer):
        res = client.post("/api/auth/producer/onboarding/account", json={
            "username": producer["username"],
            "password": "SecureP@ss1",
        })
        data = res.get_json()
        assert data["status"] == "error"
        assert "taken" in data["message"].lower()


# ─────────────────────────────────────────────────────────────────────────────
# Producer onboarding — step 2: complete (multipart submission)
# ─────────────────────────────────────────────────────────────────────────────

class TestProducerOnboardingComplete:

    BASE = {
        "username":    "farmerfinn",
        "password":    "SecureP@ss1",
        "name":        "Finn's Farm",
        "address":     "99 Green Road, Cork",
        "eircode":     "T12 AB34",
        "county":      "Cork",
        "phone":       "0861234567",
        "description": "Family-run farm in Cork.",
        "is_organic":  "0",
        "categories":  '["Fruit & Vegetables"]',
    }

    def _post(self, client, overrides=None, pdf=None):
        data = {**self.BASE, **(overrides or {})}
        if pdf is None:
            pdf = io.BytesIO(FAKE_PDF)
        data["fsai_cert"] = (pdf, "cert.pdf", "application/pdf")
        return client.post(
            "/api/auth/producer/onboarding/complete",
            data=data,
            content_type="multipart/form-data",
        )

    def test_happy_path(self, client):
        res = self._post(client)
        data = res.get_json()
        assert res.status_code == 200
        assert data["status"] == "success"
        assert data.get("redirect") == "/producer_dashboard"

    def test_session_set_as_producer(self, client):
        self._post(client)
        me = client.get("/api/auth/me").get_json()
        assert me["user_type"] == "producer"
        assert me["username"] == self.BASE["username"]

    def test_can_login_after_onboarding(self, app):
        c = app.test_client()
        data = {**self.BASE}
        data["fsai_cert"] = (io.BytesIO(FAKE_PDF), "cert.pdf", "application/pdf")
        c.post("/api/auth/producer/onboarding/complete", data=data,
               content_type="multipart/form-data")
        c.post("/api/auth/logout")
        res = c.post("/api/auth/producer/login", json={
            "username": self.BASE["username"],
            "password": self.BASE["password"],
        })
        assert res.get_json()["status"] == "success"

    def test_missing_required_field(self, client):
        res = self._post(client, overrides={"county": ""})
        assert res.get_json()["status"] == "error"

    def test_no_category_rejected(self, client):
        res = self._post(client, overrides={"categories": "[]"})
        data = res.get_json()
        assert data["status"] == "error"
        assert "category" in data["message"].lower()

    def test_invalid_eircode(self, client):
        res = self._post(client, overrides={"eircode": "BADCODE"})
        data = res.get_json()
        assert data["status"] == "error"
        assert "eircode" in data["message"].lower()

    def test_invalid_phone(self, client):
        res = self._post(client, overrides={"phone": "not-a-number"})
        data = res.get_json()
        assert data["status"] == "error"
        assert "telephone" in data["message"].lower()

    def test_missing_fsai_cert(self, client):
        data = {**self.BASE}
        # No file attached
        res = client.post("/api/auth/producer/onboarding/complete",
                          data=data, content_type="multipart/form-data")
        assert res.get_json()["status"] == "error"

    def test_duplicate_username_rejected(self, client, producer):
        res = self._post(client, overrides={"username": producer["username"]})
        data = res.get_json()
        assert data["status"] == "error"
        assert "taken" in data["message"].lower()

    def test_organic_cert_required_when_organic(self, client):
        # is_organic=1 but no organic_cert file supplied
        res = self._post(client, overrides={"is_organic": "1"})
        assert res.get_json()["status"] == "error"

    def test_organic_producer_with_both_certs(self, client):
        data = {**self.BASE, "is_organic": "1"}
        data["fsai_cert"]    = (io.BytesIO(FAKE_PDF), "fsai.pdf", "application/pdf")
        data["organic_cert"] = (io.BytesIO(FAKE_PDF), "organic.pdf", "application/pdf")
        res = client.post("/api/auth/producer/onboarding/complete",
                          data=data, content_type="multipart/form-data")
        assert res.get_json()["status"] == "success"
