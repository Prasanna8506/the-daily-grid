"""
THE DAILY GRID - Flask application.

Run with:   python run.py
Open:       http://127.0.0.1:5000

See README.md for setup, configuration and the admin panel.
"""
import os
import re
import sys
import hmac
import uuid
import hashlib
import logging
import secrets
import threading
import urllib.request
from datetime import datetime, timezone, timedelta
from functools import wraps
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urlparse, urlunparse

import feedparser
from flask import (
    Flask, render_template, abort, request, redirect, url_for,
    flash, jsonify, session, g
)
from flask_login import (
    LoginManager, UserMixin, login_user, logout_user,
    login_required, current_user
)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event, inspect, text, func
from sqlalchemy.engine import Engine
from werkzeug.security import generate_password_hash, check_password_hash
from apscheduler.schedulers.background import BackgroundScheduler
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def utcnow():
    """Naive UTC timestamp (what the database stores)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------------------------------------------------------------------
# Application setup
# ---------------------------------------------------------------------

app = Flask(
    __name__,
    template_folder="frontend/templates",
    static_folder="frontend/static",
    static_url_path="/static"
)

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)
logger = logging.getLogger("the_daily_grid")

_secret = os.getenv("SECRET_KEY", "").strip()
if not _secret or _secret.startswith("replace-with") or _secret == "change-this-before-deployment":
    _secret = secrets.token_hex(32)
    logger.warning(
        "SECRET_KEY is not set in .env - using a temporary key. "
        "Sessions will be reset every time the server restarts."
    )

app.config["SECRET_KEY"] = _secret
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
    "DATABASE_URL", "sqlite:///the_daily_grid.db"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}
app.config["RSS_REFRESH_MINUTES"] = max(int(os.getenv("RSS_REFRESH_MINUTES", "30")), 1)
app.config["ARTICLE_RETENTION_DAYS"] = int(os.getenv("ARTICLE_RETENTION_DAYS", "90"))
app.config["FEED_TIMEOUT_SECONDS"] = int(os.getenv("FEED_TIMEOUT_SECONDS", "12"))
app.config["MAX_CONTENT_LENGTH"] = 6 * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)
app.config["UPLOAD_FOLDER"] = os.path.join(BASE_DIR, "frontend", "static", "uploads")
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Please sign in to continue."
login_manager.login_message_category = "info"


@event.listens_for(Engine, "connect")
def _sqlite_pragmas(dbapi_connection, connection_record):
    """Make SQLite friendlier to a web server + background scheduler."""
    if dbapi_connection.__class__.__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()


CATEGORIES = {
    "global": {
        "name": "GLOBAL",
        "title": "The World. Unfiltered.",
        "description": "International news, world politics, diplomacy and global events."
    },
    "indian": {
        "name": "INDIAN",
        "title": "India in Focus.",
        "description": "Indian national news, politics, government and current affairs."
    },
    "education_careers": {
        "name": "EDUCATION & CAREERS",
        "title": "Build Your Future.",
        "description": "Examinations, admissions, scholarships, jobs and career guidance."
    },
    "technology": {
        "name": "TECHNOLOGY",
        "title": "Tomorrow Starts Now.",
        "description": "Artificial intelligence, software, gadgets and digital innovation."
    },
    "business_finance": {
        "name": "BUSINESS & FINANCE",
        "title": "Money. Markets. Power.",
        "description": "Stock markets, economy, companies and financial developments."
    },
    "sports": {
        "name": "SPORTS",
        "title": "Beyond The Game.",
        "description": "Cricket, football, tennis, badminton and global sporting events."
    }
}

DEFAULT_SETTINGS = {
    "site_name": "THE DAILY GRID",
    "site_tagline": "NEWS WITHOUT NOISE.",
}

PLACEHOLDER_IMAGE = "/static/img/placeholder.svg"
ARTICLES_PER_PAGE = 12
ADMIN_PER_PAGE = 25


# ---------------------------------------------------------------------
# Database models
# ---------------------------------------------------------------------

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default="reader", nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    bookmarks = db.relationship(
        "Bookmark", back_populates="user", cascade="all, delete-orphan"
    )

    @property
    def is_admin(self):
        return self.role == "admin"

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class RSSFeed(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    url = db.Column(db.String(1000), unique=True, nullable=False)
    category = db.Column(db.String(40), nullable=False)
    publisher = db.Column(db.String(160), nullable=False)
    enabled = db.Column(db.Boolean, default=True, nullable=False)
    last_checked = db.Column(db.DateTime)
    last_success = db.Column(db.DateTime)
    last_error = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class NewsArticle(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    guid = db.Column(db.String(1200), unique=True, nullable=False)
    slug = db.Column(db.String(300), unique=True, nullable=False, index=True)
    title = db.Column(db.String(500), nullable=False)
    summary = db.Column(db.Text)
    source_url = db.Column(db.String(2000), nullable=False, unique=True)
    image_url = db.Column(db.String(2000))
    publisher = db.Column(db.String(160), nullable=False)
    category = db.Column(db.String(40), nullable=False, index=True)
    published_at = db.Column(db.DateTime, index=True)
    collected_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    is_featured = db.Column(db.Boolean, default=False, nullable=False)

    # Columns added after Day 2 (added automatically to older databases).
    content = db.Column(db.Text)
    author = db.Column(db.String(160))
    status = db.Column(db.String(20), default="published", nullable=False,
                       server_default="published")
    is_manual = db.Column(db.Boolean, default=False, nullable=False,
                          server_default=db.text("0"))
    locked = db.Column(db.Boolean, default=False, nullable=False,
                       server_default=db.text("0"))
    view_count = db.Column(db.Integer, default=0, nullable=False,
                           server_default=db.text("0"))

    bookmarks = db.relationship(
        "Bookmark", back_populates="article", cascade="all, delete-orphan"
    )

    # ---- convenience properties used by the templates ----
    @property
    def url(self):
        return self.source_url

    @property
    def link(self):
        return self.source_url

    @property
    def description(self):
        return self.summary

    @property
    def source(self):
        return self.publisher

    @property
    def category_name(self):
        return CATEGORIES.get(self.category, {}).get("name", (self.category or "").upper())

    @property
    def is_published(self):
        return self.status == "published"

    @property
    def image_original(self):
        return self.image_url or ""

    @property
    def image(self):
        """Card-sized image (falls back to the site placeholder)."""
        return resize_image(self.image_url, 624) if self.image_url else PLACEHOLDER_IMAGE

    @property
    def cover_image(self):
        """Large image for the article page and featured blocks."""
        return resize_image(self.image_url, 976) if self.image_url else PLACEHOLDER_IMAGE

    @property
    def paragraphs(self):
        text_value = (self.content or "").replace("\r\n", "\n").strip()
        if not text_value:
            return []
        return [p.strip() for p in re.split(r"\n\s*\n", text_value) if p.strip()]


class Bookmark(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    article_id = db.Column(db.Integer, db.ForeignKey("news_article.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    user = db.relationship("User", back_populates="bookmarks")
    article = db.relationship("NewsArticle", back_populates="bookmarks")
    __table_args__ = (
        db.UniqueConstraint("user_id", "article_id", name="uq_user_article_bookmark"),
    )


class ContactMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), nullable=False)
    message = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class NewsletterSubscriber(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class SiteSetting(db.Model):
    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.Text, nullable=False, default="")


@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


@login_manager.unauthorized_handler
def unauthorized():
    if request.path.startswith("/api/"):
        return jsonify({"error": "Please sign in first.", "login": url_for("login")}), 401
    flash(login_manager.login_message, login_manager.login_message_category)
    return redirect(url_for("login", next=request.full_path.rstrip("?")))


def ensure_schema():
    """Add columns introduced after the first database was created."""
    insp = inspect(db.engine)
    if "news_article" not in insp.get_table_names():
        return
    existing = {col["name"] for col in insp.get_columns("news_article")}
    false_literal = "0" if db.engine.dialect.name == "sqlite" else "FALSE"
    wanted = {
        "content": "TEXT",
        "author": "VARCHAR(160)",
        "status": "VARCHAR(20) NOT NULL DEFAULT 'published'",
        "is_manual": f"BOOLEAN NOT NULL DEFAULT {false_literal}",
        "locked": f"BOOLEAN NOT NULL DEFAULT {false_literal}",
        "view_count": "INTEGER NOT NULL DEFAULT 0",
    }
    with db.engine.begin() as conn:
        for name, ddl in wanted.items():
            if name not in existing:
                conn.execute(text(f"ALTER TABLE news_article ADD COLUMN {name} {ddl}"))
                logger.info("Database upgraded: added news_article.%s", name)


# ---------------------------------------------------------------------
# RSS utilities
# ---------------------------------------------------------------------

class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        cleaned = data.strip()
        if cleaned:
            self.parts.append(cleaned)

    def text(self):
        return " ".join(self.parts)


def strip_html(value):
    if not value:
        return ""
    parser = TextExtractor()
    try:
        parser.feed(unescape(str(value)))
        return re.sub(r"\s+", " ", parser.text()).strip()
    except Exception:
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(value))).strip()


def normalize_url(url):
    if not url:
        return ""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    # Remove query strings / fragments (tracking parameters) but keep the path.
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path.rstrip("/") or "/", "", "", ""))


def safe_image_url(url):
    """Only allow http(s) images, or images served from this site."""
    url = (url or "").strip()
    if not url:
        return None
    if url.startswith("//"):
        url = "https:" + url
    if url.startswith("/static/"):
        return url
    parsed = urlparse(url)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        return url[:2000]
    return None


def resize_image(url, width):
    """BBC thumbnails are tiny (240px); ask for a larger rendition."""
    if not url:
        return url
    return re.sub(r"(ichef\.bbci\.co\.uk/ace/standard/)\d+(/)", rf"\g<1>{width}\2", url)


def _media_width(item):
    try:
        return int(item.get("width") or 0)
    except (TypeError, ValueError):
        return 0


def entry_image(entry):
    candidates = []
    for item in entry.get("media_content", []) or []:
        url = item.get("url")
        medium = str(item.get("medium", "image"))
        kind = str(item.get("type", "image"))
        if url and medium in ("image", "") and kind.startswith("image"):
            candidates.append((_media_width(item), url))
    if candidates:
        return safe_image_url(max(candidates, key=lambda pair: pair[0])[1])

    thumbs = [
        (_media_width(item), item["url"])
        for item in (entry.get("media_thumbnail", []) or []) if item.get("url")
    ]
    if thumbs:
        return safe_image_url(max(thumbs, key=lambda pair: pair[0])[1])

    for item in entry.get("enclosures", []) or []:
        if item.get("href") and str(item.get("type", "")).startswith("image/"):
            return safe_image_url(item["href"])

    for field in ("summary", "description"):
        value = entry.get(field, "")
        match = re.search(r"""<img[^>]+src=[\"']([^\"']+)[\"']""", str(value), re.I)
        if match:
            return safe_image_url(unescape(match.group(1)))
    for block in entry.get("content", []) or []:
        match = re.search(r"""<img[^>]+src=[\"']([^\"']+)[\"']""", str(block.get("value", "")), re.I)
        if match:
            return safe_image_url(unescape(match.group(1)))
    return None


