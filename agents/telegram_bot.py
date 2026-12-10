"""Interactive Telegram Menu Bot for Hasaan Bazaar Admin."""

import time
import requests

from agents.config import (
    CLOUDFLARE_API_TOKEN,
    GEMINI_API_KEY,
    GROQ_API_KEY,
    TELEGRAM_ADMIN_CHAT_ID,
    TELEGRAM_BOT_TOKEN,
)
from agents.storage import get_conn

MENU_KEYBOARD = {
    "keyboard": [
        [{"text": "Orders"}, {"text": "Inquiries"}],
        [{"text": "Comments"}, {"text": "Bot Status"}],
        [{"text": "Auto-Post Now"}],
    ],
    "resize_keyboard": True,
    "is_persistent": True,
}


def _send_tg(chat_id: str, text: str, with_menu: bool = True) -> None:
    if not TELEGRAM_BOT_TOKEN:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text[:3900],
        "disable_web_page_preview": True,
    }
    if with_menu:
        payload["reply_markup"] = MENU_KEYBOARD
    requests.post(url, json=payload, timeout=15)


def _format_orders() -> str:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, customer_name, phone, address, product_name, size, quantity, total "
            "FROM orders ORDER BY id DESC LIMIT 10"
        ).fetchall()
    if not rows:
        return "এখনো কোনো অর্ডার আসেনি, বস।"
    lines = ["সর্বশেষ অর্ডারসমূহ:"]
    for r in rows:
        lines.append(
            f"#{r[0]} | {r[1]} ({r[2]})\n"
            f"পণ্য: {r[4]} ({r[5]} x{r[6]}) — {r[7]} টাকা\n"
            f"ঠিকানা: {r[3]}"
        )
    return "\n\n".join(lines)


def _format_inquiries() -> str:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT psid, last_message, last_interaction_at, has_ordered "
            "FROM customers ORDER BY last_interaction_at DESC LIMIT 10"
        ).fetchall()
    if not rows:
        return "এখনো কোনো কাস্টমার মেসেজ পাওয়া যায়নি, বস।"
    lines = ["সাম্প্রতিক কাস্টমার মেসেজ:"]
    for r in rows:
        tag = "Ordered" if r[3] else "Inquiry"
        lines.append(f"[{tag}] {r[0]}: {r[1]}")
    return "\n".join(lines)


def _format_comments() -> str:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT status, COUNT(*) FROM processed_comments GROUP BY status"
        ).fetchall()
        total = conn.execute("SELECT COUNT(*) FROM processed_comments").fetchone()[0]
    if not total:
        return "এখনো কোনো কমেন্ট প্রসেস হয়নি, বস।"
    lines = [f"মোট প্রসেসড কমেন্ট: {total}"]
    for status, cnt in rows:
        lines.append(f"- {status}: {cnt}")
    return "\n".join(lines)


def _format_status() -> str:
    return (
        "Hasaan Bazaar Bot Status:\n"
        f"- Gemini API: {'OK' if GEMINI_API_KEY else 'Missing'}\n"
        f"- Groq Backup: {'OK' if GROQ_API_KEY else 'Missing'}\n"
        f"- Cloudflare Image: {'OK' if CLOUDFLARE_API_TOKEN else 'Missing'}\n"
        "- Server: Running"
    )


def handle_telegram_command(chat_id: str, text: str) -> None:
    cmd = (text or "").strip()
    if cmd in ("/start", "/menu", "Menu"):
        _send_tg(chat_id, "বস, নিচের মেনু থেকে যেকোনো সেকশন বেছে নিন:")
    elif cmd == "Orders":
        _send_tg(chat_id, _format_orders())
    elif cmd == "Inquiries":
        _send_tg(chat_id, _format_inquiries())
    elif cmd == "Comments":
        _send_tg(chat_id, _format_comments())
    elif cmd == "Bot Status":
        _send_tg(chat_id, _format_status())
    elif cmd == "Auto-Post Now":
        _send_tg(chat_id, "নতুন পোস্ট তৈরি হচ্ছে, বস... একটু অপেক্ষা করুন।")
        try:
            from agents.auto_poster import run_auto_post

            res = run_auto_post(auto_plan=True)
            _send_tg(chat_id, f"অটো-পোস্ট সম্পন্ন!\nTopic: {res.get('topic')}\nPost ID: {res.get('post_id')}")
        except Exception as exc:
            _send_tg(chat_id, f"অটো-পোস্ট ব্যর্থ হয়েছে: {exc}")
    else:
        _send_tg(chat_id, "নিচের মেনু বাটন থেকে একটি অপশন সিলেক্ট করুন, বস।")


def poll_telegram_commands() -> None:
    """Background polling loop for the interactive Telegram admin menu."""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_ADMIN_CHAT_ID:
        return
    offset = 0
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
    while True:
        try:
            resp = requests.get(
                url,
                params={"offset": offset, "timeout": 25},
                timeout=35,
            )
            if resp.status_code == 200:
                for upd in resp.json().get("result", []):
                    offset = max(offset, upd["update_id"] + 1)
                    msg = upd.get("message") or {}
                    chat_id = str((msg.get("chat") or {}).get("id", ""))
                    text = msg.get("text", "")
                    if chat_id == str(TELEGRAM_ADMIN_CHAT_ID) and text:
                        handle_telegram_command(chat_id, text)
        except Exception as exc:
            print(f"[TELEGRAM_BOT_ERR] {exc}", flush=True)
            time.sleep(5)
