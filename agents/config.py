"""Shared configuration, environment loader, and Hasaan Bazaar catalog."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets"
OUTPUT_DIR = BASE_DIR / "output"
DATA_DIR = BASE_DIR / "data"
CONTENT_QUEUE_DIR = BASE_DIR / "Content_Queue"
PUBLISHED_DIR = BASE_DIR / "Published"
LOGO_PATH = ASSETS_DIR / "logo-transparent.png"


def load_env(env_path: Path | None = None) -> None:
    """Load key=value pairs from .env into os.environ without external deps."""
    path = env_path or (BASE_DIR / ".env")
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


load_env()

def _clean_env(name: str, default: str = "") -> str:
    val = os.getenv(name, default).strip()
    if val.startswith("your_") and val.endswith("_here"):
        return ""
    return val


FB_PAGE_ID = _clean_env("FB_PAGE_ID", "1552603561259331")
FB_PAGE_ACCESS_TOKEN = _clean_env("FB_PAGE_ACCESS_TOKEN", "")
FB_APP_SECRET = _clean_env("FB_APP_SECRET", "")
FB_VERIFY_TOKEN = _clean_env("FB_VERIFY_TOKEN", "hasaan_bazaar_verify_2026")
GRAPH_API_VERSION = "v21.0"

GEMINI_API_KEY = _clean_env("GEMINI_API_KEY", "")
GEMINI_TEXT_MODEL = _clean_env("GEMINI_TEXT_MODEL", "gemini-3-flash-preview")
GEMINI_IMAGE_MODEL = _clean_env("GEMINI_IMAGE_MODEL", "imagen-3.0-generate-002")
GROQ_API_KEY = _clean_env("GROQ_API_KEY", "")
GROQ_MODEL = _clean_env("GROQ_MODEL", "openai/gpt-oss-120b")
CLOUDFLARE_ACCOUNT_ID = _clean_env("CLOUDFLARE_ACCOUNT_ID", "")
CLOUDFLARE_API_TOKEN = _clean_env("CLOUDFLARE_API_TOKEN", "")
TELEGRAM_BOT_TOKEN = _clean_env("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_ADMIN_CHAT_ID = _clean_env("TELEGRAM_ADMIN_CHAT_ID", "")

STORE_NAME = os.getenv("STORE_NAME", "Hasaan Bazaar")
STORE_URL = os.getenv("STORE_URL", "https://hasaanbazaar.netlify.app/")
STORE_WHATSAPP = os.getenv("STORE_WHATSAPP", "01640-026177")
DELIVERY_DHAKA = os.getenv("DELIVERY_DHAKA", "80")
DELIVERY_OUTSIDE = os.getenv("DELIVERY_OUTSIDE", "150")

UNIVERSAL_COMMENT = (
    f"আমাদের সব পণ্যের দাম ও বিস্তারিত দেখে সরাসরি অর্ডার করতে ভিজিট করুন:\n"
    f"{STORE_URL}\n\n"
    f"এছাড়া অর্ডার করতে বা কোনো কিছু জানতে চাইলে পেজে ইনবক্স করুন অথবা "
    f"হোয়াটসঅ্যাপে মেসেজ দিন: {STORE_WHATSAPP} (সারাদেশে ক্যাশ অন ডেলিভারি সুবিধা রয়েছে)।"
)

CATALOG_CONTEXT = """
Store: Hasaan Bazaar (Online-only shop, open 24/7, no physical showroom).
Website: https://hasaanbazaar.netlify.app/
WhatsApp: 01640-026177
Delivery: Cash on Delivery all over Bangladesh. Inside Dhaka 80 BDT, Outside Dhaka 150 BDT. Easy return policy.
Products (Pure & Organic Daily Essentials):
1. Honey: Sundarban Honey, Black Seed Honey (কালোজিরার মধু), Litchi Flower Honey, Kashmiri Sidr Honey, Honey Nuts (হানি নাটস).
2. Oil & Ghee: Pure Danadar Gawa Ghee (গাওয়া ঘি), Cold-pressed Deshi Mustard Oil (ঘানি ভাঙা সরিষার তেল), Black Seed Oil, Coconut Oil.
3. Dates, Nuts & Seeds: Ajwa, Medjool, Sukkari, Mabroom dates; Chia seeds, Almonds, Cashews, Pistachios, Walnuts.
4. Spices & Homemade Pickles: Pure Turmeric, Chili, Cumin, Coriander, Mixed Spices, Homemade Mango/Olive Achar.
5. Others: Tea, Coffee, Rice/Lentils, Moringa/Functional Foods.
""".strip()

SPAM_KEYWORDS = (
    "http://",
    "https://",
    "bit.ly",
    "t.me/",
    "whatsapp.com/",
    "বাজে",
    "ফেক",
    "চোর",
    "বাটপার",
)