def entry_date(entry):
    """Publication time of a feed entry, or None when the feed gives none."""
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        parsed = entry.get(key)
        if parsed:
            try:
                value = datetime(*parsed[:6])
                # Some feeds publish times slightly in the future.
                return min(value, utcnow())
            except (TypeError, ValueError):
                pass
    return None


def make_slug(title, guid):
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:160] or "news"
    suffix = hashlib.sha1(guid.encode("utf-8")).hexdigest()[:8]
    return f"{base}-{suffix}"


# Keyword rules for the transparent category classifier.
_CATEGORY_KEYWORDS = [
    ("education_careers", [
        "exam", "exams", "examination", "admission", "admissions", "scholarship",
        "university", "universities", "college", "school", "schools", "student",
        "students", "neet", "jee", "upsc", "cbse", "career", "careers",
        "recruitment", "vacancy", "board result", "teacher", "teachers", "curriculum"
    ]),
    ("technology", [
        "technology", "tech", "artificial intelligence", "ai", "chatgpt", "openai",
        "software", "smartphone", "smartphones", "cyber", "cyberattack", "startup",
        "gadget", "robot", "robots", "google", "microsoft", "apple", "meta", "tesla",
        "chip", "chips", "semiconductor", "internet", "social media", "tiktok",
        "algorithm", "data centre", "data center", "hackers", "app store"
    ]),
    ("business_finance", [
        "stock", "stocks", "shares", "sensex", "nifty", "economy", "economic",
        "business", "finance", "financial", "bank", "banks", "inflation", "rupee",
        "ipo", "earnings", "profit", "tariff", "tariffs", "investors", "gdp",
        "interest rates", "recession", "market", "markets", "oil prices"
    ]),
    ("sports", [
        "cricket", "football", "tennis", "badminton", "olympic", "olympics",
        "world cup", "ipl", "f1", "formula one", "athlete", "athletes",
        "tournament", "premier league", "champions league", "test match",
        "wicket", "batter", "bowler", "goal", "grand slam", "nba", "fifa"
    ]),
    ("indian", [
        "india", "indian", "new delhi", "delhi", "mumbai", "bengaluru", "kolkata",
        "chennai", "modi", "parliament", "lok sabha", "rajya sabha", "bjp",
        "congress party", "supreme court of india"
    ]),
]
_CATEGORY_PATTERNS = [
    (slug, re.compile(r"\b(?:" + "|".join(re.escape(w) for w in words) + r")\b", re.I))
    for slug, words in _CATEGORY_KEYWORDS
]
# Only general-interest feeds are re-classified by keywords. A feed that is
# dedicated to one topic (BBC Technology, BBC Sport...) is trusted as it is.
_GENERAL_FEED_CATEGORIES = {"global", "indian"}


def classify_category(title, summary, fallback):
    """Keyword scoring. The feed's configured category is the fallback."""
    if fallback not in CATEGORIES:
        fallback = "global"
    if fallback not in _GENERAL_FEED_CATEGORIES:
        return fallback
    best_slug, best_score = None, 0
    for slug, pattern in _CATEGORY_PATTERNS:
        score = len(pattern.findall(title or "")) * 3 + min(len(pattern.findall(summary or "")), 2)
        if score > best_score:
            best_slug, best_score = slug, score
    # A headline match (3) or several summary matches are required.
    if best_slug and best_score >= 3:
        # A general "indian" feed already means India - don't relabel it as Indian twice.
        return best_slug
    return fallback


