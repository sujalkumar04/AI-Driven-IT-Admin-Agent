"""
Slack bot that triggers the Notion AI agent from chat messages.

Usage:
    1. Create a Slack App at https://api.slack.com/apps
    2. Enable Socket Mode and Event Subscriptions
    3. Subscribe to bot events: app_mention, message.im
    4. Install the app to your workspace
    5. Add SLACK_BOT_TOKEN and SLACK_APP_TOKEN to .env
    6. Run:  python slack_bot.py

Send a DM or mention the bot:
    @Agent create a new page called Meeting Notes
    @Agent search and open page Project Plan
"""

import os
import threading

from dotenv import load_dotenv
load_dotenv()

from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

# Import the agent runner
from notion_agent import run_agent

# ---------------------------------------------------------------------------
# Slack App setup
# ---------------------------------------------------------------------------

SLACK_BOT_TOKEN = os.getenv("SLACK_BOT_TOKEN", "")
SLACK_APP_TOKEN = os.getenv("SLACK_APP_TOKEN", "")

if not SLACK_BOT_TOKEN or not SLACK_APP_TOKEN:
    raise RuntimeError(
        "Set SLACK_BOT_TOKEN and SLACK_APP_TOKEN in your .env file.\n"
        "See: https://api.slack.com/apps"
    )

app = App(token=SLACK_BOT_TOKEN)


# ---------------------------------------------------------------------------
# Background agent runner
# ---------------------------------------------------------------------------

def run_agent_background(goal: str, say, thread_ts: str, channel: str):
    """Run the Notion agent in a background thread and post result to Slack."""
    try:
        summary = run_agent(goal)
        say(
            text=f"Done! {summary}",
            thread_ts=thread_ts,
            channel=channel,
        )
    except Exception as e:
        say(
            text=f"Agent failed: {e}",
            thread_ts=thread_ts,
            channel=channel,
        )


# ---------------------------------------------------------------------------
# Event handlers
# ---------------------------------------------------------------------------

@app.event("app_mention")
def handle_mention(event, say):
    """Triggered when someone @mentions the bot in a channel."""
    raw_text = event.get("text", "")
    # Strip the bot mention to get the actual goal
    # Format: <@BOT_ID> create a new page called X
    goal = raw_text.split(">", 1)[-1].strip() if ">" in raw_text else raw_text
    thread_ts = event.get("ts", "")
    channel = event.get("channel", "")

    if not goal:
        say("Please provide a task. Example: `@Agent create a new page called Meeting Notes`", thread_ts=thread_ts)
        return

    say(f"On it! Working on: *{goal}*", thread_ts=thread_ts, channel=channel)

    # Run agent in background so Slack doesn't timeout
    t = threading.Thread(
        target=run_agent_background,
        args=(goal, say, thread_ts, channel),
        daemon=True,
    )
    t.start()


@app.event("message")
def handle_dm(event, say):
    """Triggered when someone sends a DM to the bot."""
    # Ignore bot's own messages
    if event.get("bot_id"):
        return

    goal = event.get("text", "").strip()
    thread_ts = event.get("ts", "")
    channel = event.get("channel", "")

    if not goal:
        say("Please provide a task. Example: `create a new page called Meeting Notes`")
        return

    say(f"On it! Working on: *{goal}*", thread_ts=thread_ts, channel=channel)

    t = threading.Thread(
        target=run_agent_background,
        args=(goal, say, thread_ts, channel),
        daemon=True,
    )
    t.start()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("Slack bot is running! Send a message to your bot.")
    handler = SocketModeHandler(app, SLACK_APP_TOKEN)
    handler.start()
