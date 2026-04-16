# 🤖 AI-Driven IT Admin Agent

An LLM-powered browser automation agent that takes natural-language IT support requests and executes them on a web admin panel — navigating, clicking, and typing like a human would.

Built with **Python**, **Playwright**, **FastAPI**, and **OpenAI GPT-4o-mini**.

---

## 📋 Table of Contents

- [Features](#-features)
- [Architecture](#-architecture)
- [Project Structure](#-project-structure)
- [Quick Start](#-quick-start)
- [Usage](#-usage)
- [Bonus Features](#-bonus-features)
- [How It Works](#-how-it-works)
- [Key Design Decisions](#-key-design-decisions)
- [Tech Stack](#-tech-stack)
- [Environment Variables](#-environment-variables)

---

## ✨ Features

### Core
- ✅ **Mock IT Admin Panel** — FastAPI app with Login, Dashboard, Users, Create User, and Reset Password pages
- ✅ **AI Browser Agent** — LLM-driven agentic loop using Playwright to control a real Chromium browser
- ✅ **Human-like Interaction** — No DOM selectors or API shortcuts; the agent reads visible UI text only
- ✅ **Anti-Hallucination** — Strict validation ensures the LLM only interacts with elements that actually exist on screen
- ✅ **Structured JSON Output** — Every agent decision follows a strict `{action, target, value, reason}` schema

### Bonus
- ✅ **Multi-step Conditional Logic** — e.g., "Reset password for a user" → checks if user exists → creates if missing → then resets
- ✅ **Real SaaS Integration** — Notion agent with persistent login sessions (`auth.json`)
- ✅ **Slack Bot Trigger** — Send a chat message to trigger the agent (Socket Mode)
- ✅ **One-click Scripts** — `setupdev.bat` and `runapplication.bat` for instant setup and execution

---

## 🏗 Architecture

```
┌─────────────┐     ┌──────────────┐     ┌──────────────────┐
│  User Goal  │────>│  LLM Agent   │────>│  Playwright      │
│  (text)     │     │  (GPT-4o-mini)│     │  (Chromium)      │
└─────────────┘     └──────┬───────┘     └────────┬─────────┘
                           │                       │
                    ┌──────▼───────┐     ┌────────▼─────────┐
                    │  Page State  │<────│  Admin Panel     │
                    │  Extractor   │     │  (FastAPI)       │
                    └──────────────┘     └──────────────────┘
```

**Loop:** Extract page state → Send to LLM → Parse JSON action → Execute in browser → Repeat until "done"

---

## 📁 Project Structure

```
it-admin-panel/
├── main.py              # FastAPI backend (Login, Dashboard, Users, Create, Reset)
├── agent.py             # LLM-driven browser agent (mock admin panel)
├── notion_agent.py      # LLM-driven browser agent (real Notion SaaS)
├── setup_auth.py        # One-time Notion login session saver
├── slack_bot.py         # Slack bot trigger for the Notion agent
├── automate.py          # Scripted Playwright automation (non-AI, for regression)
├── page_context.py      # Standalone page state extraction utility
├── requirements.txt     # Python dependencies
├── setupdev.bat         # One-click dev environment setup (Windows)
├── runapplication.bat   # One-click application launcher (Windows)
├── .env                 # API keys (not committed)
├── .gitignore
└── templates/
    ├── login.html
    ├── dashboard.html
    ├── users.html
    ├── create_user.html
    └── reset_password.html
```

---

## 🚀 Quick Start

### Prerequisites
- Python 3.10+
- An OpenAI API key

### Option A: One-click Setup (Windows)
```bash
# 1. Clone the repo
git clone https://github.com/YOUR_USERNAME/it-admin-panel.git
cd it-admin-panel

# 2. Run setup script
setupdev.bat

# 3. Add your API key to .env
echo OPENAI_API_KEY=sk-your-key-here > .env

# 4. Launch everything
runapplication.bat
```

### Option B: Manual Setup
```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Install Playwright browsers
playwright install chromium

# 3. Create .env file
echo OPENAI_API_KEY=sk-your-key-here > .env

# 4. Start the admin panel (Terminal 1)
uvicorn main:app --reload --port 8000

# 5. Run the agent (Terminal 2)
python agent.py
```

---

## 🎯 Usage

### Mock Admin Panel Agent

Start the server and agent, then enter any goal in plain English:

| Goal | What the Agent Does |
|------|-------------------|
| `Create a user named Sarah with email sarah@test.com` | Login → Navigate to Create User → Fill form → Submit |
| `Reset password for charlie@example.com` | Login → Check Users list → Create Charlie (if missing) → Reset password |
| `Show me all users` | Login → Navigate to Users page → Done |

### Notion Agent (Real SaaS)

```bash
# First time: save your Notion login
python setup_auth.py

# Then run the agent
python notion_agent.py
```

Goals: `create a new page called Meeting Notes` or `search and open page Sprint Review`

### Slack Bot

```bash
# Add Slack tokens to .env, then:
python slack_bot.py
```

Message the bot: `@Agent create a new page called Sprint Review`

---

## 🌟 Bonus Features

### 1. Multi-step Conditional Logic
The agent handles complex workflows with branching logic:
```
Goal: "Reset password for charlie@example.com"

Step 1: Login with admin/password
Step 2: Navigate to /users
Step 3: Read user list — Charlie NOT found
Step 4: Navigate to /create-user
Step 5: Fill name = "charlie", email = "charlie@example.com"
Step 6: Click Submit → "User created successfully"
Step 7: Navigate to /reset-password
Step 8: Fill email = "charlie@example.com"
Step 9: Click Reset Password → "Password reset successfully"
Step 10: Done
```

### 2. Real SaaS Integration (Notion)
- Persistent login via `auth.json` (no re-authentication needed)
- Compact UI extraction (top-5 elements only) to minimize token usage
- Flexible text matching for dynamic SaaS interfaces

### 3. Slack Bot Trigger
- Uses Slack Socket Mode (no public URL needed)
- Instant acknowledgment → background agent execution → result posted back to thread
- Supports `@mentions` in channels and direct messages

---

## ⚙️ How It Works

### 1. Page State Extraction
At each step, the agent extracts a lightweight snapshot of the current page:
- **Buttons:** Visible text of `<button>` and `<input type="submit">` elements
- **Inputs:** `name` and `type` attributes of form fields
- **Links:** Visible text of `<a>` tags
- **Page text:** Truncated visible body text for context

### 2. LLM Decision
The snapshot is sent to GPT-4o-mini with a strict system prompt. The LLM returns exactly one JSON object:
```json
{
  "action": "click",
  "target": "Login",
  "value": "",
  "reason": "To submit the login form"
}
```

### 3. Validation & Execution
Before executing, the agent validates:
- Click targets must exist in the Buttons or Links list
- Type targets must exist in the Inputs list
- If validation fails → the LLM retries (up to 3 attempts)

### 4. Execution
Actions are executed using Playwright's human-like API:
- `click` → `page.get_by_text(target, exact=False)`
- `type` → `page.locator("input[name='...']").fill(value)`
- `navigate` → `page.goto(url)`

---

## 🧠 Key Design Decisions

| Decision | Why |
|----------|-----|
| **No DOM selectors** | The agent uses only visible text, mimicking how a real human operates a UI |
| **Strict JSON schema** | Ensures predictable, parseable output from the LLM every single time |
| **Anti-hallucination validation** | Cross-checks LLM targets against actual page elements before execution |
| **GPT-4o-mini** | Fast, cheap (~$0.002 per full task), and reliable for structured JSON output |
| **Compact page state** | Only sends button/input/link text (not raw HTML) to minimize token usage |
| **3-attempt retry** | Handles occasional LLM formatting errors gracefully |

---

## 🛠 Tech Stack

| Component | Technology |
|-----------|-----------|
| Backend | FastAPI + Jinja2 |
| Browser Automation | Playwright (Chromium) |
| LLM | OpenAI GPT-4o-mini |
| Chat Trigger | Slack Bolt (Socket Mode) |
| Language | Python 3.10+ |

---

## 🔐 Environment Variables

Create a `.env` file in the project root:

```env
# Required
OPENAI_API_KEY=sk-your-openai-key

# Optional (for Notion agent)
GEMINI_API_KEY=your-gemini-key

# Optional (for Slack bot)
SLACK_BOT_TOKEN=xoxb-your-slack-bot-token
SLACK_APP_TOKEN=xapp-your-slack-app-token
```

---

## 📄 License

MIT License. See [LICENSE](LICENSE) for details.
