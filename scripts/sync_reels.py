# -*- coding: utf-8 -*-
"""Sync Flow's Table Flow to Grow reels (FT01..FT13) + FB captions into flowstable.net.

Generates:
  1. Optimized 540px posters in assets/photos/reels/ftXX.jpg
  2. Updated _data/reels.json (FT series prepended ahead of legacy social archive)
  3. Dedicated SEO/AEO/GEO static watch pages in reels/<slug>.html (VideoObject + BreadcrumbList + full FB caption)
  4. Pre-rendered reels.html with static cards + ItemList VideoObject JSON-LD
  5. Updated sitemap.xml (via generate_sitemap.py) and llms.txt index section

Run: python scripts/sync_reels.py
"""
from __future__ import annotations

import csv
import html
import json
import re
import shutil
import subprocess
import urllib.parse
from datetime import datetime
from pathlib import Path

SITE = "https://flowstable.net"
REPO = Path(__file__).resolve().parents[1]
STUDIO_DIR = Path(r"C:\Users\Re dmi\.gemini\antigravity\scratch\fengshui-reels-captions")
LIBRARY_JSON = STUDIO_DIR / "flow" / "library.json"
EPISODES_CSV = Path(r"C:\Users\Re dmi\.gemini\antigravity\scratch\flowstable-reels\Flow-Reels-Rules\episodes.csv")
POSTS_JSON = REPO / "assets" / "data" / "posts.json"
REELS_JSON = REPO / "_data" / "reels.json"
POSTERS_OUT = REPO / "assets" / "photos" / "reels"
WATCH_DIR = REPO / "reels"

SLUGS = {
    "FT01": "brand-and-brain",
    "FT02": "vibe-coding-30-days",
    "FT03": "dress-and-identity",
    "FT04": "customer-chat-before-automation",
    "FT05": "conviction-and-hesitation",
    "FT06": "solopreneur-community",
    "FT07": "amor-fati",
    "FT08": "best-seller-award-service",
    "FT09": "yoguruto-kitchen-to-franchise",
    "FT10": "panpuri-sammakorn-hotel-lease",
    "FT11": "sports-creator-retention-edit",
    "FT12": "marriage-and-letting-go",
    "FT13": "watchman-film-review-rest",
}


def slug_for(ep_id: str, topic: str) -> str:
    if ep_id in SLUGS:
        return SLUGS[ep_id]
    s = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")
    return s or "reel"


def parse_csv_dates() -> dict[str, dict]:
    out = {}
    if not EPISODES_CSV.is_file():
        return out
    with EPISODES_CSV.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            ep = row.get("episode", "").strip()
            if not ep:
                continue
            iso_date = "2026-12-23"
            raw = row.get("date", "").strip()
            if raw:
                try:
                    iso_date = datetime.strptime(raw, "%d %b %Y").strftime("%Y-%m-%d")
                except ValueError:
                    pass
            out[ep] = {
                "topic_en": row.get("topic", "").strip(),
                "post_id": row.get("post_id", "").strip(),
                "date": iso_date,
            }
    return out


def optimize_poster(src: Path, dst: Path) -> None:
    POSTERS_OUT.mkdir(parents=True, exist_ok=True)
    if dst.is_file() and dst.stat().st_mtime >= src.stat().st_mtime and dst.stat().st_size < 120_000:
        return
    try:
        r = subprocess.run(
            ["ffmpeg", "-y", "-i", str(src), "-vf", "scale=540:-2", "-q:v", "4", str(dst)],
            capture_output=True,
            timeout=30,
        )
        if r.returncode == 0 and dst.is_file() and dst.stat().st_size > 0:
            return
    except Exception:
        pass
    shutil.copy2(src, dst)


def split_caption_body_tags(caption: str) -> tuple[list[str], list[str]]:
    """Split FB caption into body paragraphs and trailing hashtag tokens."""
    blocks = [b.strip() for b in re.split(r"\n\s*\n", caption.strip()) if b.strip()]
    tags: list[str] = []
    body: list[str] = []
    for b in blocks:
        tokens = b.split()
        if tokens and all(t.startswith("#") for t in tokens):
            tags.extend(tokens)
        else:
            body.append(b)
    return body, tags


def clean_desc(text: str, max_len: int = 160) -> str:
    flat = re.sub(r"\s+", " ", re.sub(r"#\S+", "", text)).strip()
    return flat if len(flat) <= max_len else flat[: max_len - 1].rstrip() + "…"


