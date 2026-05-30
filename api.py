"""
api.py – REST API blueprint for Irish Grown (PostgreSQL backend).

All routes are mounted under /api (registered in app.py).

Route map
---------
Auth
  POST  /api/auth/customer/login
  POST  /api/auth/customer/register
  POST  /api/auth/producer/login
  POST  /api/auth/producer/onboarding/account
  POST  /api/auth/producer/onboarding/complete
  POST  /api/auth/logout
  GET   /api/auth/me

Cart
  GET   /api/cart/contents
  POST  /api/cart/add
  POST  /api/cart/remove
  POST  /api/cart/update

Checkout
  POST  /api/checkout/submit

Coupons
  GET   /api/coupons
  POST  /api/coupons/create
  POST  /api/coupons/delete
  GET   /api/coupons/validate

Products
  POST  /api/products/add
  POST  /api/products/update-stock
  GET   /api/search
  GET   /api/products
  GET   /api/unsplash/search
  POST  /api/products/generate-image

Markets / Producers (public)
  GET   /api/markets
  GET   /api/producers
  GET   /api/producers/<username>

Producer settings
  GET   /api/producer/settings
  POST  /api/producer/settings
  GET   /api/producer/pickup-locations
  POST  /api/producer/product-delivery

Customer account
  GET   /api/account/me

Featured products (public)
  GET   /api/featured-products

Reviews
  POST  /api/reviews

Producer image library
  GET   /api/producer/library-images

Admin
  GET   /api/admin/analytics
"""

import base64
import io
import os
import re
import uuid
from datetime import datetime, date
from functools import wraps
from pathlib import Path

import psycopg2.extras
import requests as http_requests
from flask import Blueprint, request, jsonify, session
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from extensions import limiter
from db import get_db, db_fetchone, db_fetchall, db_execute
from validators import validate_password, validate_username, check_password

# ── Blueprint ─────────────────────────────────────────────────────────────────

api = Blueprint("api", __name__, url_prefix="/api")

# ── Constants ─────────────────────────────────────────────────────────────────

ALLOWED_EXTENSIONS  = {"png", "jpg", "jpeg", "gif", "webp"}
ALLOWED_MIMES       = {"image/png", "image/jpeg", "image/gif", "image/webp"}
MAX_UPLOAD_BYTES    = 5 * 1024 * 1024
UPLOAD_FOLDER       = "static"
PRODUCTS_IMG_FOLDER = os.path.join("static", "img", "products")
UNSPLASH_ACCESS_KEY = os.getenv("UNSPLASH_ACCESS_KEY", "")
PDF_UPLOAD_FOLDER  = os.path.join("static", "producer_docs")
IMAGE_SERVER_URL    = os.getenv("IMAGE_SERVER_URL", "http://localhost:3001")
GOOGLE_API_KEY      = os.getenv("GOOGLE_API_KEY", "")

# EU 14 mandatory declarable allergens
_VALID_ALLERGENS = {
    "gluten", "crustaceans", "eggs", "fish", "peanuts", "soybeans",
    "milk", "nuts", "celery", "mustard", "sesame", "sulphites",
    "lupin", "molluscs",
}

PRODUCT_CATEGORIES = [
    "Dairy & Eggs",
    "Meat & Poultry",
    "Fish & Seafood",
    "Fruit & Vegetables",
    "Baked Goods",
    "Preserves & Jams",
    "Honey & Bee Products",
    "Drinks & Beverages",
    "Herbs & Spices",
    "Grains & Pulses",
    "Ready Meals & Sauces",
    "Other",
]

# ── Test bypass ───────────────────────────────────────────────────────────────
# Credentials that let you walk through producer onboarding without touching
# the database — useful for UI testing.  Nothing is persisted.
_TEST_PRODUCER_USERNAME = "testproducer123"
_TEST_PRODUCER_PASSWORD = "password"

DELIVERY_FEES = {
    "collect_in_person": 0.0,
    "market_pickup":     0.0,
    "dropoff_box":       0.0,
    "producer_delivery": 3.99,
}

# ── Auth decorators ───────────────────────────────────────────────────────────

def _require_login(f):
    @wraps(f)
    def _wrap(*args, **kwargs):
        if not session.get("logged_in"):
            return jsonify({"status": "error", "message": "Login required"}), 401
        return f(*args, **kwargs)
    return _wrap


def _require_producer(f):
    @wraps(f)
    def _wrap(*args, **kwargs):
        if not (session.get("logged_in") and session.get("user_type") == "producer"):
            return jsonify({"status": "error", "message": "Producer login required"}), 403
        return f(*args, **kwargs)
    return _wrap


def _require_customer(f):
    @wraps(f)
    def _wrap(*args, **kwargs):
        if not (session.get("logged_in") and session.get("user_type") == "customer"):
            return jsonify({"status": "error", "message": "Customer login required"}), 401
        return f(*args, **kwargs)
    return _wrap


def _require_admin(f):
    @wraps(f)
    def _wrap(*args, **kwargs):
        if not (session.get("logged_in") and session.get("username") == "admin"):
            return jsonify({"status": "error", "message": "Admin access required"}), 403
        return f(*args, **kwargs)
    return _wrap


def _image_url(image_path: str | None) -> str:
    """Return the public URL for an image path stored in the DB.

    Paths that contain no slash are image-server UUIDs; anything else is a
    legacy static file served directly by Flask.
    """
    if not image_path:
        return ""
    if "/" not in image_path:
        return f"{IMAGE_SERVER_URL}/images/{image_path}"
    return f"/static/{image_path}"


def _upload_to_image_server(data: bytes, filename: str, content_type: str,
                             tags: list[str] | None = None,
                             directory: str | None = None) -> str | None:
    """POST raw bytes to the Rust image server, return the image UUID or None."""
    try:
        resp = http_requests.post(
            f"{IMAGE_SERVER_URL}/images",
            files={"image": (filename, data, content_type)},
            timeout=15,
        )
        resp.raise_for_status()
        image_id = resp.json()["id"]
    except Exception:
        return None

    if tags:
        try:
            http_requests.post(
                f"{IMAGE_SERVER_URL}/images/{image_id}/tags",
                json={"tags": tags},
                timeout=5,
            )
        except Exception:
            pass

    if directory:
        try:
            http_requests.post(f"{IMAGE_SERVER_URL}/dirs", json={"name": directory}, timeout=5)
            http_requests.post(f"{IMAGE_SERVER_URL}/dirs/{directory}/images/{image_id}", timeout=5)
        except Exception:
            pass

    return image_id


def _allowed_image(filename: str, content_type: str) -> bool:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return ext in ALLOWED_EXTENSIONS and content_type in ALLOWED_MIMES

# ── Auth ──────────────────────────────────────────────────────────────────────

@api.route("/auth/customer/login", methods=["POST"])
@limiter.limit("10 per minute; 50 per day")
def customer_login():
    data     = request.get_json(force=True, silent=True) or {}
    username = data.get("username", "").strip()
    password = data.get("password", "")

    if not username or not password:
        return jsonify({"status": "error", "message": "Please enter your credentials"}), 400

    row = db_fetchone(
        "SELECT username, password_hash FROM customers WHERE username = %s",
        (username,)
    )
    if not row or not check_password_hash(row["password_hash"], password):
        return jsonify({"status": "error", "message": "Incorrect credentials"}), 401

    session["user_type"] = "customer"
    session["username"]  = username
    session["logged_in"] = True
    return jsonify({"status": "success", "redirect": "/account"})


@api.route("/auth/customer/register", methods=["POST"])
@limiter.limit("5 per minute")
def customer_register():
    try:
        data = request.get_json(force=True, silent=True)
        if not data:
            return jsonify({"status": "error", "message": "No data received"}), 400

        name     = data.get("name",     "").strip()
        email    = data.get("email",    "").strip().lower()
        username = data.get("username", "").strip()
        password = data.get("password", "")

        if not all([name, email, username, password]):
            return jsonify({"status": "error", "message": "All fields are required"})

        if not re.match(r"^[\w.+-]+@[\w-]+\.[a-zA-Z]{2,}$", email):
            return jsonify({"status": "error", "message": "Invalid email address"})

        if len(name) > 120:
            return jsonify({"status": "error", "message": "Name too long (max 120 characters)"})

        username_ok = validate_username(username)
        if not username_ok[0]:
            return jsonify({"status": "error", "message": username_ok[1]})

        password_ok = validate_password(password)
        if not password_ok[0]:
            return jsonify({"status": "error", "message": password_ok[1]})

        # Check uniqueness
        conflict = db_fetchone(
            "SELECT username FROM customers WHERE username = %s OR email = %s",
            (username, email)
        )
        if conflict:
            if conflict["username"] == username:
                return jsonify({"status": "error", "message": "Username already taken"})
            return jsonify({"status": "error", "message": "Email address already registered"})

        db_execute(
            "INSERT INTO customers (username, display_name, email, password_hash) VALUES (%s, %s, %s, %s)",
            (username, name, email, generate_password_hash(password))
        )

        session["user_type"] = "customer"
        session["username"]  = username
        session["logged_in"] = True
        return jsonify({"status": "success", "redirect": "/account"})

    except Exception as e:
        print(f"[customer_register] Error: {e}")
        return jsonify({"status": "error", "message": "A server error occurred. Please try again."}), 500


