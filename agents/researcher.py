"""Free Online Market Researcher using DuckDuckGo HTML Search (0 BDT, no API key)."""

import html
import re
import time
import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36"
}


def search_duckduckgo(query: str, max_results: int = 4) -> list[dict]:
    """Fetch public web search snippets from DuckDuckGo HTML endpoint."""
    try:
        resp = requests.post(
            "https://html.duckduckgo.com/html/",
            data={"q": query},
            headers=HEADERS,
            timeout=15,
        )
        resp.raise_for_status()
        raw = resp.text
        titles = re.findall(r'class="result__a"[^>]*>(.*?)</a>', raw, re.S)
        snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', raw, re.S)
        results = []
        for t, s in zip(titles[:max_results], snippets[:max_results]):
            clean_t = html.unescape(re.sub(r"<[^>]+>", "", t)).strip()
            clean_s = html.unescape(re.sub(r"<[^>]+>", "", s)).strip()
            if clean_t or clean_s:
                results.append({"title": clean_t, "snippet": clean_s})
        return results
    except Exception as exc:
        print(f"[DDG_SEARCH_WARN] {query!r}: {exc}", flush=True)
        return []


def run_online_research(queries: list[str] | None = None) -> str:
    """Run polite, spaced DuckDuckGo searches for Bangladesh organic food & competitors."""
    if not queries:
        queries = [
            "ghorerbazar.com honey ghee dates offers Bangladesh",
            "Bangladesh organic honey mustard oil winter demand 2026",
        ]
    lines = []
    for idx, q in enumerate(queries):
        if idx > 0:
            time.sleep(1.5)
        hits = search_duckduckgo(q, max_results=3)
        if hits:
            lines.append(f"Query: {q}")
            for h in hits:
                lines.append(f"  - {h['title']}: {h['snippet']}")
    return "\n".join(lines) if lines else "No live web search results retrieved; use seasonal Bangladesh market knowledge."