def fmt_dur(sec: int) -> str:
    sec = max(0, int(round(sec)))
    return f"{sec // 60}:{sec % 60:02d}"


def jsonld_script(obj: dict) -> str:
    raw = json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{raw}</script>'


def render_watch_page(item: dict, prev_item: dict | None, next_item: dict | None) -> str:
    title = item["title"]
    tag = item["tag"]
    caption = item["caption"]
    body_paras, tags = split_caption_body_tags(caption)
    desc = clean_desc(caption, 160)
    canonical = f"{SITE}{item['url']}"
    thumb_abs = f"{SITE}/{item['thumbnail_url'].lstrip('/')}"
    upload_date = item["timestamp"][:10]
    dur_iso = f"PT{int(item['duration'])}S"
    dur_label = fmt_dur(item["duration"])

    video_ld = {
        "@context": "https://schema.org",
        "@type": "VideoObject",
        "name": title,
        "description": caption,
        "thumbnailUrl": [thumb_abs],
        "uploadDate": f"{upload_date}T00:00:00+07:00",
        "duration": dur_iso,
        "contentUrl": item["video_url"],
        "embedUrl": canonical,
        "inLanguage": "th",
        "author": {"@type": "Person", "name": "Mac Nattapong Vivattanaprasert"},
        "publisher": {
            "@type": "Organization",
            "name": "Flow's Table",
            "url": SITE,
            "logo": {"@type": "ImageObject", "url": f"{SITE}/assets/favicon.png"},
        },
        "mainEntityOfPage": {"@type": "WebPage", "@id": canonical},
    }
    if item.get("note_url"):
        video_ld["isBasedOn"] = f"{SITE}{item['note_url']}"

    crumb_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Flow's Table", "item": SITE},
            {"@type": "ListItem", "position": 2, "name": "Reels", "item": f"{SITE}/reels"},
            {"@type": "ListItem", "position": 3, "name": title, "item": canonical},
        ],
    }

    paras_html = "\n          ".join(
        f"<p>{html.escape(p).replace(chr(10), '<br>')}</p>" for p in body_paras
    )
    tags_html = (
        '<div class="reel-tags">'
        + "".join(f'<span class="reel-tag-pill">{html.escape(t)}</span>' for t in tags)
        + "</div>"
        if tags
        else ""
    )

    actions = []
    if item.get("note_url"):
        actions.append(
            f'<a class="button primary" href="{html.escape(item["note_url"])}">อ่านบันทึกฉบับเต็ม (Full Field Note) →</a>'
        )
    if item.get("source_url"):
        actions.append(
            f'<a class="button secondary" href="{html.escape(item["source_url"])}" target="_blank" rel="noopener">ดูโพสต์ต้นฉบับบน Facebook</a>'
        )
    actions_html = "\n          ".join(actions)

    nav_links = []
    if prev_item:
        nav_links.append(
            f'<a class="reel-pager-link" href="{html.escape(prev_item["url"])}">← {html.escape(prev_item["title"])}</a>'
        )
    else:
        nav_links.append("<span></span>")
    if next_item:
        nav_links.append(
            f'<a class="reel-pager-link reel-pager-next" href="{html.escape(next_item["url"])}">{html.escape(next_item["title"])} →</a>'
        )
    pager_html = "\n          ".join(nav_links)

    return f"""<!doctype html>
<html lang="th">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)} | Flow's Table Reels</title>
  <meta name="description" content="{html.escape(desc)}">
  <meta name="robots" content="index, follow, max-image-preview:large">
  <link rel="canonical" href="{html.escape(canonical)}">
  <meta property="og:type" content="video.other">
  <meta property="og:title" content="{html.escape(title)} | Flow's Table">
  <meta property="og:description" content="{html.escape(desc)}">
  <meta property="og:url" content="{html.escape(canonical)}">
  <meta property="og:site_name" content="Flow's Table">
  <meta property="og:locale" content="th_TH">
  <meta property="og:image" content="{html.escape(thumb_abs)}">
  <meta property="og:image:width" content="540">
  <meta property="og:image:height" content="960">
  <meta property="og:video" content="{html.escape(item['video_url'])}">
  <meta property="og:video:type" content="video/mp4">
  <meta property="fb:app_id" content="914737241717875">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{html.escape(title)} | Flow's Table">
  <meta name="twitter:description" content="{html.escape(desc)}">
  <meta name="twitter:image" content="{html.escape(thumb_abs)}">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="preload" as="style" href="https://fonts.googleapis.com/css2?family=Noto+Sans+Thai:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" onload="this.onload=null;this.rel='stylesheet'">
  <noscript><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+Thai:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap"></noscript>
  <link rel="stylesheet" href="/assets/styles.min.css?v=20260812a">
  <link rel="icon" type="image/png" href="/assets/favicon.png" sizes="32x32">
  <link rel="icon" type="image/x-icon" href="/assets/favicon.ico">
  <link rel="apple-touch-icon" href="/assets/favicon.png">
  <script async src="https://www.googletagmanager.com/gtag/js?id=G-0ECKJR4VDH"></script>
  <script>
    window.dataLayer = window.dataLayer || [];
    function gtag(){{dataLayer.push(arguments);}}
    gtag('js', new Date());
    gtag('config', 'G-0ECKJR4VDH', {{ anonymize_ip: true }});
  </script>
  {jsonld_script(video_ld)}
  {jsonld_script(crumb_ld)}
  <style>
    body {{ font-family: 'Plus Jakarta Sans', 'Noto Sans Thai', sans-serif; }}
    .reel-watch-wrap {{ max-width: 1080px; margin: 0 auto; padding: 120px 24px 72px; }}
    .reel-breadcrumb {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; font-size: 13px; color: var(--muted); margin-bottom: 24px; }}
    .reel-breadcrumb a {{ color: var(--coral); text-decoration: none; font-weight: 600; }}
    .reel-watch-grid {{ display: grid; grid-template-columns: minmax(280px, 380px) minmax(0, 1fr); gap: 40px; align-items: start; }}
    .reel-player-card {{ background: #120d0b; border-radius: 22px; overflow: hidden; box-shadow: 0 24px 60px rgba(28, 19, 14, 0.16); aspect-ratio: 9/16; }}
    .reel-player-card video {{ width: 100%; height: 100%; display: block; object-fit: contain; background: #000; }}
    .reel-detail-card {{ background: var(--panel, #fffdf9); border: 1px solid var(--line, rgba(44,30,22,0.1)); border-radius: 24px; padding: 32px; }}
    .reel-eyebrow {{ display: inline-flex; align-items: center; gap: 8px; font-size: 12px; font-weight: 800; letter-spacing: 0.08em; text-transform: uppercase; color: var(--coral, #c56b46); margin: 0 0 12px; }}
    .reel-detail-card h1 {{ margin: 0 0 12px; font-size: clamp(24px, 3vw, 34px); line-height: 1.35; color: var(--ink); }}
    .reel-meta-row {{ display: flex; flex-wrap: wrap; gap: 10px 16px; font-size: 14px; color: var(--muted); margin-bottom: 24px; padding-bottom: 18px; border-bottom: 1px solid var(--line, rgba(44,30,22,0.1)); }}
    .reel-caption-body p {{ margin: 0 0 16px; font-size: 16px; line-height: 1.85; color: var(--ink); }}
    .reel-tags {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 20px; }}
    .reel-tag-pill {{ font-size: 13px; padding: 5px 12px; border-radius: 999px; background: rgba(197, 107, 70, 0.1); color: var(--coral, #c56b46); font-weight: 600; }}
    .reel-actions {{ display: flex; flex-wrap: wrap; gap: 12px; margin-top: 28px; padding-top: 22px; border-top: 1px solid var(--line, rgba(44,30,22,0.1)); }}
    .reel-actions .button.primary {{ background: var(--coral, #c56b46); color: #ffffff; border: 1px solid var(--coral, #c56b46); }}
    .reel-actions .button.primary:hover {{ filter: brightness(0.92); }}
    .reel-actions .button.secondary {{ background: transparent; color: var(--ink, #1c1512); border: 1px solid var(--line, rgba(44,30,22,0.2)); }}
    .reel-pager {{ display: flex; justify-content: space-between; gap: 16px; margin-top: 36px; flex-wrap: wrap; }}
    .reel-pager-link {{ color: var(--ink); text-decoration: none; font-weight: 600; font-size: 14px; padding: 12px 18px; border-radius: 14px; border: 1px solid var(--line, rgba(44,30,22,0.12)); background: var(--panel, #fff); }}
    .reel-pager-link:hover {{ border-color: var(--coral, #c56b46); color: var(--coral, #c56b46); }}
    @media (max-width: 820px) {{
      .reel-watch-wrap {{ padding: 96px 16px 56px; }}
      .reel-watch-grid {{ grid-template-columns: 1fr; gap: 24px; }}
      .reel-player-card {{ max-width: 360px; margin: 0 auto; width: 100%; }}
      .reel-detail-card {{ padding: 24px 20px; }}
    }}
  </style>
</head>
<body>
  <a href="#main" class="skip-link">Skip to content</a>
  <header class="site-header">
    <a class="brand" href="/">
      <img src="/assets/logo.svg" alt="Flow's Table logo" width="36" height="36" style="width: 36px; height: 36px; display: block; border-radius: 50%; object-fit: cover;">
    </a>
    <nav aria-label="Main navigation">
      <a href="/#story">Story</a>
      <a href="/#moments">Moments</a>
      <a href="/flow-society">Flow Society</a>
      <a href="/articles">Articles</a>
      <a href="/reels" aria-current="page">Reels</a>
      <a href="/guests">Guests</a>
      <a href="/about">About Us</a>
      <a href="/#join" class="nav-join">Join</a>
    </nav>
  </header>

  <main id="main" class="reel-watch-wrap">
    <nav class="reel-breadcrumb" aria-label="Breadcrumb">
      <a href="/">Flow's Table</a>
      <span aria-hidden="true">/</span>
      <a href="/reels">Reels</a>
      <span aria-hidden="true">/</span>
      <span>{html.escape(title)}</span>
    </nav>

    <div class="reel-watch-grid">
      <div class="reel-player-card">
        <video controls playsinline preload="metadata" poster="/{html.escape(item['thumbnail_url'].lstrip('/'))}">
          <source src="{html.escape(item['video_url'])}" type="video/mp4">
        </video>
      </div>

      <article class="reel-detail-card">
        <p class="reel-eyebrow">Flow to Grow</p>
        <h1>{html.escape(title)}</h1>
        <div class="reel-meta-row">
          <span>{html.escape(tag)}</span>
          <span>·</span>
          <span>ความยาว {html.escape(dur_label)}</span>
          <span>·</span>
          <time datetime="{html.escape(upload_date)}">{html.escape(upload_date)}</time>
        </div>

        <div class="reel-caption-body">
          {paras_html}
        </div>
        {tags_html}

        <div class="reel-actions">
          {actions_html}
          <a class="button secondary" href="/reels">← ดู Reels ทั้งหมด</a>
        </div>
      </article>
    </div>

    <nav class="reel-pager" aria-label="Episode navigation">
      {pager_html}
    </nav>
  </main>

  <footer class="site-footer">
    <div>
      <img src="/assets/logo.svg" alt="Flow's Table" class="footer-logo" width="48" height="48" style="width: 48px; height: 48px; display: block; border-radius: 50%; object-fit: cover;">
    </div>
    <div class="footer-links">
      <a href="https://www.facebook.com/914737241717875" target="_blank" rel="noopener">Facebook</a>
      <a href="https://instagram.com/flowstable" target="_blank" rel="noopener">Instagram</a>
      <a href="https://line.me/R/ti/p/@010eyqrs" target="_blank" rel="noopener">LINE @010eyqrs</a>
      <a href="mailto:flowstable.th@gmail.com">flowstable.th@gmail.com</a>
    </div>
  </footer>
</body>
</html>
"""


