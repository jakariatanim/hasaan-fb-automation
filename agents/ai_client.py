"""Multi-Provider AI Client: Full AI Studio Model Rotation + Groq Rotation + Cloudflare Free Image."""

import base64
from pathlib import Path
import requests

from agents.config import (
    CATALOG_CONTEXT,
    CLOUDFLARE_ACCOUNT_ID,
    CLOUDFLARE_API_TOKEN,
    DELIVERY_DHAKA,
    DELIVERY_OUTSIDE,
    GEMINI_API_KEY,
    GEMINI_IMAGE_MODEL,
    GEMINI_TEXT_MODEL,
    GROQ_API_KEY,
    GROQ_MODEL,
)

GEMINI_TEXT_MODELS = [
    GEMINI_TEXT_MODEL,
    "gemini-flash-latest",
    "gemini-flash-lite-latest",
    "gemini-3.1-flash-lite-preview",
    "gemini-2.5-pro",
    "gemini-3.1-pro-preview",
    "gemma-4-31b-it",
    "gemma-4-26b-a4b-it",
]

GROQ_TEXT_MODELS = [
    GROQ_MODEL,
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
]

HUMAN_WRITER_SYSTEM = f"""
You are the real human owner of Hasaan Bazaar, a Bangladeshi online organic food shop.
Write in natural, warm, slightly conversational Bangladeshi Bengali with an engaging opening hook (একটু রসকস ও আন্তরিক ভঙ্গিতে, যেন একজন মানুষ লিখছে).
STRICT RULES:
- NEVER use any emojis.
- NEVER assume customer gender or address anyone as "ভাই" or "আপু"; always use polite, gender-neutral "আপনি".
- Keep replies short, crisp, and easy to read on mobile (2 to 4 short lines max for Messenger/DM/comment replies). Give only the asked product's price, weight, delivery charge, and order link/WhatsApp—no long paragraphs.
- NEVER use robotic AI templates, bullet lists, or corporate/stiff phrases.
- NEVER mention any physical shop, showroom, or opening hours (24/7 online-only store).
- Keep the tone authentic, relatable, and persuasive like a real Bangladeshi entrepreneur.

Store & Catalog Info:
{CATALOG_CONTEXT}
""".strip()


def _call_gemini_text(prompt: str, system_prompt: str, max_tokens: int) -> str | None:
    if not GEMINI_API_KEY:
        return None
    for model in dict.fromkeys(GEMINI_TEXT_MODELS):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        # Gemma models do not always support system_instruction; prepend safely for gemma-*
        if model.startswith("gemma-"):
            payload = {
                "contents": [{"parts": [{"text": f"{system_prompt}\n\n{prompt}"}]}],
                "generationConfig": {"temperature": 0.7, "maxOutputTokens": max_tokens},
            }
        else:
            payload = {
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.7, "maxOutputTokens": max_tokens},
            }
        try:
            resp = requests.post(
                url,
                headers={"x-goog-api-key": GEMINI_API_KEY},
                json=payload,
                timeout=25,
            )
            if resp.status_code in (400, 404, 429, 503):
                continue
            resp.raise_for_status()
            parts = resp.json()["candidates"][0]["content"].get("parts", [])
            txt = "".join(p.get("text", "") for p in parts).strip()
            if txt:
                return txt
        except Exception as exc:
            print(f"[GEMINI_ROTATE_WARN] {model}: {exc}", flush=True)
    return None


def _call_groq_text(prompt: str, system_prompt: str, max_tokens: int) -> str | None:
    if not GROQ_API_KEY:
        return None
    for model in dict.fromkeys(GROQ_TEXT_MODELS):
        try:
            resp = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.7,
                    "max_tokens": min(max_tokens, 4096),
                },
                timeout=25,
            )
            if resp.status_code in (404, 429, 503):
                continue
            resp.raise_for_status()
            txt = (resp.json()["choices"][0]["message"].get("content") or "").strip()
            if txt:
                return txt
        except Exception as exc:
            print(f"[GROQ_ROTATE_WARN] {model}: {exc}", flush=True)
    return None


