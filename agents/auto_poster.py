"""Agent 1: Content & Auto-Post Agent (Image Gen + Transparent Logo + Auto Post & Comment)."""

import argparse
from datetime import datetime
from pathlib import Path
import shutil
from PIL import Image

from agents.ai_client import generate_post_caption, generate_product_image
from agents.config import CONTENT_QUEUE_DIR, LOGO_PATH, OUTPUT_DIR, PUBLISHED_DIR, UNIVERSAL_COMMENT
from agents.meta_client import add_comment, post_photo_to_page
from agents.storage import record_post
from agents.strategist import plan_next_post

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def pick_next_queued_image() -> Path | None:
    """Return the oldest image waiting in Content_Queue/ if any."""
    CONTENT_QUEUE_DIR.mkdir(parents=True, exist_ok=True)
    PUBLISHED_DIR.mkdir(parents=True, exist_ok=True)
    files = sorted(
        (p for p in CONTENT_QUEUE_DIR.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS),
        key=lambda p: p.stat().st_mtime,
    )
    return files[0] if files else None


def apply_transparent_logo(image_path: Path, output_path: Path) -> Path:
    """Overlay the transparent Hasaan Bazaar logo cleanly without any background box."""
    logo = Image.open(LOGO_PATH).convert("RGBA")
    bbox = logo.getbbox()
    if bbox:
        logo = logo.crop(bbox)

    im = Image.open(image_path).convert("RGBA")
    target_w = max(160, int(im.width * 0.205))
    target_h = int(logo.height * (target_w / logo.width))
    logo_orig = logo.resize((target_w, target_h), Image.Resampling.LANCZOS)

    # Check top-left brightness to choose navy or white text automatically
    margin = max(24, int(im.width * 0.03))
    crop = im.crop((margin, margin, margin + target_w, margin + target_h)).convert("L")
    pixels = list(crop.get_flattened_data() if hasattr(crop, "get_flattened_data") else crop.getdata())
    avg_lum = sum(pixels) / max(1, len(pixels))

    if avg_lum <= 140:
        logo_to_use = logo_orig.copy()
        src_pixels = logo_to_use.get_flattened_data() if hasattr(logo_to_use, "get_flattened_data") else logo_to_use.getdata()
        white_pixels = [
            (255, 255, 255, a) if (a > 10 and r < 95 and b > r) else (r, g, b, a)
            for r, g, b, a in src_pixels
        ]
        logo_to_use.putdata(white_pixels)
    else:
        logo_to_use = logo_orig

    im.paste(logo_to_use, (margin, margin), logo_to_use)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(output_path, quality=95)
    return output_path


def run_auto_post(
    topic: str | None = None,
    source_image: Path | None = None,
    dry_run: bool = False,
    auto_plan: bool = False,
) -> dict:
    """Run the full content-to-post pipeline, optionally planning topic via market analysis."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    raw_path = OUTPUT_DIR / f"raw_{stamp}.jpg"
    branded_path = OUTPUT_DIR / f"post_{stamp}.jpg"

    plan = None
    if auto_plan or not topic:
        plan = plan_next_post()
        topic = plan["topic"]
        caption = plan["caption"]
        image_subject = plan.get("image_prompt", topic)
        angle = plan.get("angle", "")
    else:
        caption = generate_post_caption(topic)
        image_subject = topic
        angle = "manual_topic"

    queued_image = None
    if source_image:
        image_to_brand = source_image
    else:
        queued_image = pick_next_queued_image()
        if queued_image:
            image_to_brand = queued_image
            if auto_plan or not topic:
                # Use filename (e.g. honey_nuts.jpg -> honey nuts) as product hint if no topic given
                topic = queued_image.stem.replace("_", " ").replace("-", " ")
                caption = generate_post_caption(topic)
                angle = "queued_image_hybrid"
        else:
            image_to_brand = generate_product_image(image_subject, raw_path)

    final_image = apply_transparent_logo(image_to_brand, branded_path)

    if dry_run:
        return {
            "status": "dry_run",
            "source": f"queue:{queued_image.name}" if queued_image else "generated_or_manual",
            "topic": topic,
            "angle": angle,
            "market_insight": plan.get("market_insight", "") if plan else "",
            "image": str(final_image),
            "caption": caption,
            "first_comment": UNIVERSAL_COMMENT,
        }

    post_res = post_photo_to_page(final_image, caption)
    post_id = post_res.get("post_id") or post_res.get("id")
    comment_res = add_comment(post_id, UNIVERSAL_COMMENT) if post_id else {}
    record_post(topic=topic, angle=angle, post_id=post_id)

    if queued_image and queued_image.exists():
        shutil.move(str(queued_image), str(PUBLISHED_DIR / queued_image.name))

    return {
        "status": "published",
        "topic": topic,
        "post_id": post_id,
        "comment_id": comment_res.get("id"),
        "image": str(final_image),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Hasaan Bazaar Autonomous Content & Auto-Post Agent")
    parser.add_argument("--topic", default=None, help="Optional manual topic; omit or use --auto for market analysis")
    parser.add_argument("--auto", action="store_true", help="Let the agent analyze market & page to pick topic")
    parser.add_argument("--image", type=Path, default=None, help="Optional existing image path")
    parser.add_argument("--dry-run", action="store_true", help="Generate locally without posting to Facebook")
    args = parser.parse_args()

    result = run_auto_post(
        topic=args.topic,
        source_image=args.image,
        dry_run=args.dry_run,
        auto_plan=args.auto or (args.topic is None),
    )
    for k, v in result.items():
        if v:
            print(f"{k}: {v}")


if __name__ == "__main__":
    main()
