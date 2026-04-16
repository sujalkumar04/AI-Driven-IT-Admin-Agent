"""
LLM-driven browser agent using Playwright.

Usage:
    set OPENAI_API_KEY=sk-...
    python agent.py

The agent takes a natural-language goal, asks an LLM what to do next,
executes the browser action, and repeats until the LLM says "done".
"""

import json
import os
import re

from dotenv import load_dotenv
load_dotenv()

from openai import OpenAI
from playwright.sync_api import sync_playwright, Page

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

BASE_URL = "http://localhost:8000"
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
MAX_STEPS = 20                           # safety-cap to prevent runaway loops

SYSTEM_PROMPT = """\
You are an AI agent controlling a web browser to perform IT admin tasks.

You MUST:
  - Act like a human using the UI
  - Only use visible elements (buttons, inputs, links)
  - Never assume backend access
  - Work step-by-step
  - Do NOT skip steps
  - Do NOT hallucinate UI elements

At each step you receive:
  - The user's original goal
  - The current page URL
  - The EXACT lists of Buttons, Inputs, and Links currently on the page
  - The visible page content
  - The history of actions you have already taken

CRITICAL RULES:
  - You may ONLY click targets that appear in the Buttons or Links list.
  - You may ONLY type into fields that appear in the Inputs list.
  - If an element is NOT in the provided lists, it DOES NOT EXIST. Do not guess.
  - Respond with EXACTLY ONE valid JSON object. No markdown, no explanation, no extra text.
  - Every response must contain all four keys: action, target, value, reason.

Allowed actions:

  {"action": "navigate", "target": "<full url>",            "value": "",      "reason": "<why>"}
  {"action": "click",    "target": "<exact text from Buttons or Links list>", "value": "",      "reason": "<why>"}
  {"action": "type",     "target": "<exact name from Inputs list>",  "value": "<text>", "reason": "<why>"}
  {"action": "done",     "target": "",                       "value": "",      "reason": "<summary>"}

Workflows:

  RESET PASSWORD for a user:
    1. Log in first using username "admin" and password "password". (if not already on dashboard).
    2. Navigate to the Users page (/users).
    3. Look at the visible user list to check if the user exists.
    4. If the user is NOT in the list:
       a. Navigate to Create User page.
       b. Fill in the name and email fields.
       c. Submit the form.
       d. Confirm "User created successfully" message appears.
    5. Navigate to Reset Password page.
    6. Fill in the email field.
    7. Submit the form.
    8. Confirm "Password reset successfully" message appears.
    9. Return action = "done".

  IMPORTANT: You MUST visit /users and visually verify whether the user
  exists before deciding to create or skip. Never assume a user exists
  or doesn't exist without checking the list first.
"""

VALID_ACTIONS = {"navigate", "click", "type", "done"}
REQUIRED_KEYS = {"action", "target", "value", "reason"}

# ---------------------------------------------------------------------------
# Page state extraction
# ---------------------------------------------------------------------------

def get_page_state(page: Page) -> dict:
    """Return a structured snapshot of the current page for the LLM."""
    url = page.url

    # Buttons — visible text of <button> and <input type="submit">
    buttons = page.eval_on_selector_all(
        'button, input[type="submit"]',
        """els => els.map(e => e.innerText?.trim() || e.value || '').filter(t => t)""",
    )

    # Input fields — name, type, placeholder
    inputs = page.eval_on_selector_all(
        "input:not([type='submit']):not([type='hidden']), textarea, select",
        """els => els.map(e => ({
            name: e.name || '',
            type: e.type || '',
            placeholder: e.placeholder || ''
        }))""",
    )

    # Links — visible text of <a> tags
    links = page.eval_on_selector_all(
        "a",
        """els => els.map(e => e.innerText?.trim() || '').filter(t => t)""",
    )

    # Visible page text — needed so the LLM can read table contents, messages, etc.
    visible_text = page.inner_text("body")
    if len(visible_text) > 2000:
        visible_text = visible_text[:2000] + "\n... (truncated)"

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
    """Initialise OpenAI client."""
    global client
    
    if OPENAI_API_KEY:
        client = OpenAI(api_key=OPENAI_API_KEY)
        
    if not client:
        raise RuntimeError(
            "Set the OPENAI_API_KEY environment variable before running."
        )


def parse_llm_json(raw: str) -> dict:
    """Extract and validate a JSON action object from raw LLM output."""
    text = raw.strip()

    # Strip markdown fences if the model wraps them
    if text.startswith("```"):
        text = text.split("\n", 1)[1]
        text = text.rsplit("```", 1)[0].strip()

    # Try to find JSON object in the response
    match = re.search(r"\{[^{}]+\}", text)
    if match:
        text = match.group(0)

    parsed = json.loads(text)

    # Validate required keys
    missing = REQUIRED_KEYS - set(parsed.keys())
    if missing:
        raise ValueError(f"Missing keys in LLM response: {missing}")

    # Validate action type
    if parsed["action"] not in VALID_ACTIONS:
        raise ValueError(f"Invalid action: {parsed['action']}")

    return parsed


