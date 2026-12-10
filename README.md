# Hasaan Bazaar — Custom Automation & AI Agents

এই প্রজেক্টে **Hasaan Bazaar** ফেসবুক পেজের (`https://www.facebook.com/hasaanbazaar`) জন্য ৪টি কাস্টম Python এজেন্ট রয়েছে:

1. **Content & Auto-Post Agent (`agents/auto_poster.py`):** AI দিয়ে প্রোডাক্টের ছবি তৈরি করে, ট্রান্সপারেন্ট লোগো বসায়, হিউম্যান-স্টাইল বাংলা ক্যাপশন লিখে ফেসবুকে পোস্ট করে এবং প্রথম কমেন্টে ওয়েবসাইট ও WhatsApp নম্বর যোগ করে।
2. **Messenger AI Sales Agent (`agents/sales_agent.py`):** ডেলিভারি চার্জ, অর্ডার নিয়ম এবং পণ্যের প্রশ্নের উত্তর বাংলায় দেয়।
3. **Comment-to-DM & Moderation Agent (`agents/comment_agent.py`):** পোস্টের নিচে স্প্যাম/লিংক কমেন্ট হাইড করে এবং `"দাম"` বা `"price"` কমেন্ট করলে অটো রিপ্লাই + ইনবক্সে ডিটেইলস পাঠায়।
4. **Follow-up & Retention Agent (`agents/followup_agent.py`):** অসমাপ্ত ইনকোয়ারিতে ফলো-আপ, ডেলিভারির পর রিভিউ এবং ২৮ দিন পর রি-অর্ডার রিমাইন্ডার পাঠায়।

## সেটআপ (Setup)

1. `.env.example` কপি করে `.env` ফাইল তৈরি করুন:
   ```bash
   cp .env.example .env
   ```
2. `.env` ফাইলে আপনার আসল `FB_PAGE_ACCESS_TOKEN`, `FB_APP_SECRET`, এবং `GEMINI_API_KEY` বসান।
3. প্রয়োজনীয় লাইব্রেরি ইনস্টল করুন:
   ```bash
   pip install -r requirements.txt
   ```

## চালানোর নিয়ম (Usage)

* **Auto-Post Agent (ড্রাই-রান টেস্ট):**
  ```bash
  python3 -m agents.auto_poster --topic "সুন্দরবনের খাঁটি মধু" --image "food-1-honey-nuts.jpg" --dry-run
  ```
* **Auto-Post Agent (সরাসরি ফেসবুকে পোস্ট):**
  ```bash
  python3 -m agents.auto_poster --topic "সুন্দরবনের খাঁটি মধু"
  ```
* **Webhook Server (Messenger + Comment এজেন্টের জন্য):**
  ```bash
  python3 server.py
  ```
* **Follow-up Agent (Cron দিয়ে প্রতি ঘণ্টায় চালাতে):**
  ```bash
  python3 -m agents.followup_agent
  ```
