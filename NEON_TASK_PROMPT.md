# Neon / Gemini Pro Daily Scheduled Task Prompt (Every Day at 4:00 AM)

আপনার **Gemini Pro** (`gemini.google.com`)-তে একটি **Daily Scheduled Task** তৈরি করে সময় দিন **ভোর ৪:০০ টা (4:00 AM)** এবং নিচের প্রম্পটটি কপি-পেস্ট করে বসিয়ে দিন:

---

## Copy-Paste Prompt for Gemini Pro (Daily 4:00 AM)

> Check my Google Drive folder `Hasaan_Bazaar/Briefs/` and read `POST_BRIEF.txt`.
>
> Look at **today's date** and find all `POST #` entries scheduled for **today** (usually 3 posts: 2 product posts + 1 brand/engagement/lifestyle post).
>
> For each post scheduled for **today**:
> 1. Check `Needs Image`:
>    - If `Needs Image: False`, skip image generation (it is a text-only post).
>    - If `Needs Image: True`, read its `Image Prompt for Gemini Pro / Neon` and `Target Filename`.
> 2. Generate a photorealistic 1:1 square image matching that exact prompt.
> 3. STRICT RULES for every generated image:
>    - Leave the top-left corner clean, uncluttered, and naturally lit (our script overlays our transparent Hasaan Bazaar logo there).
>    - Do NOT add any text, price tags, watermarks, or logos on the image.
> 4. Save each generated image into my Google Drive folder `Hasaan_Bazaar/Content_Queue/` (draft queue) using the exact `Target Filename` from `POST_BRIEF.txt`.
>
> At the end, confirm today's date and list which image filenames were saved into `Content_Queue/`.