def seed_default_feeds():
    """Add a starter set of public RSS feeds. Admins can edit/disable them."""
    starter_feeds = [
        ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml", "global", "BBC News"),
        ("The Guardian World", "https://www.theguardian.com/world/rss", "global", "The Guardian"),
        ("BBC India", "https://feeds.bbci.co.uk/news/world/asia/india/rss.xml", "indian", "BBC News"),
        ("Indian Express India", "https://indianexpress.com/section/india/feed/", "indian", "The Indian Express"),
        ("BBC Education", "https://feeds.bbci.co.uk/news/education/rss.xml", "education_careers", "BBC News"),
        ("BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml", "technology", "BBC News"),
        ("The Guardian Technology", "https://www.theguardian.com/technology/rss", "technology", "The Guardian"),
        ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml", "business_finance", "BBC News"),
        ("The Guardian Business", "https://www.theguardian.com/business/rss", "business_finance", "The Guardian"),
        ("BBC Sport", "https://feeds.bbci.co.uk/sport/rss.xml", "sports", "BBC Sport"),
        ("ESPN Cricinfo", "https://www.espncricinfo.com/rss/content/story/feeds/0.xml", "sports", "ESPNcricinfo")
    ]
    for name, url, category, publisher in starter_feeds:
        if not RSSFeed.query.filter_by(url=url).first():
            db.session.add(RSSFeed(name=name, url=url, category=category, publisher=publisher))
    db.session.commit()


MAX_FEED_BYTES = 8 * 1024 * 1024


def fetch_feed_bytes(url):
    """Download a feed with a hard timeout (a stuck publisher must not hang the site)."""
    request_obj = urllib.request.Request(url, headers={
        "User-Agent": "TheDailyGrid/1.0 (+RSS news reader)",
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
    })
    with urllib.request.urlopen(request_obj, timeout=app.config["FEED_TIMEOUT_SECONDS"]) as response:
        data = response.read(MAX_FEED_BYTES + 1)
    if len(data) > MAX_FEED_BYTES:
        raise ValueError("Feed is larger than 8 MB.")
    return data


def collect_feed(feed):
    feed.last_checked = utcnow()
    try:
        parsed = feedparser.parse(fetch_feed_bytes(feed.url))
        if parsed.bozo and not parsed.entries:
            raise ValueError(str(parsed.bozo_exception) or "The feed could not be read.")
        added = 0
        updated = 0
        seen_guids = set()
        seen_links = set()

        for entry in parsed.entries:
            title = strip_html(entry.get("title", ""))
            link = normalize_url(entry.get("link", ""))
            if not title or not link:
                continue

            guid = str(entry.get("id") or entry.get("guid") or link).strip()[:1200]
            if guid in seen_guids or link in seen_links:
                continue  # duplicate inside the same feed
            seen_guids.add(guid)
            seen_links.add(link)

            summary = strip_html(entry.get("summary") or entry.get("description") or "")[:1800]
            category = classify_category(title, summary, feed.category)
            published = entry_date(entry)
            image = entry_image(entry)

            article = NewsArticle.query.filter(
                (NewsArticle.guid == guid) | (NewsArticle.source_url == link)
            ).first()

            if article:
                if article.is_manual or article.locked:
                    continue  # never overwrite edits made in the admin panel
                article.title = title[:500]
                if summary:
                    article.summary = summary
                article.image_url = image or article.image_url
                article.publisher = feed.publisher
                article.category = category
                if published:
                    article.published_at = published
                updated += 1
                continue

            slug = make_slug(title, guid)
            if NewsArticle.query.filter_by(slug=slug).first():
                slug = f"{slug}-{hashlib.md5(link.encode()).hexdigest()[:5]}"

            db.session.add(NewsArticle(
                guid=guid,
                slug=slug,
                title=title[:500],
                summary=summary,
                source_url=link,
                image_url=image,
                publisher=feed.publisher,
                category=category,
                published_at=published or utcnow(),
            ))
            added += 1

        feed.last_success = utcnow()
        feed.last_error = None
        db.session.commit()
        return {"feed": feed.name, "added": added, "updated": updated, "error": None}

    except Exception as exc:
        db.session.rollback()
        feed = db.session.get(RSSFeed, feed.id)
        if feed is not None:
            feed.last_checked = utcnow()
            feed.last_error = (str(exc) or exc.__class__.__name__)[:1000]
            db.session.commit()
        logger.warning("RSS feed failed (%s): %s", getattr(feed, "name", "?"), exc)
        return {"feed": getattr(feed, "name", "?"), "added": 0, "updated": 0, "error": str(exc)}


def prune_old_articles():
    """Remove old collected stories so the database does not grow forever."""
    days = app.config["ARTICLE_RETENTION_DAYS"]
    if days <= 0:
        return 0
    cutoff = utcnow() - timedelta(days=days)
    old = NewsArticle.query.filter(
        NewsArticle.is_manual.is_(False),
        NewsArticle.is_featured.is_(False),
        NewsArticle.locked.is_(False),
        NewsArticle.published_at < cutoff,
        ~NewsArticle.bookmarks.any()
    ).all()
    for item in old:
        db.session.delete(item)
    db.session.commit()
    return len(old)


_refresh_lock = threading.Lock()


def refresh_all_feeds():
    """Collect every enabled feed. Returns None if a refresh is already running."""
    if not _refresh_lock.acquire(blocking=False):
        return None
    try:
        results = []
        with app.app_context():
            for feed in RSSFeed.query.filter_by(enabled=True).all():
                results.append(collect_feed(feed))
            try:
                removed = prune_old_articles()
                if removed:
                    logger.info("Removed %s old stories", removed)
            except Exception:
                db.session.rollback()
                logger.exception("Could not prune old stories")
            logger.info(
                "RSS refresh finished: %s new stories, %s feed errors",
                sum(r["added"] for r in results), sum(1 for r in results if r["error"])
            )
        return results
    finally:
        _refresh_lock.release()


def refresh_in_background():
    """Start a refresh without making the visitor wait for it."""
    if _refresh_lock.locked():
        return False
    threading.Thread(target=refresh_all_feeds, name="rss-refresh", daemon=True).start()
    return True


# ---------------------------------------------------------------------
# Security helpers: CSRF protection, headers, login throttling
# ---------------------------------------------------------------------

def csrf_token():
    token = session.get("_csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf"] = token
    return token


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def csrf_protect():
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token") or ""
        expected = session.get("_csrf", "")
        if not expected or not hmac.compare_digest(str(sent), str(expected)):
            abort(400)


@app.after_request
def security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.path.startswith("/admin") or request.path in ("/login", "/register", "/profile"):
        response.headers["Cache-Control"] = "no-store"
    return response


_login_failures = {}
_login_lock = threading.Lock()
LOGIN_WINDOW = timedelta(minutes=15)
LOGIN_MAX_FAILURES = 8


def _login_key(identity):
    return f"{request.remote_addr}|{identity.lower()}"


def login_blocked(identity):
    now = utcnow()
    with _login_lock:
        attempts = [t for t in _login_failures.get(_login_key(identity), []) if now - t < LOGIN_WINDOW]
        _login_failures[_login_key(identity)] = attempts
        return len(attempts) >= LOGIN_MAX_FAILURES


