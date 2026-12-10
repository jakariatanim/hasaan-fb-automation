"""Autonomous Market, Online Research & Catalog Strategist for Hasaan Bazaar (16 Products)."""

from datetime import datetime, timedelta
import json
import re

from agents.ai_client import generate_text
from agents.catalog import get_catalog_summary, load_catalog
from agents.config import (
    DELIVERY_DHAKA,
    DELIVERY_OUTSIDE,
    FB_PAGE_ACCESS_TOKEN,
    GEMINI_API_KEY,
    GROQ_API_KEY,
)
from agents.meta_client import get_recent_page_posts
from agents.researcher import run_online_research
from agents.storage import get_conn, get_recent_topics


def _fetch_page_summary() -> str:
    """Summarize recent Facebook Page posts and engagement."""
    if not FB_PAGE_ACCESS_TOKEN:
        return "Live Page API not connected; rely on local post history."
    try:
        posts = get_recent_page_posts(limit=6)
        lines = []
        for p in posts:
            msg = (p.get("message") or "").replace("\n", " ")[:90]
            reacts = p.get("reactions", {}).get("summary", {}).get("total_count", 0)
            comments = p.get("comments", {}).get("summary", {}).get("total_count", 0)
            lines.append(f"- {msg!r} (reactions={reacts}, comments={comments})")
        return "\n".join(lines) if lines else "No recent posts found."
    except Exception as exc:
        return f"Could not fetch live page posts ({exc})."


