import os
import json
from datetime import datetime
from xml.sax.saxutils import escape as xml_escape

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POSTS_FILE = os.path.join(BASE_DIR, "assets", "data", "posts.json")
REELS_FILE = os.path.join(BASE_DIR, "_data", "reels.json")
SITEMAP_FILE = os.path.join(BASE_DIR, "sitemap.xml")

STATIC_PAGES = [
    ("", "weekly", "1.0"),
    ("flow-society", "monthly", "0.8"),
    ("about", "monthly", "0.8"),
    ("articles", "weekly", "0.9"),
    ("reels", "weekly", "0.9"),
    ("guests", "monthly", "0.8")
]

MIN_MSG_CHARS = 100  # Only include posts with meaningful content

def generate_sitemap():
    today = datetime.now().strftime("%Y-%m-%d")
    
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:video="http://www.google.com/schemas/sitemap-video/1.1">'
    ]
    
    # Static pages
    for path, changefreq, priority in STATIC_PAGES:
        loc = f"https://flowstable.net/{path}"
        lines.append("  <url>")
        lines.append(f"    <loc>{loc}</loc>")
        lines.append(f"    <lastmod>{today}</lastmod>")
        lines.append(f"    <changefreq>{changefreq}</changefreq>")
        lines.append(f"    <priority>{priority}</priority>")
        lines.append("  </url>")

    # Dedicated reel watch pages (Flow to Grow series) with Google Video Sitemap metadata
    reels_count = 0
    if os.path.exists(REELS_FILE):
        with open(REELS_FILE, "r", encoding="utf-8") as f:
            try:
                reels = json.load(f)
                for r in reels:
                    url = r.get("url", "")
                    if not url.startswith("/reels/"):
                        continue
                    loc = f"https://flowstable.net{url}"
                    lastmod = (r.get("timestamp") or today)[:10]
                    thumb = r.get("thumbnail_url", "").lstrip("/")
                    thumb_abs = f"https://flowstable.net/{thumb}" if thumb else "https://flowstable.net/assets/photos/hero/hero-reels.jpg"
                    title = r.get("title", "").strip() or "Flow's Table Reel"
                    desc = " ".join((r.get("caption") or title).split())[:2048]
                    lines.append("  <url>")
                    lines.append(f"    <loc>{xml_escape(loc)}</loc>")
                    lines.append(f"    <lastmod>{lastmod}</lastmod>")
                    lines.append("    <changefreq>monthly</changefreq>")
                    lines.append("    <priority>0.8</priority>")
                    if r.get("video_url"):
                        lines.append("    <video:video>")
                        lines.append(f"      <video:thumbnail_loc>{xml_escape(thumb_abs)}</video:thumbnail_loc>")
                        lines.append(f"      <video:title>{xml_escape(title)}</video:title>")
                        lines.append(f"      <video:description>{xml_escape(desc)}</video:description>")
                        lines.append(f"      <video:content_loc>{xml_escape(r['video_url'])}</video:content_loc>")
                        if r.get("duration"):
                            lines.append(f"      <video:duration>{int(r['duration'])}</video:duration>")
                        lines.append(f"      <video:publication_date>{lastmod}T12:00:00+07:00</video:publication_date>")
                        lines.append("    </video:video>")
                    lines.append("  </url>")
                    reels_count += 1
            except Exception as e:
                print(f"Error loading reels.json for sitemap: {e}")

    # Dynamic posts — only include those with meaningful message content
    posts_count = 0
    skipped = 0
    if os.path.exists(POSTS_FILE):
        with open(POSTS_FILE, "r", encoding="utf-8") as f:
            try:
                posts = json.load(f)
                for post in posts:
                    if "id" in post:
                        msg = post.get("message", "").strip()
                        if len(msg) < MIN_MSG_CHARS:
                            skipped += 1
                            continue
                        loc = f"https://flowstable.net/notes/{post['id']}"
                        lastmod = today
                        if post.get("created_time"):
                            lastmod = post["created_time"][:10]
                        lines.append("  <url>")
                        lines.append(f"    <loc>{loc}</loc>")
                        lines.append(f"    <lastmod>{lastmod}</lastmod>")
                        lines.append("    <changefreq>monthly</changefreq>")
                        lines.append("    <priority>0.6</priority>")
                        lines.append("  </url>")
                        posts_count += 1
                if skipped:
                    print(f"  Skipped {skipped} posts with message < {MIN_MSG_CHARS} chars")
            except Exception as e:
                print(f"Error loading posts.json for sitemap: {e}")
                
    lines.append("</urlset>")
    
    with open(SITEMAP_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
        
    print(f"Generated sitemap.xml with {len(STATIC_PAGES) + reels_count + posts_count} URLs ({reels_count} reels, {posts_count} posts)")

if __name__ == "__main__":
    generate_sitemap()