def record_login_failure(identity):
    with _login_lock:
        _login_failures.setdefault(_login_key(identity), []).append(utcnow())


def clear_login_failures(identity):
    with _login_lock:
        _login_failures.pop(_login_key(identity), None)


# ---------------------------------------------------------------------
# Template helpers
# ---------------------------------------------------------------------

def load_settings():
    if "site_settings" not in g:
        data = dict(DEFAULT_SETTINGS)
        try:
            for row in SiteSetting.query.all():
                if row.value:
                    data[row.key] = row.value
        except Exception:
            db.session.rollback()
        g.site_settings = data
    return g.site_settings


class SiteInfo:
    """Site name / tagline with the derived pieces the layout needs."""

    def __init__(self, settings):
        self.name = settings["site_name"].strip() or DEFAULT_SETTINGS["site_name"]
        self.tagline = settings["site_tagline"].strip() or DEFAULT_SETTINGS["site_tagline"]

    @property
    def brand_lines(self):
        words = self.name.upper().split()
        if len(words) >= 3:
            return " ".join(words[:-1]), words[-1]
        if len(words) == 2:
            return words[0], words[1]
        return self.name.upper(), ""

    @property
    def initials(self):
        words = [w for w in self.name.upper().split() if w != "THE"] or self.name.upper().split()
        letters = "".join(w[0] for w in words[:3] if w[0].isalnum())
        return (letters or "DG") + "."


@app.template_filter("timeago")
def timeago(value):
    if not value:
        return ""
    seconds = max(int((utcnow() - value).total_seconds()), 0)
    if seconds < 60:
        return "JUST NOW"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} MIN AGO"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} HOUR{'S' if hours != 1 else ''} AGO"
    days = hours // 24
    if days < 7:
        return f"{days} DAY{'S' if days != 1 else ''} AGO"
    return value.strftime("%d %b %Y").upper()


@app.template_filter("fmt_date")
def fmt_date(value, pattern="%d %b %Y"):
    return value.strftime(pattern).upper() if value else ""


@app.context_processor
def inject_template_globals():
    def latest_headline():
        if "latest_headline" not in g:
            try:
                g.latest_headline = newest(published()).first()
            except Exception:
                db.session.rollback()
                g.latest_headline = None
        return g.latest_headline

    def bookmarked_slugs():
        if "bookmarked_slugs" not in g:
            slugs = set()
            if current_user.is_authenticated:
                rows = db.session.query(NewsArticle.slug).join(
                    Bookmark, Bookmark.article_id == NewsArticle.id
                ).filter(Bookmark.user_id == current_user.id).all()
                slugs = {row[0] for row in rows}
            g.bookmarked_slugs = slugs
        return g.bookmarked_slugs

    def unread_messages():
        try:
            return ContactMessage.query.filter_by(is_read=False).count()
        except Exception:
            db.session.rollback()
            return 0

    return {
        "categories": CATEGORIES,
        "site": SiteInfo(load_settings()),
        "latest_headline": latest_headline,
        "unread_messages": unread_messages,
        "bookmarked_slugs": bookmarked_slugs(),
    }


# ---------------------------------------------------------------------
# Query helpers
# ---------------------------------------------------------------------

def published():
    return NewsArticle.query.filter(NewsArticle.status == "published")


def newest(query):
    return query.order_by(NewsArticle.published_at.desc(), NewsArticle.id.desc())


def like_escape(value):
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def page_number():
    return max(request.args.get("page", 1, type=int) or 1, 1)


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def valid_email(value):
    return bool(value) and len(value) <= 255 and bool(EMAIL_RE.match(value))


def safe_next_url(target):
    if target and target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return None


# ---------------------------------------------------------------------
# Public routes
# ---------------------------------------------------------------------

@app.route("/")
def home():
    latest = newest(published()).limit(9).all()

    week_ago = utcnow() - timedelta(days=7)
    trending = published().filter(NewsArticle.published_at >= week_ago).order_by(
        NewsArticle.view_count.desc(), NewsArticle.published_at.desc()
    ).limit(4).all() or latest[:4]

    category_news = {
        slug: newest(published().filter(NewsArticle.category == slug)).limit(3).all()
        for slug in CATEGORIES
    }
    return render_template(
        "index.html",
        articles=latest,
        news=latest,
        latest_news=latest,
        trending_articles=trending,
        category_news=category_news,
    )


@app.route("/latest")
def latest():
    pagination = newest(published()).paginate(
        page=page_number(), per_page=ARTICLES_PER_PAGE, error_out=False
    )
    return render_template(
        "search/results.html",
        mode="latest",
        query="",
        pagination=pagination,
        results=pagination.items,
        articles=pagination.items,
    )


@app.route("/category/<slug>")
def category(slug):
    category_data = CATEGORIES.get(slug)
    if category_data is None:
        abort(404)
    page = page_number()
    pagination = newest(published().filter(NewsArticle.category == slug)).paginate(
        page=page, per_page=ARTICLES_PER_PAGE, error_out=False
    )
    items = pagination.items
    featured = items[0] if page == 1 and items else None
    grid_articles = items[1:] if featured else items
    return render_template(
        f"categories/{slug}.html",
        category=category_data,
        category_slug=slug,
        articles=grid_articles,
        featured=featured,
        news=items,
        pagination=pagination,
    )


@app.route("/article/<slug>")
def article(slug):
    story = NewsArticle.query.filter_by(slug=slug).first()
    if story is None:
        abort(404)
    if not story.is_published and not (current_user.is_authenticated and current_user.is_admin):
        abort(404)

    if story.is_published:
        NewsArticle.query.filter_by(id=story.id).update(
            {NewsArticle.view_count: NewsArticle.view_count + 1}
        )
        db.session.commit()
        story = db.session.get(NewsArticle, story.id)

    related = newest(published().filter(
        NewsArticle.category == story.category, NewsArticle.id != story.id
    )).limit(3).all()
    return render_template(
        "articles/article_detail.html",
        slug=slug,
        article=story,
        story=story,
        related_articles=related,
    )


@app.route("/search")
def search():
    query = request.args.get("q", "").strip()[:100]
    pagination = None
    results = []
    if query:
        like = f"%{like_escape(query)}%"
        pagination = newest(published().filter(db.or_(
            NewsArticle.title.ilike(like, escape="\\"),
            NewsArticle.summary.ilike(like, escape="\\"),
            NewsArticle.publisher.ilike(like, escape="\\"),
        ))).paginate(page=page_number(), per_page=ARTICLES_PER_PAGE, error_out=False)
        results = pagination.items
    return render_template(
        "search/results.html",
        mode="search",
        query=query,
        pagination=pagination,
        results=results,
        articles=results,
        news=results,
    )


# ---------------------------------------------------------------------
# Authentication and reader routes
# ---------------------------------------------------------------------

_DUMMY_HASH = generate_password_hash("not-a-real-password")


