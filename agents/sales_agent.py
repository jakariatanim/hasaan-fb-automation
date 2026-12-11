"""Agent 3: Messenger AI Sales Agent (AI Studio Full Rotation -> Groq Rotation -> Catalog Fallback)."""

import json
import re
import requests

from agents.ai_client import GEMINI_TEXT_MODELS, GROQ_TEXT_MODELS, HUMAN_WRITER_SYSTEM
from agents.catalog import calculate_quote, get_catalog_summary
from agents.config import (
    DELIVERY_DHAKA,
    DELIVERY_OUTSIDE,
    FB_PAGE_ID,
    GEMINI_API_KEY,
    GROQ_API_KEY,
    STORE_URL,
    STORE_WHATSAPP,
)
from agents.meta_client import send_messenger_message, send_recurring_optin
from agents.storage import get_recent_chat, record_inquiry, save_chat_turn, save_order
from agents.telegram_notifier import notify_telegram

EMOJI_PATTERN = re.compile(
    "[\U0001F300-\U0001FAFF\U00002700-\U000027BF\U0001F000-\U0001F02F]+",
    flags=re.UNICODE,
)

SALES_SYSTEM_PROMPT = f"""{HUMAN_WRITER_SYSTEM}

You are chatting with a customer on Facebook Messenger for Hasaan Bazaar.
Rules:
1. Understand Bengali, Banglish (Romanized Bengali), or English naturally.
2. ALWAYS use `get_catalog` before quoting prices, and `calculate_quote` before stating totals.
3. To confirm an order, you MUST have: customer's name, 11-digit Bangladeshi mobile number (01XXXXXXXXX), delivery address, product, size, and quantity. Then call `confirm_order`.
4. If the customer has a complaint or wants a bulk/custom order, call `escalate_to_human`.
5. Reply in natural Bangladeshi Bengali matching the exact length needed: if 1-2 words is enough (e.g. "জি", "ধন্যবাদ"), reply in 1-2 words; if 1 line is enough, reply in 1 line; NEVER exceed 2 short lines unless quoting multiple prices. NEVER use emojis or markdown bullet lists.
""".strip()

TOOL_DECLARATIONS = [
    {
        "functionDeclarations": [
            {
                "name": "get_catalog",
                "description": "Search Hasaan Bazaar product catalog and prices.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "query": {
                            "type": "STRING",
                            "description": "Product keyword in Bengali or English (empty string for all).",
                        }
                    },
                },
            },
            {
                "name": "calculate_quote",
                "description": "Calculate exact subtotal, delivery charge (Dhaka 80 / Outside 150), and grand total.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "product_id": {"type": "STRING", "description": "Product ID from catalog (e.g. sundarban_honey)"},
                        "size": {"type": "STRING", "description": "Variant size (e.g. 500g, 1kg, 1L)"},
                        "quantity": {"type": "INTEGER", "description": "Number of units"},
                        "area": {"type": "STRING", "description": "'dhaka' or 'outside'"},
                    },
                    "required": ["product_id", "size", "quantity", "area"],
                },
            },
            {
                "name": "confirm_order",
                "description": "Validate 11-digit phone number and save a confirmed order to the database.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "customer_name": {"type": "STRING"},
                        "phone": {"type": "STRING"},
                        "address": {"type": "STRING"},
                        "product_id": {"type": "STRING"},
                        "size": {"type": "STRING"},
                        "quantity": {"type": "INTEGER"},
                        "area": {"type": "STRING", "description": "'dhaka' or 'outside'"},
                    },
                    "required": [
                        "customer_name",
                        "phone",
                        "address",
                        "product_id",
                        "size",
                        "quantity",
                        "area",
                    ],
                },
            },
            {
                "name": "escalate_to_human",
                "description": "Escalate complaint, refund issue, or bulk order to a human admin.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {"reason": {"type": "STRING"}},
                    "required": ["reason"],
                },
            },
        ]
    }
]


