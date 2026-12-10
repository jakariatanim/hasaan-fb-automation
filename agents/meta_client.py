"""Meta Graph API client for Facebook Page posts, comments, and Messenger."""

from pathlib import Path
import requests

from agents.config import (
    FB_PAGE_ACCESS_TOKEN,
    FB_PAGE_ID,
    GRAPH_API_VERSION,
)

BASE_GRAPH_URL = f"https://graph.facebook.com/{GRAPH_API_VERSION}"


def _require_token() -> str:
    if not FB_PAGE_ACCESS_TOKEN:
        raise RuntimeError("FB_PAGE_ACCESS_TOKEN is not set in .env")
    return FB_PAGE_ACCESS_TOKEN


def get_recent_page_posts(limit: int = 10) -> list[dict]:
    """Fetch recent posts and engagement counts from the Facebook Page."""
    token = _require_token()
    url = f"{BASE_GRAPH_URL}/{FB_PAGE_ID}/posts"
    resp = requests.get(
        url,
        params={
            "fields": "id,message,created_time,comments.summary(true),reactions.summary(true)",
            "limit": limit,
            "access_token": token,
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json().get("data", [])


def post_photo_to_page(image_path: Path, caption: str) -> dict:
    """Upload and publish a photo post to the Facebook Page."""
    token = _require_token()
    url = f"{BASE_GRAPH_URL}/{FB_PAGE_ID}/photos"
    with image_path.open("rb") as img_file:
        resp = requests.post(
            url,
            data={"caption": caption, "published": "true", "access_token": token},
            files={"source": img_file},
            timeout=60,
        )
    resp.raise_for_status()
    return resp.json()


def post_text_to_page(message: str) -> dict:
    """Publish a text-only post (no image) to the Facebook Page."""
    token = _require_token()
    url = f"{BASE_GRAPH_URL}/{FB_PAGE_ID}/feed"
    resp = requests.post(
        url,
        data={"message": message, "access_token": token},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def add_comment(object_id: str, message: str) -> dict:
    """Add a comment to a post or reply to an existing comment."""
    token = _require_token()
    url = f"{BASE_GRAPH_URL}/{object_id}/comments"
    resp = requests.post(
        url,
        data={"message": message, "access_token": token},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def hide_comment(comment_id: str, is_hidden: bool = True) -> dict:
    """Hide or unhide a comment on the Page."""
    token = _require_token()
    url = f"{BASE_GRAPH_URL}/{comment_id}"
    resp = requests.post(
        url,
        data={"is_hidden": str(is_hidden).lower(), "access_token": token},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def send_messenger_message(recipient_psid: str, text: str) -> dict:
    """Send a text message to a user via Messenger Send API."""
    token = _require_token()
    url = f"{BASE_GRAPH_URL}/{FB_PAGE_ID}/messages"
    payload = {
        "recipient": {"id": recipient_psid},
        "messaging_type": "RESPONSE",
        "message": {"text": text},
    }
    resp = requests.post(
        url,
        params={"access_token": token},
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def send_private_reply_to_comment(comment_id: str, text: str) -> dict:
    """Send a private Messenger DM triggered by a Page post comment."""
    token = _require_token()
    url = f"{BASE_GRAPH_URL}/{FB_PAGE_ID}/messages"
    payload = {
        "recipient": {"comment_id": comment_id},
        "message": {"text": text},
    }
    resp = requests.post(
        url,
        params={"access_token": token},
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()
