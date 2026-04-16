"""
AI browser agent for real SaaS apps (Notion).

Usage:
    1. Run  python setup_auth.py   (once, to save login session)
    2. Run  python notion_agent.py

The agent reuses auth.json so no manual login is needed each run.
"""

import json
import os
import re
import time

from dotenv import load_dotenv
load_dotenv()

from openai import OpenAI
from playwright.sync_api import sync_playwright, Page

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
AUTH_FILE = "auth.json"
MAX_STEPS = 15

SYSTEM_PROMPT = """\
You are an AI agent controlling a real web browser on Notion (notion.so).

You MUST:
  - Act like a human using the UI
  - Only interact with elements listed in Buttons, Inputs, or Links
  - Work step-by-step, one action at a time
  - Do NOT hallucinate UI elements
  - Do NOT use CSS selectors or XPaths

CRITICAL RULES:
  - Only click targets from the Buttons or Links list.
  - Only type into fields from the Inputs list.
  - If an element is NOT listed, it DOES NOT EXIST.
  - Respond with EXACTLY ONE JSON object. No markdown, no extra text.
  - Every response must have keys: action, target, value, reason.

Allowed actions:
  {"action": "navigate", "target": "<url>",         "value": "", "reason": "<why>"}
  {"action": "click",    "target": "<button/link text>", "value": "", "reason": "<why>"}
  {"action": "type",     "target": "<input name or placeholder>", "value": "<text>", "reason": "<why>"}
  {"action": "done",     "target": "",               "value": "", "reason": "<summary>"}

Notion-specific tips:
  - To create a new page: look for "+", "New", "New page", or "Add a page" buttons/links.
  - To search: look for "Search" or use Ctrl+K shortcut via click on search.
  - The UI changes dynamically. Adapt based on what you see.
  - Prefer clicking visible text over navigating to URLs.
  - After creating a page, you may need to type the title directly.
"""

VALID_ACTIONS = {"navigate", "click", "type", "done"}
REQUIRED_KEYS = {"action", "target", "value", "reason"}

# ---------------------------------------------------------------------------
# Page state extraction (lightweight, top-5 each)
# ---------------------------------------------------------------------------

def get_page_state(page: Page) -> dict:
    """Return a compact snapshot of visible UI elements."""
    url = page.url

    buttons = page.eval_on_selector_all(
        'button, input[type="submit"], [role="button"]',
        """els => els
            .map(e => (e.innerText || e.value || e.getAttribute('aria-label') || '').trim())
            .filter(t => t && t.length < 60)
            .slice(0, 5)""",
    )

    inputs = page.eval_on_selector_all(
        "input:not([type='submit']):not([type='hidden']), textarea, [contenteditable='true']",
        """els => els
            .map(e => (e.name || e.placeholder || e.getAttribute('aria-label') || 'text-field').trim())
            .filter(t => t)
            .slice(0, 5)""",
    )

    links = page.eval_on_selector_all(
        "a",
        """els => els
            .map(e => (e.innerText || '').trim())
            .filter(t => t && t.length < 60)
            .slice(0, 5)""",
    )

    # Short visible text snippet for context
    visible_text = page.inner_text("body")
    if len(visible_text) > 800:
        visible_text = visible_text[:800] + "\n..."

    return {
        "url": url,
        "buttons": buttons,
        "inputs": inputs,
        "links": links,
        "visible_text": visible_text,
    }

# ---------------------------------------------------------------------------
# LLM interaction
# ---------------------------------------------------------------------------

client: OpenAI | None = None


def init_llm() -> None:
    global client
    if OPENAI_API_KEY:
        client = OpenAI(api_key=OPENAI_API_KEY)
    if not client:
        raise RuntimeError("Set the OPENAI_API_KEY environment variable.")


def parse_llm_json(raw: str) -> dict:
    text = raw.strip()

    if text.startswith("```"):
        text = text.split("\n", 1)[1]
        text = text.rsplit("```", 1)[0].strip()

    match = re.search(r"\{[^{}]+\}", text)
    if match:
        text = match.group(0)

    parsed = json.loads(text)

    missing = REQUIRED_KEYS - set(parsed.keys())
    if missing:
        raise ValueError(f"Missing keys: {missing}")

    if parsed["action"] not in VALID_ACTIONS:
        raise ValueError(f"Invalid action: {parsed['action']}")

    return parsed


