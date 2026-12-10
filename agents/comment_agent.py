"""Agent 4: AI-Powered Comment-to-DM, Moderation & Poller Agent."""

import json
import re
import requests

from agents.ai_client import HUMAN_WRITER_SYSTEM, generate_text
from agents.catalog import get_catalog_summary
from agents.config import (
    FB_PAGE_ACCESS_TOKEN,
    FB_PAGE_ID,
    GEMINI_API_KEY,
    GRAPH_API_VERSION,
    GROQ_API_KEY,
    SPAM_KEYWORDS,
    STORE_URL,
    STORE_WHATSAPP,
)
from agents.meta_client import (
    add_comment,
    hide_comment,
    send_private_reply_to_comment,
)
from agents.storage import is_comment_processed, mark_comment_processed
from agents.telegram_notifier import notify_telegram

EMOJI_PATTERN = re.compile(
    "[\U0001F300-\U0001FAFF\U00002700-\U000027BF\U0001F000-\U0001F02F]+",
    flags=re.UNICODE,
)

PRICE_INQUIRY_KEYWORDS = (
    "দাম", "price", "কত", "koto", "dam", "details", "বিস্তারিত",
    "অর্ডার", "order", "নিব", "নিতে চাই", "lagbe", "nibo", "pp", "tk",
    "delivery", "ডেলিভারি", "kore",
)


def _strip_emojis(text: str) -> str:
    return EMOJI_PATTERN.sub("", text).strip()


def _catalog_topic_hint(text: str) -> str:
    """Match Bengali/Banglish product words to exact catalog prices."""
    t = text.lower()
    mapping = [
        (("modhu", "মধু", "honey"), "সুন্দরবনের খাঁটি মধু (৫০০ গ্রাম ৬৫০ টাকা, ১ কেজি ১২০০ টাকা), কালোজিরা মধু (৫০০ গ্রাম ৭৫০ টাকা) এবং হানি নাটস (৪০০ গ্রাম ৬৮০ টাকা)"),
        (("ghee", "ঘি"), "দেশি দানাদার গাওয়া ঘি (২৫০ গ্রাম ৪৫০ টাকা, ৫০০ গ্রাম ৮৫০ টাকা, ১ কেজি ১৬৫০ টাকা)"),
        (("tel", "তেল", "sorisha", "সরিষা", "oil"), "কাঠের ঘানি ভাঙা সরিষার তেল (১ লিটার ৩৪০ টাকা, ২ লিটার ৬৬০ টাকা, ৫ লিটার ১৬০০ টাকা)"),
        (("khejur", "খেজুর", "dates", "ajwa", "আজওয়া"), "আসল আজওয়া খেজুর (৫০০ গ্রাম ৭৫০ টাকা, ১ কেজি ১৪৫০ টাকা) এবং মেডজুল খেজুর (৫০০ গ্রাম ৮৫০ টাকা)"),
        (("badam", "বাদাম", "nuts", "chia", "চিয়া"), "প্রিমিয়াম মিক্সড বাদাম (২৫০ গ্রাম ৪৫০ টাকা, ৫০০ গ্রাম ৮৬০ টাকা) এবং চিয়া সিডস (২৫০ গ্রাম ২৬০ টাকা)"),
        (("dhonia", "ধনিয়া", "moshla", "মশলা", "holud", "morich", "achar", "আচার"), "খাঁটি গুঁড়া মশলা (২০০ গ্রাম ১৮০ টাকা, ৫০০ গ্রাম ৪২০ টাকা) এবং ঘরোয়া আচার (৪০০ গ্রাম ৩২০ টাকা)"),
    ]
    for keys, info in mapping:
        if any(k in t for k in keys):
            return info
    return ""


def _keyword_fallback(comment_text: str) -> dict:
    lower = comment_text.lower()
    if any(kw in lower for kw in PRICE_INQUIRY_KEYWORDS):
        hint = _catalog_topic_hint(comment_text)
        dm = (
            f"আসসালামু আলাইকুম। আপনার কমেন্টের জন্য ধন্যবাদ। আমাদের কাছে {hint} পাবেন। "
            if hint
            else "আসসালামু আলাইকুম। আপনার কমেন্টের জন্য ধন্যবাদ। "
        )
        dm += (
            f"ঢাকায় ডেলিভারি চার্জ ৮০ টাকা ও ঢাকার বাইরে ১৫০ টাকা (ক্যাশ অন ডেলিভারি)। "
            f"সরাসরি অর্ডার করতে ভিজিট করুন: {STORE_URL} অথবা হোয়াটসঅ্যাপ করুন: {STORE_WHATSAPP}"
        )
        return {
            "intent": "inquiry",
            "public_reply": "ধন্যবাদ। বিস্তারিত দাম ও অর্ডারের নিয়ম আপনার ইনবক্সে পাঠিয়ে দিয়েছি, একটু চেক করে দেখুন।",
            "dm_message": dm,
        }
    return {"intent": "ignore", "public_reply": "", "dm_message": ""}


