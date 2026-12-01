#!/usr/bin/env python3
"""Официальный сайт GT/OS — Flask."""

from __future__ import annotations

import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import json

# Публичный сайт (GitHub Pages): ISO с Releases, префикс /gtos
SITE_PUBLIC = os.environ.get("GTOS_SITE_PUBLIC", "").strip() in ("1", "true", "yes")
SITE_PREFIX = (os.environ.get("GTOS_SITE_PREFIX") or ("/gtos" if SITE_PUBLIC else "")).rstrip("/")
# Абсолютные URL для OG/canonical всегда на прод (даже когда url_for без префикса при freeze)
SITE_PUBLIC_ORIGIN = (
    os.environ.get("GTOS_SITE_ORIGIN") or "https://vi1wer.github.io"
).rstrip("/")
SITE_PUBLIC_BASE = f"{SITE_PUBLIC_ORIGIN}/gtos"
GH_RELEASE_DL = "https://github.com/vi1wer/gtos/releases/download"
GH_DISCUSSIONS = "https://github.com/vi1wer/gtos/discussions"
GH_REPO = "https://github.com/vi1wer/gtos"

from flask import (
    Flask,
    abort,
    flash,
    g,
    has_app_context,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    send_from_directory,
)
from flask import url_for as flask_url_for

# В Python-коде — обычный url_for Flask
url_for = flask_url_for
from markupsafe import Markup, escape

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / "out"
DATA = ROOT / "data"
STORE_CATALOG = ROOT / "static" / "store" / "catalog.json"
BLOG_POSTS = DATA / "blog_posts.json"
COMMUNITY_DB = DATA / "community.db"

app = Flask(__name__, static_folder="static", template_folder="templates")
app.secret_key = "gtos-site-local-2026"


def load_store_catalog() -> dict:
    if not STORE_CATALOG.is_file():
        return {"count": 0, "apps": [], "categories": ["all"]}
    return json.loads(STORE_CATALOG.read_text(encoding="utf-8"))


def load_blog_posts() -> list[dict]:
    if not BLOG_POSTS.is_file():
        return []
    posts = json.loads(BLOG_POSTS.read_text(encoding="utf-8"))
    return sorted(posts, key=lambda p: p.get("date") or "", reverse=True)


def get_blog_post(slug: str) -> dict | None:
    for post in load_blog_posts():
        if post.get("slug") == slug:
            return post
    return None


def _inline_md(text: str) -> str:
    """Escape text with simple **bold** and [label](url)."""

    def link_sub(m: re.Match[str]) -> str:
        href = m.group(2).strip()
        if not (href.startswith("/") or href.startswith("https://") or href.startswith("http://")):
            return escape(m.group(0))
        return f'<a href="{escape(href)}">{escape(m.group(1))}</a>'

    parts = re.split(r"(\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\))", text)
    html: list[str] = []
    for part in parts:
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            html.append(f"<strong>{escape(part[2:-2])}</strong>")
        elif part.startswith("[") and "](" in part:
            m = re.match(r"\[([^\]]+)\]\(([^)]+)\)", part)
            html.append(link_sub(m) if m else escape(part))
        else:
            html.append(escape(part))
    return "".join(html)


