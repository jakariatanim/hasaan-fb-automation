"""Agent 4: Follow-up & Retention Agent (Run periodically via cron)."""

import argparse
from datetime import datetime, timedelta, timezone

from agents.config import STORE_URL, STORE_WHATSAPP
from agents.meta_client import send_messenger_message, send_recurring_message
from agents.storage import get_conn


def run_followups(dry_run: bool = False) -> dict:
    """Send polite follow-ups for unfinished inquiries, reviews, and re-orders."""
    now = datetime.now(timezone.utc)
    counts = {"inquiry_followup": 0, "review_request": 0, "reorder_reminder": 0}

    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM customers").fetchall()
        for row in rows:
            psid = row["psid"]
            last_at = datetime.fromisoformat(row["last_interaction_at"])

            # 1. Unfinished inquiry follow-up (after 4 hours, within 23 hours of 24h window)
            if (
                not row["has_ordered"]
                and not row["followup_sent"]
                and timedelta(hours=4) <= (now - last_at) <= timedelta(hours=23)
            ):
                msg = (
                    f"আসসালামু আলাইকুম। কিছুক্ষণ আগে হাসান বাজারে পণ্য সম্পর্কে জানতে চেয়েছিলেন। "
                    f"আপনার কোনো সাহায্য বা পণ্যের তথ্য লাগলে জানাতে পারেন। সরাসরি অর্ডার করতে: {STORE_URL}"
                )
                if not dry_run:
                    send_messenger_message(psid, msg)
                    conn.execute("UPDATE customers SET followup_sent = 1 WHERE psid = ?", (psid,))
                counts["inquiry_followup"] += 1

            # 2. Review request (4 days after order) & Re-order reminder (28 days after order)
            if row["has_ordered"] and row["ordered_at"]:
                ord_at = datetime.fromisoformat(row["ordered_at"])
                if not row["review_asked"] and (now - ord_at) >= timedelta(days=4):
                    msg = (
                        "আসসালামু আলাইকুম। আশা করি হাসান বাজার থেকে নেওয়া পণ্যটি হাতে পেয়েছেন। "
                        "পণ্যটি কেমন লেগেছে তা জানালে আমরা খুব খুশি হব।"
                    )
                    if not dry_run:
                        notif_token = row["notification_token"] if "notification_token" in row.keys() else None
                        if notif_token:
                            send_recurring_message(notif_token, msg)
                        else:
                            send_messenger_message(psid, msg)
                        conn.execute("UPDATE customers SET review_asked = 1 WHERE psid = ?", (psid,))
                    counts["review_request"] += 1

                if not row["reorder_reminded"] and (now - ord_at) >= timedelta(days=28):
                    msg = (
                        f"আসসালামু আলাইকুম। হাসান বাজারের খাঁটি মধু, ঘি বা নিত্যপ্রয়োজনীয় পণ্য "
                        f"আবার প্রয়োজন হলে সহজেই অর্ডার করতে পারেন: {STORE_URL} অথবা হোয়াটসঅ্যাপ: {STORE_WHATSAPP}"
                    )
                    if not dry_run:
                        notif_token = row["notification_token"] if "notification_token" in row.keys() else None
                        if notif_token:
                            send_recurring_message(notif_token, msg)
                        else:
                            send_messenger_message(psid, msg)
                        conn.execute("UPDATE customers SET reorder_reminded = 1 WHERE psid = ?", (psid,))
                    counts["reorder_reminder"] += 1

    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Hasaan Bazaar Follow-up & Retention Agent")
    parser.add_argument("--dry-run", action="store_true", help="Count eligible follow-ups without sending")
    args = parser.parse_args()
    print(run_followups(dry_run=args.dry_run))


if __name__ == "__main__":
    main()