def _fetch_inbox_demand(limit: int = 12) -> str:
    """Inspect recent customer messages in SQLite to see what people are asking for."""
    try:
        with get_conn() as conn:
            rows = conn.execute(
                "SELECT message FROM chat_history WHERE role = 'user' ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        if not rows:
            return "No customer inbox queries recorded yet."
        return "\n".join(f"- {r['message'][:100]}" for r in rows)
    except Exception:
        return "Inbox history unavailable."


def analyze_market(online_findings: str) -> str:
    """Separate Market Analysis step (prefers Groq): combines DuckDuckGo + Page + Inbox + Catalog."""
    page_summary = _fetch_page_summary()
    inbox_demand = _fetch_inbox_demand()
    recent_topics = get_recent_topics(limit=12)
    catalog_text = get_catalog_summary()

    if not GROQ_API_KEY and not GEMINI_API_KEY:
        return "Winter seasonal demand for honey, ghee, mustard oil, and dates."

    prompt = f"""
Analyze the Bangladesh organic food market for Hasaan Bazaar using:
1. Online Research (DuckDuckGo):
{online_findings}

2. Our Page Recent Engagement:
{page_summary}

3. Customer Inbox Demand:
{inbox_demand}

4. Recently Posted Topics (avoid repeating):
{recent_topics}

5. Our 16-Product Catalog:
{catalog_text}

Summarize in 3-4 concise Bengali sentences what products and angles will perform best over the next 3 days (no emojis).
""".strip()
    return generate_text(prompt, prefer="groq", max_tokens=1000)


def plan_next_post() -> dict:
    """Analyze online research, market & catalog to pick 1 post."""
    plan = generate_multi_day_brief(days=1, posts_per_day=1)
    return plan["posts"][0]


def generate_multi_day_brief(days: int = 3, posts_per_day: int = 3) -> dict:
    """Step 1: DuckDuckGo online research -> Step 2: Groq market analysis -> Step 3: 9-post brief + AI Studio captions."""
    today_dt = datetime.now()
    date_list = [(today_dt + timedelta(days=i)).strftime("%Y-%m-%d (%A)") for i in range(days)]
    total_posts = days * posts_per_day

    online_findings = run_online_research()
    market_insight = analyze_market(online_findings)
    catalog_text = get_catalog_summary()
    recent_topics = get_recent_topics(limit=12)

    if not GEMINI_API_KEY and not GROQ_API_KEY:
        products = load_catalog().get("products", [])
        posts = []
        idx_p = 0
        for d_idx in range(days):
            for slot in range(1, posts_per_day + 1):
                if posts_per_day >= 3 and slot == 2:
                    posts.append(
                        {
                            "date": date_list[d_idx],
                            "slot": f"Post {slot}/3 (Brand / Engagement)",
                            "post_type": "engagement_or_brand",
                            "needs_image": True,
                            "filename": f"brand_engagement_{date_list[d_idx][:10].replace('-', '')}_{slot}.jpg",
                            "product_id": "brand_story",
                            "topic": "সকালের চা ও পরিবারের সুস্থতা নিয়ে ছোট গল্প",
                            "angle": "বিনোদনমূলক বা সচেতনতামূলক ঘরোয়া পোস্ট",
                            "image_prompt": "Warm lifestyle photo of a Bangladeshi family morning table with tea and healthy snacks, clean top-left corner for logo, 1:1 square, no text.",
                            "caption": "সকালের চায়ের সাথে পরিবারের সবার একটু আড্ডা আর খাঁটি খাবার—দিনটা সুন্দর শুরু করার জন্য এর চেয়ে ভালো কিছু হয় না। আপনার সকালটা কেমন কাটছে আজ?",
                        }
                    )
                else:
                    p = products[idx_p % len(products)]
                    idx_p += 1
                    posts.append(
                        {
                            "date": date_list[d_idx],
                            "slot": f"Post {slot}/{posts_per_day} (Product)",
                            "post_type": "product",
                            "needs_image": True,
                            "filename": f"{p['id']}_{date_list[d_idx][:10].replace('-', '')}_{slot}.jpg",
                            "product_id": p["id"],
                            "topic": p["name_bn"],
                            "angle": f"পরিবারের প্রতিদিনের সুস্থতায় {p['name_bn']}",
                            "image_prompt": f"Photorealistic commercial food photography of {p['name_en']} on a sunlit oak wood table, clean top-left corner for logo, 1:1 square, no text.",
                            "caption": (
                                f"পরিবারের প্রতিদিনের খাবারের জন্য খাঁটি {p['name_bn']} এখন পাচ্ছেন হাসান বাজারে। {p['description']}\n\n"
                                f"ঢাকায় ডেলিভারি চার্জ {DELIVERY_DHAKA} টাকা ও ঢাকার বাইরে {DELIVERY_OUTSIDE} টাকা। "
                                "অর্ডার করতে পেজে ইনবক্স করুন অথবা নিচের কমেন্টের লিংক দেখুন।"
                            ),
                        }
                    )
        return {
            "generated_at": today_dt.isoformat(),
            "online_research": online_findings,
            "market_insight": market_insight,
            "posts": posts,
        }

    # Prefer AI Studio (Gemini) for final human Bengali captions, with automatic Groq fallback
    prompt = f"""
You are the Content Strategist & Bengali Copywriter for Hasaan Bazaar (Bangladesh).
Based on this Market Analysis:
{market_insight}

Online Research Context:
{online_findings}

Create a complete {days}-day content plan with {posts_per_day} posts per day (TOTAL = {total_posts} posts) for dates: {date_list}.

Daily Mix Rule (when posts_per_day == 3):
- For EACH day, plan 2 PRODUCT posts (distinct items from the 16-product catalog) + 1 NON-PRODUCT post (brand story, funny/relatable food humor/entertainment, health/adulteration awareness, or seasonal lifestyle).
- For the non-product post, sometimes set "needs_image": false (text-only) and sometimes "needs_image": true (custom non-product image).

Catalog:
{catalog_text}

Recently Posted (DO NOT repeat):
{recent_topics}

For EVERY post (1 to {total_posts}), return JSON keys:
"date", "slot", "post_type", "needs_image", "filename", "product_id", "topic", "angle", "image_prompt", "caption".
Caption rules: natural human Bangladeshi Bengali with a strong hook (NO emojis, NO hashtags, NO URLs, NO phone numbers, NO physical shop/hours mention; product posts mention COD Dhaka {DELIVERY_DHAKA} BDT / outside {DELIVERY_OUTSIDE} BDT and tell readers to check the comment below or inbox).

Return ONLY valid JSON:
{{"posts": [...]}}
""".strip()

    raw = generate_text(prompt, prefer="gemini", max_tokens=8192)
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        raise ValueError(f"Strategist did not return valid JSON: {raw[:200]}")
    data = json.loads(match.group(0))
    data["generated_at"] = today_dt.isoformat()
    data["online_research"] = online_findings
    data["market_insight"] = market_insight
    return data


def format_brief_txt(brief: dict) -> str:
    """Format the multi-day plan as POST_BRIEF.txt."""
    lines = [
        f"HASAAN BAZAAR — MARKET-ANALYZED POST BRIEF ({brief.get('generated_at', '')[:10]})",
        f"Total Planned Posts: {len(brief.get('posts', []))}",
        f"Market Insight: {brief.get('market_insight', '')}",
        "=" * 65,
        "",
    ]
    for idx, post in enumerate(brief.get("posts", []), 1):
        needs_img = post.get("needs_image", True)
        lines.extend(
            [
                f"POST #{idx} | Date: {post.get('date')} | {post.get('slot', '')} | Type: {post.get('post_type', 'product')}",
                f"Needs Image: {needs_img}",
                f"Target Filename (save to Content_Queue/): {post.get('filename') or 'NONE (Text-only post)'}",
                f"Topic: {post.get('topic')}",
                f"Angle: {post.get('angle')}",
            ]
        )
        if needs_img:
            lines.append("Image Prompt:")
            lines.append(f"  {post.get('image_prompt')}")
        lines.extend(
            [
                "Ready Bengali Caption (DO NOT add emojis or links):",
                post.get("caption", ""),
                "-" * 65,
                "",
            ]
        )
    return "\n".join(lines)
