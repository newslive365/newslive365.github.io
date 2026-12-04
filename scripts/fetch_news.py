#!/usr/bin/env python3
"""
NewsLive365 — automatic news fetcher.

Pulls Hindi headlines from publishers' own public RSS feeds (Amar Ujala for
most categories, Google News RSS as a fallback for tech) — a free, keyless
syndication format every news site already publishes. For each headline it
also grabs the original article's own <meta name="description"> /
og:description tag — the one- or two-sentence summary every publisher
already puts on the page for search engines and social-media link previews.
That gives readers a fuller summary on NewsLive365 itself, without copying
the article body, and it still links back to the original for the full
story (standard, copyright-safe aggregator practice — no API key, no cost).

Note: Google News RSS links are encoded redirect URLs that don't resolve to
a real article page without extra, undocumented steps, so their articles'
meta descriptions can't be fetched reliably — that's why direct publisher
feeds (which link straight to the real article) are used wherever available.

If a GEMINI_API_KEY secret is set (see .github/workflows/update-news.yml),
each headline is also rewritten into a short, original Hindi summary by
Gemini's free-tier API — so the site shows genuinely original text, not a
copy of anyone's wording. When no key is set, or a call fails or is rate
limited, the article's own meta description is used instead (see above),
so the site keeps working either way.

Run manually:   python3 scripts/fetch_news.py
Run on a schedule: see .github/workflows/update-news.yml (every 30 minutes)
"""
import json
import datetime
import html
import os
import re
import socket
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed

# category -> (feed URL, source label to use if the feed doesn't label itself)
# Amar Ujala's own RSS feeds link straight to amarujala.com articles, so the
# meta-description fetch below can actually reach them. Google News RSS is
# kept only for "tech", where it's used as-is (its items already include a
# " - Source Name" suffix in the title, parsed out below).
FEEDS = {
    "home":          ("https://www.amarujala.com/rss/breaking-news.xml", "Amar Ujala"),
    "india":         ("https://www.amarujala.com/rss/india-news.xml", "Amar Ujala"),
    "world":         ("https://www.amarujala.com/rss/world.xml", "Amar Ujala"),
    "sports":        ("https://www.amarujala.com/rss/sports.xml", "Amar Ujala"),
    "entertainment": ("https://www.amarujala.com/rss/entertainment.xml", "Amar Ujala"),
    "business":      ("https://www.amarujala.com/rss/business.xml", "Amar Ujala"),
    "tech":          ("https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=hi&gl=IN&ceid=IN:hi", None),
}

CAT_LABELS = {
    "home": "होम", "india": "देश", "world": "दुनिया", "sports": "खेल",
    "entertainment": "मनोरंजन", "business": "बिजनेस", "tech": "टेक्नोलॉजी",
}

ITEMS_PER_CATEGORY = 10
TIMEOUT = 15
ARTICLE_TIMEOUT = 6          # seconds per article page when fetching its meta description
ARTICLE_FETCH_WORKERS = 12   # how many article pages to fetch in parallel
MAX_SUMMARY_CHARS = 220

# Gemini (free tier) — optional. Set the GEMINI_API_KEY repo secret to enable.
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = "gemini-2.5-flash-lite"
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
GEMINI_TIMEOUT = 20
GEMINI_WORKERS = 4  # kept low to stay comfortably inside the free-tier rate limit
GEMINI_MAX_CHARS = 260
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 NewsLive365-Bot/1.0"
)

_META_DESC_RE = re.compile(
    r'<meta[^>]+(?:name=["\']description["\']|property=["\']og:description["\'])'
    r'[^>]+content=["\']([^"\']+)["\']',
    re.IGNORECASE,
)


def strip_html(text):
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def fetch_meta_description(url):
    """Read just the original article's own meta/og description tag.

    This is the short blurb every publisher already exposes for search
    engines and link-preview cards — not the article body — so copying it
    is the same thing a browser does when it shows a link preview.
    """
    if not url or url == "#":
        return ""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=ARTICLE_TIMEOUT) as resp:
            chunk = resp.read(60_000)  # only the first ~60KB: the <head> is enough
        text = chunk.decode("utf-8", errors="ignore")
        m = _META_DESC_RE.search(text)
        if not m:
            return ""
        return strip_html(html.unescape(m.group(1)))[:MAX_SUMMARY_CHARS]
    except (urllib.error.URLError, socket.timeout, ValueError, UnicodeDecodeError):
        return ""
    except Exception:
        return ""


def generate_ai_summary(title, hint):
    """Ask Gemini to write a short, original Hindi summary of this headline.

    `hint` is whatever short description we already have (the article's own
    meta description, or the RSS description) — given to Gemini as context,
    never asked to be copied verbatim. This keeps the output original rather
    than a reproduction of the publisher's own wording.
    """
    if not GEMINI_API_KEY:
        return ""
    prompt = (
        "आप एक हिंदी समाचार संपादक हैं। नीचे दी गई हेडलाइन (और यदि दी गई हो तो संदर्भ) "
        "के आधार पर, अपने शब्दों में एक छोटा, मौलिक सारांश (1-2 वाक्य, अधिकतम 230 "
        "अक्षर) लिखें। केवल सारांश लिखें, कोई अतिरिक्त टिप्पणी नहीं।\n\n"
        f"हेडलाइन: {title}\n"
    )
    if hint:
        prompt += f"संदर्भ: {hint}\n"
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": 150, "temperature": 0.4},
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{GEMINI_URL}?key={GEMINI_API_KEY}",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=GEMINI_TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        text = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
        )
        return strip_html(text).strip()[:GEMINI_MAX_CHARS]
    except (urllib.error.URLError, socket.timeout, ValueError, KeyError, IndexError):
        return ""
    except Exception:
        return ""