def _execute_tool(psid: str, name: str, args: dict) -> dict:
    if name == "get_catalog":
        return {"catalog": get_catalog_summary(args.get("query", ""))}
    if name == "calculate_quote":
        return calculate_quote(
            product_id=args["product_id"],
            size=args["size"],
            quantity=args.get("quantity", 1),
            area=args.get("area", "dhaka"),
        )
    if name == "confirm_order":
        quote = calculate_quote(
            product_id=args["product_id"],
            size=args["size"],
            quantity=args.get("quantity", 1),
            area=args.get("area", "dhaka"),
        )
        if "error" in quote:
            return quote
        res = save_order(
            psid=psid,
            customer_name=args["customer_name"],
            phone=args["phone"],
            address=args["address"],
            product_name=quote["product"],
            size=quote["size"],
            quantity=quote["quantity"],
            subtotal=quote["subtotal"],
            delivery_fee=quote["delivery_fee"],
            total=quote["total"],
        )
        if "order_id" in res:
            notify_telegram(
                "NEW ORDER",
                f"Order #{res['order_id']} কনফার্ম হয়েছে!",
                (
                    f"Customer: {args['customer_name']}\n"
                    f"Phone: {res['phone']}\n"
                    f"Address: {args['address']}\n"
                    f"Item: {quote['product']} ({quote['size']} x {quote['quantity']})\n"
                    f"Total: {quote['total']} BDT"
                ),
            )
            if psid.isdigit():
                try:
                    send_recurring_optin(psid)
                except Exception as exc:
                    print(f"[RECURRING_OPTIN_SKIP] {exc}", flush=True)
        return {**quote, **res}
    if name == "escalate_to_human":
        notify_telegram("HUMAN HANDOFF", "কাস্টমার হ্যান্ডঅফ প্রয়োজন", f"PSID: {psid}\nReason: {args.get('reason')}")
        return {"escalated": True, "reason": args.get("reason", "customer_request")}
    return {"error": f"Unknown tool: {name}"}


def _strip_emojis(text: str) -> str:
    return EMOJI_PATTERN.sub("", text).strip()


def _try_gemini_sales(psid: str, history: list[dict]) -> str | None:
    if not GEMINI_API_KEY:
        return None
    contents = [
        {"role": "user" if t["role"] == "user" else "model", "parts": [{"text": t["message"]}]}
        for t in history
    ]
    # Gemma models don't support Gemini functionDeclarations cleanly, so rotate Gemini models first
    gemini_tool_models = [m for m in dict.fromkeys(GEMINI_TEXT_MODELS) if not m.startswith("gemma-")]
    for model in gemini_tool_models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        try:
            local_contents = list(contents)
            for _ in range(4):
                payload = {
                    "system_instruction": {"parts": [{"text": SALES_SYSTEM_PROMPT}]},
                    "contents": local_contents,
                    "tools": TOOL_DECLARATIONS,
                    "generationConfig": {"temperature": 0.6, "maxOutputTokens": 1024},
                }
                resp = requests.post(
                    url,
                    headers={"x-goog-api-key": GEMINI_API_KEY},
                    json=payload,
                    timeout=25,
                )
                if resp.status_code in (400, 404, 429, 503):
                    break
                resp.raise_for_status()
                parts = resp.json()["candidates"][0]["content"].get("parts", [])
                func_calls = [p["functionCall"] for p in parts if "functionCall" in p]
                if not func_calls:
                    clean = _strip_emojis("".join(p.get("text", "") for p in parts))
                    if clean:
                        save_chat_turn(psid, "model", clean)
                        return clean
                    break
                local_contents.append({"role": "model", "parts": parts})
                tool_responses = [
                    {"functionResponse": {"name": fc["name"], "response": {"result": _execute_tool(psid, fc["name"], fc.get("args", {}))}}}
                    for fc in func_calls
                ]
                local_contents.append({"role": "user", "parts": tool_responses})
        except Exception as exc:
            print(f"[GEMINI_SALES_ROTATE] {model}: {exc}", flush=True)
    return None