def agent_step(goal: str, page_state: dict, history: list[dict]) -> dict:
    input_names = [inp for inp in page_state["inputs"]]
    btn_list = ", ".join(page_state["buttons"]) or "(none)"
    inp_list = ", ".join(page_state["inputs"]) or "(none)"
    lnk_list = ", ".join(page_state["links"]) or "(none)"

    hist_text = ""
    if history:
        lines = []
        for i, h in enumerate(history, 1):
            lines.append(f"  {i}. {h['action']} > {h.get('target','')} | {h.get('result','')}")
        hist_text = "\n".join(lines)
    else:
        hist_text = "  (none)"

    user_msg = (
        f"Goal: {goal}\n"
        f"Page: {page_state['url']}\n"
        f"Buttons: {btn_list}\n"
        f"Inputs: {inp_list}\n"
        f"Links: {lnk_list}\n"
        f"Text: {page_state['visible_text']}\n"
        f"History:\n{hist_text}\n"
        f"Next step?"
    )

    last_error = None
    for attempt in range(3):
        try:
            resp = client.chat.completions.create(
                model="gpt-4o-mini",
                temperature=0,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_msg},
                ],
            )
            raw = resp.choices[0].message.content.strip()
            action = parse_llm_json(raw)

            act = action["action"]
            target = action.get("target", "")

            if act == "click" and target:
                clickables = page_state["buttons"] + page_state["links"]
                if not any(target.lower() in c.lower() for c in clickables):
                    raise ValueError(
                        f"Target '{target}' not in available elements: {clickables}"
                    )

            if act == "type" and target:
                if not any(target.lower() in n.lower() for n in input_names):
                    raise ValueError(
                        f"Input '{target}' not in available inputs: {input_names}"
                    )

            return action

        except (json.JSONDecodeError, ValueError) as e:
            last_error = e
            print(f"   [!] Parse error (attempt {attempt+1}): {e}")
        except Exception as e:
            last_error = e
            err = str(e).lower()
            if any(x in err for x in ["429", "quota", "exhausted", "503", "unavailable"]):
                print(f"   [~] Rate limited (attempt {attempt+1}). Waiting 10s...")
                time.sleep(10)
            else:
                print(f"   [!] API error (attempt {attempt+1}): {e}")

    raise RuntimeError(f"LLM failed after 3 attempts: {last_error}")

# ---------------------------------------------------------------------------
# Action execution
# ---------------------------------------------------------------------------

def execute_action(page: Page, action: dict) -> str:
    act = action.get("action")
    target = action.get("target", "")
    value = action.get("value", "")
    reason = action.get("reason", "")

    if act == "navigate":
        page.goto(target)
        page.wait_for_load_state("domcontentloaded")
        return f"Navigated to {target}"

    if act == "click":
        loc = page.get_by_text(target, exact=False).first
        try:
            loc.wait_for(state="visible", timeout=5000)
            loc.click()
            time.sleep(1)  # let Notion UI settle
            return f"Clicked '{target}'"
        except Exception:
            return f"FAILED - '{target}' not visible"

    if act == "type":
        # Try matching by placeholder or name
        field = page.locator(
            f"input[placeholder*='{target}' i], "
            f"textarea[placeholder*='{target}' i], "
            f"input[name*='{target}' i], "
            f"textarea[name*='{target}' i], "
            f"[contenteditable='true']"
        ).first
        try:
            field.wait_for(state="visible", timeout=5000)
            field.fill(value)
            return f"Typed '{value}' into '{target}'"
        except Exception:
            # Fallback: type with keyboard
            page.keyboard.type(value, delay=50)
            return f"Typed '{value}' via keyboard"

    if act == "done":
        return f"Done - {reason}"

    return f"Unknown action: {act}"

# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def run_agent(goal: str) -> str:
    """Run the agent for a given goal. Returns a summary string."""
    init_llm()

    if not os.path.exists(AUTH_FILE):
        return "ERROR: auth.json not found. Run setup_auth.py first."

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=False, slow_mo=300)
        context = browser.new_context(storage_state=AUTH_FILE)
        page = context.new_page()

        page.goto("https://www.notion.so")
        page.wait_for_load_state("domcontentloaded")
        time.sleep(3)  # let Notion fully load

        history: list[dict] = []
        result_summary = ""

        for step_num in range(1, MAX_STEPS + 1):
            state = get_page_state(page)

            print(f"\n-- Step {step_num} --")
            print(f"   URL:    {state['url']}")
            action = agent_step(goal, state, history)
            print(f"   Action: {action.get('action')}")
            print(f"   Target: {action.get('target', '-')}")
            if action.get("value"):
                print(f"   Value:  {action['value']}")
            print(f"   Reason: {action.get('reason', '-')}")

            result = execute_action(page, action)
            print(f"   Result: {result}")

            history.append({**action, "result": result})

            if action.get("action") == "done":
                result_summary = action.get("reason", "Task completed.")
                print("\n[OK] Agent finished.")
                break
        else:
            result_summary = f"Reached max steps ({MAX_STEPS})."
            print(f"\n[!] {result_summary}")

        # Save updated session cookies
        context.storage_state(path=AUTH_FILE)

        input("\nPress Enter to close the browser...")
        browser.close()

    return result_summary


def main() -> None:
    goal = input("\n>>> Enter your goal: ").strip()
    if not goal:
        print("No goal provided.")
        return
    summary = run_agent(goal)
    print(f"\nResult: {summary}")


if __name__ == "__main__":
    main()