def clean_text(value, limit):
    return re.sub(r"\s+", " ", (value or "")).strip()[:limit]


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("profile"))
    form = {"username": "", "email": ""}
    if request.method == "POST":
        username = clean_text(request.form.get("username"), 70)
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm_password")
        form = {"username": username, "email": email}

        if not username or not email or not password:
            flash("Please complete all required fields.", "error")
        elif len(username) < 2:
            flash("Please enter your name.", "error")
        elif not valid_email(email):
            flash("Please enter a valid email address.", "error")
        elif len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
        elif len(password) > 128:
            flash("Password is too long.", "error")
        elif confirm is not None and confirm != password:
            flash("Passwords do not match.", "error")
        elif User.query.filter(func.lower(User.email) == email).first():
            flash("That email address is already registered. Try signing in.", "error")
        else:
            handle, counter = username, 2
            while User.query.filter(func.lower(User.username) == handle.lower()).first():
                handle = f"{username} {counter}"
                counter += 1
            user = User(username=handle, email=email, role="reader")
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            flash("Your account has been created. Welcome to THE DAILY GRID.", "success")
            return redirect(url_for("profile"))
    return render_template("auth/register.html", form=form)


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("admin_dashboard") if current_user.is_admin else url_for("profile"))
    form = {"email": ""}
    if request.method == "POST":
        identity = (request.form.get("email") or request.form.get("username")
                    or request.form.get("identity") or "").strip()
        password = request.form.get("password") or ""
        form = {"email": identity}

        if login_blocked(identity):
            flash("Too many failed attempts. Please wait a few minutes and try again.", "error")
            return render_template("auth/login.html", form=form), 429

        user = None
        if identity:
            user = User.query.filter(db.or_(
                func.lower(User.email) == identity.lower(),
                func.lower(User.username) == identity.lower()
            )).first()
        valid = check_password_hash(user.password_hash if user else _DUMMY_HASH, password)
        if user and valid:
            clear_login_failures(identity)
            login_user(user)
            flash("Welcome back.", "success")
            next_url = safe_next_url(request.args.get("next"))
            if next_url:
                return redirect(next_url)
            return redirect(url_for("admin_dashboard") if user.is_admin else url_for("profile"))
        record_login_failure(identity)
        flash("Invalid email or password.", "error")
    return render_template("auth/login.html", form=form)


@app.route("/logout", methods=["GET", "POST"])
@login_required
def logout():
    logout_user()
    flash("You have been signed out.", "success")
    return redirect(url_for("home"))


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "update_name":
            name = clean_text(request.form.get("username"), 70)
            if len(name) < 2:
                flash("Please enter your name.", "error")
            elif User.query.filter(
                func.lower(User.username) == name.lower(), User.id != current_user.id
            ).first():
                flash("That name is already in use. Please choose another.", "error")
            else:
                current_user.username = name
                db.session.commit()
                flash("Your name has been updated.", "success")
        elif action == "change_password":
            current = request.form.get("current_password") or ""
            new = request.form.get("new_password") or ""
            if not current_user.check_password(current):
                flash("Your current password is incorrect.", "error")
            elif len(new) < 8 or len(new) > 128:
                flash("New password must contain 8 to 128 characters.", "error")
            else:
                current_user.set_password(new)
                db.session.commit()
                flash("Your password has been changed.", "success")
        return redirect(url_for("profile"))

    bookmark_count = Bookmark.query.filter_by(user_id=current_user.id).count()
    return render_template("user/profile.html", user=current_user, bookmark_count=bookmark_count)


@app.route("/bookmarks")
def bookmarks():
    saved_articles = []
    if current_user.is_authenticated:
        saved_articles = [
            item.article for item in Bookmark.query.filter_by(user_id=current_user.id)
            .order_by(Bookmark.created_at.desc()).all()
            if item.article and item.article.is_published
        ]
    return render_template(
        "user/bookmarks.html",
        articles=saved_articles,
        news=saved_articles,
    )


SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,299}$")


@app.route("/bookmarks/fragment")
def bookmarks_fragment():
    """Cards for the slugs saved in a guest's browser (rendered by the server)."""
    slugs = [s for s in request.args.get("slugs", "").split(",") if SLUG_RE.match(s)][:100]
    found = {a.slug: a for a in published().filter(NewsArticle.slug.in_(slugs)).all()} if slugs else {}
    ordered = [found[s] for s in reversed(slugs) if s in found]
    return render_template("components/card_list.html", articles=ordered)


@app.route("/api/bookmark/<slug>", methods=["POST"])
@login_required
def api_toggle_bookmark(slug):
    story = NewsArticle.query.filter_by(slug=slug).first()
    if story is None or not story.is_published:
        return jsonify({"error": "Story not found."}), 404
    saved = Bookmark.query.filter_by(user_id=current_user.id, article_id=story.id).first()
    if saved:
        db.session.delete(saved)
        state = False
    else:
        db.session.add(Bookmark(user_id=current_user.id, article_id=story.id))
        state = True
    db.session.commit()
    return jsonify({"bookmarked": state})


@app.route("/api/bookmarks/sync", methods=["POST"])
@login_required
def api_sync_bookmarks():
    """Move bookmarks saved in the browser (before sign-in) into the account."""
    payload = request.get_json(silent=True) or {}
    slugs = [s for s in (payload.get("slugs") or []) if isinstance(s, str) and SLUG_RE.match(s)][:200]
    added = 0
    for story in (published().filter(NewsArticle.slug.in_(slugs)).all() if slugs else []):
        if not Bookmark.query.filter_by(user_id=current_user.id, article_id=story.id).first():
            db.session.add(Bookmark(user_id=current_user.id, article_id=story.id))
            added += 1
    db.session.commit()
    return jsonify({"added": added})


@app.route("/newsletter", methods=["POST"])
def newsletter_subscribe():
    payload = request.get_json(silent=True) or request.form
    email = (payload.get("email") or "").strip().lower()
    if not valid_email(email):
        return jsonify({"ok": False, "message": "PLEASE ENTER A VALID EMAIL ADDRESS."}), 400
    if NewsletterSubscriber.query.filter(func.lower(NewsletterSubscriber.email) == email).first():
        return jsonify({"ok": True, "message": "YOU ARE ALREADY SUBSCRIBED. THANK YOU!"})
    db.session.add(NewsletterSubscriber(email=email))
    db.session.commit()
    return jsonify({"ok": True, "message": "THANK YOU! YOU ARE NOW SUBSCRIBED."})


@app.route("/contact", methods=["GET", "POST"])
def contact():
    form = {"name": "", "email": "", "message": ""}
    if request.method == "POST":
        name = clean_text(request.form.get("name"), 120)
        email = (request.form.get("email") or "").strip().lower()
        message = (request.form.get("message") or "").strip()[:5000]
        form = {"name": name, "email": email, "message": message}
        if not name or not email or not message:
            flash("Please complete all fields.", "error")
        elif not valid_email(email):
            flash("Please enter a valid email address.", "error")
        else:
            db.session.add(ContactMessage(name=name, email=email, message=message))
            db.session.commit()
            flash("Thank you. Your message has been sent to our editorial team.", "success")
            return redirect(url_for("contact"))
    return render_template("pages/contact.html", form=form)


@app.route("/<page>")
def static_page(page):
    allowed_pages = {"about", "privacy", "editorial_policy"}
    if page not in allowed_pages:
        abort(404)
    return render_template(f"pages/{page}.html")


# ---------------------------------------------------------------------
# Admin routes: all protected by authenticated admin role
# ---------------------------------------------------------------------