def generate_text(
    prompt: str,
    system_prompt: str = HUMAN_WRITER_SYSTEM,
    max_tokens: int = 4096,
    prefer: str = "gemini",
) -> str:
    """Role-based AI routing: prefer='gemini' (captions/replies) or prefer='groq' (planning/followups)."""
    order = [_call_gemini_text, _call_groq_text] if prefer == "gemini" else [_call_groq_text, _call_gemini_text]
    for fn in order:
        out = fn(prompt, system_prompt, max_tokens)
        if out:
            return out
    raise RuntimeError("All AI Studio and Groq models are currently unavailable or unconfigured.")


def generate_post_caption(topic: str) -> str:
    """Generate an emoji-free human-style Facebook post caption (prefers AI Studio)."""
    if not GEMINI_API_KEY and not GROQ_API_KEY:
        return (
            f"পরিবারের প্রতিদিনের খাবারের জন্য খাঁটি ও নিরাপদ {topic} এখন পাচ্ছেন হাসান বাজারে। "
            f"সরাসরি নির্ভরযোগ্য উৎস থেকে সংগ্রহ করা হয়, তাই মান নিয়ে নিশ্চিন্ত থাকতে পারেন।\n\n"
            f"সারা দেশে ক্যাশ অন ডেলিভারি সুবিধা রয়েছে। ঢাকায় ডেলিভারি চার্জ {DELIVERY_DHAKA} টাকা "
            f"এবং ঢাকার বাইরে {DELIVERY_OUTSIDE} টাকা। অর্ডার করতে পেজে ইনবক্স করুন অথবা নিচের "
            f"কমেন্টে দেওয়া লিংক থেকে অর্ডার করুন।"
        )

    prompt = (
        f"Write a short, natural Facebook post caption in Bengali about: {topic}.\n"
        f"Do NOT include emojis or hashtags. Do NOT include any URL or phone number in the caption "
        f"(tell readers to check the comment below or inbox to order). "
        f"Mention Cash on Delivery (Dhaka {DELIVERY_DHAKA} BDT, outside Dhaka {DELIVERY_OUTSIDE} BDT)."
    )
    return generate_text(prompt, prefer="gemini")


def generate_product_image(topic_or_prompt: str, output_path: Path) -> Path:
    """Generate a 1:1 photo via Cloudflare Workers AI (free) first, or Gemini Imagen if configured."""
    image_prompt = (
        f"Close-up editorial food photography of {topic_or_prompt} served naturally in a rustic wooden bowl or ceramic plate, "
        f"warm golden morning sunlight on an oak table, shallow depth of field, "
        f"clean uncluttered top-left corner for brand logo, 1:1 square."
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN:
        cf_url = (
            f"https://api.cloudflare.com/client/v4/accounts/{CLOUDFLARE_ACCOUNT_ID}"
            f"/ai/run/@cf/black-forest-labs/flux-1-schnell"
        )
        resp = requests.post(
            cf_url,
            headers={"Authorization": f"Bearer {CLOUDFLARE_API_TOKEN}"},
            json={"prompt": image_prompt},
            timeout=60,
        )
        resp.raise_for_status()
        ctype = resp.headers.get("Content-Type", "")
        if "application/json" in ctype:
            b64 = resp.json()["result"]["image"]
            output_path.write_bytes(base64.b64decode(b64))
        else:
            output_path.write_bytes(resp.content)
        return output_path

    if GEMINI_API_KEY:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_IMAGE_MODEL}:predict"
        resp = requests.post(
            url,
            headers={"x-goog-api-key": GEMINI_API_KEY},
            json={"instances": [{"prompt": image_prompt}], "parameters": {"sampleCount": 1, "aspectRatio": "1:1"}},
            timeout=60,
        )
        resp.raise_for_status()
        b64 = resp.json()["predictions"][0]["bytesBase64Encoded"]
        output_path.write_bytes(base64.b64decode(b64))
        return output_path

    raise RuntimeError("Configure CLOUDFLARE_ACCOUNT_ID + CLOUDFLARE_API_TOKEN (free) or paid GEMINI_API_KEY for image generation.")