def classify_legacy(caption: str) -> str:
    low = (caption or "").lower()
    if "society" in low:
        return "Society"
    if "kbtg" in low or "visit" in low:
        return "Gathering"
    if "mindset" in low or "ความฝัน" in (caption or ""):
        return "Mindset"
    if any(k in (caption or "") for k in ("interview", "สัมภาษณ์", "พี่มี่", "พี่เจ้กกี้", "พี่เชน", "พี่ตรี", "พี่tre")):
        return "Interview"
    return "Highlight"


def render_hub_card(r: dict) -> str:
    url = r.get("url", "")
    video_url = r.get("video_url", "")
    caption = r.get("caption", "")
    timestamp = r.get("timestamp", "")
    thumb = r.get("thumbnail_url", "")
    thumb_src = thumb if (thumb.startswith("http") or thumb.startswith("/")) else (f"/{thumb}" if thumb else "")
    cat = r.get("category") or classify_legacy(caption)
    is_series = bool(r.get("series"))
    tag = r.get("tag", "")
    title = r.get("title", "")
    if not title:
        lines = [l.strip() for l in caption.splitlines() if l.strip()]
        if lines:
            title = re.sub(r"^[^\w\s\u0e00-\u0e7f]+", "", lines[0]).strip()
            if len(title) > 64:
                title = title[:61] + "..."
        else:
            title = "Flow's Table Video Reel"

    full_title = title
    date_lbl = ""
    if timestamp:
        try:
            dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00").replace("+0000", "+00:00"))
            date_lbl = dt.strftime("%d %b %Y").lstrip("0")
        except Exception:
            date_lbl = timestamp[:10]

    meta_lbl = cat
    cap_enc = urllib.parse.quote(caption, safe="")
    cap_snippet = clean_desc(caption, 110) if is_series else ""
    watch_link = (
        f'<a class="reel-watch-link" href="{html.escape(url)}" aria-label="อ่านและดู {html.escape(full_title)}">อ่านฉบับเต็ม →</a>'
        if url.startswith("/reels/")
        else ""
    )

    thumb_html = (
        f'<img class="reel-thumbnail" src="{html.escape(thumb_src)}" alt="Flow\'s Table Reel: {html.escape(title)}" loading="lazy">'
        if thumb_src
        else '<div class="reel-thumbnail reel-thumbnail-fallback" style="background:linear-gradient(135deg, var(--coral, #c56b46), #1a1a2e);display:flex;align-items:center;justify-content:center;"><span style="font-size:2rem;opacity:0.3;">▶</span></div>'
    )

    return (
        f'          <article class="reel-card" data-url="{html.escape(url)}" data-video="{html.escape(video_url)}" '
        f'data-poster="{html.escape(thumb_src)}" data-title="{html.escape(full_title)}" '
        f'data-tag="{html.escape(tag)}" data-caption="{cap_enc}" '
        f'data-timestamp="{html.escape(timestamp)}" data-category="{html.escape(cat)}">\n'
        f'            {thumb_html}\n'
        f'            <div class="reel-play-overlay"><div class="reel-play-btn"><svg viewBox="0 0 24 24"><path d="M8 5v14l11-7z"/></svg></div></div>\n'
        f'            <div class="reel-text-info">\n'
        f'              <span class="reel-meta-category">{html.escape(meta_lbl)}</span>\n'
        f'              <h3 class="reel-title-excerpt">{html.escape(title)}</h3>\n'
        + (f'              <p class="reel-card-snippet">{html.escape(cap_snippet)}</p>\n' if cap_snippet else "")
        + f'              <div class="reel-card-foot">'
        + (f'<span class="reel-date">{html.escape(date_lbl)}</span>' if date_lbl else "<span></span>")
        + f'{watch_link}</div>\n'
        f'            </div>\n'
        f'          </article>'
    )