def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def admin_back(default_endpoint, **values):
    """Return to the page the admin came from (only ever inside /admin)."""
    target = safe_next_url(request.form.get("next"))
    if target and target.startswith("/admin"):
        return redirect(target)
    return redirect(url_for(default_endpoint, **values))


@app.route("/admin")
@admin_required
def admin_dashboard():
    stats = {
        "total_articles": NewsArticle.query.count(),
        "total_readers": User.query.filter(User.role != "admin").count(),
        "page_views": db.session.query(func.coalesce(func.sum(NewsArticle.view_count), 0)).scalar() or 0,
        "drafts": NewsArticle.query.filter_by(status="draft").count(),
        "total_users": User.query.count(),
        "total_feeds": RSSFeed.query.count(),
        "active_feeds": RSSFeed.query.filter_by(enabled=True).count(),
        "failed_feeds": RSSFeed.query.filter(
            RSSFeed.enabled.is_(True), RSSFeed.last_error.isnot(None)
        ).count(),
        "unread_messages": ContactMessage.query.filter_by(is_read=False).count(),
        "subscribers": NewsletterSubscriber.query.count(),
        "media_files": len(list_uploads()),
    }
    latest_articles = NewsArticle.query.order_by(
        NewsArticle.collected_at.desc(), NewsArticle.id.desc()
    ).limit(10).all()
    return render_template("admin/dashboard.html", stats=stats, latest_articles=latest_articles)


# ---- articles --------------------------------------------------------

@app.route("/admin/articles")
@admin_required
def admin_articles():
    query = NewsArticle.query
    term = request.args.get("q", "").strip()[:100]
    category_filter = request.args.get("category", "")
    status_filter = request.args.get("status", "")
    if term:
        like = f"%{like_escape(term)}%"
        query = query.filter(db.or_(
            NewsArticle.title.ilike(like, escape="\\"),
            NewsArticle.publisher.ilike(like, escape="\\"),
        ))
    if category_filter in CATEGORIES:
        query = query.filter(NewsArticle.category == category_filter)
    if status_filter in ("published", "draft"):
        query = query.filter(NewsArticle.status == status_filter)
    elif status_filter == "featured":
        query = query.filter(NewsArticle.is_featured.is_(True))
    elif status_filter == "manual":
        query = query.filter(NewsArticle.is_manual.is_(True))
    pagination = newest(query).paginate(page=page_number(), per_page=ADMIN_PER_PAGE, error_out=False)
    return render_template(
        "admin/articles.html",
        pagination=pagination,
        articles=pagination.items,
        filters={"q": term, "category": category_filter, "status": status_filter},
    )


def read_article_form(editing=None):
    form = request.form
    data = {
        "title": clean_text(form.get("title"), 500),
        "subtitle": clean_text(form.get("subtitle"), 1800),
        "category": (form.get("category") or "").strip(),
        "image_url": (form.get("image_url") or "").strip(),
        "content": (form.get("content") or "").strip(),
        "author": clean_text(form.get("author"), 160),
        "status": "draft" if form.get("status") == "draft" else "published",
        "is_featured": form.get("is_featured") == "on",
    }
    errors = []
    if not data["title"]:
        errors.append("Please enter a headline.")
    if data["category"] not in CATEGORIES:
        errors.append("Please choose a category.")
    if data["image_url"] and not safe_image_url(data["image_url"]):
        errors.append("The image URL must start with http:// or https:// (or /static/).")
    if (editing is None or editing.is_manual) and not data["content"]:
        errors.append("Please write the article content.")
    return data, errors


@app.route("/admin/create", methods=["GET", "POST"])
@admin_required
def admin_create_article():
    form = {"status": "published"}
    if request.method == "POST":
        form, errors = read_article_form()
        if errors:
            for message in errors:
                flash(message, "error")
        else:
            guid = f"manual-{uuid.uuid4().hex}"
            slug = make_slug(form["title"], guid)
            story = NewsArticle(
                guid=guid,
                slug=slug,
                title=form["title"],
                summary=form["subtitle"],
                content=form["content"],
                source_url=f"/article/{slug}",
                image_url=safe_image_url(form["image_url"]),
                publisher=form["author"] or SiteInfo(load_settings()).name,
                author=form["author"],
                category=form["category"],
                published_at=utcnow(),
                status=form["status"],
                is_featured=form["is_featured"],
                is_manual=True,
                locked=True,
            )
            db.session.add(story)
            db.session.commit()
            flash("Article saved.", "success")
            return redirect(url_for("admin_edit_article", article_id=story.id))
    return render_template("admin/create_article.html", form=form, article=None)


@app.route("/admin/edit")
@admin_required
def admin_edit_redirect():
    return redirect(url_for("admin_articles"))


@app.route("/admin/edit/<int:article_id>", methods=["GET", "POST"])
@admin_required
def admin_edit_article(article_id):
    story = db.session.get(NewsArticle, article_id)
    if story is None:
        abort(404)
    form = {
        "title": story.title, "subtitle": story.summary or "", "category": story.category,
        "image_url": story.image_url or "", "content": story.content or "",
        "author": story.author or "", "status": story.status,
        "is_featured": story.is_featured,
    }
    if request.method == "POST":
        form, errors = read_article_form(story)
        if errors:
            for message in errors:
                flash(message, "error")
        else:
            story.title = form["title"]
            story.summary = form["subtitle"]
            story.category = form["category"]
            story.image_url = safe_image_url(form["image_url"])
            story.status = form["status"]
            story.is_featured = form["is_featured"]
            if story.is_manual:
                story.content = form["content"]
                story.author = form["author"]
                story.publisher = form["author"] or SiteInfo(load_settings()).name
            else:
                story.locked = True  # keep the editor's changes on the next RSS refresh
            db.session.commit()
            flash("Article updated.", "success")
            return redirect(url_for("admin_edit_article", article_id=story.id))
    return render_template("admin/edit_article.html", form=form, article=story)


@app.route("/admin/articles/<int:article_id>/<action>", methods=["POST"])
@admin_required
def admin_article_action(article_id, action):
    story = db.session.get(NewsArticle, article_id)
    if story is None:
        abort(404)
    if action == "feature":
        story.is_featured = not story.is_featured
        flash("Story marked as featured." if story.is_featured else "Story is no longer featured.", "success")
    elif action == "status":
        story.status = "draft" if story.is_published else "published"
        flash("Story published." if story.is_published else "Story hidden from the website.", "success")
    elif action == "delete":
        if not story.is_manual:
            flash("Collected RSS stories cannot be deleted (they would be collected again). "
                  "Hide the story instead.", "error")
            return admin_back("admin_articles")
        db.session.delete(story)
        flash("Article deleted.", "success")
    else:
        abort(404)
    db.session.commit()
    return admin_back("admin_articles")


# ---- categories ------------------------------------------------------

@app.route("/admin/categories")
@admin_required
def admin_categories():
    story_counts = dict(db.session.query(NewsArticle.category, func.count(NewsArticle.id))
                        .filter(NewsArticle.status == "published").group_by(NewsArticle.category).all())
    feed_counts = dict(db.session.query(RSSFeed.category, func.count(RSSFeed.id))
                       .group_by(RSSFeed.category).all())
    return render_template("admin/categories.html", story_counts=story_counts, feed_counts=feed_counts)


