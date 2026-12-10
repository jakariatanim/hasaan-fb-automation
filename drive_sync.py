"""Step 5: Google Drive Bridge, Cloudflare Auto Image Gen & Telegram Alert Sync."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess

from agents.ai_client import generate_post_caption, generate_product_image
from agents.auto_poster import apply_transparent_logo
from agents.config import (
    BASE_DIR,
    CONTENT_QUEUE_DIR,
    OUTPUT_DIR,
    PUBLISHED_DIR,
    UNIVERSAL_COMMENT,
    load_env,
)
from agents.meta_client import add_comment, post_photo_to_page, post_text_to_page
from agents.storage import record_post
from agents.strategist import format_brief_txt, generate_multi_day_brief
from agents.telegram_notifier import notify_telegram

load_env()
BRIEFS_DIR = BASE_DIR / "Briefs"
BRIEF_JSON_PATH = BRIEFS_DIR / "POST_BRIEF.json"
BRIEF_TXT_PATH = BRIEFS_DIR / "POST_BRIEF.txt"


def _gdrive_available() -> bool:
    return shutil.which("gdrive") is not None


def _gdrive_upload_or_update(local_path: Path, parent_id: str) -> str:
    """Upload file to Drive folder (or update if same name exists)."""
    ls = subprocess.run(["gdrive", "readonly", "ls", parent_id], capture_output=True, text=True)
    for line in ls.stdout.splitlines()[2:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == local_path.name:
            up = subprocess.run(["gdrive", "mutate", "update", parts[0], str(local_path)], capture_output=True, text=True)
            return up.stdout.strip() or f"updated:{parts[0]}"
    up = subprocess.run(["gdrive", "mutate", "upload", str(local_path), "--parent", parent_id], capture_output=True, text=True)
    return up.stdout.strip()


def push_brief_locally_and_drive(days: int = 3, posts_per_day: int = 3) -> dict:
    """Generate a multi-day market-analyzed brief, sync to Drive, and notify Telegram."""
    BRIEFS_DIR.mkdir(parents=True, exist_ok=True)
    brief = generate_multi_day_brief(days=days, posts_per_day=posts_per_day)
    BRIEF_JSON_PATH.write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")
    BRIEF_TXT_PATH.write_text(format_brief_txt(brief), encoding="utf-8")

    briefs_folder_id = os.getenv("GDRIVE_BRIEFS_ID", "").strip()
    drive_status = "local_only"
    if _gdrive_available() and briefs_folder_id:
        r1 = _gdrive_upload_or_update(BRIEF_TXT_PATH, briefs_folder_id)
        r2 = _gdrive_upload_or_update(BRIEF_JSON_PATH, briefs_folder_id)
        drive_status = f"synced_to_drive ({r1}; {r2})"

    notify_telegram(
        "MARKET BRIEF",
        f"{len(brief.get('posts', []))}টি পোস্টের ব্রিফ তৈরি হয়েছে",
        f"{brief.get('market_insight', '')}\nDrive: {drive_status}",
    )
    return {
        "brief_txt": str(BRIEF_TXT_PATH),
        "brief_json": str(BRIEF_JSON_PATH),
        "posts_planned": len(brief.get("posts", [])),
        "market_insight": brief.get("market_insight", ""),
        "drive_status": drive_status,
    }


def generate_images_from_brief(max_images: int = 3) -> dict:
    """Generate images via Cloudflare AI for queued brief items and save to Content_Queue/ + Drive."""
    if not BRIEF_JSON_PATH.exists():
        return {"status": "no_brief", "message": "Run --push-brief first."}

    CONTENT_QUEUE_DIR.mkdir(parents=True, exist_ok=True)
    PUBLISHED_DIR.mkdir(parents=True, exist_ok=True)
    queue_id = os.getenv("GDRIVE_QUEUE_ID", "").strip()
    brief = json.loads(BRIEF_JSON_PATH.read_text(encoding="utf-8"))

    created = []
    for post in brief.get("posts", []):
        if len(created) >= max_images:
            break
        if not post.get("needs_image", True):
            continue
        fname = post.get("filename") or f"{post.get('product_id', 'post')}.jpg"
        local_q = CONTENT_QUEUE_DIR / fname
        if local_q.exists() or (PUBLISHED_DIR / fname).exists():
            continue
        generate_product_image(post.get("image_prompt", post.get("topic", "organic honey")), local_q)
        if _gdrive_available() and queue_id:
            _gdrive_upload_or_update(local_q, queue_id)
        created.append(fname)

    if created:
        notify_telegram(
            "IMAGE GENERATED",
            f"{len(created)}টি ছবি তৈরি হয়ে Content_Queue/-এ রাখা হয়েছে",
            "\n".join(f"- {f}" for f in created),
        )
    return {"status": "ok", "generated_count": len(created), "files": created}


def _find_caption_for_image(image_path: Path) -> tuple[str, str]:
    """Match queued image filename against POST_BRIEF.json to get its planned caption."""
    if BRIEF_JSON_PATH.exists():
        data = json.loads(BRIEF_JSON_PATH.read_text(encoding="utf-8"))
        for post in data.get("posts", []):
            if post.get("filename") == image_path.name or post.get("product_id", "") in image_path.name:
                return post.get("topic", image_path.stem), post.get("caption", "")
    return image_path.stem.replace("_", " "), ""


def publish_next_from_queue(dry_run: bool = False) -> dict:
    """Pick next image from local or Drive Content_Queue/, overlay logo, publish, and move to Published/."""
    CONTENT_QUEUE_DIR.mkdir(parents=True, exist_ok=True)
    PUBLISHED_DIR.mkdir(parents=True, exist_ok=True)

    exts = {".jpg", ".jpeg", ".png", ".webp"}
    drive_file_id = None
    queue_id = os.getenv("GDRIVE_QUEUE_ID", "").strip()
    published_id = os.getenv("GDRIVE_PUBLISHED_ID", "").strip()

    files = sorted(
        (p for p in CONTENT_QUEUE_DIR.iterdir() if p.is_file() and p.suffix.lower() in exts),
        key=lambda p: p.stat().st_mtime,
    )
    if not files and _gdrive_available() and queue_id:
        ls = subprocess.run(["gdrive", "readonly", "ls", queue_id], capture_output=True, text=True)
        for line in ls.stdout.splitlines()[2:]:
            parts = line.split()
            if len(parts) >= 2 and Path(parts[1]).suffix.lower() in exts:
                drive_file_id = parts[0]
                local_dl = CONTENT_QUEUE_DIR / parts[1]
                subprocess.run(["gdrive", "readonly", "download", drive_file_id, "--out", str(local_dl)], check=True)
                files = [local_dl]
                break

    if not files:
        return {"status": "empty_queue", "message": "No images waiting in local or Drive Content_Queue/."}

    img = files[0]
    topic, caption = _find_caption_for_image(img)
    if not caption:
        caption = generate_post_caption(topic)

    branded = apply_transparent_logo(img, OUTPUT_DIR / f"sync_{img.name}.jpg")
    if dry_run:
        return {"status": "dry_run", "image": str(branded), "topic": topic, "caption": caption}

    res = post_photo_to_page(branded, caption)
    post_id = res.get("post_id") or res.get("id")
    if post_id:
        add_comment(post_id, UNIVERSAL_COMMENT)
    record_post(topic=topic, angle="drive_sync_brief", post_id=post_id)
    shutil.move(str(img), str(PUBLISHED_DIR / img.name))
    if drive_file_id and published_id:
        subprocess.run(["gdrive", "mutate", "mv", drive_file_id, published_id], check=False)

    notify_telegram(
        "AUTO POST",
        f"নতুন পোস্ট লাইভ হয়েছে: {topic}",
        f"Post ID: {post_id}\nImage: {img.name}",
    )
    return {"status": "published", "post_id": post_id, "topic": topic, "moved_to": str(PUBLISHED_DIR / img.name)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Hasaan Bazaar Brief, Image Gen & Drive Sync")
    parser.add_argument("--push-brief", action="store_true", help="Generate multi-day market brief")
    parser.add_argument("--generate-images", action="store_true", help="Generate images for brief via Cloudflare AI")
    parser.add_argument("--max-images", type=int, default=3, help="Max images to generate per run")
    parser.add_argument("--days", type=int, default=3, help="Number of days to plan")
    parser.add_argument("--posts-per-day", type=int, default=3, help="Posts per day")
    parser.add_argument("--sync-post", action="store_true", help="Publish next queued image")
    parser.add_argument("--dry-run", action="store_true", help="Preview without posting to Facebook")
    args = parser.parse_args()

    if args.push_brief:
        print(json.dumps(push_brief_locally_and_drive(days=args.days, posts_per_day=args.posts_per_day), ensure_ascii=False, indent=2))
    elif args.generate_images:
        print(json.dumps(generate_images_from_brief(max_images=args.max_images), ensure_ascii=False, indent=2))
    elif args.sync_post:
        print(json.dumps(publish_next_from_queue(dry_run=args.dry_run), ensure_ascii=False, indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