def analyze_comment_with_ai(comment_text: str) -> dict:
    """Understand any Bengali/Banglish/English comment via AI Studio -> Groq -> AI-limit flag."""
    if not GEMINI_API_KEY and not GROQ_API_KEY:
        return {"intent": "ai_failed", "public_reply": "", "dm_message": "", "ai_failed": True}

    catalog_text = get_catalog_summary()
    prompt = f"""
A customer left this comment on a Hasaan Bazaar Facebook Page post:
"{comment_text}"

Store Catalog:
{catalog_text}

Website: {STORE_URL}
WhatsApp: {STORE_WHATSAPP}

Task:
1. Understand Bengali, Banglish, or English.
2. Classify intent as "inquiry", "appreciation", or "ignore".
3. Write a warm human Bengali `public_reply` (MAX 1–2 short lines, NO emojis, NO URLs, NEVER say "ভাই" or "আপু").
4. If intent is "inquiry", write a VERY concise Bengali `dm_message` (MAX 2–3 short lines total, NO numbered/bullet lists, NO long paragraphs, NO emojis, NEVER say "ভাই" or "আপু") with ONLY the asked product's price + {STORE_URL} + {STORE_WHATSAPP}.

Return ONLY valid JSON:
{{"intent": "...", "public_reply": "...", "dm_message": "..."}}
""".strip()

    for prefer in ("gemini", "groq"):
        try:
            raw = generate_text(prompt, system_prompt=HUMAN_WRITER_SYSTEM, max_tokens=4096, prefer=prefer)
            if not raw:
                continue
            match = re.search(r"\{.*\}", raw, re.S)
            if not match:
                print(f"[COMMENT_AI_PARSE_FAIL:{prefer}] {raw[:120]}", flush=True)
                continue
            data = json.loads(match.group(0))
            return {
                "intent": data.get("intent", "ignore"),
                "public_reply": _strip_emojis(data.get("public_reply", "")),
                "dm_message": _strip_emojis(data.get("dm_message", "")),
                "ai_failed": False,
            }
        except Exception as exc:
            print(f"[COMMENT_AI_FALLBACK:{prefer}] {exc}", flush=True)

    return {"intent": "ai_failed", "public_reply": "", "dm_message": "", "ai_failed": True}


def handle_comment_event(
    comment_id: str,
    message: str,
    is_page_author: bool = False,
    post_id: str | None = None,
) -> str:
    """Moderate spam comments, reply via AI, or alert Telegram with direct link if all AI fail."""
    if is_page_author or not message or is_comment_processed(comment_id):
        return "ignored"

    lower = message.lower()
    if any(bad in lower for bad in SPAM_KEYWORDS):
        hide_comment(comment_id, is_hidden=True)
        mark_comment_processed(comment_id, "hidden_spam")
        notify_telegram("COMMENT", "স্প্যাম কমেন্ট হাইড করা হয়েছে", f"Comment: {message}")
        return "hidden_spam"

    decision = analyze_comment_with_ai(message)
    if decision.get("ai_failed"):
        comment_url = (
            f"https://www.facebook.com/{post_id}?comment_id={comment_id}"
            if post_id
            else f"https://www.facebook.com/{comment_id}"
        )
        notify_telegram(
            "AI LIMIT ALERT",
            "কমেন্টে সব AI মডেল লিমিট শেষ বা ফেল করেছে — ম্যানুয়াল রিপ্লাই দিন",
            f"Comment: {message}\n\nDirect Comment Link:\n{comment_url}",
        )
        polite_wait = (
            "ধন্যবাদ। অনুগ্রহ করে একটু অপেক্ষা করুন, আমাদের একজন প্রতিনিধি খুব দ্রুতই "
            "আপনাকে বিস্তারিত জানাবেন।"
        )
        add_comment(comment_id, polite_wait)
        mark_comment_processed(comment_id, "ai_limit_wait_replied")
        return "ai_limit_wait_replied"

    intent = decision.get("intent", "ignore")
    public_reply = decision.get("public_reply", "")
    dm_message = decision.get("dm_message", "")

    if intent == "inquiry":
        if public_reply:
            add_comment(comment_id, public_reply)
        if dm_message:
            send_private_reply_to_comment(comment_id, dm_message)
        mark_comment_processed(comment_id, "replied_and_dm_sent")
        return "replied_and_dm_sent"

    if intent == "appreciation" and public_reply:
        add_comment(comment_id, public_reply)
        mark_comment_processed(comment_id, "replied_publicly")
        return "replied_publicly"

    mark_comment_processed(comment_id, "no_action")
    return "no_action"


def poll_recent_comments(limit_posts: int = 15) -> int:
    """Poll recent Page posts for new comments (works even in Meta Development Mode)."""
    if not FB_PAGE_ACCESS_TOKEN:
        return 0
    url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{FB_PAGE_ID}/posts"
    resp = requests.get(
        url,
        params={
            "fields": "id,comments.limit(10){id,message,from,comments{from}}",
            "limit": limit_posts,
            "access_token": FB_PAGE_ACCESS_TOKEN,
        },
        timeout=25,
    )
    resp.raise_for_status()
    handled = 0
    for post in resp.json().get("data", []):
        post_id = post.get("id")
        for c in post.get("comments", {}).get("data", []):
            cid = c.get("id")
            msg = c.get("message", "")
            from_id = c.get("from", {}).get("id", "")
            sub_replies = c.get("comments", {}).get("data", [])
            already_replied = any(r.get("from", {}).get("id") == FB_PAGE_ID for r in sub_replies)
            if not cid or from_id == FB_PAGE_ID or already_replied or is_comment_processed(cid):
                continue
            status = handle_comment_event(cid, msg, is_page_author=False, post_id=post_id)
            print(f"[COMMENT_POLLER] id={cid} text={msg!r} -> {status}", flush=True)
            handled += 1
    return handled
