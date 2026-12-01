#!/usr/bin/env python3
"""Собрать статический сайт GT/OS для GitHub Pages (ветка gh-pages).

Русский — в корне (/gtos/…), английский — под /gtos/en/… (через ?lang=).
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "site-dist"

os.environ.setdefault("GTOS_SITE_PUBLIC", "1")
# Префикс Pages добавляем только при записи HTML (url_for остаётся от корня /)
os.environ.pop("GTOS_SITE_PREFIX", None)

PAGES_PREFIX = "/gtos"
PAGES_ORIGIN = "https://vi1wer.github.io"
PAGES_BASE = f"{PAGES_ORIGIN}{PAGES_PREFIX}"

# Импорт после env — app читает флаги при загрузке
sys.path.insert(0, str(ROOT))
from app import app, get_db, init_community_db, load_blog_posts  # noqa: E402


def page_path(url_path: str) -> Path:
    p = url_path.strip("/")
    if not p:
        return DIST / "index.html"
    return DIST / p / "index.html"


def apply_pages_prefix(html: str) -> str:
    if not PAGES_PREFIX:
        return html

    def _pfx(m: re.Match[str]) -> str:
        return f"{m.group(1)}{PAGES_PREFIX}/"

    html = re.sub(r'((?:href|src|action)=["\'])/(?!/)', _pfx, html)

    def _srcset(m: re.Match[str]) -> str:
        attr, body, quote = m.group(1), m.group(2), m.group(3)
        parts = []
        for chunk in body.split(","):
            chunk = chunk.strip()
            if not chunk:
                continue
            if chunk.startswith("/") and not chunk.startswith("//"):
                chunk = PAGES_PREFIX + chunk
            parts.append(chunk)
        return f'{attr}{", ".join(parts)}{quote}'

    html = re.sub(
        r'(srcset=["\'])([^"\']*)(["\'])',
        _srcset,
        html,
        flags=re.IGNORECASE,
    )
    # Страховка: test_client мог оставить localhost в OG/canonical
    html = re.sub(
        r"https?://(?:127\.0\.0\.1|localhost)(?::\d+)?",
        PAGES_BASE,
        html,
        flags=re.IGNORECASE,
    )
    return html


def write_page(url_path: str, html: str) -> None:
    out = page_path(url_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    html = apply_pages_prefix(html)
    if html.startswith("\ufeff"):
        html = html.lstrip("\ufeff")
    out.write_text(html, encoding="utf-8", newline="\n")
    print(" ", url_path or "/", "→", out.relative_to(DIST))


def collect_routes() -> list[str]:
    routes = [
        "/",
        "/product",
        "/download",
        "/changelog",
        "/changes",
        "/blog",
        "/community",
        "/about",
        "/whats-new",
        "/tips",
        "/requirements",
        "/privacy",
        "/accessibility",
        "/support",
        "/developers",
    ]
    for post in load_blog_posts():
        slug = post.get("slug")
        if slug:
            routes.append(f"/blog/{slug}")
    return routes


def public_loc(route: str, lang: str) -> str:
    if route == "/":
        path = "/en/" if lang == "en" else "/"
    else:
        path = f"/en{route}/" if lang == "en" else f"{route}/"
    return PAGES_BASE + ("" if path == "/" else path)


def write_sitemap(routes: list[str]) -> None:
    today = date.today().isoformat()
    # Не дублируем /changes рядом с /changelog
    skip = {"/changes"}
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"',
        '        xmlns:xhtml="http://www.w3.org/1999/xhtml">',
    ]
    for route in routes:
        if route in skip:
            continue
        ru = public_loc(route, "ru")
        en = public_loc(route, "en")
        priority = "1.0" if route == "/" else ("0.9" if route in ("/download", "/product") else "0.7")
        if route.startswith("/blog/") and route != "/blog":
            priority = "0.6"
        for loc in (ru, en):
            lines.append("  <url>")
            lines.append(f"    <loc>{escape(loc)}</loc>")
            lines.append(f"    <lastmod>{today}</lastmod>")
            lines.append(f"    <priority>{priority}</priority>")
            lines.append(
                f'    <xhtml:link rel="alternate" hreflang="ru" href="{escape(ru)}"/>'
            )
            lines.append(
                f'    <xhtml:link rel="alternate" hreflang="en" href="{escape(en)}"/>'
            )
            lines.append(
                f'    <xhtml:link rel="alternate" hreflang="x-default" href="{escape(ru)}"/>'
            )
            lines.append("  </url>")
    lines.append("</urlset>")
    text = "\n".join(lines) + "\n"
    (DIST / "sitemap.xml").write_text(text, encoding="utf-8", newline="\n")
    (ROOT / "static" / "sitemap.xml").write_text(text, encoding="utf-8", newline="\n")
    print(f"  sitemap.xml ({len(routes) - len(skip)} routes × 2 langs)")


def main() -> int:
    init_community_db()
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)

    routes = collect_routes()
    print(f"Freeze → {DIST} (prefix={PAGES_PREFIX}, ru + en)")
    client = app.test_client()
    with app.app_context():
        db = get_db()
        for (tid,) in db.execute("SELECT id FROM threads ORDER BY id").fetchall():
            routes.append(f"/community/t/{tid}")

        for route in routes:
            # RU (корень)
            resp = client.get(route, query_string={"lang": "ru"})
            if resp.status_code != 200:
                print(f"FAIL {route}?lang=ru: HTTP {resp.status_code}")
                return 1
            write_page(route, resp.get_data(as_text=True))

            # EN → /en/…
            resp_en = client.get(route, query_string={"lang": "en"})
            if resp_en.status_code != 200:
                print(f"FAIL {route}?lang=en: HTTP {resp_en.status_code}")
                return 1
            en_path = "/en" if route == "/" else f"/en{route}"
            write_page(en_path, resp_en.get_data(as_text=True))

        static_src = ROOT / "static"
        shutil.copytree(static_src, DIST / "static")
        # Макет /concept-download пока не публикуем
        for name in ("css/download-concept.css",):
            p = DIST / "static" / name
            if p.is_file():
                p.unlink()
                print(f"  skipped {name}")
        print("  static/ copied")

        api = client.get("/api/store/catalog")
        if api.status_code == 200:
            (DIST / "api" / "store").mkdir(parents=True, exist_ok=True)
            (DIST / "api" / "store" / "catalog.json").write_bytes(api.data)
            print("  api/store/catalog.json")

        write_sitemap(routes)

    (DIST / ".nojekyll").write_text("", encoding="utf-8")
    home = (DIST / "index.html").read_text(encoding="utf-8")
    if home.startswith("\ufeff"):
        home = home.lstrip("\ufeff")
        (DIST / "index.html").write_text(home, encoding="utf-8")
    (DIST / "404.html").write_text(home, encoding="utf-8")

    ico = ROOT / "static" / "img" / "favicon.ico"
    if ico.is_file():
        shutil.copy2(ico, DIST / "favicon.ico")
        print("  favicon.ico (root)")

    robots = ROOT / "static" / "robots.txt"
    if robots.is_file():
        shutil.copy2(robots, DIST / "robots.txt")
        print("  robots.txt (root)")

    print("OK", DIST)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
