"""Unified Meta Webhook + Comment Poller Server for Hasaan Bazaar."""

import hashlib
import hmac
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from agents.comment_agent import handle_comment_event, poll_recent_comments
from agents.config import FB_APP_SECRET, FB_PAGE_ID, FB_VERIFY_TOKEN
from agents.sales_agent import handle_messenger_event
from agents.storage import save_notification_token
from agents.telegram_bot import poll_telegram_commands


def verify_signature(body: bytes, signature_header: str | None) -> bool:
    """Verify X-Hub-Signature-256 when FB_APP_SECRET is configured."""
    if not FB_APP_SECRET:
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(FB_APP_SECRET.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.split("=", 1)[1])


_SEEN_MIDS: set[str] = set()


class MetaWebhookHandler(BaseHTTPRequestHandler):
    """Handle Meta webhook verification (GET) and event payloads (POST)."""

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/webhook":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Hasaan Bazaar Automation Server Running")
            return

        qs = parse_qs(parsed.query)
        mode = qs.get("hub.mode", [""])[0]
        token = qs.get("hub.verify_token", [""])[0]
        challenge = qs.get("hub.challenge", [""])[0]

        if mode == "subscribe" and token == FB_VERIFY_TOKEN:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(challenge.encode("utf-8"))
        else:
            self.send_response(403)
            self.end_headers()

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/webhook":
            self.send_response(404)
            self.end_headers()
            return

        length = int(self.headers.get("Content-Length", 0))
        raw_body = self.rfile.read(length)
        if not verify_signature(raw_body, self.headers.get("X-Hub-Signature-256")):
            self.send_response(403)
            self.end_headers()
            return

        payload = json.loads(raw_body.decode("utf-8"))
        print(f"[WEBHOOK] object={payload.get('object')} entries={len(payload.get('entry', []))}", flush=True)
        for entry in payload.get("entry", []):
            for msg_ev in entry.get("messaging", []):
                optin = msg_ev.get("optin", {})
                notif_token = optin.get("notification_messages_token")
                optin_sender = msg_ev.get("sender", {}).get("id")
                if notif_token and optin_sender:
                    save_notification_token(optin_sender, notif_token)
                    print(f"[OPTIN] Saved notification_token for {optin_sender}", flush=True)
                    continue
                msg_obj = msg_ev.get("message", {})
                mid = msg_obj.get("mid")
                if mid:
                    if mid in _SEEN_MIDS:
                        continue
                    _SEEN_MIDS.add(mid)
                    if len(_SEEN_MIDS) > 2000:
                        _SEEN_MIDS.clear()
                sender_id = msg_ev.get("sender", {}).get("id")
                text = msg_obj.get("text")
                is_echo = msg_obj.get("is_echo", False)
                if sender_id and text and not is_echo and sender_id != FB_PAGE_ID:
                    print(f"[MESSENGER] From {sender_id}: {text}", flush=True)
                    reply = handle_messenger_event(sender_id, text)
                    print(f"[MESSENGER] Replied: {reply[:80]}", flush=True)

            for change in entry.get("changes", []):
                field = change.get("field")
                val = change.get("value", {})
                if field == "feed" and val.get("item") == "comment" and val.get("verb") == "add":
                    comment_id = val.get("comment_id")
                    post_id = val.get("post_id")
                    message = val.get("message", "")
                    from_id = val.get("from", {}).get("id", "")
                    if comment_id:
                        status = handle_comment_event(
                            comment_id=comment_id,
                            message=message,
                            is_page_author=(from_id == FB_PAGE_ID),
                            post_id=post_id,
                        )
                        print(f"[COMMENT] id={comment_id} -> {status}", flush=True)

        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"EVENT_RECEIVED")


def _comment_poller_loop(interval_sec: int = 30) -> None:
    while True:
        try:
            poll_recent_comments(limit_posts=15)
        except Exception as exc:
            print(f"[COMMENT_POLLER_ERR] {exc}", flush=True)
        time.sleep(interval_sec)


def _scheduler_loop() -> None:
    """Built-in 24/7 scheduler (works both locally and on cloud servers)."""
    from datetime import datetime, timezone, timedelta
    bdt = timezone(timedelta(hours=6))
    ran_slots: set[str] = set()
    while True:
        try:
            now = datetime.now(bdt)
            date_key = now.strftime("%Y-%m-%d")
            hhmm = now.strftime("%H:%M")

            # Auto-Post 3 times a day: 10:00, 17:00, 20:00 BDT
            if hhmm in ("10:00", "17:00", "20:00"):
                slot = f"post_{date_key}_{hhmm}"
                if slot not in ran_slots:
                    ran_slots.add(slot)
                    from agents.auto_poster import run_auto_post
                    res = run_auto_post(auto_plan=True)
                    print(f"[SCHEDULER_POST] {res.get('status')} -> {res.get('post_id')}", flush=True)

            # Follow-up once a day at 11:00 BDT
            if hhmm == "11:00":
                slot = f"followup_{date_key}"
                if slot not in ran_slots:
                    ran_slots.add(slot)
                    from agents.followup_agent import run_followups
                    res = run_followups(dry_run=False)
                    print(f"[SCHEDULER_FOLLOWUP] {res}", flush=True)

            if len(ran_slots) > 100:
                ran_slots.clear()
        except Exception as exc:
            print(f"[SCHEDULER_ERR] {exc}", flush=True)
        time.sleep(30)


def main() -> None:
    port = int(os.getenv("PORT", "8787"))
    threading.Thread(target=_comment_poller_loop, daemon=True).start()
    threading.Thread(target=poll_telegram_commands, daemon=True).start()
    threading.Thread(target=_scheduler_loop, daemon=True).start()
    server = HTTPServer(("0.0.0.0", port), MetaWebhookHandler)
    print(f"Hasaan Bazaar Webhook Server listening on port {port} (Comment Poller + Telegram Menu active)", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