@api.route("/auth/producer/login", methods=["POST"])
@limiter.limit("10 per minute; 50 per day")
def producer_login():
    data     = request.get_json(force=True, silent=True) or {}
    username = data.get("username", "").strip()
    password = data.get("password", "")

    if not username or not password:
        return jsonify({"status": "error", "message": "Please enter your credentials"}), 400

    if check_password(username, password):
        session["user_type"] = "producer"
        session["username"]  = username
        session["logged_in"] = True
        return jsonify({"status": "success", "redirect": "/producer_dashboard"})

    return jsonify({"status": "error", "message": "Incorrect credentials"}), 401


@api.route("/auth/producer/onboarding/account", methods=["POST"])
@limiter.limit("10 per minute")
def producer_onboarding_account():
    data = request.get_json(force=True, silent=True)
    if not data:
        return jsonify({"status": "error", "message": "No data received"}), 400

    username = data.get("username", "").strip()
    password = data.get("password", "")

    if username == _TEST_PRODUCER_USERNAME and password == _TEST_PRODUCER_PASSWORD:
        return jsonify({"status": "success"})

    username_ok = validate_username(username)
    if not username_ok[0]:
        return jsonify({"status": "error", "message": username_ok[1]})

    password_ok = validate_password(password)
    if not password_ok[0]:
        return jsonify({"status": "error", "message": password_ok[1]})

    existing = db_fetchone("SELECT 1 FROM producers WHERE username = %s", (username,))
    if existing:
        return jsonify({"status": "error", "message": "Username already taken"})

    return jsonify({"status": "success"})