# ---- RSS feeds -------------------------------------------------------

def collect_feed_by_id(feed_id):
    with app.app_context():
        feed = db.session.get(RSSFeed, feed_id)
        if feed:
            collect_feed(feed)


@app.route("/admin/feeds", methods=["GET", "POST"])
@admin_required
def admin_feeds():
    if request.method == "POST":
        name = clean_text(request.form.get("name"), 160)
        url = (request.form.get("url") or "").strip()
        category = (request.form.get("category") or "").strip()
        publisher = clean_text(request.form.get("publisher"), 160)
        parsed_url = urlparse(url)
        if not all([name, url, category, publisher]):
            flash("Complete all feed fields.", "error")
        elif category not in CATEGORIES:
            flash("Choose a valid category.", "error")
        elif parsed_url.scheme not in ("http", "https") or not parsed_url.netloc:
            flash("Feed URL must start with http:// or https://.", "error")
        elif len(url) > 1000:
            flash("Feed URL is too long.", "error")
        elif RSSFeed.query.filter_by(url=url).first():
            flash("That RSS feed already exists.", "error")
        else:
            feed = RSSFeed(name=name, url=url, category=category, publisher=publisher)
            db.session.add(feed)
            db.session.commit()
            threading.Thread(target=collect_feed_by_id, args=(feed.id,), daemon=True).start()
            flash("RSS feed added. Its stories are being collected now - reload in a moment.", "success")
        return redirect(url_for("admin_feeds"))

    feeds = RSSFeed.query.order_by(RSSFeed.name.asc()).all()
    return render_template("admin/rss_sources.html", feeds=feeds)


@app.route("/admin/feeds/<int:feed_id>/toggle", methods=["POST"])
@admin_required
def toggle_feed(feed_id):
    feed = db.session.get(RSSFeed, feed_id)
    if not feed:
        abort(404)
    feed.enabled = not feed.enabled
    db.session.commit()
    flash("RSS feed status updated.", "success")
    return redirect(url_for("admin_feeds"))


@app.route("/admin/feeds/<int:feed_id>/delete", methods=["POST"])
@admin_required
def delete_feed(feed_id):
    feed = db.session.get(RSSFeed, feed_id)
    if not feed:
        abort(404)
    db.session.delete(feed)
    db.session.commit()
    flash("RSS feed removed. Stories already collected stay on the website.", "success")
    return redirect(url_for("admin_feeds"))


@app.route("/admin/feeds/refresh", methods=["POST"])
@admin_required
def admin_refresh_feeds():
    if refresh_in_background():
        flash("RSS refresh started. New stories will appear within a minute - "
              "reload this page to see the result.", "success")
    else:
        flash("A refresh is already running. Please wait a moment.", "info")
    return admin_back("admin_feeds")


# ---- users -----------------------------------------------------------

@app.route("/admin/users")
@admin_required
def admin_users():
    users = User.query.order_by(User.created_at.desc()).all()
    counts = dict(db.session.query(Bookmark.user_id, func.count(Bookmark.id)).group_by(Bookmark.user_id).all())
    return render_template("admin/users.html", users=users, bookmark_counts=counts)


@app.route("/admin/users/<int:user_id>/role", methods=["POST"])
@admin_required
def admin_user_role(user_id):
    user = db.session.get(User, user_id)
    if not user:
        abort(404)
    role = request.form.get("role")
    if user.id == current_user.id:
        flash("You cannot change your own role.", "error")
    elif role not in ("admin", "reader"):
        flash("Invalid role.", "error")
    else:
        user.role = role
        db.session.commit()
        flash(f"{user.username} is now {'an administrator' if role == 'admin' else 'a reader'}.", "success")
    return redirect(url_for("admin_users"))


