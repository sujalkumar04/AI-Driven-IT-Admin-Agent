"""Utility to extract simple page context from a Playwright page."""

from playwright.sync_api import Page


def get_page_context(page: Page) -> dict:
    """Return buttons, inputs, and links visible on the current page."""

    buttons = page.eval_on_selector_all(
        'button, input[type="submit"]',
        "els => els.map(e => (e.innerText || e.value || '').trim()).filter(Boolean)",
    )

    inputs = page.eval_on_selector_all(
        "input:not([type='submit']):not([type='hidden']), textarea, select",
        "els => els.map(e => e.name).filter(Boolean)",
    )

    links = page.eval_on_selector_all(
        "a",
        "els => els.map(e => (e.innerText || '').trim()).filter(Boolean)",
    )

    return {"buttons": buttons, "inputs": inputs, "links": links}
