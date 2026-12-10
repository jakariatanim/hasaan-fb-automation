"""Step 1 Helper: Exchange a 1-hour Meta Token into a Never-Expiring Page Access Token."""

import os
from pathlib import Path
import requests

from agents.config import BASE_DIR, FB_PAGE_ID, GRAPH_API_VERSION, load_env


def _update_env_value(env_path: Path, key: str, value: str) -> None:
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    updated = False
    new_lines = []
    for line in lines:
        if line.strip().startswith(f"{key}="):
            new_lines.append(f"{key}={value}")
            updated = True
        else:
            new_lines.append(line)
    if not updated:
        new_lines.append(f"{key}={value}")
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def exchange_to_never_expiring_token() -> None:
    load_env()
    app_id = os.getenv("FB_APP_ID", "").strip()
    app_secret = os.getenv("FB_APP_SECRET", "").strip()
    short_token = os.getenv("FB_SHORT_LIVED_TOKEN", "").strip()

    if not app_id or not app_secret or not short_token:
        print("Missing FB_APP_ID, FB_APP_SECRET, or FB_SHORT_LIVED_TOKEN in .env")
        return

    base = f"https://graph.facebook.com/{GRAPH_API_VERSION}"

    # 1. Exchange 1-hour User Token -> 60-day Long-Lived User Token
    r1 = requests.get(
        f"{base}/oauth/access_token",
        params={
            "grant_type": "fb_exchange_token",
            "client_id": app_id,
            "client_secret": app_secret,
            "fb_exchange_token": short_token,
        },
        timeout=30,
    )
    r1.raise_for_status()
    long_user_token = r1.json()["access_token"]

    # 2. Fetch Never-Expiring Page Access Token using Long-Lived User Token
    r2 = requests.get(
        f"{base}/me/accounts",
        params={"access_token": long_user_token},
        timeout=30,
    )
    r2.raise_for_status()
    pages = r2.json().get("data", [])

    target_page = next((p for p in pages if p.get("id") == FB_PAGE_ID), None)
    if not target_page and pages:
        target_page = pages[0]

    if not target_page:
        print("No Facebook Pages found for this token.")
        return

    page_id = target_page["id"]
    page_name = target_page.get("name", "Unknown")
    never_token = target_page["access_token"]

    env_path = BASE_DIR / ".env"
    _update_env_value(env_path, "FB_PAGE_ID", page_id)
    _update_env_value(env_path, "FB_PAGE_ACCESS_TOKEN", never_token)
    print(f"Success! Saved Never-Expiring Page Access Token for '{page_name}' (ID: {page_id}) to .env")


if __name__ == "__main__":
    exchange_to_never_expiring_token()