def _save_pdf(file_obj):
    """Save a PDF upload to PDF_UPLOAD_FOLDER and return the relative path."""
    os.makedirs(PDF_UPLOAD_FOLDER, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.pdf"
    path = os.path.join(PDF_UPLOAD_FOLDER, filename)
    file_obj.save(path)
    return path


def _validate_pdf(file_obj, field_name):
    """Return (file_obj, None) on success or (None, error_message) on failure."""
    if not file_obj or file_obj.filename == "":
        return None, f"{field_name} is required."
    if not file_obj.filename.lower().endswith(".pdf"):
        return None, f"{field_name} must be a PDF file."
    file_obj.seek(0, 2)
    size = file_obj.tell()
    file_obj.seek(0)
    if size > MAX_UPLOAD_BYTES:
        return None, f"{field_name} must be under 5 MB."
    return file_obj, None


@api.route("/auth/producer/onboarding/complete", methods=["POST"])
@limiter.limit("10 per minute")
def producer_onboarding_complete():
    fsai_path    = None
    organic_path = None
    try:
        # Test-mode shortcut (JSON, no file uploads)
        if request.is_json:
            data     = request.get_json(force=True, silent=True) or {}
            username = data.get("username", "").strip()
            password = data.get("password", "")
            if username == _TEST_PRODUCER_USERNAME and password == _TEST_PRODUCER_PASSWORD:
                session["user_type"] = "producer"
                session["username"]  = _TEST_PRODUCER_USERNAME
                session["logged_in"] = True
                return jsonify({"status": "success", "redirect": "/producer_dashboard"})
            return jsonify({"status": "error", "message": "No data received"}), 400

        # Real submission — multipart/form-data
        f          = request.form
        username    = f.get("username",    "").strip()
        password    = f.get("password",    "")
        biz_name    = f.get("name",        "").strip()
        address     = f.get("address",     "").strip()
        eircode     = f.get("eircode",     "").strip().upper()
        county      = f.get("county",      "").strip()
        phone       = f.get("phone",       "").strip()
        description = f.get("description", "").strip()
        is_organic  = f.get("is_organic",  "0") == "1"

        import json as _json
        try:
            categories = _json.loads(f.get("categories", "[]"))
        except ValueError:
            categories = []

        if not all([username, password, biz_name, address, eircode, county, phone]):
            return jsonify({"status": "error", "message": "Missing required fields"})
        if not categories:
            return jsonify({"status": "error", "message": "Please select at least one category"})
        if len(biz_name) > 120:
            return jsonify({"status": "error", "message": "Business name too long (max 120 characters)"})
        if len(address) > 200:
            return jsonify({"status": "error", "message": "Address too long (max 200 characters)"})
        if len(description) > 1000:
            return jsonify({"status": "error", "message": "Description too long (max 1000 characters)"})
        if not re.match(r"^[A-Z0-9]{3}\s?[A-Z0-9]{4}$", eircode):
            return jsonify({"status": "error", "message": "Invalid Eircode format (e.g. D02 XY67)"})
        if not re.match(r"^[\d\s\+\-\(\)]{7,20}$", phone):
            return jsonify({"status": "error", "message": "Invalid telephone number"})

        fsai_file, err = _validate_pdf(request.files.get("fsai_cert"), "FSAI accreditation certificate")
        if err:
            return jsonify({"status": "error", "message": err})

        if is_organic:
            org_file, err = _validate_pdf(request.files.get("organic_cert"), "Organic certification")
            if err:
                return jsonify({"status": "error", "message": err})

        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute("SELECT 1 FROM producers WHERE username = %s", (username,))
                if cur.fetchone():
                    return jsonify({"status": "error", "message": "Username already taken"})

                # Save PDFs only after all validation passes
                fsai_path = _save_pdf(fsai_file)
                if is_organic:
                    organic_path = _save_pdf(org_file)

                cur.execute(
                    """INSERT INTO producers
                       (username, business_name, address, eircode, county, telephone,
                        description, password_hash, is_organic, fsai_cert_path, organic_cert_path)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                       RETURNING id""",
                    (username, biz_name, address, eircode, county, phone, description,
                     generate_password_hash(password), is_organic, fsai_path, organic_path)
                )
                producer_id = cur.fetchone()["id"]

                if categories:
                    cur.executemany(
                        "INSERT INTO producer_categories (producer_id, category) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                        [(producer_id, c) for c in categories]
                    )

                cur.execute(
                    "INSERT INTO producer_settings (producer_id) VALUES (%s) ON CONFLICT DO NOTHING",
                    (producer_id,)
                )

        session["user_type"] = "producer"
        session["username"]  = username
        session["logged_in"] = True
        return jsonify({"status": "success", "redirect": "/producer_dashboard"})

    except Exception as e:
        # Clean up any PDFs already written if the DB insert failed
        for p in (fsai_path, organic_path):
            if p and os.path.exists(p):
                os.remove(p)
        print(f"[producer_onboarding_complete] Error: {e}")
        return jsonify({
            "status": "error",
            "message": "A server error occurred. Your details are safe — please try again.",
        }), 500


@api.route("/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"status": "success", "redirect": "/"})


@api.route("/auth/me", methods=["GET"])
@_require_login
def auth_me():
    return jsonify({
        "logged_in": True,
        "username":  session.get("username"),
        "user_type": session.get("user_type"),
    })

# ── Cart ──────────────────────────────────────────────────────────────────────

@api.route("/cart/contents", methods=["GET"])
def cart_contents():
    cart = session.get("cart", [])
    # Ensure image_url is present for all items (handles items stored before this field was added)
    enriched = [{**item, "image_url": item.get("image_url") or _image_url(item.get("image", ""))} for item in cart]
    subtotal = sum(item.get("price", 0) * item.get("qty", 1) for item in enriched)
    return jsonify({"items": enriched, "subtotal": round(subtotal, 2)})


@api.route("/cart/add", methods=["POST"])
@limiter.limit("120 per minute")
def cart_add():
    data = request.get_json(force=True, silent=True)
    if not data:
        return jsonify({"status": "error", "message": "No data received"}), 400

    product_id = data.get("product_id")
    qty        = max(1, int(data.get("qty", 1)))

    # Load product + producer info in one query
    row = db_fetchone(
        """SELECT p.id::TEXT AS id, p.name, p.price, p.stock, p.image_path,
                  pr.username AS producer_username, pr.business_name AS producer_name,
                  ps.delivery_methods,
                  ARRAY(SELECT delivery_method::TEXT FROM product_delivery_methods WHERE product_id = p.id) AS product_delivery_methods,
                  COALESCE(
                      (SELECT json_agg(json_build_object(
                          'id', pl.id::TEXT, 'name', pl.name, 'address', pl.address,
                          'lat', pl.latitude, 'lng', pl.longitude, 'w3w', pl.what3words, 'type', pl.location_type
                      ))
                       FROM pickup_locations pl WHERE pl.producer_id = pr.id),
                      '[]'::json
                  ) AS pickup_locations
           FROM products p
           JOIN producers pr ON pr.id = p.producer_id
           LEFT JOIN producer_settings ps ON ps.producer_id = pr.id
           WHERE p.id = %s::UUID""",
        (product_id,)
    )
    if not row:
        return jsonify({"status": "error", "message": "Product not found"}), 404

    if row["stock"] <= 0:
        return jsonify({"status": "error", "message": "This product is out of stock"}), 409

    producer_username = row["producer_username"]
    cart = session.get("cart", [])

    # Delivery methods: product-level overrides first, then producer settings, then all
    product_dm = row.get("product_delivery_methods") or []
    producer_dm = list(row.get("delivery_methods") or [])
    effective_dm = (
        product_dm if product_dm
        else producer_dm if producer_dm
        else ["collect_in_person", "market_pickup", "dropoff_box", "producer_delivery"]
    )

    existing = next((i for i in cart if i["product_id"] == product_id), None)

    # ── Multi-producer market constraint ─────────────────────────────────────
    if not existing and cart:
        existing_usernames = {i["producer_username"] for i in cart}
        if producer_username not in existing_usernames:
            # Find markets shared by the new producer
            new_markets = set(
                r["market_id"] for r in db_fetchall(
                    "SELECT market_id FROM producer_markets pm JOIN producers pr ON pr.id = pm.producer_id WHERE pr.username = %s",
                    (producer_username,)
                )
            )
            # Find markets for all existing-cart producers
            all_market_sets = [new_markets]
            for u in existing_usernames:
                u_markets = set(
                    r["market_id"] for r in db_fetchall(
                        "SELECT market_id FROM producer_markets pm JOIN producers pr ON pr.id = pm.producer_id WHERE pr.username = %s",
                        (u,)
                    )
                )
                all_market_sets.append(u_markets)

            shared = all_market_sets[0].intersection(*all_market_sets[1:])
            if not shared:
                # Get display names for error message
                cart_producers = []
                for u in existing_usernames:
                    pr = db_fetchone("SELECT business_name FROM producers WHERE username = %s", (u,))
                    cart_producers.append(pr["business_name"] if pr else u)
                return jsonify({
                    "status":  "error",
                    "message": (
                        f"Your cart already contains items from {', '.join(cart_producers)}. "
                        "You can only mix products from different producers if they all attend "
                        "a common farmer's market. Check the Markets page to find producers "
                        "who share a market near you."
                    )
                }), 409

    if existing:
        existing["qty"] = min(existing["qty"] + qty, 99)
    else:
        cart.append({
            "product_id":        product_id,
            "name":              row["name"],
            "price":             float(row["price"]),
            "qty":               qty,
            "image":             row["image_path"] or "",
            "image_url":         _image_url(row["image_path"] or ""),
            "producer_username": producer_username,
            "producer_name":     row["producer_name"],
            "delivery_methods":  effective_dm,
            "pickup_locations":  row["pickup_locations"] or [],
        })

    session["cart"]    = cart
    session.modified   = True
    return jsonify({"status": "success", "cart_count": sum(i["qty"] for i in cart)})


@api.route("/cart/remove", methods=["POST"])
def cart_remove():
    data       = request.get_json(force=True, silent=True)
    product_id = data.get("product_id") if data else None
    cart       = [i for i in session.get("cart", []) if i["product_id"] != product_id]
    session["cart"]  = cart
    session.modified = True
    return jsonify({"status": "success"})


@api.route("/cart/update", methods=["POST"])
def cart_update():
    data       = request.get_json(force=True, silent=True)
    product_id = data.get("product_id") if data else None
    qty        = int(data.get("qty", 0)) if data else 0
    cart       = session.get("cart", [])
    if qty <= 0:
        cart = [i for i in cart if i["product_id"] != product_id]
    else:
        for item in cart:
            if item["product_id"] == product_id:
                item["qty"] = min(qty, 99)
                break
    session["cart"]  = cart
    session.modified = True
    return jsonify({"status": "success"})

# ── Checkout ──────────────────────────────────────────────────────────────────

@api.route("/checkout/submit", methods=["POST"])
@limiter.limit("10 per minute")
def checkout_submit():
    try:
        data = request.get_json(force=True, silent=True)
        if not data:
            return jsonify({"status": "error", "message": "No data received"}), 400

        cart = session.get("cart", [])
        if not cart:
            return jsonify({"status": "error", "message": "Your cart is empty"}), 400

        delivery_method = data.get("delivery_method", "producer_delivery").strip()
        needs_address   = delivery_method == "producer_delivery"
        delivery_fee    = DELIVERY_FEES.get(delivery_method, 3.99)

        contact_required = ["first_name", "last_name", "email", "phone"]
        address_required = ["address", "town", "eircode"] if needs_address else []
        for field in contact_required + address_required:
            if not data.get(field, "").strip():
                return jsonify({"status": "error", "message": f"Missing field: {field.replace('_', ' ')}"}), 400

        if not re.match(r"^[\w.+-]+@[\w-]+\.[a-zA-Z]{2,}$", data["email"].strip().lower()):
            return jsonify({"status": "error", "message": "Invalid email address"}), 400

        subtotal = sum(item.get("price", 0) * item.get("qty", 1) for item in cart)
        discount = 0.0
        coupon_code = data.get("coupon_code", "").strip().upper()

        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:

                # Validate & apply coupon
                coupon_id = None
                if coupon_code:
                    cur.execute(
                        """SELECT id, discount_type, discount_value, min_order, max_uses, uses_so_far, expires_at
                           FROM coupons
                           WHERE code = %s AND active = TRUE""",
                        (coupon_code,)
                    )
                    coupon = cur.fetchone()
                    if coupon:
                        if coupon["expires_at"] and coupon["expires_at"].date() < date.today():
                            pass  # expired — no discount
                        elif coupon["max_uses"] and coupon["uses_so_far"] >= coupon["max_uses"]:
                            pass  # used up
                        elif float(subtotal) < float(coupon["min_order"]):
                            pass  # min order not met
                        else:
                            if coupon["discount_type"] == "percent":
                                discount = round(subtotal * float(coupon["discount_value"]) / 100, 2)
                            else:
                                discount = min(float(coupon["discount_value"]), subtotal)
                            coupon_id = coupon["id"]

                # Auto-apply: if no manual coupon matched, find best eligible auto-apply coupon
                # from producers whose products are in the cart
                if not coupon_id:
                    product_ids = [item["product_id"] for item in cart if item.get("product_id")]
                    if product_ids:
                        cur.execute(
                            """SELECT c.id, c.code, c.discount_type, c.discount_value
                               FROM coupons c
                               JOIN producers p ON p.id = c.producer_id
                               JOIN products pr ON pr.producer_id = p.id
                               WHERE pr.id = ANY(%s::UUID[])
                                 AND c.active = TRUE
                                 AND c.auto_apply = TRUE
                                 AND (c.expires_at IS NULL OR c.expires_at > now())
                                 AND (c.max_uses IS NULL OR c.uses_so_far < c.max_uses)
                                 AND %s >= c.min_order
                               ORDER BY c.discount_value DESC
                               LIMIT 1""",
                            (product_ids, subtotal)
                        )
                        auto_coupon = cur.fetchone()
                        if auto_coupon:
                            if auto_coupon["discount_type"] == "percent":
                                discount = round(subtotal * float(auto_coupon["discount_value"]) / 100, 2)
                            else:
                                discount = min(float(auto_coupon["discount_value"]), subtotal)
                            coupon_id = auto_coupon["id"]
                            coupon_code = auto_coupon["code"]

                total = round(max(0, subtotal + delivery_fee - discount), 2)

                # Resolve customer_id (NULL for guest)
                customer_username = session.get("username") if session.get("user_type") == "customer" else None
                customer_id = None
                if customer_username:
                    cur.execute("SELECT id FROM customers WHERE username = %s", (customer_username,))
                    cr = cur.fetchone()
                    if cr:
                        customer_id = cr["id"]

                # Insert order
                cur.execute(
                    """INSERT INTO orders
                       (customer_id, delivery_first_name, delivery_last_name, delivery_email,
                        delivery_phone, delivery_address, delivery_town, delivery_eircode,
                        delivery_method, subtotal, delivery_fee, discount, total, coupon_code, status)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::delivery_method_t,
                               %s, %s, %s, %s, %s, 'pending'::order_status_t)
                       RETURNING id""",
                    (
                        customer_id,
                        data.get("first_name", "").strip(),
                        data.get("last_name",  "").strip(),
                        data.get("email",      "").strip().lower(),
                        data.get("phone",      "").strip(),
                        data.get("address",    "").strip() or None,
                        data.get("town",       "").strip() or None,
                        data.get("eircode",    "").strip() or None,
                        delivery_method,
                        round(subtotal, 2), round(delivery_fee, 2),
                        round(discount, 2), round(total, 2),
                        coupon_code or None,
                    )
                )
                order_id = str(cur.fetchone()["id"])

                # Insert order items
                for item in cart:
                    # Resolve product_id and producer_id (may be None if item is stale)
                    try:
                        pid_raw = item.get("product_id")
                        p_row = None
                        pr_row = None
                        if pid_raw:
                            cur.execute("SELECT id, producer_id FROM products WHERE id = %s::UUID", (pid_raw,))
                            p_row = cur.fetchone()
                        if p_row:
                            pr_row = p_row["producer_id"]
                    except Exception:
                        p_row = None
                        pr_row = None

                    cur.execute(
                        """INSERT INTO order_items
                           (order_id, product_id, producer_id, product_name, unit_price, quantity, image_path)
                           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                        (
                            order_id,
                            p_row["id"] if p_row else None,
                            pr_row if pr_row else None,
                            item.get("name", ""),
                            float(item.get("price", 0)),
                            int(item.get("qty", 1)),
                            item.get("image") or None,
                        )
                    )

                # Increment coupon usage
                if coupon_id:
                    cur.execute(
                        """UPDATE coupons SET uses_so_far = uses_so_far + 1,
                           active = CASE WHEN max_uses IS NOT NULL AND uses_so_far + 1 >= max_uses THEN FALSE ELSE active END
                           WHERE id = %s""",
                        (coupon_id,)
                    )

        session["cart"]  = []
        session.modified = True
        return jsonify({"status": "success", "order_id": order_id})

    except Exception as e:
        print(f"[checkout_submit] Error: {e}")
        return jsonify({"status": "error", "message": "Server error — please try again."}), 500

# ── Coupons ───────────────────────────────────────────────────────────────────

@api.route("/coupons", methods=["GET"])
@_require_producer
def get_coupons():
    username = session["username"]
    coupons  = db_fetchall(
        """SELECT c.id::TEXT, c.code, c.discount_type AS type, c.discount_value AS amount,
                  c.min_order, c.max_uses, c.uses_so_far AS uses,
                  c.expires_at::TEXT AS expiry, c.active, c.auto_apply,
                  c.created_at::TEXT AS created
           FROM coupons c
           JOIN producers p ON p.id = c.producer_id
           WHERE p.username = %s
           ORDER BY c.created_at DESC""",
        (username,)
    )
    return jsonify({"status": "success", "coupons": coupons})


@api.route("/coupons/create", methods=["POST"])
@_require_producer
@limiter.limit("20 per minute")
def create_coupon():
    data = request.get_json(force=True, silent=True)
    if not data:
        return jsonify({"status": "error", "message": "No data received"}), 400

    code       = data.get("code", "").strip().upper()
    dtype      = data.get("type", "percent")
    amount     = float(data.get("amount", 0))
    min_order  = float(data.get("min_order", 0))
    max_uses   = int(data.get("max_uses", 0)) or None
    expires    = data.get("expiry", "").strip() or None
    auto_apply = bool(data.get("auto_apply", False))

    if not code or not re.match(r"^[A-Z0-9_-]{3,20}$", code):
        return jsonify({"status": "error", "message": "Code must be 3–20 alphanumeric characters (hyphens/underscores allowed)"})
    if amount <= 0:
        return jsonify({"status": "error", "message": "Discount amount must be > 0"})
    if dtype == "percent" and amount > 100:
        return jsonify({"status": "error", "message": "Percentage cannot exceed 100"})

    username = session["username"]
    conflict = db_fetchone(
        """SELECT 1 FROM coupons c JOIN producers p ON p.id = c.producer_id
           WHERE p.username = %s AND c.code = %s""",
        (username, code)
    )
    if conflict:
        return jsonify({"status": "error", "message": "Coupon code already exists"})

    db_execute(
        """INSERT INTO coupons (producer_id, code, discount_type, discount_value, min_order, max_uses, expires_at, auto_apply)
           SELECT p.id, %s, %s, %s, %s, %s, %s::TIMESTAMPTZ, %s
           FROM producers p WHERE p.username = %s""",
        (code, dtype, amount, min_order, max_uses, expires, auto_apply, username)
    )
    return jsonify({"status": "success"})


@api.route("/coupons/delete", methods=["POST"])
@_require_producer
def delete_coupon():
    data     = request.get_json(force=True, silent=True)
    code     = data.get("code", "").strip().upper() if data else ""
    username = session["username"]
    db_execute(
        """DELETE FROM coupons c USING producers p
           WHERE c.producer_id = p.id AND p.username = %s AND c.code = %s""",
        (username, code)
    )
    return jsonify({"status": "success"})


@api.route("/coupons/validate", methods=["GET"])
@limiter.limit("30 per minute")
def validate_coupon():
    code  = request.args.get("code", "").strip().upper()
    total = float(request.args.get("total", 0) or 0)
    if not code:
        return jsonify({"status": "error", "message": "No code provided"})

    coupon = db_fetchone(
        """SELECT discount_type AS type, discount_value AS amount, min_order, max_uses, uses_so_far AS uses, expires_at
           FROM coupons WHERE code = %s AND active = TRUE""",
        (code,)
    )
    if not coupon:
        return jsonify({"status": "error", "message": "Invalid or expired coupon"})

    if coupon["expires_at"] and coupon["expires_at"].date() < date.today():
        return jsonify({"status": "error", "message": "This coupon has expired"})
    if coupon["max_uses"] and coupon["uses"] >= coupon["max_uses"]:
        return jsonify({"status": "error", "message": "Coupon has reached its usage limit"})
    if total < float(coupon["min_order"]):
        return jsonify({"status": "error", "message": f"Minimum order €{float(coupon['min_order']):.2f} required"})

    amount = float(coupon["amount"])
    discount = (
        round(total * amount / 100, 2) if coupon["type"] == "percent"
        else min(amount, total)
    )
    label = f"{int(amount)}%" if coupon["type"] == "percent" else f"€{amount:.2f}"
    return jsonify({
        "status":   "success",
        "code":     code,
        "discount": discount,
        "message":  f"{label} discount applied!",
    })

# ── Products ──────────────────────────────────────────────────────────────────

@api.route("/unsplash/search", methods=["GET"])
@_require_login
@limiter.limit("30 per minute")
def unsplash_search():
    q = (request.args.get("q") or "").strip()[:100]
    if not q:
        return jsonify({"results": []}), 200
    if not UNSPLASH_ACCESS_KEY:
        return jsonify({"status": "error", "message": "Unsplash not configured"}), 503

    resp = http_requests.get(
        "https://api.unsplash.com/search/photos",
        params={"query": q, "per_page": 9, "orientation": "squarish"},
        headers={"Authorization": f"Client-ID {UNSPLASH_ACCESS_KEY}"},
        timeout=8,
    )
    if not resp.ok:
        return jsonify({"status": "error", "message": "Unsplash search failed"}), 502

    photos = []
    for p in resp.json().get("results", []):
        photos.append({
            "id":                p["id"],
            "thumb":             p["urls"]["small"],
            "download_location": p["links"]["download_location"],
            "alt":               p.get("alt_description") or p.get("description") or q,
            "author":            p["user"]["name"],
            "author_url":        p["user"]["links"]["html"],
        })
    return jsonify({"results": photos}), 200


def _download_unsplash_photo(download_location: str, photo_id: str) -> str | None:
    """Download an Unsplash photo, store in the image server, return its UUID."""
    # Hit the download endpoint so Unsplash can track it (API requirement)
    dl_resp = http_requests.get(
        download_location,
        headers={"Authorization": f"Client-ID {UNSPLASH_ACCESS_KEY}"},
        timeout=8,
    )
    if not dl_resp.ok:
        return None
    download_url = dl_resp.json().get("url")
    if not download_url:
        return None

    img_resp = http_requests.get(download_url, timeout=15)
    if not img_resp.ok:
        return None

    content_type = img_resp.headers.get("Content-Type", "image/jpeg")
    ext = content_type.split("/")[-1].split(";")[0].strip() or "jpg"
    if ext not in ALLOWED_EXTENSIONS:
        ext = "jpg"

    return _upload_to_image_server(
        img_resp.content,
        f"{photo_id}.{ext}",
        content_type,
        tags=["products", "unsplash"],
        directory="products",
    )


@api.route("/products/generate-image", methods=["POST"])
@_require_login
@limiter.limit("10 per minute")
def generate_product_image():
    if not GOOGLE_API_KEY:
        return jsonify({"status": "error", "message": "AI image generation is not configured"}), 503

    data = request.get_json(silent=True) or {}
    product_name = (data.get("product_name") or "").strip()[:200]
    if not product_name:
        return jsonify({"status": "error", "message": "Product name is required"}), 400

    try:
        from google import genai
        from google.genai import types as genai_types
        client = genai.Client(api_key=GOOGLE_API_KEY)

        # Stage 1: expand product name into a detailed image prompt
        expansion = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=(
                f"You are a food photography art director. Given the Irish food product name "
                f'"{product_name}", write a single detailed image generation prompt (under 120 words) '
                f"describing a beautiful, appetising product photo. Focus on natural lighting, "
                f"rustic Irish setting, fresh ingredients, and professional composition. "
                f"Return only the prompt text, nothing else."
            ),
        )
        image_prompt = expansion.text.strip()

        # Stage 2: generate the image
        img_response = client.models.generate_content(
            model="gemini-2.0-flash-preview-image-generation",
            contents=image_prompt,
            config=genai_types.GenerateContentConfig(
                response_modalities=["IMAGE", "TEXT"],
            ),
        )

        for part in img_response.candidates[0].content.parts:
            if part.inline_data:
                encoded = base64.b64encode(part.inline_data.data).decode("utf-8")
                return jsonify({
                    "status":    "success",
                    "image_b64": encoded,
                    "mime_type": part.inline_data.mime_type,
                    "prompt":    image_prompt,
                }), 200

        return jsonify({"status": "error", "message": "No image was returned by the model"}), 502

    except Exception as exc:
        return jsonify({"status": "error", "message": f"Image generation failed: {exc}"}), 502


@api.route("/products/add", methods=["POST"])
@_require_login
def add_product():
    file       = request.files.get("image")
    image_path = None

    generated_b64  = request.form.get("generated_image_b64",  "").strip()
    generated_mime = request.form.get("generated_image_mime", "image/png").strip()

    if file and file.filename:
        if not _allowed_image(file.filename, file.content_type or ""):
            return jsonify({"status": "error", "message": "Invalid file type. Only PNG, JPG, GIF and WEBP images are allowed."}), 400
        content = file.read(MAX_UPLOAD_BYTES + 1)
        if len(content) > MAX_UPLOAD_BYTES:
            return jsonify({"status": "error", "message": "File is too large (max 5MB)"}), 413
        image_path = _upload_to_image_server(
            content,
            file.filename,
            file.content_type or "image/jpeg",
            tags=["products"],
            directory="products",
        )
        if not image_path:
            return jsonify({"status": "error", "message": "Image upload failed. Please try again."}), 502
    elif generated_b64:
        try:
            img_bytes = base64.b64decode(generated_b64)
        except Exception:
            return jsonify({"status": "error", "message": "Invalid generated image data"}), 400
        if len(img_bytes) > MAX_UPLOAD_BYTES:
            return jsonify({"status": "error", "message": "Generated image is too large"}), 413
        ext = generated_mime.split("/")[-1].split(";")[0].strip() or "png"
        image_path = _upload_to_image_server(
            img_bytes,
            f"generated_{uuid.uuid4().hex[:8]}.{ext}",
            generated_mime,
            tags=["products", "ai-generated"],
            directory="products",
        )
        if not image_path:
            return jsonify({"status": "error", "message": "Image upload failed. Please try again."}), 502

    name        = request.form.get("name",        "")[:200]
    description = request.form.get("description", "")[:1000]
    stock       = int(request.form.get("stock",   "0") or 0)
    price       = float(request.form.get("price", "0") or 0)
    category    = request.form.get("category", "") or None
    allergens   = [a for a in request.form.getlist("allergens") if a in _VALID_ALLERGENS]
    username    = session.get("username")

    if not image_path:
        return jsonify({"status": "error", "message": "A product photo is required. Please upload one or choose a library image."}), 400

    if not category:
        return jsonify({"status": "error", "message": "Please select a product category"}), 400

    row = db_fetchone(
        """INSERT INTO products (producer_id, name, description, price, stock, category, allergens, image_path)
           SELECT p.id, %s, %s, %s, %s, %s, %s, %s FROM producers p WHERE p.username = %s
           RETURNING id""",
        (name, description or None, price, stock, category, allergens, image_path, username)
    )

    return jsonify({
        "status":     "success",
        "message":    "Product added successfully",
        "image_url":  _image_url(image_path) if image_path else None,
        "product_id": str(row["id"]) if row else None,
    }), 200


@api.route("/products/edit", methods=["POST"])
@_require_login
def edit_product():
    file      = request.files.get("image")
    new_image = None

    generated_b64  = request.form.get("generated_image_b64",  "").strip()
    generated_mime = request.form.get("generated_image_mime", "image/png").strip()

    if file and file.filename:
        if not _allowed_image(file.filename, file.content_type or ""):
            return jsonify({"status": "error", "message": "Invalid file type."}), 400
        content = file.read(MAX_UPLOAD_BYTES + 1)
        if len(content) > MAX_UPLOAD_BYTES:
            return jsonify({"status": "error", "message": "File is too large (max 5MB)"}), 413
        new_image = _upload_to_image_server(
            content,
            file.filename,
            file.content_type or "image/jpeg",
            tags=["products"],
            directory="products",
        )
        if not new_image:
            return jsonify({"status": "error", "message": "Image upload failed."}), 502
    elif generated_b64:
        try:
            img_bytes = base64.b64decode(generated_b64)
        except Exception:
            return jsonify({"status": "error", "message": "Invalid generated image data"}), 400
        if len(img_bytes) > MAX_UPLOAD_BYTES:
            return jsonify({"status": "error", "message": "Generated image is too large"}), 413
        ext = generated_mime.split("/")[-1].split(";")[0].strip() or "png"
        new_image = _upload_to_image_server(
            img_bytes,
            f"generated_{uuid.uuid4().hex[:8]}.{ext}",
            generated_mime,
            tags=["products", "ai-generated"],
            directory="products",
        )
        if not new_image:
            return jsonify({"status": "error", "message": "Image upload failed."}), 502

    product_id  = request.form.get("product_id", "").strip()
    name        = request.form.get("name", "")[:200]
    description = request.form.get("description", "")[:1000]
    price       = float(request.form.get("price", "0") or 0)
    stock       = int(request.form.get("stock", "0") or 0)
    category    = request.form.get("category", "") or None
    allergens   = [a for a in request.form.getlist("allergens") if a in _VALID_ALLERGENS]
    username    = session.get("username")

    if not product_id or not name or not category:
        return jsonify({"status": "error", "message": "Missing required fields"}), 400

    if new_image:
        updated = db_fetchone(
            """UPDATE products SET name=%s, description=%s, price=%s, stock=%s,
                  category=%s, allergens=%s, image_path=%s
               WHERE id=%s::UUID
                 AND producer_id=(SELECT id FROM producers WHERE username=%s)
               RETURNING id""",
            (name, description or None, price, stock, category, allergens, new_image, product_id, username)
        )
    else:
        updated = db_fetchone(
            """UPDATE products SET name=%s, description=%s, price=%s, stock=%s,
                  category=%s, allergens=%s
               WHERE id=%s::UUID
                 AND producer_id=(SELECT id FROM producers WHERE username=%s)
               RETURNING id""",
            (name, description or None, price, stock, category, allergens, product_id, username)
        )

    if not updated:
        return jsonify({"status": "error", "message": "Product not found or access denied"}), 404

    return jsonify({"status": "success", "message": "Product updated successfully"}), 200


@api.route("/products/update-stock", methods=["POST"])
@_require_login
def update_stock():
    data       = request.get_json(force=True, silent=True)
    product_id = data.get("id") if data else None
    new_stock  = data.get("stock") if data else None

    if product_id is None or new_stock is None:
        return jsonify({"status": "error", "message": "Missing product ID or stock level"}), 400

    username = session.get("username")
    try:
        updated = db_fetchone(
            """UPDATE products SET stock = %s
               WHERE id = %s::UUID
               AND producer_id = (SELECT id FROM producers WHERE username = %s)
               RETURNING id""",
            (int(new_stock), product_id, username)
        )
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

    if not updated:
        return jsonify({"status": "error", "message": "Product not found"}), 404

    return jsonify({"status": "success", "message": "Stock updated successfully"}), 200


@api.route("/search", methods=["GET"])
@limiter.limit("60 per minute")
def search():
    query = request.args.get("q", "").lower().strip()
    if not query or len(query) > 100:
        return jsonify([])

    results = db_fetchall(
        """SELECT p.id::TEXT AS id, p.name, p.description, p.price, p.stock, p.image_path AS image,
                  pr.username AS producer, pr.business_name AS producer_display, pr.county AS producer_county,
                  p.category
           FROM products p
           JOIN producers pr ON pr.id = p.producer_id
           WHERE LOWER(p.name) LIKE %s OR LOWER(COALESCE(p.description, '')) LIKE %s
           LIMIT 50""",
        (f"%{query}%", f"%{query}%")
    )
    for r in results:
        r["image_url"] = _image_url(r.get("image", ""))
    return jsonify(results)

# ── Public catalogue data ─────────────────────────────────────────────────────

@api.route("/products", methods=["GET"])
def get_products():
    rows = db_fetchall(
        """SELECT p.id::TEXT AS id, p.name, p.description, p.price, p.stock, p.image_path AS image,
                  pr.username AS producer, pr.business_name AS producer_display, pr.county AS producer_county,
                  p.category,
                  ARRAY(SELECT delivery_method::TEXT FROM product_delivery_methods WHERE product_id = p.id) AS delivery_methods
           FROM products p
           JOIN producers pr ON pr.id = p.producer_id
           ORDER BY pr.business_name, p.name"""
    )
    for r in rows:
        r["image_url"] = _image_url(r.get("image", ""))
    categories = sorted({r["category"] for r in rows if r.get("category")})
    counties   = sorted({r["producer_county"] for r in rows if r.get("producer_county")})
    return jsonify({"products": rows, "categories": categories, "counties": counties})


@api.route("/markets", methods=["GET"])
@limiter.limit("60 per minute")
def get_markets():
    markets = db_fetchall(
        """SELECT id, name, county, town, address,
                  latitude AS lat, longitude AS lng,
                  days, open_time AS time, frequency, description
           FROM markets ORDER BY county, name"""
    )

    # Producers attending each market
    attendees = db_fetchall(
        """SELECT pm.market_id, pr.username, pr.business_name, pr.county
           FROM producer_markets pm
           JOIN producers pr ON pr.id = pm.producer_id"""
    )
    producer_markets: dict = {}
    for a in attendees:
        producer_markets.setdefault(a["market_id"], []).append(a)

    # In-stock products per producer
    products_rows = db_fetchall(
        """SELECT p.id::TEXT AS id, p.name, p.price, p.stock, p.image_path AS image,
                  pr.username AS producer
           FROM products p
           JOIN producers pr ON pr.id = p.producer_id
           WHERE p.stock > 0"""
    )
    products_by_producer: dict = {}
    for p in products_rows:
        p["image_url"] = _image_url(p.get("image", ""))
        products_by_producer.setdefault(p["producer"], []).append(p)

    enriched = []
    for m in markets:
        producers_for_market = []
        for a in producer_markets.get(m["id"], []):
            producers_for_market.append({
                "username":      a["username"],
                "business_name": a["business_name"],
                "county":        a["county"],
                "products":      products_by_producer.get(a["username"], []),
            })
        item = dict(m)
        item["attending_producers"] = producers_for_market
        enriched.append(item)

    counties = sorted({m["county"] for m in markets if m.get("county")})
    return jsonify({"markets": enriched, "counties": counties})


@api.route("/producers", methods=["GET"])
def get_producers():
    rows = db_fetchall(
        """SELECT pr.username, pr.business_name, pr.county, pr.address, pr.eircode,
                  pr.telephone, pr.description, pr.joined_at::TEXT AS joined,
                  ARRAY(SELECT category FROM producer_categories WHERE producer_id = pr.id) AS categories,
                  COUNT(p.id) AS product_count
           FROM producers pr
           LEFT JOIN products p ON p.producer_id = pr.id
           GROUP BY pr.id
           ORDER BY pr.business_name"""
    )
    return jsonify({"producers": rows})


@api.route("/producers/<username>", methods=["GET"])
def get_producer_profile(username):
    producer = db_fetchone(
        """SELECT pr.username, pr.business_name, pr.county, pr.address, pr.eircode,
                  pr.telephone, pr.description, pr.joined_at::TEXT AS joined,
                  ARRAY(SELECT category FROM producer_categories WHERE producer_id = pr.id) AS categories
           FROM producers pr WHERE pr.username = %s""",
        (username,)
    )
    if not producer:
        return jsonify({"status": "error", "message": "Producer not found"}), 404

    products = db_fetchall(
        """SELECT p.id::TEXT AS id, p.name, p.description, p.price, p.stock, p.image_path AS image,
                  p.category,
                  ARRAY(SELECT delivery_method::TEXT FROM product_delivery_methods WHERE product_id = p.id) AS delivery_methods
           FROM products p
           JOIN producers pr ON pr.id = p.producer_id
           WHERE pr.username = %s
           ORDER BY p.name""",
        (username,)
    )
    for p in products:
        p["image_url"] = _image_url(p.get("image", ""))
    return jsonify({"producer": producer, "products": products})

# ── Customer account data ─────────────────────────────────────────────────────

@api.route("/account/me", methods=["GET"])
@_require_customer
def account_me():
    username = session["username"]
    customer = db_fetchone(
        """SELECT username, display_name AS name, email, joined_at::TEXT AS joined
           FROM customers WHERE username = %s""",
        (username,)
    )
    if not customer:
        return jsonify({}), 404

    orders = db_fetchall(
        """SELECT o.id::TEXT AS id,
                  TO_CHAR(o.placed_at AT TIME ZONE 'UTC', 'DD Mon YYYY') AS date,
                  o.total::FLOAT AS total,
                  o.status::TEXT AS status,
                  COALESCE(
                      json_agg(json_build_object(
                          'name',        oi.product_name,
                          'qty',         oi.quantity,
                          'price',       oi.unit_price::FLOAT,
                          'product_id',  oi.product_id::TEXT,
                          'image_path',  oi.image_path,
                          'has_review',  (rv.id IS NOT NULL)
                      )) FILTER (WHERE oi.id IS NOT NULL),
                      '[]'::json
                  ) AS items
           FROM customers c
           JOIN orders o ON o.customer_id = c.id
           LEFT JOIN order_items oi ON oi.order_id = o.id
           LEFT JOIN reviews rv ON rv.product_id = oi.product_id AND rv.customer_id = c.id
           WHERE c.username = %s
           GROUP BY o.id, o.placed_at, o.total, o.status
           ORDER BY o.placed_at DESC""",
        (username,)
    )

    for order in orders:
        for item in order.get("items") or []:
            item["image_url"] = _image_url(item.get("image_path", ""))

    result = dict(customer)
    result["orders"] = orders
    return jsonify(result)

# ── Producer settings ─────────────────────────────────────────────────────────

@api.route("/producer/settings", methods=["GET"])
@_require_producer
def get_producer_settings():
    username = session["username"]
    settings = db_fetchone(
        """SELECT ps.payment_methods, ps.delivery_methods
           FROM producer_settings ps
           JOIN producers pr ON pr.id = ps.producer_id
           WHERE pr.username = %s""",
        (username,)
    )
    pickup_locations = db_fetchall(
        """SELECT pl.id::TEXT AS id, pl.name, pl.address,
                  pl.latitude AS lat, pl.longitude AS lng,
                  pl.what3words AS w3w, pl.location_type AS type
           FROM pickup_locations pl
           JOIN producers pr ON pr.id = pl.producer_id
           WHERE pr.username = %s""",
        (username,)
    )
    market_ids = [
        r["market_id"] for r in db_fetchall(
            """SELECT pm.market_id FROM producer_markets pm
               JOIN producers pr ON pr.id = pm.producer_id
               WHERE pr.username = %s""",
            (username,)
        )
    ]
    result = {
        "payment_methods":  list(settings["payment_methods"])  if settings and settings["payment_methods"]  else [],
        "delivery_methods": list(settings["delivery_methods"]) if settings and settings["delivery_methods"] else [],
        "pickup_locations": pickup_locations,
        "market_ids":       market_ids,
    }
    return jsonify({"status": "success", "settings": result})


@api.route("/producer/settings", methods=["POST"])
@_require_producer
@limiter.limit("30 per minute")
def save_producer_settings():
    username = session["username"]
    data     = request.get_json(force=True, silent=True) or {}

    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT id FROM producers WHERE username = %s", (username,))
            producer = cur.fetchone()
            if not producer:
                return jsonify({"status": "error", "message": "Producer not found"}), 404
            producer_id = producer["id"]

            # Ensure settings row exists
            cur.execute(
                "INSERT INTO producer_settings (producer_id) VALUES (%s) ON CONFLICT DO NOTHING",
                (producer_id,)
            )

            if "payment_methods" in data:
                allowed = {"card", "cash_collection", "cash_delivery"}
                pm = [m for m in data["payment_methods"] if m in allowed]
                cur.execute(
                    "UPDATE producer_settings SET payment_methods = %s::payment_method_t[], updated_at = now() WHERE producer_id = %s",
                    (pm, producer_id)
                )

            if "delivery_methods" in data:
                allowed = {"collect_in_person", "market_pickup", "dropoff_box", "producer_delivery"}
                dm = [m for m in data["delivery_methods"] if m in allowed]
                cur.execute(
                    "UPDATE producer_settings SET delivery_methods = %s::delivery_method_t[], updated_at = now() WHERE producer_id = %s",
                    (dm, producer_id)
                )

            if "pickup_locations" in data:
                cur.execute("DELETE FROM pickup_locations WHERE producer_id = %s", (producer_id,))
                for loc in data["pickup_locations"][:20]:
                    if not loc.get("name"):
                        continue
                    cur.execute(
                        """INSERT INTO pickup_locations (producer_id, name, address, latitude, longitude, what3words, location_type)
                           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                        (
                            producer_id,
                            str(loc.get("name", ""))[:100],
                            str(loc.get("address", ""))[:200] or None,
                            float(loc["lat"]) if loc.get("lat") else None,
                            float(loc["lng"]) if loc.get("lng") else None,
                            str(loc.get("w3w", ""))[:80] or None,
                            str(loc.get("type", "farm"))[:30],
                        )
                    )

            if "market_ids" in data:
                cur.execute(
                    "SELECT id FROM markets WHERE id = ANY(%s)",
                    (data["market_ids"],)
                )
                valid_ids = [r["id"] for r in cur.fetchall()]
                cur.execute("DELETE FROM producer_markets WHERE producer_id = %s", (producer_id,))
                for mid in valid_ids:
                    cur.execute(
                        "INSERT INTO producer_markets (producer_id, market_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                        (producer_id, mid)
                    )

    return jsonify({"status": "success"})


@api.route("/producer/pickup-locations", methods=["GET"])
def get_pickup_locations():
    usernames = request.args.getlist("u")
    if not usernames:
        return jsonify({})

    rows = db_fetchall(
        """SELECT pr.username,
                  COALESCE(
                      (SELECT json_agg(json_build_object(
                          'id', pl.id::TEXT, 'name', pl.name, 'address', pl.address,
                          'lat', pl.latitude, 'lng', pl.longitude, 'w3w', pl.what3words, 'type', pl.location_type
                      )) FROM pickup_locations pl WHERE pl.producer_id = pr.id),
                      '[]'::json
                  ) AS pickup_locations,
                  COALESCE(ps.delivery_methods::TEXT[], ARRAY['collect_in_person','market_pickup','dropoff_box','producer_delivery']) AS delivery_methods
           FROM producers pr
           LEFT JOIN producer_settings ps ON ps.producer_id = pr.id
           WHERE pr.username = ANY(%s)
           LIMIT 10""",
        (usernames[:10],)
    )
    return jsonify({r["username"]: {
        "pickup_locations": r["pickup_locations"] or [],
        "delivery_methods": list(r["delivery_methods"]) if r["delivery_methods"] else [],
    } for r in rows})


@api.route("/producer/products", methods=["GET"])
@_require_producer
def get_producer_products():
    username = session["username"]
    rows = db_fetchall(
        """SELECT p.id::TEXT AS id, p.name, p.price, p.stock, p.image_path AS image,
                  p.category, p.allergens, p.description, pr.username AS producer,
                  ARRAY(SELECT delivery_method::TEXT FROM product_delivery_methods
                        WHERE product_id = p.id) AS delivery_methods
           FROM products p
           JOIN producers pr ON pr.id = p.producer_id
           WHERE pr.username = %s
           ORDER BY p.name""",
        (username,)
    )
    for r in rows:
        r["image_url"] = _image_url(r.get("image", ""))
    return jsonify(rows)


@api.route("/producer/orders", methods=["GET"])
@_require_producer
def get_producer_orders():
    username = session["username"]
    rows = db_fetchall(
        """SELECT o.id::TEXT AS id,
                  COALESCE(c.username, o.delivery_email, 'guest') AS customer,
                  o.placed_at::TEXT AS date,
                  o.total::FLOAT AS total,
                  o.status::TEXT AS status
           FROM orders o
           JOIN order_items oi ON oi.order_id = o.id
           JOIN producers pr ON pr.id = oi.producer_id
           LEFT JOIN customers c ON c.id = o.customer_id
           WHERE pr.username = %s
           GROUP BY o.id, o.placed_at, o.total, o.status, c.username, o.delivery_email
           ORDER BY o.placed_at DESC""",
        (username,)
    )
    return jsonify(rows)


@api.route("/producer/transactions", methods=["GET"])
@_require_producer
def get_producer_transactions():
    username = session["username"]
    rows = db_fetchall(
        """SELECT 'TXN-' || UPPER(SUBSTRING(o.id::TEXT, 1, 8)) AS id,
                  o.placed_at::TEXT AS date,
                  'Sale' AS type,
                  ROUND(o.total::NUMERIC, 2)::FLOAT AS amount,
                  CASE o.status
                      WHEN 'delivered' THEN 'Completed'
                      WHEN 'cancelled' THEN 'Cancelled'
                      WHEN 'refunded'  THEN 'Cancelled'
                      ELSE 'Pending'
                  END AS status
           FROM orders o
           JOIN order_items oi ON oi.order_id = o.id
           JOIN producers pr ON pr.id = oi.producer_id
           WHERE pr.username = %s
           GROUP BY o.id, o.placed_at, o.total, o.status
           ORDER BY o.placed_at DESC""",
        (username,)
    )
    for row in rows:
        row["amount"] = f"€{row['amount']:.2f}"
    return jsonify(rows)


@api.route("/producer/product-delivery", methods=["POST"])
@_require_producer
@limiter.limit("60 per minute")
def update_product_delivery():
    data       = request.get_json(force=True, silent=True) or {}
    product_id = data.get("product_id")
    methods    = data.get("delivery_methods", [])
    username   = session["username"]

    allowed = {"collect_in_person", "market_pickup", "dropoff_box", "producer_delivery"}
    methods = [m for m in methods if m in allowed]

    # Verify product belongs to this producer
    product = db_fetchone(
        """SELECT p.id FROM products p
           JOIN producers pr ON pr.id = p.producer_id
           WHERE p.id = %s::UUID AND pr.username = %s""",
        (product_id, username)
    )
    if not product:
        return jsonify({"status": "error", "message": "Product not found or not yours"}), 404

    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM product_delivery_methods WHERE product_id = %s", (product["id"],))
            for m in methods:
                cur.execute(
                    "INSERT INTO product_delivery_methods (product_id, delivery_method) VALUES (%s, %s::delivery_method_t)",
                    (product["id"], m)
                )

    return jsonify({"status": "success"})

# ── Producer image library ────────────────────────────────────────────────────

@api.route("/producer/library-images", methods=["GET"])
@_require_producer
def library_images():
    images = []
    try:
        resp = http_requests.get(f"{IMAGE_SERVER_URL}/dirs/products", timeout=5)
        if resp.ok:
            for img in resp.json().get("images", []):
                img_id = img["id"]
                name_tags = [t for t in img.get("tags", []) if t not in ("products", "unsplash")]
                name = " ".join(name_tags).replace("_", " ").title() or img.get("filename", img_id)
                images.append({
                    "path": img_id,
                    "url":  f"{IMAGE_SERVER_URL}/images/{img_id}?w=320&h=320&fit=cover",
                    "name": name,
                })
    except Exception:
        pass
    return jsonify({"images": images})


# ── Featured products ─────────────────────────────────────────────────────────

@api.route("/featured-products", methods=["GET"])
@limiter.limit("60 per minute")
def featured_products():
    try:
        user_lat = float(request.args["lat"]) if request.args.get("lat") else None
        user_lng = float(request.args["lng"]) if request.args.get("lng") else None
    except ValueError:
        return jsonify({"status": "error", "message": "Invalid lat/lng"}), 400

    limit = min(int(request.args.get("limit", 8)), 20)

    # Score = 60 % rating + 40 % proximity (capped at ~250 km meaningful range).
    # Products with no reviews still appear, ranked by proximity then recency.
    rows = db_fetchall(
        """
        WITH product_ratings AS (
            SELECT product_id,
                   ROUND(AVG(rating)::NUMERIC, 1)::FLOAT AS avg_rating,
                   COUNT(*)::INT                          AS review_count
            FROM   reviews
            GROUP  BY product_id
        ),
        closest_pickup AS (
            SELECT pl.producer_id,
                   MIN(
                       CASE WHEN %s IS NOT NULL AND pl.latitude IS NOT NULL THEN
                           6371.0 * acos(LEAST(1.0,
                               cos(radians(%s::FLOAT)) * cos(radians(pl.latitude::FLOAT))
                               * cos(radians(pl.longitude::FLOAT) - radians(%s::FLOAT))
                               + sin(radians(%s::FLOAT)) * sin(radians(pl.latitude::FLOAT))
                           ))
                       ELSE NULL END
                   ) AS distance_km
            FROM   pickup_locations pl
            GROUP  BY pl.producer_id
        )
        SELECT
            p.id::TEXT                                    AS id,
            p.name,
            p.price::FLOAT                                AS price,
            p.image_path,
            p.category,
            pr.business_name                              AS producer_name,
            pr.username                                   AS producer_username,
            pr.county,
            COALESCE(rats.avg_rating,   0.0)              AS avg_rating,
            COALESCE(rats.review_count, 0)                AS review_count,
            ROUND(cp.distance_km::NUMERIC, 1)::FLOAT      AS distance_km,
            (
                COALESCE(rats.avg_rating, 0.0) / 5.0 * 0.6
                + CASE WHEN cp.distance_km IS NOT NULL
                      THEN 1.0 / (1.0 + cp.distance_km / 50.0) * 0.4
                      ELSE 0.0 END
            )                                             AS score
        FROM   products p
        JOIN   producers pr       ON pr.id = p.producer_id
        LEFT   JOIN product_ratings rats ON rats.product_id = p.id
        LEFT   JOIN closest_pickup  cp   ON cp.producer_id  = pr.id
        WHERE  p.stock > 0
        ORDER  BY score DESC,
                  COALESCE(rats.review_count, 0) DESC,
                  p.created_at DESC
        LIMIT  %s
        """,
        (user_lat, user_lat, user_lng, user_lat, limit)
    )
    for r in rows:
        r["image_url"] = _image_url(r.get("image_path", ""))
    return jsonify({"products": rows})


# ── Reviews ───────────────────────────────────────────────────────────────────

@api.route("/reviews", methods=["POST"])
@_require_customer
@limiter.limit("20 per minute")
def submit_review():
    username = session["username"]
    data     = request.get_json(force=True, silent=True) or {}

    product_id   = (data.get("product_id") or "").strip()
    rating       = data.get("rating")
    body         = (data.get("body") or "").strip() or None
    is_anonymous = bool(data.get("is_anonymous", False))

    if not product_id:
        return jsonify({"status": "error", "message": "product_id required"}), 400
    try:
        uuid.UUID(product_id)
    except ValueError:
        return jsonify({"status": "error", "message": "Invalid product_id"}), 400
    if not isinstance(rating, int) or not (1 <= rating <= 5):
        return jsonify({"status": "error", "message": "Rating must be 1–5"}), 400

    customer = db_fetchone("SELECT id FROM customers WHERE username = %s", (username,))
    if not customer:
        return jsonify({"status": "error", "message": "Customer not found"}), 404

    purchased = db_fetchone(
        """SELECT 1
           FROM   orders o
           JOIN   order_items oi ON oi.order_id = o.id
           WHERE  o.customer_id = %s
             AND  oi.product_id = %s::UUID
             AND  o.status      = 'delivered'
           LIMIT  1""",
        (customer["id"], product_id)
    )
    if not purchased:
        return jsonify({
            "status":  "error",
            "message": "You can only review products from delivered orders"
        }), 403

    try:
        db_execute(
            """INSERT INTO reviews (product_id, customer_id, rating, body, is_anonymous)
               VALUES (%s::UUID, %s, %s, %s, %s)""",
            (product_id, customer["id"], rating, body, is_anonymous)
        )
    except Exception as exc:
        if "reviews_one_per_customer" in str(exc):
            return jsonify({"status": "error", "message": "You have already reviewed this product"}), 409
        raise

    return jsonify({"status": "success"})


# ── Admin analytics ───────────────────────────────────────────────────────────

@api.route("/admin/analytics", methods=["GET"])
@_require_admin
@limiter.limit("30 per minute")
def admin_analytics():
    try:
        # Overview KPIs
        overview_row = db_fetchone(
            """SELECT
               (SELECT COUNT(*) FROM customers)::INT                                          AS total_customers,
               (SELECT COUNT(*) FROM producers)::INT                                          AS total_producers,
               (SELECT COUNT(*) FROM products)::INT                                           AS total_products,
               (SELECT COUNT(*) FROM orders)::INT                                             AS total_orders,
               (SELECT COALESCE(SUM(total), 0)::FLOAT FROM orders)                           AS total_revenue,
               (SELECT COUNT(*) FROM markets)::INT                                            AS active_markets,
               (SELECT COUNT(*) FROM products WHERE stock > 0 AND stock <= 5)::INT           AS low_stock_products,
               (SELECT COUNT(*) FROM products WHERE stock = 0)::INT                          AS out_of_stock_products"""
        )
        total_orders   = overview_row["total_orders"]
        total_revenue  = float(overview_row["total_revenue"])
        overview = dict(overview_row)
        overview["avg_order_value"] = round(total_revenue / total_orders, 2) if total_orders else 0.0
        overview["total_revenue"]   = round(total_revenue, 2)

        # Revenue / orders by date
        orders_by_date = db_fetchall(
            """SELECT placed_at::DATE::TEXT AS date,
                      COUNT(*)::INT         AS count,
                      ROUND(SUM(total)::NUMERIC, 2)::FLOAT AS revenue
               FROM orders
               GROUP BY placed_at::DATE
               ORDER BY date"""
        )

        # Top products
        top_products = db_fetchall(
            """SELECT oi.product_name AS name,
                      COUNT(DISTINCT oi.order_id)::INT AS orders,
                      SUM(oi.quantity)::INT             AS qty,
                      ROUND(SUM(oi.unit_price * oi.quantity)::NUMERIC, 2)::FLOAT AS revenue
               FROM order_items oi
               GROUP BY oi.product_name
               ORDER BY qty DESC
               LIMIT 10"""
        )

        # Top producers
        top_producers = db_fetchall(
            """SELECT COALESCE(pr.username, 'unknown') AS username,
                      COALESCE(pr.business_name, oi.product_name) AS business_name,
                      COUNT(DISTINCT oi.order_id)::INT AS orders,
                      SUM(oi.quantity)::INT             AS qty,
                      ROUND(SUM(oi.unit_price * oi.quantity)::NUMERIC, 2)::FLOAT AS revenue
               FROM order_items oi
               LEFT JOIN producers pr ON pr.id = oi.producer_id
               GROUP BY pr.id, pr.username, pr.business_name, oi.product_name
               ORDER BY revenue DESC
               LIMIT 10"""
        )

        # Category breakdown
        category_breakdown = db_fetchall(
            """SELECT COALESCE(p.category, 'Uncategorised') AS category,
                      SUM(oi.quantity)::INT AS qty,
                      ROUND(SUM(oi.unit_price * oi.quantity)::NUMERIC, 2)::FLOAT AS revenue
               FROM order_items oi
               LEFT JOIN products p ON p.id = oi.product_id
               GROUP BY COALESCE(p.category, 'Uncategorised')
               ORDER BY qty DESC"""
        )

        # Delivery method breakdown
        delivery_rows = db_fetchall(
            """SELECT delivery_method::TEXT AS method, COUNT(*)::INT AS count
               FROM orders GROUP BY delivery_method"""
        )
        delivery_counts = {r["method"]: r["count"] for r in delivery_rows}

        # Orders by location (town/eircode)
        orders_by_location = db_fetchall(
            """SELECT COALESCE(NULLIF(delivery_town, ''), NULLIF(delivery_eircode, ''), 'Unknown') AS location,
                      COUNT(*)::INT AS count,
                      ROUND(SUM(total)::NUMERIC, 2)::FLOAT AS revenue
               FROM orders
               GROUP BY COALESCE(NULLIF(delivery_town, ''), NULLIF(delivery_eircode, ''), 'Unknown')
               ORDER BY count DESC
               LIMIT 15"""
        )

        # Customer growth (cumulative)
        growth_rows = db_fetchall(
            "SELECT joined_at::DATE::TEXT AS date FROM customers ORDER BY joined_at"
        )
        growth = []
        for i, r in enumerate(growth_rows, 1):
            growth.append({"date": r["date"], "cumulative": i})

        # Producer counties
        producer_counties = db_fetchall(
            """SELECT COALESCE(county, 'Unknown') AS county, COUNT(*)::INT AS count
               FROM producers GROUP BY COALESCE(county, 'Unknown') ORDER BY count DESC"""
        )

        # Market attendance
        market_attendance = db_fetchall(
            """SELECT m.id AS market_id, m.name, COUNT(pm.producer_id)::INT AS producer_count
               FROM markets m
               LEFT JOIN producer_markets pm ON pm.market_id = m.id
               GROUP BY m.id, m.name
               ORDER BY producer_count DESC"""
        )

        # Recent orders
        recent_orders = db_fetchall(
            """SELECT o.id::TEXT AS id,
                      COALESCE(c.username, o.delivery_email, 'guest') AS customer,
                      o.placed_at::TEXT AS date,
                      o.total::FLOAT,
                      o.status::TEXT,
                      o.delivery_method::TEXT AS delivery_method,
                      (SELECT SUM(quantity)::INT FROM order_items WHERE order_id = o.id) AS item_count
               FROM orders o
               LEFT JOIN customers c ON c.id = o.customer_id
               ORDER BY o.placed_at DESC
               LIMIT 20"""
        )

        return jsonify({
            "overview":           overview,
            "orders_by_date":     orders_by_date,
            "top_products":       top_products,
            "top_producers":      top_producers,
            "category_breakdown": category_breakdown,
            "delivery_counts":    delivery_counts,
            "orders_by_location": orders_by_location,
            "customer_growth":    growth,
            "producer_counties":  producer_counties,
            "market_attendance":  market_attendance,
            "recent_orders":      recent_orders,
        })
    except Exception as e:
        print(f"[admin_analytics] Error: {e}")
        return jsonify({"status": "error", "message": "Analytics query failed"}), 500
