"""
E2E tests: consumer and producer onboarding flows.

These drive a real browser through the complete sign-up journeys and verify
that a new user ends up on the correct page with a live session.
"""

import os
import pytest
from playwright.sync_api import expect
from conftest import (
    BASE_URL,
    CUSTOMER_USERNAME, CUSTOMER_PASSWORD, CUSTOMER_EMAIL, CUSTOMER_NAME,
    PRODUCER_USERNAME, PRODUCER_PASSWORD,
)

FAKE_PDF_PATH = os.path.join(os.path.dirname(__file__), "_fake_cert.pdf")


@pytest.fixture(scope="module", autouse=True)
def create_fake_pdf():
    """Write a minimal PDF file to disk for upload tests."""
    content = (
        b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n"
        b"xref\n0 3\n0000000000 65535 f \n0000000009 00000 n \n"
        b"0000000058 00000 n \ntrailer\n<< /Size 3 /Root 1 0 R >>\n"
        b"startxref\n110\n%%EOF"
    )
    with open(FAKE_PDF_PATH, "wb") as f:
        f.write(content)
    yield
    if os.path.exists(FAKE_PDF_PATH):
        os.remove(FAKE_PDF_PATH)


# ─────────────────────────────────────────────────────────────────────────────
# Consumer registration
# ─────────────────────────────────────────────────────────────────────────────

class TestConsumerOnboarding:

    def test_registration_page_loads(self, page):
        page.goto(f"{BASE_URL}/login")
        # The register link / tab should be visible
        expect(page.get_by_text("Register", exact=False).first).to_be_visible()

    def test_full_registration_flow(self, page):
        page.goto(f"{BASE_URL}/login")

        # Switch to the register tab / form
        register_tab = page.get_by_role("button", name="Register").or_(
            page.get_by_role("link", name="Register")
        ).first
        register_tab.click()

        # Fill in the form
        page.get_by_label("Full Name", exact=False).fill(CUSTOMER_NAME)
        page.get_by_label("Email",     exact=False).fill(CUSTOMER_EMAIL)
        page.get_by_label("Username",  exact=False).fill(CUSTOMER_USERNAME)

        # Password fields — use locator to avoid label ambiguity
        pw_inputs = page.locator("input[type='password']")
        pw_inputs.nth(0).fill(CUSTOMER_PASSWORD)
        if pw_inputs.count() > 1:
            pw_inputs.nth(1).fill(CUSTOMER_PASSWORD)

        page.get_by_role("button", name="Register").last.click()
        page.wait_for_url(f"**/account**", timeout=8000)

        expect(page).to_have_url(f"{BASE_URL}/account")

    def test_account_page_shows_username(self, page):
        # Relies on the registration having been completed in the previous test.
        # Login with the newly created account.
        page.goto(f"{BASE_URL}/login")
        page.locator("input[type='text'], input[name='username']").first.fill(CUSTOMER_USERNAME)
        page.locator("input[type='password']").first.fill(CUSTOMER_PASSWORD)
        page.get_by_role("button", name="Login").first.click()
        page.wait_for_url("**/account**", timeout=8000)

        expect(page.get_by_text(CUSTOMER_USERNAME, exact=False)).to_be_visible()

    def test_duplicate_username_shows_error(self, page):
        page.goto(f"{BASE_URL}/login")
        register_tab = page.get_by_role("button", name="Register").or_(
            page.get_by_role("link", name="Register")
        ).first
        register_tab.click()

        page.get_by_label("Full Name", exact=False).fill("Another Person")
        page.get_by_label("Email", exact=False).fill("other@example.com")
        page.get_by_label("Username", exact=False).fill(CUSTOMER_USERNAME)
        page.locator("input[type='password']").nth(0).fill(CUSTOMER_PASSWORD)

        page.get_by_role("button", name="Register").last.click()
        page.wait_for_timeout(2000)

        expect(page.get_by_text("taken", exact=False).or_(
            page.get_by_text("already", exact=False)
        ).first).to_be_visible()


# ─────────────────────────────────────────────────────────────────────────────
# Producer onboarding
# ─────────────────────────────────────────────────────────────────────────────

