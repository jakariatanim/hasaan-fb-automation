"""Sectioned Telegram Control & Alert Notifier for Hasaan Bazaar."""

import requests

from agents.config import TELEGRAM_ADMIN_CHAT_ID, TELEGRAM_BOT_TOKEN


def notify_telegram(section: str, title: str, body: str) -> bool:
    """Send a cleanly sectioned notification to the owner's Telegram chat."""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_ADMIN_CHAT_ID:
        return False
    text = f"[{section}]\n{title}\n\n{body}".strip()
    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": TELEGRAM_ADMIN_CHAT_ID, "text": text[:3900]},
            timeout=15,
        )
        return resp.status_code == 200
    except Exception as exc:
        print(f"[TELEGRAM_ERR] {exc}", flush=True)
        return False
