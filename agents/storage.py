"""SQLite persistence for customers, chat memory, orders, and post history."""

from datetime import datetime, timezone
import re
import sqlite3

from agents.config import DATA_DIR

DB_PATH = DATA_DIR / "hasaan_bazaar.db"


def get_conn() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS customers (
            psid TEXT PRIMARY KEY,
            last_message TEXT,
            last_interaction_at TEXT NOT NULL,
            has_ordered INTEGER DEFAULT 0,
            followup_sent INTEGER DEFAULT 0,
            review_asked INTEGER DEFAULT 0,
            reorder_reminded INTEGER DEFAULT 0,
            ordered_at TEXT,
            notification_token TEXT
        )
        """
    )
    try:
        conn.execute("ALTER TABLE customers ADD COLUMN notification_token TEXT")
    except sqlite3.OperationalError:
        pass
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS chat_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            psid TEXT NOT NULL,
            role TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            psid TEXT,
            customer_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            address TEXT NOT NULL,
            product_name TEXT NOT NULL,
            size TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            subtotal INTEGER NOT NULL,
            delivery_fee INTEGER NOT NULL,
            total INTEGER NOT NULL,
            status TEXT DEFAULT 'pending',
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS post_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL,
            angle TEXT,
            post_id TEXT,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS processed_comments (
            comment_id TEXT PRIMARY KEY,
            status TEXT NOT NULL,
            processed_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def is_comment_processed(comment_id: str) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM processed_comments WHERE comment_id = ?", (comment_id,)
        ).fetchone()
    return row is not None


def mark_comment_processed(comment_id: str, status: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO processed_comments (comment_id, status, processed_at) VALUES (?, ?, ?)",
            (comment_id, status, _now_iso()),
        )


def save_notification_token(psid: str, token: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO customers(psid, last_interaction_at, notification_token) VALUES (?, ?, ?) "
            "ON CONFLICT(psid) DO UPDATE SET notification_token = excluded.notification_token",
            (psid, _now_iso(), token),
        )


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def save_chat_turn(psid: str, role: str, message: str) -> None:
    """Save a user or assistant message in chat_history."""
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO chat_history (psid, role, message, created_at) VALUES (?, ?, ?, ?)",
            (psid, role, message[:1000], _now_iso()),
        )


def get_recent_chat(psid: str, limit: int = 8) -> list[dict]:
    """Fetch recent conversation turns for context."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT role, message FROM chat_history WHERE psid = ? ORDER BY id DESC LIMIT ?",
            (psid, limit),
        ).fetchall()
    return [{"role": r["role"], "message": r["message"]} for r in reversed(rows)]


def record_inquiry(psid: str, message_text: str) -> None:
    """Record or update an incoming customer inquiry."""
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO customers (psid, last_message, last_interaction_at, followup_sent)
            VALUES (?, ?, ?, 0)
            ON CONFLICT(psid) DO UPDATE SET
                last_message = excluded.last_message,
                last_interaction_at = excluded.last_interaction_at,
                followup_sent = 0
            """,
            (psid, message_text[:500], _now_iso()),
        )


def save_order(
    psid: str,
    customer_name: str,
    phone: str,
    address: str,
    product_name: str,
    size: str,
    quantity: int,
    subtotal: int,
    delivery_fee: int,
    total: int,
) -> dict:
    """Validate 11-digit Bangladeshi phone number and persist order in SQLite."""
    digits = re.sub(r"\D", "", phone)
    if digits.startswith("880") and len(digits) == 13:
        digits = "0" + digits[3:]
    if not re.fullmatch(r"01[3-9]\d{8}", digits):
        return {"error": "সঠিক ১১ সংখ্যার বাংলাদেশি মোবাইল নম্বর দিন (যেমন: 017XXXXXXXX)।"}

    now = _now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO orders (
                psid, customer_name, phone, address, product_name, size,
                quantity, subtotal, delivery_fee, total, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmed', ?)
            """,
            (
                psid,
                customer_name.strip(),
                digits,
                address.strip(),
                product_name,
                size,
                int(quantity),
                int(subtotal),
                int(delivery_fee),
                int(total),
                now,
            ),
        )
        order_id = cur.lastrowid
        if psid:
            conn.execute(
                """
                INSERT INTO customers (psid, last_message, last_interaction_at, has_ordered, ordered_at)
                VALUES (?, ?, ?, 1, ?)
                ON CONFLICT(psid) DO UPDATE SET
                    has_ordered = 1, ordered_at = excluded.ordered_at
                """,
                (psid, f"Order #{order_id}", now, now),
            )
    return {"order_id": order_id, "phone": digits, "total": total, "status": "confirmed"}


def mark_ordered(psid: str) -> None:
    """Mark a customer as having placed an order."""
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE customers
            SET has_ordered = 1, ordered_at = ?, review_asked = 0, reorder_reminded = 0
            WHERE psid = ?
            """,
            (_now_iso(), psid),
        )


def get_recent_topics(limit: int = 10) -> list[str]:
    """Return recently posted topics so the strategist avoids repetition."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT topic FROM post_history ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [r["topic"] for r in rows]


def record_post(topic: str, angle: str, post_id: str | None) -> None:
    """Save a published post topic to local history."""
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO post_history (topic, angle, post_id, created_at) VALUES (?, ?, ?, ?)",
            (topic, angle, post_id, _now_iso()),
        )