class TestProducerOnboarding:

    def test_onboarding_page_loads(self, page):
        page.goto(f"{BASE_URL}/producer_onboarding")
        expect(page).to_have_title(
            lambda t: "producer" in t.lower() or "onboard" in t.lower() or "join" in t.lower(),
            timeout=5000,
        )

    def test_full_producer_onboarding_flow(self, page):
        page.goto(f"{BASE_URL}/producer_onboarding")

        # ── Step 1: account credentials ──────────────────────────────────────
        page.get_by_label("Username", exact=False).fill(PRODUCER_USERNAME)
        pw = page.locator("input[type='password']")
        pw.nth(0).fill(PRODUCER_PASSWORD)
        if pw.count() > 1:
            pw.nth(1).fill(PRODUCER_PASSWORD)

        next_btn = page.get_by_role("button", name="Next").or_(
            page.get_by_role("button", name="Continue")
        ).first
        next_btn.click()
        page.wait_for_timeout(1000)

        # ── Step 2: business details ──────────────────────────────────────────
        page.get_by_label("Business Name", exact=False).or_(
            page.get_by_label("Farm Name",     exact=False)
        ).first.fill("E2E Test Farm")

        page.get_by_label("Address", exact=False).first.fill("1 Test Road, Galway")
        page.get_by_label("Eircode", exact=False).fill("H91 AB12")
        page.get_by_label("County",  exact=False).first.fill("Galway")

        # Phone
        page.get_by_label("Phone", exact=False).or_(
            page.get_by_label("Telephone", exact=False)
        ).first.fill("0871234567")

        # Description
        desc = page.locator("textarea").first
        if desc.is_visible():
            desc.fill("A wonderful test farm for E2E purposes.")

        # Select at least one category
        category_check = page.locator("input[type='checkbox']").first
        if category_check.is_visible() and not category_check.is_checked():
            category_check.check()

        # Upload FSAI cert
        fsai_input = page.locator("input[type='file']").first
        if fsai_input.is_visible():
            fsai_input.set_input_files(FAKE_PDF_PATH)

        # Submit
        submit_btn = page.get_by_role("button", name="Submit").or_(
            page.get_by_role("button", name="Create")
        ).last
        submit_btn.click()

        page.wait_for_url("**/producer_dashboard**", timeout=10000)
        expect(page).to_have_url(f"{BASE_URL}/producer_dashboard")

    def test_producer_dashboard_accessible_after_onboarding(self, page):
        # Log in as the newly onboarded producer.
        page.goto(f"{BASE_URL}/producer_login")
        page.locator("input[type='text'], input[name='username']").first.fill(PRODUCER_USERNAME)
        page.locator("input[type='password']").first.fill(PRODUCER_PASSWORD)
        page.get_by_role("button", name="Login").first.click()
        page.wait_for_url("**/producer_dashboard**", timeout=8000)
        expect(page).to_have_url(f"{BASE_URL}/producer_dashboard")

    def test_invalid_eircode_shows_error(self, page):
        page.goto(f"{BASE_URL}/producer_onboarding")

        page.get_by_label("Username", exact=False).fill("badeircode_test")
        pw = page.locator("input[type='password']")
        pw.nth(0).fill(PRODUCER_PASSWORD)
        next_btn = page.get_by_role("button", name="Next").or_(
            page.get_by_role("button", name="Continue")
        ).first
        next_btn.click()
        page.wait_for_timeout(1000)

        page.get_by_label("Business Name", exact=False).or_(
            page.get_by_label("Farm Name", exact=False)
        ).first.fill("Bad Eircode Farm")
        page.get_by_label("Address",  exact=False).first.fill("1 Test Rd")
        page.get_by_label("Eircode",  exact=False).fill("NOTVALID")
        page.get_by_label("County",   exact=False).first.fill("Cork")
        page.get_by_label("Phone", exact=False).or_(
            page.get_by_label("Telephone", exact=False)
        ).first.fill("0871234567")

        fsai_input = page.locator("input[type='file']").first
        if fsai_input.is_visible():
            fsai_input.set_input_files(FAKE_PDF_PATH)

        category_check = page.locator("input[type='checkbox']").first
        if category_check.is_visible() and not category_check.is_checked():
            category_check.check()

        page.get_by_role("button", name="Submit").or_(
            page.get_by_role("button", name="Create")
        ).last.click()
        page.wait_for_timeout(2000)

        expect(page.get_by_text("eircode", exact=False).or_(
            page.get_by_text("invalid", exact=False)
        ).first).to_be_visible()