def build_reels_hub(ft_items: list[dict], all_items: list[dict]) -> str:
    video_gallery_ld = {
        "@context": "https://schema.org",
        "@type": "VideoGallery",
        "name": "Flow's Table Reels | Flow to Grow",
        "description": "Short-form video wisdom, business lessons, and life reflections from Flow's Table.",
        "url": f"{SITE}/reels",
        "publisher": {"@type": "Organization", "name": "Flow's Table", "url": SITE},
    }

    list_elements = []
    for i, r in enumerate(ft_items, 1):
        thumb_abs = f"{SITE}/{r['thumbnail_url'].lstrip('/')}"
        list_elements.append(
            {
                "@type": "ListItem",
                "position": i,
                "url": f"{SITE}{r['url']}",
                "item": {
                    "@type": "VideoObject",
                    "name": r["title"],
                    "description": r["caption"],
                    "thumbnailUrl": thumb_abs,
                    "uploadDate": f"{r['timestamp'][:10]}T00:00:00+07:00",
                    "duration": f"PT{int(r['duration'])}S",
                    "contentUrl": r["video_url"],
                    "embedUrl": f"{SITE}{r['url']}",
                    "inLanguage": "th",
                },
            }
        )

    itemlist_ld = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": "Flow's Table — Flow to Grow Video Reels",
        "numberOfItems": len(list_elements),
        "itemListElement": list_elements,
    }

    cards_html = "\n".join(render_hub_card(r) for r in all_items)

    return f"""<!doctype html>
<html lang="th">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Video Reels | Flow's Table</title>
  <meta name="description" content="รวมคลิป Reels ซีรีส์ Flow to Grow และไฮไลต์จากวงสนทนา Flow's Table — ถอดบทเรียนชีวิต ธุรกิจ และการลงทุน พร้อมแคปชันฉบับเต็ม">
  <meta name="robots" content="index, follow, max-image-preview:large">
  <link rel="canonical" href="https://flowstable.net/reels">
  <meta property="og:title" content="Video Reels | Flow's Table">
  <meta property="og:description" content="รวมคลิป Reels ซีรีส์ Flow to Grow ถอดบทเรียนชีวิต ธุรกิจ และการลงทุนจาก Flow's Table">
  <meta property="og:image" content="https://flowstable.net/assets/photos/hero/hero-reels.jpg">
  <meta property="og:image:width" content="1920">
  <meta property="og:image:height" content="1280">
  <meta property="og:image:alt" content="Flow's Table — Flow to Grow Video Reels">
  <meta property="og:site_name" content="Flow's Table">
  <meta property="og:locale" content="th_TH">
  <meta property="og:type" content="website">
  <meta property="og:url" content="https://flowstable.net/reels">
  <meta property="fb:app_id" content="914737241717875">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="Video Reels | Flow's Table">
  <meta name="twitter:description" content="รวมคลิป Reels ซีรีส์ Flow to Grow ถอดบทเรียนชีวิต ธุรกิจ และการลงทุนจาก Flow's Table">
  <meta name="twitter:image" content="https://flowstable.net/assets/photos/hero/hero-reels.jpg">

  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="preload" as="style" href="https://fonts.googleapis.com/css2?family=Noto+Sans+Thai:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" onload="this.onload=null;this.rel='stylesheet'">
  <noscript><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+Thai:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap"></noscript>
  <link rel="stylesheet" href="assets/styles.min.css?v=20260812a">
  <script src="assets/site.min.js?v=20261224b" defer></script>
  <link rel="manifest" href="/manifest.json">
  <link rel="icon" type="image/png" href="/assets/favicon.png" sizes="32x32">
  <link rel="icon" type="image/x-icon" href="/assets/favicon.ico">
  <link rel="apple-touch-icon" href="/assets/favicon.png">

  <script async src="https://www.googletagmanager.com/gtag/js?id=G-0ECKJR4VDH"></script>
  <script>
    window.dataLayer = window.dataLayer || [];
    function gtag(){{dataLayer.push(arguments);}}
    gtag('js', new Date());
    gtag('config', 'G-0ECKJR4VDH', {{ anonymize_ip: true }});
  </script>
  {jsonld_script(video_gallery_ld)}
  {jsonld_script(itemlist_ld)}
  <style>
    body {{ font-family: 'Plus Jakarta Sans', 'Noto Sans Thai', sans-serif; }}
    .reel-title-excerpt {{ margin: 4px 0 4px; font-size: 15px; line-height: 1.4; font-weight: 700; color: #fff; }}
    .reel-card-snippet {{ margin: 0 0 8px; font-size: 12px; line-height: 1.5; color: rgba(255,255,255,0.78); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }}
    .reel-card-foot {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-top: 4px; }}
    .reel-watch-link {{ font-size: 12px; font-weight: 700; color: #f6c4a8; text-decoration: none; white-space: nowrap; position: relative; z-index: 3; }}
    .reel-watch-link:hover {{ text-decoration: underline; color: #fff; }}
  </style>
</head>
<body>
  <a href="#main" class="skip-link">Skip to content</a>
  <header class="site-header">
    <a class="brand" href="/">
      <img src="/assets/logo.svg" alt="Flow's Table logo" width="36" height="36" style="width: 36px; height: 36px; display: block; border-radius: 50%; object-fit: cover;">
    </a>
    <nav aria-label="Main navigation">
      <a href="/#story">Story</a>
      <a href="/#moments">Moments</a>
      <a href="/flow-society">Flow Society</a>
      <a href="/articles">Articles</a>
      <a href="/reels" aria-current="page">Reels</a>
      <a href="/guests">Guests</a>
      <a href="/about">About Us</a>
      <a href="/#join" class="nav-join">Join</a>
    </nav>
  </header>

  <main id="main">
    <section class="about-hero hero-mesh-bg" style="padding: 140px 0 80px;">
      <div class="hero-content">
        <p class="eyebrow">Flow to Grow · Life · Business · Investment</p>
        <h1>Flow's Table Reels</h1>
        <p class="hero-copy">รวมคลิปวิดีโอสั้นและไฮไลต์จากวงสนทนา Flow's Table — ถอดบทเรียนจริงด้านชีวิต ธุรกิจ และการลงทุนจากผู้ประกอบการและนักลงทุนแถวหน้า พร้อมแคปชันฉบับเต็ม</p>
      </div>
    </section>

    <section class="section" style="padding: 40px 0 0 0;">
      <div class="section-inner" style="display:flex; flex-direction:column; gap:24px; align-items:center;">
        <div class="search-box" style="width: min(480px, 100%);">
          <input type="text" id="reelsSearch" placeholder="ค้นหาตามหัวข้อหรือชื่อแขกรับเชิญ (เช่น พี่มี่, แบรนด์, AI)..." aria-label="Search video reels by topic or speaker" style="width:100%; padding:14px 20px; border-radius:12px; border:1px solid var(--line); font-family:inherit; font-size:14px; background:var(--panel); color:var(--ink); outline:none; transition:border 0.3s;" onfocus="this.style.borderColor='var(--coral)'" onblur="this.style.borderColor='var(--line)'">
        </div>

        <div id="reelsChips" class="chips" style="display:flex; gap:10px; flex-wrap:wrap; justify-content:center;">
          <button type="button" class="chip active" data-value="all">All ({len(all_items)})</button>
          <button type="button" class="chip" data-value="Flow to Grow">Flow to Grow ({len(ft_items)})</button>
          <button type="button" class="chip" data-value="Interview">Interviews</button>
          <button type="button" class="chip" data-value="Mindset">Mindset</button>
          <button type="button" class="chip" data-value="Gathering">Gatherings</button>
          <button type="button" class="chip" data-value="Society">Society</button>
        </div>
      </div>
    </section>

    <section class="section" style="padding: 40px 0 80px 0;">
      <div class="section-inner">
        <div class="reels-grid" id="reelsGrid" data-ssr="true">
{cards_html}
        </div>

        <div id="reelsEmptyState" style="display:none; text-align:center; padding: 60px 20px;">
          <p style="font-size:16px; color:var(--muted); margin:0;">No reels found matching your search.</p>
        </div>
      </div>
    </section>

    <section class="reels-follow-cta">
      <h2>See more on social.</h2>
      <p>Follow us for behind-the-scenes reels, live moments, and community updates.</p>
      <div class="reels-follow-actions">
        <a class="button fb-btn" href="https://www.facebook.com/914737241717875" target="_blank" rel="noopener">👍 Follow on Facebook</a>
        <a class="button ig-btn" href="https://instagram.com/flowstable" target="_blank" rel="noopener">📸 Follow on Instagram</a>
        <a class="button line-btn-cta" href="https://line.me/R/ti/p/@010eyqrs" target="_blank" rel="noopener">💬 Add on LINE</a>
      </div>
    </section>
  </main>

  <footer class="site-footer">
    <div>
      <img src="/assets/logo.svg" alt="Flow's Table" class="footer-logo" width="48" height="48" style="width: 48px; height: 48px; display: block; border-radius: 50%; object-fit: cover;">
    </div>
    <div class="footer-links">
      <a href="https://www.facebook.com/914737241717875" target="_blank" rel="noopener">Facebook</a>
      <a href="https://instagram.com/flowstable" target="_blank" rel="noopener">Instagram</a>
      <a href="https://line.me/R/ti/p/@010eyqrs" target="_blank" rel="noopener">LINE @010eyqrs</a>
      <a href="mailto:flowstable.th@gmail.com">flowstable.th@gmail.com</a>
    </div>
  </footer>

<script>if('serviceWorker'in navigator){{window.addEventListener('load',()=>{{navigator.serviceWorker.register('/sw.js').catch(()=>{{}})}})}}</script>
</body>
</html>
"""