def agent_step(goal: str, page_state: dict, history: list[dict]) -> dict:
    """
    Send the current context to the LLM and return the next action as a dict.
    """
    # Format inputs for readability
    input_names = [inp["name"] for inp in page_state["inputs"] if inp["name"]]
    input_list = ", ".join(
        f"{inp['name']} ({inp['type']})" for inp in page_state["inputs"] if inp["name"]
    ) or "(none)"
    button_list = ", ".join(page_state["buttons"]) or "(none)"
    link_list = ", ".join(page_state["links"]) or "(none)"

    history_text = ""
    if history:
        lines = []
        for i, h in enumerate(history, 1):
            lines.append(f"  {i}. {h['action']} → {h.get('target', '')}  |  result: {h.get('result', '')}")
        history_text = "\n".join(lines)
    else:
        history_text = "  (none yet)"

    user_message = (
        f"User request: {goal}\n"
        f"\n"
        f"Current page: {page_state['url']}\n"
        f"\n"
        f"* Buttons: {button_list}\n"
        f"* Inputs:  {input_list}\n"
        f"* Links:   {link_list}\n"
        f"\n"
        f"Page content:\n{page_state['visible_text']}\n"
        f"\n"
        f"Action history:\n{history_text}\n"
        f"\n"
        f"What is the next step?"
    )

    # Retry up to 2 times on invalid JSON
    last_error = None
    for attempt in range(3):
        try:
            # Call OpenAI gpt-4o-mini
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                temperature=0,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_message},
                ],
            )
            raw = response.choices[0].message.content.strip()

            action = parse_llm_json(raw)

            # Validate targets against actual page elements
            act = action["action"]
            target = action.get("target", "")

            if act == "click" and target:
                clickables = page_state["buttons"] + page_state["links"]
                if not any(target.lower() in c.lower() for c in clickables):
                    raise ValueError(
                        f"Hallucinated click target '{target}'. "
                        f"Available: {clickables}"
                    )

            if act == "type" and target:
                if target not in input_names:
                    raise ValueError(
                        f"Hallucinated input field '{target}'. "
                        f"Available: {input_names}"
                    )

            return action

        except (json.JSONDecodeError, ValueError) as e:
            last_error = e
            print(f"   ⚠️  LLM parsing error (attempt {attempt + 1}): {e}")
            if raw:
                print(f"      Raw: {raw[:200]}")
        except Exception as e:
            last_error = e
            # Catch 429 quota limits, 503 unavailable, or network errors and back off
            error_str = str(e).lower()
            if any(x in error_str for x in ["429", "quota", "exhausted", "503", "unavailable", "high demand"]):
                print(f"   ⏳ API busy/rate-limited (attempt {attempt + 1}). Pausing for 30 seconds...")
                import time
                time.sleep(30)
            else:
                print(f"   ⚠️  API error (attempt {attempt + 1}): {e}")

    raise RuntimeError(f"LLM failed after 3 attempts: {last_error}")


# ---------------------------------------------------------------------------
# Action execution
# ---------------------------------------------------------------------------

def execute_action(page: Page, action: dict) -> str:
    """
    Execute a single browser action and return a human-readable status line.
    """
    act = action.get("action")
    target = action.get("target", "")
    value = action.get("value", "")
    reason = action.get("reason", "")

    if act == "navigate":
        page.goto(target)
        page.wait_for_load_state("domcontentloaded")
        return f"Navigated to {target}"

    if act == "click":
        locator = page.get_by_text(target, exact=False).first
        if not locator.is_visible(timeout=3000):
            return f"FAILED — '{target}' not visible on page"
        locator.click()
        page.wait_for_load_state("domcontentloaded")
        return f"Clicked '{target}'"

    if act == "type":
        field = page.locator(f"input[name='{target}'], textarea[name='{target}']")
        if field.count() == 0:
            return f"FAILED — input field '{target}' not found on page"
        field.first.fill(value)
        return f"Typed '{value}' into '{target}'"

    if act == "done":
        return f"Done — {reason}"

    return f"Unknown action: {act}"


# ---------------------------------------------------------------------------
# Main agent loop
# ---------------------------------------------------------------------------

def main() -> None:
    init_llm()

    goal = input("\n>>> Enter your goal: ").strip()
    if not goal:
        print("No goal provided. Exiting.")
        return

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=False, slow_mo=400)
        page = browser.new_page()

        # Start on the login page
        page.goto(f"{BASE_URL}/login")
        page.wait_for_load_state("domcontentloaded")

        history: list[dict] = []

        for step_num in range(1, MAX_STEPS + 1):
            # 1. Capture page state
            state = get_page_state(page)

            # 2. Ask the LLM what to do next
            print(f"\n── Step {step_num} ──")
            print(f"   📍 URL:    {state['url']}")
            action = agent_step(goal, state, history)
            print(f"   🤖 Action: {action.get('action')}")
            print(f"   🎯 Target: {action.get('target', '-')}")
            if action.get('value'):
                print(f"   📝 Value:  {action['value']}")
            print(f"   💬 Reason: {action.get('reason', '-')}")

            # 3. Execute the action
            result = execute_action(page, action)
            print(f"   ✔  {result}")

            # 4. Record in history
            history.append({**action, "result": result})

            # 5. Check termination
            if action.get("action") == "done":
                print("\n✅ Agent finished.")
                break
        else:
            print(f"\n⚠️  Reached max steps ({MAX_STEPS}). Stopping.")

        input("\nPress Enter to close the browser...")
        browser.close()


if __name__ == "__main__":
    main()
