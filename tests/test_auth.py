"""Tests for login and logout endpoints."""

import pytest


class TestCustomerLogin:
    def test_login_success(self, app, customer):
        c = app.test_client()
        res = c.post("/api/auth/customer/login", json={
            "username": customer["username"],
            "password": customer["password"],
        })
        assert res.status_code == 200
        assert res.get_json()["status"] == "success"

    def test_login_wrong_password(self, app, customer):
        c = app.test_client()
        res = c.post("/api/auth/customer/login", json={
            "username": customer["username"],
            "password": "WrongPass9!",
        })
        assert res.status_code == 401

    def test_login_unknown_user(self, client):
        res = client.post("/api/auth/customer/login", json={
            "username": "nobody",
            "password": "TestPass1!",
        })
        assert res.status_code == 401

    def test_login_missing_fields(self, client):
        res = client.post("/api/auth/customer/login", json={"username": "x"})
        assert res.status_code == 400


class TestProducerLogin:
    def test_login_success(self, app, producer):
        c = app.test_client()
        res = c.post("/api/auth/producer/login", json={
            "username": producer["username"],
            "password": producer["password"],
        })
        assert res.status_code == 200
        assert res.get_json()["status"] == "success"

    def test_login_wrong_password(self, app, producer):
        c = app.test_client()
        res = c.post("/api/auth/producer/login", json={
            "username": producer["username"],
            "password": "WrongPass9!",
        })
        assert res.status_code == 401

    def test_login_sets_session(self, app, producer):
        c = app.test_client()
        c.post("/api/auth/producer/login", json={
            "username": producer["username"],
            "password": producer["password"],
        })
        res = c.get("/api/auth/me")
        data = res.get_json()
        assert data["user_type"] == "producer"
        assert data["username"] == producer["username"]


class TestLogout:
    def test_logout_clears_session(self, customer_client):
        res = customer_client.post("/api/auth/logout")
        assert res.status_code == 200
        me = customer_client.get("/api/auth/me")
        assert me.get_json().get("logged_in") is not True

    def test_logout_unauthenticated(self, client):
        res = client.post("/api/auth/logout")
        assert res.status_code == 200


class TestAuthMe:
    def test_me_authenticated(self, customer_client, customer):
        res = customer_client.get("/api/auth/me")
        data = res.get_json()
        assert data["username"] == customer["username"]
        assert data["user_type"] == "customer"

    def test_me_unauthenticated(self, client):
        res = client.get("/api/auth/me")
        data = res.get_json()
        assert data.get("logged_in") is not True