def update_llms_txt(ft_items: list[dict]) -> None:
    llms = REPO / "llms.txt"
    if not llms.is_file():
        return
    txt = llms.read_text(encoding="utf-8")
    marker_start = "## Flow to Grow Video Reels"
    lines = [
        marker_start,
        f"Full index: [{SITE}/reels]({SITE}/reels)",
    ]
    for r in ft_items:
        summary = clean_desc(r["caption"], 130)
        lines.append(f"- **[{r['title']}]({SITE}{r['url']})** ({r['tag']}): {summary}")
    block = "\n".join(lines) + "\n\n"

    if marker_start in txt:
        txt = re.sub(rf"{re.escape(marker_start)}[\s\S]*?(?=\n## |\Z)", block.rstrip(), txt)
    else:
        txt = txt.replace("## Contact Information", block + "## Contact Information")
    llms.write_text(txt, encoding="utf-8", newline="\n")


def main() -> None:
    lib = json.loads(LIBRARY_JSON.read_text(encoding="utf-8"))
    csv_meta = parse_csv_dates()
    posts = json.loads(POSTS_JSON.read_text(encoding="utf-8")) if POSTS_JSON.is_file() else []
    post_ids = {p["id"] for p in posts if "id" in p}

    existing_reels = json.loads(REELS_JSON.read_text(encoding="utf-8")) if REELS_JSON.is_file() else []
    legacy_reels = [
        r for r in existing_reels
        if not str(r.get("episode", "")).startswith("FT") and r.get("series") != "Flow to Grow"
    ]

    ft_items: list[dict] = []
    for r in lib:
        ep = r["id"]
        meta = csv_meta.get(ep, {})
        slug = slug_for(ep, meta.get("topic_en", r.get("topic", "")))
        src_poster = STUDIO_DIR / r["poster"]
        poster_rel = f"assets/photos/reels/{slug}.jpg"
        optimize_poster(src_poster, REPO / poster_rel)

        # Match /notes/<post_id>
        note_url = ""
        m = re.search(r"/posts/(\d+)", r.get("source", ""))
        if m:
            pid = m.group(1)
            for full_id in post_ids:
                if full_id.endswith(pid):
                    note_url = f"/notes/{full_id}"
                    break

        iso_date = meta.get("date", "2026-12-23")
        ft_items.append(
            {
                "id": slug,
                "series": "Flow to Grow",
                "title": r["title"],
                "tag": r.get("tag", ""),
                "category": "Flow to Grow",
                "url": f"/reels/{slug}",
                "video_url": r["video"],
                "thumbnail_url": poster_rel,
                "duration": int(round(float(r.get("duration", 45)))),
                "caption": r["captions"]["fb"].strip(),
                "source_url": r.get("source", ""),
                "note_url": note_url,
                "timestamp": f"{iso_date}T12:00:00+07:00",
            }
        )

    all_items = ft_items + legacy_reels
    REELS_JSON.write_text(json.dumps(all_items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    # Clean old watch pages (e.g. legacy ftXX-* files) before writing fresh pages
    WATCH_DIR.mkdir(exist_ok=True)
    expected_html = {f"{item['id']}.html" for item in ft_items}
    for old in WATCH_DIR.glob("*.html"):
        if old.name not in expected_html:
            old.unlink()
    for old_thumb in POSTERS_OUT.glob("ft[0-9][0-9].jpg"):
        old_thumb.unlink()

    for i, item in enumerate(ft_items):
        prev_it = ft_items[i - 1] if i > 0 else None
        next_it = ft_items[i + 1] if i + 1 < len(ft_items) else None
        (WATCH_DIR / f"{item['id']}.html").write_text(
            render_watch_page(item, prev_it, next_it), encoding="utf-8", newline="\n"
        )

    (REPO / "reels.html").write_text(build_reels_hub(ft_items, all_items), encoding="utf-8", newline="\n")
    update_llms_txt(ft_items)

    # Mirror assets/site.js -> assets/site.min.js if site.js was edited
    site_js = REPO / "assets" / "site.js"
    site_min = REPO / "assets" / "site.min.js"
    if site_js.is_file():
        shutil.copy2(site_js, site_min)

    print(f"Synced {len(ft_items)} Flow to Grow reels (+ {len(legacy_reels)} legacy reels)")
    print(f"Generated {len(ft_items)} watch pages in {WATCH_DIR}")


if __name__ == "__main__":
    main()
