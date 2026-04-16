"""
One-time setup script to save Notion login session.

Usage:
    python setup_auth.py

This opens a Chromium browser pointed at https://www.notion.so/login.
Log in manually (email + password, Google SSO, whatever you use).
Once you see your Notion workspace, press Enter in the terminal.
The session cookies are saved to auth.json for future agent runs.
"""

from playwright.sync_api import sync_playwright

AUTH_FILE = "auth.json"


def main() -> None:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()

        page.goto("https://www.notion.so/login")
        print("\n----------------------------------------------------")
        print("  Log into Notion manually in the browser window.")
        print("  Once you see your workspace, come back here")
        print("  and press Enter to save the session.")
        print("----------------------------------------------------\n")

        input(">>> Press Enter after you are logged in... ")

        context.storage_state(path=AUTH_FILE)
        print(f"\nSession saved to {AUTH_FILE}")

        browser.close()


if __name__ == "__main__":
    main()
