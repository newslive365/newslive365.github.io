#!/usr/bin/env python3
"""
NewsLive365 — automatic news fetcher.

Pulls Hindi headlines from Google News RSS (a public, free syndication feed —
no API key, no scraping of any single publisher's website) for each site
category, keeps only the headline, a short snippet, the source name and a
link back to the original article (never the full article text, to respect
publishers' copyright), and writes everything to news-data.json next to
index.html.

Run manually:   python3 scripts/fetch_news.py
Run on a schedule: see .github/workflows/update-news.yml (every 30 minutes)
"""
import json
import datetime
import html
import re
import urllib.request
import xml.etree.ElementTree as ET

# category -> Google News RSS query (Hindi edition, India region)
FEEDS = {
    "home":          "https://news.google.com/rss?hl=hi&gl=IN&ceid=IN:hi",
    "india":         "https://news.google.com/rss/headlines/section/topic/NATION?hl=hi&gl=IN&ceid=IN:hi",
    "world":         "https://news.google.com/rss/headlines/section/topic/WORLD?hl=hi&gl=IN&ceid=IN:hi",
    "sports":        "https://news.google.com/rss/headlines/section/topic/SPORTS?hl=hi&gl=IN&ceid=IN:hi",
    "entertainment": "https://news.google.com/rss/headlines/section/topic/ENTERTAINMENT?hl=hi&gl=IN&ceid=IN:hi",
    "business":      "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=hi&gl=IN&ceid=IN:hi",
    "tech":          "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=hi&gl=IN&ceid=IN:hi",
}

CAT_LABELS = {
    "home": "होम", "india": "देश", "world": "दुनिया", "sports": "खेल",
    "entertainment": "मनोरंजन", "business": "बिजनेस", "tech": "टेक्नोलॉजी",
}

ITEMS_PER_CATEGORY = 10
TIMEOUT = 15
USER_AGENT = "NewsLive365-Bot/1.0 (+https://github.com/; static site RSS aggregator)"


def strip_html(text):
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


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


def parse_items(root, category):
    out = []
    for item in root.findall(".//item")[:ITEMS_PER_CATEGORY]:
        raw_title = (item.findtext("title") or "").strip()
        if not raw_title:
            continue
        title, source = split_title_source(raw_title)
        link = (item.findtext("link") or "#").strip()
        pub = (item.findtext("pubDate") or "").strip()
        desc = strip_html(item.findtext("description") or "")
        # description from Google News is usually just the linked headline again;
        # keep it short and only as a fallback snippet.
        summary = desc[:160] if desc and desc != title else ""
        try:
            dt = datetime.datetime.strptime(pub, "%a, %d %b %Y %H:%M:%S %Z")
            iso = dt.replace(tzinfo=datetime.timezone.utc).isoformat()
        except Exception:
            iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
        out.append({
            "title": title,
            "summary": summary,
            "source": source,
            "link": link,
            "time": iso,
            "category": CAT_LABELS.get(category, category),
        })
    return out


def main():
    categories = {}
    errors = []
    for cat, url in FEEDS.items():
        try:
            root = fetch_feed(url)
            categories[cat] = parse_items(root, cat)
        except Exception as exc:  # keep going even if one feed fails
            errors.append(f"{cat}: {exc}")
            categories[cat] = []

    out = {
        "updated": datetime.datetime.now(datetime.timezone.utc)
            .astimezone(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
            .isoformat(),
        "note": "लाइव डेटा — Google News RSS से ऑटो-अपडेट" if not errors else
                "आंशिक अपडेट (कुछ फ़ीड विफल रहे)",
        "categories": categories,
    }
    if errors:
        out["errors"] = errors

    with open("news-data.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    total = sum(len(v) for v in categories.values())
    print(f"Wrote news-data.json with {total} items across {len(categories)} categories.")
    if errors:
        print("Warnings:", "; ".join(errors))


if __name__ == "__main__":
    main()
