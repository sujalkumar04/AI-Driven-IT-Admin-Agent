"""
Playwright automation script for the IT Admin Panel.
Run:  python automate.py
(Requires: pip install playwright && playwright install)
"""

from playwright.sync_api import sync_playwright, Page

BASE_URL = "http://localhost:8000"


# ---------------------------------------------------------------------------
# Reusable helpers
# ---------------------------------------------------------------------------

def go_to(page: Page, url: str) -> None:
    """Navigate the browser to the given URL."""
    page.goto(url)
    print(f"[NAV]  → {url}")


def type_input(page: Page, field_name: str, value: str) -> None:
    """Fill an input field identified by its 'name' attribute."""
    page.fill(f"input[name='{field_name}']", value)
    print(f"[TYPE] '{field_name}' ← {value}")


def click_element(page: Page, text: str) -> None:
    """Click the first visible element whose text matches (button, link, etc.)."""
    page.get_by_text(text, exact=True).first.click()
    print(f"[CLICK] '{text}'")


# ---------------------------------------------------------------------------
# Automation flow
# ---------------------------------------------------------------------------

def run() -> None:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=False, slow_mo=500)
        page = browser.new_page()

        # 1. Login
        print("\n=== Login ===")
        go_to(page, f"{BASE_URL}/login")
        type_input(page, "username", "admin")
        type_input(page, "password", "admin123")
        click_element(page, "Login")
        page.wait_for_url("**/dashboard")
        print("[OK]   Redirected to Dashboard\n")

        # 2. Navigate to Users list
        print("=== View Users ===")
        click_element(page, "Users")
        page.wait_for_url("**/users")
        print("[OK]   Users page loaded\n")

        # 3. Create a new user
        print("=== Create User ===")
        click_element(page, "Create User")
        page.wait_for_url("**/create-user")
        type_input(page, "name", "Charlie Brown")
        type_input(page, "email", "charlie@example.com")
        click_element(page, "Create User")
        page.wait_for_selector("text=User created successfully")
        print("[OK]   'User created successfully' message shown\n")

        # 4. Verify the new user appears in the list
        print("=== Verify User in List ===")
        go_to(page, f"{BASE_URL}/users")
        assert page.get_by_text("Charlie Brown").is_visible()
        assert page.get_by_text("charlie@example.com").is_visible()
        print("[OK]   Charlie Brown found in users list\n")

        # 5. Reset password
        print("=== Reset Password ===")
        click_element(page, "Reset Password")
        page.wait_for_url("**/reset-password")
        type_input(page, "email", "charlie@example.com")
        click_element(page, "Reset Password")
        page.wait_for_selector("text=Password reset successfully")
        print("[OK]   'Password reset successfully' message shown\n")

        # 6. Back to dashboard
        print("=== Return to Dashboard ===")
        click_element(page, "Dashboard")
        page.wait_for_url("**/dashboard")
        print("[OK]   Back on Dashboard\n")

        print("✅ All actions completed successfully!")
        browser.close()


if __name__ == "__main__":
    run()