def _try_groq_sales(psid: str, history: list[dict]) -> str | None:
    if not GROQ_API_KEY:
        return None
    groq_tools = [
        {
            "type": "function",
            "function": {
                "name": fd["name"],
                "description": fd["description"],
                "parameters": {
                    "type": "object",
                    "properties": {
                        k: {**v, "type": v["type"].lower()}
                        for k, v in fd["parameters"].get("properties", {}).items()
                    },
                    "required": fd["parameters"].get("required", []),
                },
            },
        }
        for fd in TOOL_DECLARATIONS[0]["functionDeclarations"]
    ]
    for model in dict.fromkeys(GROQ_TEXT_MODELS):
        messages = [{"role": "system", "content": SALES_SYSTEM_PROMPT}] + [
            {"role": "user" if t["role"] == "user" else "assistant", "content": t["message"]}
            for t in history
        ]
        try:
            for _ in range(4):
                resp = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
                    json={
                        "model": model,
                        "messages": messages,
                        "tools": groq_tools,
                        "temperature": 0.6,
                        "max_tokens": 1024,
                    },
                    timeout=25,
                )
                if resp.status_code in (404, 429, 503):
                    break
                resp.raise_for_status()
                msg = resp.json()["choices"][0]["message"]
                tool_calls = msg.get("tool_calls") or []
                if not tool_calls:
                    clean = _strip_emojis(msg.get("content") or "")
                    if clean:
                        save_chat_turn(psid, "model", clean)
                        return clean
                    break
                messages.append(msg)
                for tc in tool_calls:
                    args = json.loads(tc["function"].get("arguments") or "{}")
                    res = _execute_tool(psid, tc["function"]["name"], args)
                    messages.append(
                        {"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(res, ensure_ascii=False)}
                    )
        except Exception as exc:
            print(f"[GROQ_SALES_ROTATE] {model}: {exc}", flush=True)
    return None


def build_sales_reply(user_text: str, psid: str = "local_test") -> str:
    """Generate a natural Bengali reply: AI Studio Rotation -> Groq Rotation -> Polite Wait + Telegram Alert."""
    save_chat_turn(psid, "user", user_text)
    history = get_recent_chat(psid, limit=8)

    reply = _try_gemini_sales(psid, history) or _try_groq_sales(psid, history)
    if reply:
        return reply

    inbox_url = f"https://business.facebook.com/latest/inbox/all?asset_id={FB_PAGE_ID}"
    notify_telegram(
        "AI LIMIT ALERT",
        "মেসেঞ্জারে সব AI মডেল লিমিট শেষ বা ফেল করেছে — ম্যানুয়াল রিপ্লাই দিন",
        f"Customer PSID: {psid}\nMessage: {user_text}\n\nDirect Inbox Link:\n{inbox_url}",
    )

    polite_wait = (
        "আসসালামু আলাইকুম। আপনার মেসেজের জন্য ধন্যবাদ। অনুগ্রহ করে একটু অপেক্ষা করুন, "
        f"আমাদের একজন প্রতিনিধি খুব দ্রুতই আপনার সাথে যোগাযোগ করে বিস্তারিত জানাবেন। "
        f"জরুরি প্রয়োজনে হোয়াটসঅ্যাপ করতে পারেন: {STORE_WHATSAPP}"
    )
    save_chat_turn(psid, "model", polite_wait)
    return polite_wait


def handle_messenger_event(sender_psid: str, message_text: str) -> str:
    """Process an incoming Messenger message, wait naturally like a human, and reply."""
    import time

    record_inquiry(sender_psid, message_text)
    reply_text = build_sales_reply(message_text, psid=sender_psid)
    # Human-like typing delay: ~1.5s for 1-2 words, up to 6s for 2 lines
    delay = min(6.0, max(1.5, len(reply_text) * 0.03))
    time.sleep(delay)
    send_messenger_message(sender_psid, reply_text)
    return reply_text
