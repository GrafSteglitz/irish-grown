"""Tests for the product search endpoint."""

import pytest


class TestSearch:

    def test_returns_matching_results(self, client, product):
        res = client.get("/api/search?q=eggs")
        data = res.get_json()
        assert isinstance(data, list)
        assert any("eggs" in r["name"].lower() for r in data)

    def test_empty_query_returns_empty(self, client):
        res = client.get("/api/search?q=")
        assert res.get_json() == []

    def test_no_query_returns_empty(self, client):
        res = client.get("/api/search")
        assert res.get_json() == []

    def test_query_too_long_returns_empty(self, client):
        long_q = "a" * 101
        res = client.get(f"/api/search?q={long_q}")
        assert res.get_json() == []

    def test_no_match_returns_empty_list(self, client, product):
        res = client.get("/api/search?q=zzznomatch")
        assert res.get_json() == []

    def test_results_contain_expected_fields(self, client, product):
        res = client.get("/api/search?q=eggs")
        data = res.get_json()
        if data:
            result = data[0]
            assert "name" in result
            assert "price" in result
            assert "id" in result
