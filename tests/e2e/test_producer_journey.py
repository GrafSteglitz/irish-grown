"""
E2E test: producer dashboard journey.

  Login → Dashboard loads → Add product → Edit product → Create coupon
"""

import os
import pytest
from playwright.sync_api import expect
from conftest import BASE_URL, PRODUCER_USERNAME, PRODUCER_PASSWORD

FAKE_PNG_PATH = os.path.join(os.path.dirname(__file__), "_fake_product.png")

FAKE_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture(scope="module", autouse=True)
def create_fake_png():
    with open(FAKE_PNG_PATH, "wb") as f:
        f.write(FAKE_PNG)
    yield
    if os.path.exists(FAKE_PNG_PATH):
        os.remove(FAKE_PNG_PATH)


def _login_producer(page):
    page.goto(f"{BASE_URL}/producer_login")
    page.locator("input[type='text'], input[name='username']").first.fill(PRODUCER_USERNAME)
    page.locator("input[type='password']").first.fill(PRODUCER_PASSWORD)
    page.get_by_role("button", name="Login").first.click()
    page.wait_for_url("**/producer_dashboard**", timeout=8000)


class TestProducerJourney:

    def test_producer_login_page_loads(self, page):
        page.goto(f"{BASE_URL}/producer_login")
        expect(page.locator("input[type='password']").first).to_be_visible(timeout=5000)

    def test_producer_login_success(self, page):
        _login_producer(page)
        expect(page).to_have_url(f"{BASE_URL}/producer_dashboard")

    def test_dashboard_tabs_visible(self, page):
        _login_producer(page)
        expect(page.get_by_role("button", name="Products").or_(
            page.get_by_text("Products", exact=True)
        ).first).to_be_visible(timeout=5000)

    def test_products_tab_loads_table(self, page):
        _login_producer(page)
        page.get_by_role("button", name="Products").or_(
            page.locator(".tab-button", has_text="Products")
        ).first.click()
        page.wait_for_timeout(1500)
        expect(page.locator("#product-table")).to_be_visible(timeout=5000)

    def test_add_product_modal_opens(self, page):
        _login_producer(page)
        page.get_by_role("button", name="Products").or_(
            page.locator(".tab-button", has_text="Products")
        ).first.click()
        page.wait_for_timeout(500)
        page.get_by_role("button", name="Add Product").or_(
            page.get_by_role("button", name="New Product")
        ).first.click()
        expect(page.locator("#addProductModal")).to_be_visible(timeout=5000)

    def test_add_product_flow(self, page):
        _login_producer(page)
        page.get_by_role("button", name="Products").or_(
            page.locator(".tab-button", has_text="Products")
        ).first.click()
        page.wait_for_timeout(500)

        page.get_by_role("button", name="Add Product").or_(
            page.get_by_role("button", name="New Product")
        ).first.click()
        page.wait_for_timeout(500)

        page.locator("#product-name").fill("E2E Honey Jar")
        page.locator("#product-category").select_option("Honey & Bee Products")
        page.locator("#product-description").fill("Pure wildflower honey.")
        page.locator("#product-stock").fill("15")
        page.locator("input[name='price']").fill("8.00")

        # Upload image
        page.locator("#product-image").set_input_files(FAKE_PNG_PATH)

        page.locator(".submit-btn").first.click()
        page.wait_for_timeout(3000)

        # Modal should close and product appear in table
        expect(page.locator("#addProductModal")).not_to_be_visible(timeout=5000)
        expect(page.get_by_text("E2E Honey Jar", exact=False)).to_be_visible(timeout=5000)

    def test_product_filter_works(self, page):
        _login_producer(page)
        page.get_by_role("button", name="Products").or_(
            page.locator(".tab-button", has_text="Products")
        ).first.click()
        page.wait_for_timeout(1500)

        search = page.locator("#product-search-filter")
        if search.is_visible():
            search.fill("zzznomatch")
            page.wait_for_timeout(500)
            rows = page.locator("#product-table tbody tr").all()
            assert len(rows) == 0

    def test_discounts_tab_opens(self, page):
        _login_producer(page)
        page.get_by_role("button", name="Discounts").or_(
            page.locator(".tab-button", has_text="Discount")
        ).first.click()
        page.wait_for_timeout(500)
        expect(page.locator("#coupon-form")).to_be_visible(timeout=5000)

    def test_create_coupon_flow(self, page):
        _login_producer(page)
        page.get_by_role("button", name="Discounts").or_(
            page.locator(".tab-button", has_text="Discount")
        ).first.click()
        page.wait_for_timeout(500)

        page.locator("#coup-code").fill("E2ETEST")
        page.locator("#coup-type").select_option("percent")
        page.wait_for_timeout(300)

        # Label should now read "Percentage"
        label = page.locator("#coup-amount-label").inner_text()
        assert "percentage" in label.lower() or "percent" in label.lower()

        page.locator("#coup-amount").fill("15")
        page.locator("#coup-auto-apply").check()

        page.get_by_role("button", name="Create Coupon").click()
        page.wait_for_timeout(2000)

        expect(page.get_by_text("E2ETEST", exact=False)).to_be_visible(timeout=5000)

    def test_amount_label_changes_with_type(self, page):
        _login_producer(page)
        page.get_by_role("button", name="Discounts").or_(
            page.locator(".tab-button", has_text="Discount")
        ).first.click()
        page.wait_for_timeout(500)

        page.locator("#coup-type").select_option("fixed")
        page.wait_for_timeout(300)
        label = page.locator("#coup-amount-label").inner_text()
        assert "amount" in label.lower()

        page.locator("#coup-type").select_option("percent")
        page.wait_for_timeout(300)
        label = page.locator("#coup-amount-label").inner_text()
        assert "percentage" in label.lower() or "percent" in label.lower()