@app.route("/admin/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def admin_user_delete(user_id):
    user = db.session.get(User, user_id)
    if not user:
        abort(404)
    if user.id == current_user.id:
        flash("You cannot delete your own account.", "error")
    else:
        db.session.delete(user)
        db.session.commit()
        flash("User deleted.", "success")
    return redirect(url_for("admin_users"))


# ---- messages & subscribers -----------------------------------------

@app.route("/admin/messages")
@admin_required
def admin_messages():
    messages = ContactMessage.query.order_by(ContactMessage.created_at.desc()).limit(200).all()
    subscribers = NewsletterSubscriber.query.order_by(NewsletterSubscriber.created_at.desc()).limit(500).all()
    return render_template("admin/messages.html", messages=messages, subscribers=subscribers)


@app.route("/admin/comments")
@admin_required
def admin_comments_redirect():
    return redirect(url_for("admin_messages"))


@app.route("/admin/messages/<int:message_id>/<action>", methods=["POST"])
@admin_required
def admin_message_action(message_id, action):
    item = db.session.get(ContactMessage, message_id)
    if not item:
        abort(404)
    if action == "read":
        item.is_read = not item.is_read
    elif action == "delete":
        db.session.delete(item)
        flash("Message deleted.", "success")
    else:
        abort(404)
    db.session.commit()
    return redirect(url_for("admin_messages"))


@app.route("/admin/subscribers/<int:subscriber_id>/delete", methods=["POST"])
@admin_required
def admin_subscriber_delete(subscriber_id):
    item = db.session.get(NewsletterSubscriber, subscriber_id)
    if not item:
        abort(404)
    db.session.delete(item)
    db.session.commit()
    flash("Subscriber removed.", "success")
    return redirect(url_for("admin_messages"))


# ---- media library ---------------------------------------------------

UPLOAD_NAME_RE = re.compile(r"^[a-f0-9]{32}\.(png|jpg|gif|webp)$")


def detect_image_type(data):
    """Identify an image from its first bytes (never trust the file name)."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def list_uploads():
    folder = app.config["UPLOAD_FOLDER"]
    items = []
    try:
        for name in os.listdir(folder):
            if UPLOAD_NAME_RE.match(name):
                stat = os.stat(os.path.join(folder, name))
                items.append({
                    "name": name,
                    "url": f"/static/uploads/{name}",
                    "size_kb": max(round(stat.st_size / 1024), 1),
                    "uploaded": datetime.fromtimestamp(stat.st_mtime, timezone.utc).replace(tzinfo=None),
                })
    except OSError:
        pass
    return sorted(items, key=lambda item: item["uploaded"], reverse=True)


@app.route("/admin/media", methods=["GET", "POST"])
@admin_required
def admin_media():
    if request.method == "POST":
        upload = request.files.get("image")
        if not upload or not upload.filename:
            flash("Choose an image to upload.", "error")
        else:
            data = upload.read(5 * 1024 * 1024 + 1)
            kind = detect_image_type(data)
            if len(data) > 5 * 1024 * 1024:
                flash("Images must be smaller than 5 MB.", "error")
            elif kind is None:
                flash("Only PNG, JPG, GIF and WEBP images can be uploaded.", "error")
            else:
                name = f"{uuid.uuid4().hex}.{kind}"
                with open(os.path.join(app.config["UPLOAD_FOLDER"], name), "wb") as handle:
                    handle.write(data)
                flash("Image uploaded. Copy its URL to use it in an article.", "success")
        return redirect(url_for("admin_media"))
    return render_template("admin/media.html", files=list_uploads())


@app.route("/admin/media/<name>/delete", methods=["POST"])
@admin_required
def admin_media_delete(name):
    if not UPLOAD_NAME_RE.match(name):
        abort(404)
    path = os.path.join(app.config["UPLOAD_FOLDER"], name)
    if os.path.isfile(path):
        os.remove(path)
        flash("Image deleted.", "success")
    return redirect(url_for("admin_media"))


# ---- settings --------------------------------------------------------

@app.route("/admin/settings", methods=["GET", "POST"])
@admin_required
def admin_settings():
    if request.method == "POST":
        name = clean_text(request.form.get("site_name"), 60)
        tagline = clean_text(request.form.get("site_tagline"), 80)
        if not name or not tagline:
            flash("Website name and tagline cannot be empty.", "error")
        else:
            for key, value in (("site_name", name), ("site_tagline", tagline)):
                row = db.session.get(SiteSetting, key)
                if row:
                    row.value = value
                else:
                    db.session.add(SiteSetting(key=key, value=value))
            db.session.commit()
            flash("Settings saved.", "success")
        return redirect(url_for("admin_settings"))
    return render_template("admin/settings.html")


# ---------------------------------------------------------------------
# JSON API
# ---------------------------------------------------------------------

@app.route("/api/news")
def api_news():
    category_filter = request.args.get("category", "").strip()
    limit = min(max(request.args.get("limit", 30, type=int), 1), 100)
    query = published()
    if category_filter:
        if category_filter not in CATEGORIES:
            return jsonify({"error": "Unknown category"}), 400
        query = query.filter(NewsArticle.category == category_filter)
    stories = newest(query).limit(limit).all()
    return jsonify({
        "articles": [{
            "id": a.id,
            "slug": a.slug,
            "title": a.title,
            "summary": a.summary,
            "publisher": a.publisher,
            "category": a.category,
            "published_at": a.published_at.isoformat() if a.published_at else None,
            "image_url": a.image_url,
            "source_url": a.source_url,
        } for a in stories]
    })


# ---------------------------------------------------------------------
# Error pages
# ---------------------------------------------------------------------

def render_error(code, title, message):
    wants_json = request.path.startswith("/api/") or request.path == "/newsletter"
    if wants_json:
        return jsonify({"ok": False, "error": message, "message": message.upper()}), code
    try:
        return render_template(
            "404.html", error_code=code, error_title=title, error_message=message
        ), code
    except Exception:  # never let the error page itself crash
        logger.exception("Could not render the error page")
        return f"{code} - {title}", code


@app.errorhandler(400)
def bad_request(error):
    return render_error(400, "BAD REQUEST.",
                        "Your session expired or the request was invalid. "
                        "Please go back, refresh the page and try again.")


@app.errorhandler(403)
def forbidden(error):
    return render_error(403, "ACCESS DENIED.", "You do not have permission to open this page.")


@app.errorhandler(404)
def not_found(error):
    return render_error(404, "PAGE NOT FOUND.",
                        "Looks like this story hasn't made it to our newsroom.")


@app.errorhandler(405)
def method_not_allowed(error):
    return render_error(405, "NOT ALLOWED.", "This page does not accept that kind of request.")


@app.errorhandler(413)
def too_large(error):
    if request.path.startswith("/admin/media"):
        flash("That file is too large. Images must be smaller than 5 MB.", "error")
        return redirect(url_for("admin_media"))
    return render_error(413, "FILE TOO LARGE.", "The file you sent is too large.")


@app.errorhandler(500)
def server_error(error):
    db.session.rollback()
    return render_error(500, "SOMETHING WENT WRONG.",
                        "An unexpected error occurred. Please try again in a moment.")


# ---------------------------------------------------------------------
# Start-up, CLI commands and the RSS scheduler
# ---------------------------------------------------------------------

def ensure_admin():
    """Create the first administrator from .env if no admin exists yet."""
    if User.query.filter_by(role="admin").first():
        return
    username = (os.getenv("ADMIN_USERNAME") or "").strip()
    email = (os.getenv("ADMIN_EMAIL") or "").strip().lower()
    password = os.getenv("ADMIN_PASSWORD") or ""
    if not (username and email and password) or password.startswith("replace-with"):
        logger.warning("No administrator exists. Set ADMIN_USERNAME, ADMIN_EMAIL and "
                       "ADMIN_PASSWORD in .env, then restart.")
        return
    existing = User.query.filter(db.or_(
        func.lower(User.username) == username.lower(), func.lower(User.email) == email
    )).first()
    user = existing or User(username=username, email=email)
    user.role = "admin"
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    logger.info("Administrator account ready: %s", user.email)


def bootstrap():
    with app.app_context():
        db.create_all()
        ensure_schema()
        if RSSFeed.query.count() == 0:
            seed_default_feeds()
        ensure_admin()


@app.cli.command("init-db")
def init_db_command():
    """Create database tables and insert starter RSS sources."""
    bootstrap()
    print("Database initialized and starter RSS feeds added.")


@app.cli.command("refresh-news")
def refresh_news_command():
    """Fetch all enabled RSS feeds now."""
    bootstrap()
    results = refresh_all_feeds() or []
    for result in results:
        print(result)
    print(f"Finished. New stories: {sum(r['added'] for r in results)}")


@app.cli.command("create-admin")
def create_admin_command():
    """Create (or promote) the administrator using the values in .env."""
    username = os.getenv("ADMIN_USERNAME")
    email = os.getenv("ADMIN_EMAIL")
    password = os.getenv("ADMIN_PASSWORD")
    if not all([username, email, password]):
        raise SystemExit("Set ADMIN_USERNAME, ADMIN_EMAIL and ADMIN_PASSWORD in your .env file first.")
    bootstrap()
    existing = User.query.filter(db.or_(
        func.lower(User.username) == username.lower(), func.lower(User.email) == email.lower()
    )).first()
    if existing:
        existing.role = "admin"
        existing.set_password(password)
        db.session.commit()
        print("Existing user promoted/updated as administrator.")
        return
    user = User(username=username, email=email.lower(), role="admin")
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    print("Administrator account created.")


_scheduler = None
_scheduler_lock = threading.Lock()


def start_scheduler():
    """Collect the RSS feeds immediately and then every RSS_REFRESH_MINUTES."""
    global _scheduler
    if os.getenv("ENABLE_SCHEDULER", "true").lower() != "true":
        return
    with _scheduler_lock:
        if _scheduler is not None:
            return
        scheduler = BackgroundScheduler(daemon=True)
        scheduler.add_job(
            refresh_all_feeds,
            "interval",
            minutes=app.config["RSS_REFRESH_MINUTES"],
            id="rss_refresh",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=300,
            next_run_time=datetime.now(timezone.utc),  # first collection right away
        )
        scheduler.start()
        _scheduler = scheduler
        logger.info("RSS scheduler started (every %s minutes).", app.config["RSS_REFRESH_MINUTES"])


@app.before_request
def _start_scheduler_once():
    # Also covers `flask run` / WSGI servers, where the __main__ block below never runs.
    if not getattr(app, "_scheduler_checked", False):
        app._scheduler_checked = True
        start_scheduler()


bootstrap()


if __name__ == "__main__":
    start_scheduler()
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    print(f"\n  THE DAILY GRID is running at http://{host}:{port}\n")
    app.run(host=host, port=port, debug=debug, use_reloader=False)
