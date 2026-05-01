"""
HTTP client for the Irish Grown backend.
Maintains the Flask session cookie across app restarts.
"""

import json
from pathlib import Path

import httpx

# Change to your server address.  No trailing slash.
BASE_URL = "http://localhost:5000"

_COOKIE_FILE = Path.home() / ".irish_grown_producer_session.json"


class ApiClient:
    def __init__(self):
        self._http = httpx.Client(timeout=15.0, follow_redirects=True)
        self._load_cookies()

    # ── Cookie persistence ────────────────────────────────────────────────────

    def _save_cookies(self):
        try:
            _COOKIE_FILE.write_text(json.dumps(dict(self._http.cookies)))
        except Exception:
            pass

    def _load_cookies(self):
        try:
            if _COOKIE_FILE.exists():
                for k, v in json.loads(_COOKIE_FILE.read_text()).items():
                    self._http.cookies.set(k, v)
        except Exception:
            pass

    # ── Auth ──────────────────────────────────────────────────────────────────

    def login(self, username: str, password: str) -> dict:
        try:
            r = self._http.post(
                f"{BASE_URL}/api/auth/producer/login",
                json={"username": username, "password": password},
            )
            if r.is_success:
                self._save_cookies()
            return r.json()
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def logout(self):
        try:
            self._http.post(f"{BASE_URL}/api/auth/logout")
        except Exception:
            pass
        self._http.cookies.clear()
        if _COOKIE_FILE.exists():
            _COOKIE_FILE.unlink(missing_ok=True)

    def me(self) -> dict:
        try:
            r = self._http.get(f"{BASE_URL}/api/auth/me")
            return r.json() if r.is_success else {}
        except Exception:
            return {}

    # ── Producer data ─────────────────────────────────────────────────────────

    def products(self) -> list:
        try:
            r = self._http.get(f"{BASE_URL}/api/producer/products")
            return r.json() if r.is_success else []
        except Exception:
            return []

    def update_stock(self, product_id: str, stock: int) -> dict:
        try:
            r = self._http.post(
                f"{BASE_URL}/api/products/update-stock",
                json={"id": product_id, "stock": stock},
            )
            return r.json()
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def orders(self) -> list:
        try:
            r = self._http.get(f"{BASE_URL}/api/producer/orders")
            return r.json() if r.is_success else []
        except Exception:
            return []

    def transactions(self) -> list:
        try:
            r = self._http.get(f"{BASE_URL}/api/producer/transactions")
            return r.json() if r.is_success else []
        except Exception:
            return []