def render_blog_body(paragraphs: list[str]) -> Markup:
    chunks: list[str] = []
    for raw in paragraphs or []:
        text = (raw or "").strip()
        if not text:
            continue
        if text.startswith("## "):
            chunks.append(f"<h2>{escape(text[3:].strip())}</h2>")
            continue
        chunks.append(f"<p>{_inline_md(text)}</p>")
    return Markup("\n".join(chunks))


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        DATA.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(COMMUNITY_DB)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(_exc: BaseException | None = None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_community_db() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(COMMUNITY_DB)
    db.row_factory = sqlite3.Row
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS threads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            author TEXT NOT NULL,
            body TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS replies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            thread_id INTEGER NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
            author TEXT NOT NULL,
            body TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_replies_thread ON replies(thread_id);
        """
    )
    count = db.execute("SELECT COUNT(*) AS c FROM threads").fetchone()["c"]
    if count == 0:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        seeds = [
            (
                "Магазин: Telegram, Chrome и VLC",
                "misha",
                "В каталоге оставили только нормальные приложения. Кто уже ставил VLC или GIMP из сети — отпишитесь, как прошло.",
            ),
            (
                "QEMU и загрузка с ISO",
                "alex",
                "Если зависает на Booting from ROM — проверьте, что не монтируете старый ISO как единственную загрузку. Актуальный образ: 1.6.2.",
            ),
            (
                "Идеи к 1.6",
                "сообщество",
                "Что хотите следующим: уведомления как в Win11, больше приложений в магазине, проще установка на диск? Пишите ответы в этой теме.",
            ),
        ]
        for title, author, body in seeds:
            cur = db.execute(
                "INSERT INTO threads (title, author, body, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (title, author, body, now, now),
            )
            db.execute(
                "INSERT INTO replies (thread_id, author, body, created_at) VALUES (?, ?, ?, ?)",
                (cur.lastrowid, "GT/OS", "Тема открыта — отвечайте прямо здесь, сообщения сохраняются у всех.", now),
            )
        db.commit()
    db.close()


init_community_db()


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def clean_text(value: str, max_len: int) -> str:
    text = (value or "").replace("\r\n", "\n").strip()
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text[:max_len]


def clean_author(value: str) -> str:
    name = re.sub(r"\s+", " ", (value or "").strip())
    name = re.sub(r"[^\w\sА-Яа-яЁё.\-]", "", name, flags=re.UNICODE)
    guest = "guest" if getattr(g, "lang", "ru") == "en" else "гость"
    return name[:40] or guest


def avatar_letter(name: str) -> str:
    for ch in (name or "").strip():
        if ch.isalnum():
            return ch.upper()
    return "?"


def format_when(ts: str) -> str:
    try:
        dt = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return ts
    local = dt.astimezone()
    if getattr(g, "lang", "ru") == "en":
        return local.strftime("%Y-%m-%d %H:%M")
    return local.strftime("%d.%m.%Y %H:%M")


def _lang() -> str:
    return getattr(g, "lang", "ru")


def _title(en: str, ru: str) -> str:
    return en if _lang() == "en" else ru


app.jinja_env.globals["avatar_letter"] = avatar_letter
app.jinja_env.globals["format_when"] = format_when
app.jinja_env.globals["SITE_PUBLIC"] = SITE_PUBLIC
app.jinja_env.globals["SITE_PUBLIC_BASE"] = SITE_PUBLIC_BASE
app.jinja_env.globals["GH_DISCUSSIONS"] = GH_DISCUSSIONS
app.jinja_env.globals["GH_REPO"] = GH_REPO


def public_path_for(path: str | None = None, lang: str | None = None) -> str:
    """Путь на публичном сайте: / , /product/ , /en/ , /en/blog/foo/"""
    path = path if path is not None else (request.path if has_app_context() and request else "/")
    if not path.startswith("/"):
        path = "/" + path
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/") or "/"
    lang = lang or (getattr(g, "lang", "ru") if has_app_context() else "ru")
    if lang == "en":
        return "/en/" if path == "/" else f"/en{path}/"
    return "/" if path == "/" else f"{path}/"


def abs_public_url(path: str | None = None, lang: str | None = None) -> str:
    """Абсолютный URL страницы (для OG/canonical)."""
    rel = public_path_for(path, lang)
    if SITE_PUBLIC:
        return SITE_PUBLIC_BASE + ("/" if rel == "/" else rel)
    if has_app_context() and request:
        return request.url_root.rstrip("/") + ("/" if rel == "/" else rel)
    return rel


def abs_static_url(filename: str) -> str:
    if SITE_PUBLIC:
        return f"{SITE_PUBLIC_BASE}/static/{filename.lstrip('/')}"
    if has_app_context() and request:
        return flask_url_for("static", filename=filename, _external=True)
    return f"/static/{filename.lstrip('/')}"


app.jinja_env.globals["render_blog_body"] = render_blog_body
app.jinja_env.globals["abs_public_url"] = abs_public_url
app.jinja_env.globals["abs_static_url"] = abs_static_url
app.jinja_env.globals["public_path_for"] = public_path_for


def detect_lang() -> str:
    """ru | en — cookie, иначе Accept-Language браузера/системы."""
    forced = (os.environ.get("GTOS_FORCE_LANG") or "").strip().lower()
    if forced in ("ru", "en"):
        return forced
    cookie = (request.cookies.get("gtos_lang") or "").strip().lower()
    if cookie in ("ru", "en"):
        return cookie
    # ?lang= для статической сборки / отладки
    q = (request.args.get("lang") or "").strip().lower()
    if q in ("ru", "en"):
        return q
    header = (request.accept_languages.best or "en").lower()
    if header.startswith("ru"):
        return "ru"
    for code, _q in request.accept_languages:
        if str(code).lower().startswith("ru"):
            return "ru"
    return "en"


@app.before_request
def _bind_lang() -> None:
    g.lang = detect_lang()


@app.context_processor
def _inject_lang():
    lang = getattr(g, "lang", "ru")

    def template_url_for(endpoint: str, **values):
        """На GitHub Pages английские страницы живут под /en/…"""
        path = flask_url_for(endpoint, **values)
        if not (
            SITE_PUBLIC
            and lang == "en"
            and endpoint != "static"
            and not values.get("_external")
            and isinstance(path, str)
            and path.startswith("/")
            and not path.startswith("//")
            and not path.startswith("/en")
            and not path.startswith("/static")
            and not path.startswith("/api")
        ):
            return path
        if path == "/":
            return "/en/"
        return "/en" + path

    path = request.path if request else "/"
    return {
        "lang": lang,
        "en": lang == "en",
        "url_for": template_url_for,
        "canonical_url": abs_public_url(path, lang),
        "hreflang_ru": abs_public_url(path, "ru"),
        "hreflang_en": abs_public_url(path, "en"),
        "og_image_default": abs_static_url("img/gtos-promo-1.6.2.jpg"),
        "meta_description_default": (
            "GT/OS — a desktop OS of your own: Start, dock, Store and Settings on Linux · Alpine · Qt 6. Download the ISO (BIOS + UEFI)."
            if lang == "en"
            else "GT/OS — своя настольная ОС: Пуск, док, магазин и параметры на Linux · Alpine · Qt 6. Скачайте ISO (BIOS + UEFI)."
        ),
    }


@app.route("/set-lang/<code>")
def set_lang(code: str):
    code = "en" if code == "en" else "ru"
    nxt = request.args.get("next") or request.referrer or url_for("home")
    # только относительные / локальные редиректы
    if not nxt.startswith("/") and "127.0.0.1" not in nxt and "localhost" not in nxt:
        if "vi1wer.github.io" not in nxt:
            nxt = url_for("home")
    resp = make_response(redirect(nxt))
    resp.set_cookie("gtos_lang", code, max_age=365 * 24 * 3600, samesite="Lax")
    return resp

RELEASES = [
    {
        "id": "1.6.2",
        "label": "GT/OS Desktop 1.6.2 (x86_64)",
        "tag": "Текущий",
        "current": True,
        "summary": "Новый Центр обновлений и переработанная страница приложения в Магазине.",
        "summary_en": "New Update Center and a redesigned app page in the Store.",
        "filename": "GTOS-1.6.2-x86_64.iso",
    },
    {
        "id": "1.6.1",
        "label": "GT/OS Desktop 1.6.1 (x86_64)",
        "tag": "Архив",
        "current": False,
        "summary": "Настройка панели задач, магазин с живой обложкой, раскладка и эмодзи.",
        "summary_en": "Taskbar customization, Store with a live cover, keyboard layout and emoji.",
        "filename": "GTOS-1.6.1-x86_64.iso",
    },
    {
        "id": "1.6",
        "label": "GT/OS Desktop 1.6 (x86_64)",
        "tag": "Архив",
        "current": False,
        "summary": "UEFI+BIOS, HiDPI, онбординг, обновления, SHA256, сон с сетью, звук.",
        "summary_en": "UEFI+BIOS, HiDPI, onboarding, updates, SHA256, sleep with network, sound.",
        "filename": "GTOS-1.6-x86_64.iso",
    },
    {
        "id": "1.5.6",
        "label": "GT/OS Desktop 1.5.6 (x86_64)",
        "tag": "Архив",
        "current": False,
        "summary": "Ctrl+Alt+Delete, индикатор операций, бэкапы по расписанию, экономия заряда и тихие часы.",
        "summary_en": "Ctrl+Alt+Delete, operations indicator, scheduled backups, battery saver and quiet hours.",
        "filename": "GTOS-1.5.6-x86_64.iso",
    },
    {
        "id": "1.5.4",
        "label": "GT/OS Desktop 1.5.4 (x86_64)",
        "tag": "Архив",
        "current": False,
        "summary": "Wi‑Fi с памятью, буфер X11, D-Bus-уведомления, ассоциации файлов, CUPS, мультипользователи.",
        "summary_en": "Wi‑Fi with memory, X11 clipboard, D-Bus notifications, file associations, CUPS, multiple users.",
        "filename": "GTOS-1.5.4-x86_64.iso",
    },
    {
        "id": "1.5.3",
        "label": "GT/OS Desktop 1.5.3 (x86_64)",
        "tag": "Архив",
        "current": False,
        "summary": "Медиа, Bluetooth, бэкапы; UEFI/GPT, PNG‑снимки, ALSA, сон и обновление оболочки.",
        "summary_en": "Media, Bluetooth, backups; UEFI/GPT, PNG screenshots, ALSA, sleep and shell updates.",
        "filename": "GTOS-1.5.3-x86_64.iso",
    },
    {
        "id": "1.5.2",
        "label": "GT/OS Desktop 1.5.2 (x86_64)",
        "tag": "Архив",
        "current": False,
        "summary": "GT Power Manager, обновлённая сеть в Параметрах, GT Archive Manager и GT Font Manager.",
        "summary_en": "GT Power Manager, refreshed network in Settings, GT Archive Manager and GT Font Manager.",
        "filename": "GTOS-1.5.2-x86_64.iso",
    },
    {
        "id": "1.5.1",
        "label": "GT/OS Desktop 1.5.1 (x86_64)",
        "tag": "Архив",
        "current": False,
        "summary": "GT Control Center и Diagnostics, Update Engine с безопасным откатом, GT Security и GT Recovery.",
        "summary_en": "GT Control Center and Diagnostics, Update Engine with safe rollback, GT Security and GT Recovery.",
        "filename": "GTOS-1.5.1-x86_64.iso",
    },
    {
        "id": "1.5",
        "label": "GT/OS Desktop 1.5 (x86_64)",
        "tag": "Архив",
        "current": False,
        "summary": "Магазин с Telegram, Chrome, VLC и другими нужными приложениями; uptime в терминале и доработанная верхняя панель.",
        "summary_en": "Store with Telegram, Chrome, VLC and other essentials; uptime in the terminal and a polished top bar.",
        "filename": "GTOS-1.5-x86_64.iso",
    },
    {
        "id": "1.4",
        "label": "GT/OS Desktop 1.4 (x86_64)",
        "tag": "Архив",
        "current": False,
        "summary": "Пуск Deepin, блокнот с вкладками, шрифты сайта, проводник с избранным, графики в диспетчере и браузер с CSS и закладками.",
        "summary_en": "Deepin-style Start, tabbed notepad, site fonts, file manager with favorites, charts in Task Manager and a browser with CSS and bookmarks.",
        "filename": "GTOS-1.4-x86_64.iso",
    },
    {
        "id": "1.3",
        "label": "GT/OS Desktop 1.3 (x86_64)",
        "tag": "Архив",
        "current": False,
        "summary": "GT Search, Snap Layouts, буфер 2.0, виртуальные столы, Центр обновлений, Storage и конфиденциальность.",
        "summary_en": "GT Search, Snap Layouts, Clipboard 2.0, virtual desktops, Update Center, Storage and privacy.",
        "filename": "GTOS-1.3-x86_64.iso",
    },
    {
        "id": "1.2",
        "label": "GT/OS Desktop 1.2 (x86_64)",
        "tag": "Архив",
        "current": False,
        "summary": "Двенадцать удобств как в Windows: панель задач, Alt+Tab, буфер Win+V, снимки, блокировка, ночной свет и горячие клавиши.",
        "summary_en": "Twelve Windows-style comforts: taskbar, Alt+Tab, Win+V clipboard, screenshots, lock screen, night light and hotkeys.",
        "filename": "GTOS-1.2-x86_64.iso",
    },
    {
        "id": "1.1",
        "label": "GT/OS Desktop 1.1 (x86_64)",
        "tag": "Архив",
        "current": False,
        "summary": "Повседневный стол: установщик на диск, проводник в стиле Windows, параметры, браузер по сети и постоянный том.",
        "summary_en": "An everyday desktop: disk installer, Windows-style file manager, settings, a networked browser and a persistent volume.",
        "filename": "GTOS-1.1-x86_64.iso",
    },
    {
        "id": "1.0",
        "label": "GT/OS Desktop 1.0 (x86_64)",
        "tag": "Архив",
        "current": False,
        "summary": "Первый публичный выпуск: Linux + Qt 6, Пуск, док, терминал, проводник и официальный ISO x86_64.",
        "summary_en": "First public release: Linux + Qt 6, Start, dock, terminal, file manager and the official x86_64 ISO.",
        "filename": "GTOS-1.0-x86_64.iso",
    },
]

CHANGELOG_PATH = DATA / "changelog.json"


def load_changelog() -> list[dict]:
    if not CHANGELOG_PATH.is_file():
        return []
    return json.loads(CHANGELOG_PATH.read_text(encoding="utf-8"))


def localized_changelog(lang: str | None = None) -> list[dict]:
    lang = lang or getattr(g, "lang", "ru")
    out: list[dict] = []
    for e in load_changelog():
        if lang == "en":
            out.append(
                {
                    "version": e["version"],
                    "date": e.get("date_en") or e["date"],
                    "tag": e.get("tag_en") or e["tag"],
                    "title": e.get("title_en") or e["title"],
                    "changes": e.get("changes_en") or e["changes"],
                }
            )
        else:
            out.append(
                {
                    "version": e["version"],
                    "date": e["date"],
                    "tag": e["tag"],
                    "title": e["title"],
                    "changes": e["changes"],
                }
            )
    return out


def localized_post(post: dict, lang: str | None = None) -> dict:
    """Подставить English-поля поста при lang=en."""
    if not post:
        return post
    lang = lang or getattr(g, "lang", "ru")
    if lang != "en":
        return post
    p2 = dict(post)
    for src, dst in (
        ("title_en", "title"),
        ("excerpt_en", "excerpt"),
        ("date_label_en", "date_label"),
        ("body_en", "body"),
    ):
        if p2.get(src):
            p2[dst] = p2[src]
    return p2


# совместимость: старые места ожидают CHANGELOG
CHANGELOG = load_changelog()


def human_size(num: int, en: bool = False) -> str:
    if num <= 0:
        return "—"
    sep = "." if en else ","
    gb_u, mb_u, kb_u = ("GB", "MB", "KB") if en else ("ГБ", "МБ", "КБ")
    mb = num / (1024 * 1024)
    if mb >= 1000:
        gb = num / (1024 * 1024 * 1024)
        return f"{gb:.1f}".replace(".", sep) + f" {gb_u}"
    if mb >= 1:
        return f"{mb:.1f}".replace(".", sep) + f" {mb_u}"
    kb = num / 1024
    return f"{kb:.0f} {kb_u}"


def release_download_url(meta: dict, name: str | None = None) -> str:
    """Ссылка на файл: локально /files/…, на публичном сайте — GitHub Releases."""
    filename = name or meta["filename"]
    if SITE_PUBLIC:
        return f"{GH_RELEASE_DL}/v{meta['id']}/{filename}"
    return f"/files/{filename}"


def release_info(meta: dict) -> dict:
    en = has_app_context() and getattr(g, "lang", "ru") == "en"
    iso = OUT / meta["filename"]
    size = iso.stat().st_size if iso.is_file() else 0
    sha_path = Path(str(iso) + ".sha256")
    sha256 = ""
    if sha_path.is_file():
        sha256 = sha_path.read_text(encoding="utf-8", errors="replace").split()[0].strip()
    elif iso.is_file() and size > 0 and size < 900_000_000:
        # не считаем SHA на лету для огромных файлов без sidecar — только если есть .sha256
        sha256 = ""
    # На публичном сайте ISO лежит в GitHub Releases — всегда «готово» для текущего канала
    ready = size > 0 or SITE_PUBLIC
    if SITE_PUBLIC and size <= 0:
        # размер с локальной сборки недоступен — подпись без ложного «собирается»
        size_label = "GitHub Releases"
        size_bytes_label = ""
    else:
        size_label = human_size(size, en) if size else ("building…" if en else "собирается…")
        size_bytes_label = (
            (f"{size:,} bytes" if en else f"{size:,} байт".replace(",", " ")) if size else ""
        )
    sha_name = sha_path.name if sha_path.is_file() else (meta["filename"] + ".sha256" if SITE_PUBLIC else "")
    localized = {}
    if en:
        localized = {
            "tag": "Current" if meta.get("current") else "Archive",
            "summary": meta.get("summary_en") or meta["summary"],
        }
    return {
        **meta,
        **localized,
        "ready": ready,
        "bytes": size,
        "size_label": size_label,
        "size_bytes_label": size_bytes_label,
        "name": meta["filename"],
        "path": iso,
        "sha256": sha256,
        "sha256_file": sha_name,
        "download_url": release_download_url(meta),
        "sha256_url": release_download_url(meta, sha_name) if sha_name else "",
    }


def all_releases() -> list[dict]:
    return [release_info(r) for r in RELEASES]


def current_release() -> dict:
    for r in all_releases():
        if r.get("current"):
            return r
    return all_releases()[0]


def archives() -> list[dict]:
    return [r for r in all_releases() if not r.get("current")]


@app.route("/")
def home():
    return render_template(
        "home-concept.html",
        page="home",
        title=("GT/OS — official site" if getattr(g, "lang", "ru") == "en" else "GT/OS — официальный сайт"),
        release=current_release(),
        iso=current_release(),
        releases=all_releases(),
    )


@app.route("/concept")
def home_concept():
    """Макет новой главной."""
    return render_template(
        "home-concept.html",
        page="concept",
        title=_title("GT/OS — new home concept", "GT/OS — концепт главной"),
        release=current_release(),
    )


@app.route("/concept-download")
def download_concept():
    """Макет новой страницы «Скачать»."""
    current = current_release()
    return render_template(
        "download-concept.html",
        page="concept-download",
        title=_title("Download GT/OS — concept", "Скачать GT/OS — концепт"),
        release=current,
        releases=all_releases(),
        archives=archives(),
        iso=current,
    )


@app.route("/legacy-home")
def home_legacy():
    """Прежняя главная (index.html)."""
    return render_template(
        "index.html",
        page="home-legacy",
        title="GT/OS — прежняя главная",
        release=current_release(),
        iso=current_release(),
        releases=all_releases(),
    )


@app.route("/product")
def product():
    return render_template(
        "product.html",
        page="product",
        title=("GT/OS — product" if getattr(g, "lang", "ru") == "en" else "GT/OS — продукт"),
        release=current_release(),
    )


@app.route("/download")
def download():
    releases = all_releases()
    current = current_release()
    return render_template(
        "download.html",
        page="download",
        title=("Download GT/OS" if getattr(g, "lang", "ru") == "en" else "Скачать GT/OS"),
        release=current,
        releases=releases,
        archives=archives(),
        iso=current,
    )


@app.route("/changelog")
@app.route("/changes")
def changelog():
    return render_template(
        "changelog.html",
        page="changelog",
        title=_title("GT/OS Changelog", "Список изменений GT/OS"),
        changelog=localized_changelog(),
        release=current_release(),
        promo_image="img/gtos-promo-1.6.2.jpg",
    )


@app.route("/blog")
def blog():
    posts = [localized_post(p) for p in load_blog_posts()]
    return render_template(
        "blog.html",
        page="blog",
        title=_title("GT/OS Blog", "Блог GT/OS"),
        release=current_release(),
        posts=posts,
        featured=posts[0] if posts else None,
    )


@app.route("/blog/<slug>")
def blog_post(slug: str):
    post = get_blog_post(slug)
    if not post:
        abort(404)
    post = localized_post(post)
    cover = post.get("cover") or "img/gtos-promo-1.6.2.jpg"
    return render_template(
        "blog_post.html",
        page="blog",
        title=_title(f"{post['title']} — GT/OS Blog", f"{post['title']} — блог GT/OS"),
        release=current_release(),
        post=post,
        meta_description=post.get("excerpt") or None,
        og_image=abs_static_url(cover),
        og_type="article",
    )


@app.route("/community", methods=["GET", "POST"])
def community():
    db = get_db()
    if request.method == "POST":
        # honeypot
        if (request.form.get("website") or "").strip():
            return redirect(url_for("community"))
        title = clean_text(request.form.get("title", ""), 120)
        author = clean_author(request.form.get("author", ""))
        body = clean_text(request.form.get("body", ""), 4000)
        if len(title) < 4 or len(body) < 8:
            flash(
                _title(
                    "Thread: at least 4 characters in the title and 8 in the body.",
                    "Тема: минимум 4 символа в заголовке и 8 в тексте.",
                ),
                "error",
            )
            return redirect(url_for("community") + "#new")
        now = utc_now()
        cur = db.execute(
            "INSERT INTO threads (title, author, body, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (title, author, body, now, now),
        )
        db.commit()
        flash(
            _title("Thread published — everyone can see it.", "Тема опубликована — её видят все."),
            "ok",
        )
        return redirect(url_for("community_thread", thread_id=cur.lastrowid))

    rows = db.execute(
        """
        SELECT t.*,
               (SELECT COUNT(*) FROM replies r WHERE r.thread_id = t.id) AS reply_count
        FROM threads t
        ORDER BY t.updated_at DESC, t.id DESC
        """
    ).fetchall()
    return render_template(
        "community.html",
        page="community",
        title=_title("GT/OS Community", "Сообщество GT/OS"),
        release=current_release(),
        threads=rows,
    )


@app.route("/community/t/<int:thread_id>", methods=["GET", "POST"])
def community_thread(thread_id: int):
    db = get_db()
    thread = db.execute("SELECT * FROM threads WHERE id = ?", (thread_id,)).fetchone()
    if not thread:
        abort(404)

    if request.method == "POST":
        if (request.form.get("website") or "").strip():
            return redirect(url_for("community_thread", thread_id=thread_id))
        author = clean_author(request.form.get("author", ""))
        body = clean_text(request.form.get("body", ""), 4000)
        if len(body) < 2:
            flash(_title("Write a reply.", "Напишите текст ответа."), "error")
            return redirect(url_for("community_thread", thread_id=thread_id) + "#reply")
        now = utc_now()
        db.execute(
            "INSERT INTO replies (thread_id, author, body, created_at) VALUES (?, ?, ?, ?)",
            (thread_id, author, body, now),
        )
        db.execute("UPDATE threads SET updated_at = ? WHERE id = ?", (now, thread_id))
        db.commit()
        flash(_title("Reply added.", "Ответ добавлен."), "ok")
        return redirect(url_for("community_thread", thread_id=thread_id) + "#replies")

    replies = db.execute(
        "SELECT * FROM replies WHERE thread_id = ? ORDER BY id ASC",
        (thread_id,),
    ).fetchall()
    return render_template(
        "community_thread.html",
        page="community",
        title=_title(
            f"{thread['title']} — GT/OS Community",
            f"{thread['title']} — сообщество GT/OS",
        ),
        release=current_release(),
        thread=thread,
        replies=replies,
    )


@app.route("/gallery")
def gallery():
    return redirect(url_for("blog"))


@app.route("/about")
def about():
    return render_template(
        "about.html",
        page="about",
        title=_title("About GT/OS", "О GT/OS"),
        release=current_release(),
    )


@app.route("/whats-new")
def whats_new():
    return render_template(
        "whats_new.html",
        page="whats-new",
        title=_title("What's new in GT/OS", "Что нового в GT/OS"),
        release=current_release(),
    )


@app.route("/tips")
def tips():
    return render_template(
        "tips.html",
        page="tips",
        title=_title("GT/OS Tips", "Советы GT/OS"),
        release=current_release(),
    )


@app.route("/requirements")
def requirements():
    return render_template(
        "requirements.html",
        page="requirements",
        title=_title("GT/OS system requirements", "Системные требования GT/OS"),
        release=current_release(),
    )


@app.route("/privacy")
def privacy():
    return render_template(
        "privacy.html",
        page="privacy",
        title=_title("GT/OS Privacy", "Конфиденциальность GT/OS"),
        release=current_release(),
    )


@app.route("/accessibility")
def accessibility():
    return render_template(
        "accessibility.html",
        page="accessibility",
        title=_title("GT/OS Accessibility", "Специальные возможности GT/OS"),
        release=current_release(),
    )


@app.route("/support")
def support():
    return render_template(
        "support.html",
        page="support",
        title=_title("GT/OS Support", "Поддержка GT/OS"),
        release=current_release(),
    )


SOURCE_ZIP = "GTOS-source.zip"


def source_archive() -> dict:
    path = OUT / SOURCE_ZIP
    size = path.stat().st_size if path.is_file() else 0
    return {
        "filename": SOURCE_ZIP,
        "ready": size > 0,
        "size_label": human_size(size)
        if size
        else ("not built yet" if _lang() == "en" else "ещё не собран"),
        "bytes": size,
    }


@app.route("/developers")
def developers():
    return render_template(
        "developers.html",
        page="developers",
        title=_title("GT/OS Developers", "Разработчикам GT/OS"),
        release=current_release(),
        source=source_archive(),
    )


@app.route("/files/<path:name>")
def download_file(name: str):
    allowed = {r["filename"] for r in RELEASES}
    allowed |= {r["filename"] + ".sha256" for r in RELEASES}
    allowed.add(SOURCE_ZIP)
    if name not in allowed:
        abort(404)
    path = OUT / name
    if not path.is_file():
        abort(404)
    return send_from_directory(OUT, name, as_attachment=True)


@app.route("/iso/<path:name>")
def iso_file(name: str):
    return download_file(name)


@app.route("/get")
def get_iso():
    rel = current_release()
    if not rel.get("ready"):
        abort(404)
    if SITE_PUBLIC:
        return redirect(rel["download_url"])
    return redirect(url_for("download_file", name=rel["filename"]))


@app.route("/api/store/catalog")
def api_store_catalog():
    data = load_store_catalog()
    q = (request.args.get("q") or "").strip().lower()
    cat = (request.args.get("cat") or "all").strip()
    limit = request.args.get("limit", type=int) or 0
    offset = request.args.get("offset", type=int) or 0
    apps = data.get("apps") or []
    if cat and cat != "all":
        apps = [a for a in apps if a.get("cat") == cat]
    if q:
        apps = [
            a
            for a in apps
            if q in (a.get("name") or "").lower()
            or q in (a.get("id") or "").lower()
            or q in (a.get("desc") or "").lower()
            or q in (a.get("pub") or "").lower()
        ]
    total = len(apps)
    if offset:
        apps = apps[offset:]
    if limit and limit > 0:
        apps = apps[:limit]
    return jsonify(
        {
            "count": total,
            "offset": offset,
            "limit": limit,
            "alpine": data.get("alpine"),
            "categories": data.get("categories") or ["all"],
            "apps": apps,
        }
    )


@app.route("/api/store/app/<app_id>")
def api_store_app(app_id: str):
    data = load_store_catalog()
    for app in data.get("apps") or []:
        if app.get("id") == app_id:
            return jsonify(app)
    abort(404)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5050, debug=False)