def split_title_source(raw_title):
    """Google News titles look like 'Headline - Source Name'."""
    if " - " in raw_title:
        head, source = raw_title.rsplit(" - ", 1)
        return head.strip(), source.strip()
    return raw_title.strip(), "Google News"


def fetch_feed(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        data = resp.read()
    return ET.fromstring(data)


def parse_items(root, category, default_source):
    out = []
    for item in root.findall(".//item")[:ITEMS_PER_CATEGORY]:
        raw_title = (item.findtext("title") or "").strip()
        if not raw_title:
            continue
        if default_source:
            # A direct publisher feed: the title is already just the headline.
            title, source = raw_title, default_source
        else:
            # Google News format: "Headline - Source Name".
            title, source = split_title_source(raw_title)
        link = (item.findtext("link") or "#").strip()
        pub = (item.findtext("pubDate") or "").strip()
        desc = strip_html(item.findtext("description") or "")
        # Google News' own <description> is usually just the headline repeated,
        # so it's kept only as a last-resort fallback if the article's own
        # meta description (fetched later, in parallel) comes back empty.
        fallback_summary = desc[:MAX_SUMMARY_CHARS] if desc and desc != title else ""
        try:
            dt = datetime.datetime.strptime(pub, "%a, %d %b %Y %H:%M:%S %Z")
            iso = dt.replace(tzinfo=datetime.timezone.utc).isoformat()
        except Exception:
            iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
        out.append({
            "title": title,
            "summary": "",
            "fallback_summary": fallback_summary,
            "source": source,
            "link": link,
            "time": iso,
            "category": CAT_LABELS.get(category, category),
        })
    return out


def fill_in_summaries(categories):
    """Fill in each item's on-site summary, best source first:

    1. A short, original Gemini-written summary (only if GEMINI_API_KEY is set).
    2. The article's own meta/og description, fetched from its real page.
    3. The RSS feed's own description, as a last resort.

    Every step is best-effort: a failure at any stage just falls through to
    the next one, so the headline and source link always work regardless.
    """
    all_items = [it for items in categories.values() for it in items]

    # Step 2 first (it also gives Gemini useful context), in parallel.
    with ThreadPoolExecutor(max_workers=ARTICLE_FETCH_WORKERS) as pool:
        future_to_item = {pool.submit(fetch_meta_description, it["link"]): it for it in all_items}
        for future in as_completed(future_to_item):
            item = future_to_item[future]
            try:
                meta_summary = future.result()
            except Exception:
                meta_summary = ""
            item["meta_summary"] = meta_summary

    # Step 1: ask Gemini for an original summary, using whatever context we have.
    ai_count = 0
    if GEMINI_API_KEY:
        with ThreadPoolExecutor(max_workers=GEMINI_WORKERS) as pool:
            future_to_item = {
                pool.submit(generate_ai_summary, it["title"], it.get("meta_summary") or it.get("fallback_summary", "")): it
                for it in all_items
            }
            for future in as_completed(future_to_item):
                item = future_to_item[future]
                try:
                    ai_summary = future.result()
                except Exception:
                    ai_summary = ""
                if ai_summary:
                    item["ai_summary"] = ai_summary
                    ai_count += 1

    for it in all_items:
        it["summary"] = (
            it.pop("ai_summary", "")
            or it.pop("meta_summary", "")
            or it.pop("fallback_summary", "")
        )
        it.pop("meta_summary", None)
        it.pop("fallback_summary", None)
    return ai_count


def main():
    categories = {}
    errors = []
    for cat, (url, default_source) in FEEDS.items():
        try:
            root = fetch_feed(url)
            categories[cat] = parse_items(root, cat, default_source)
        except Exception as exc:  # keep going even if one feed fails
            errors.append(f"{cat}: {exc}")
            categories[cat] = []

    ai_count = fill_in_summaries(categories)

    out = {
        "updated": datetime.datetime.now(datetime.timezone.utc)
            .astimezone(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
            .isoformat(),
        "note": "लाइव डेटा — ऑटो-अपडेट" if not errors else
                "आंशिक अपडेट (कुछ फ़ीड विफल रहे)",
        "categories": categories,
    }
    if errors:
        out["errors"] = errors

    with open("news-data.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    total = sum(len(v) for v in categories.values())
    print(f"Wrote news-data.json with {total} items across {len(categories)} categories.")
    if GEMINI_API_KEY:
        print(f"Gemini AI summaries: {ai_count}/{total}")
    if errors:
        print("Warnings:", "; ".join(errors))


if __name__ == "__main__":
    main()
