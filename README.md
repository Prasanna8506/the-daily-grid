<div align="center">

# THE DAILY GRID

### News without noise.

An independent, fully working news website built with **Flask**.
Stories are collected automatically from public RSS feeds, stored in a database,
and presented in a bold neo-brutalist design — with reader accounts and a complete admin panel.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.x-000000?logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite&logoColor=white)
![RSS](https://img.shields.io/badge/News-RSS%20Powered-FFA500?logo=rss&logoColor=white)
![Status](https://img.shields.io/badge/Status-Working-brightgreen)

</div>

---

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Configuration](#configuration)
- [Admin Panel](#admin-panel)
- [How the News Works](#how-the-news-works)
- [Useful Commands](#useful-commands)
- [Security](#security)
- [Deployment Notes](#deployment-notes)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License](#license)

---

## Overview

**The Daily Grid** is a complete news platform. It pulls headlines from trusted
publishers through RSS, sorts them into six desks, and shows them on a fast,
distinctive website. Readers can search, save stories and create accounts.
Editors manage everything from a built-in admin panel — no code or database
editing required.

The site links readers to each publisher's original article; it does **not**
copy or scrape full articles.

## Features

### For readers
- **Live news feed** — latest stories on the homepage, updated automatically
- **Six category desks** — Global, Indian, Education & Careers, Technology, Business & Finance, Sports
- **Trending section** — most-read stories of the week
- **Search** — find stories by headline, summary or publisher
- **Bookmarks** — save stories as a guest (in the browser) or in your account; guest bookmarks sync when you sign in
- **Reader accounts** — register, sign in, update your name, change your password
- **Newsletter signup** and **contact form**
- **Fully responsive** design with a custom fallback image for broken or missing photos

### For editors (admin panel)
- **Dashboard** with live statistics and feed health
- **Article management** — search, filter, hide, feature, edit
- **Write your own articles** with a headline, subheadline, image and body
- **RSS source manager** — add, enable, disable, delete and refresh feeds on demand
- **User management** — promote, demote or remove accounts
- **Inbox** for contact messages and newsletter subscribers
- **Media library** — upload and manage images
- **Site settings** — change the website name and tagline

### Under the hood
- Background **RSS scheduler** that collects news at start-up and then on a timer
- Automatic **duplicate detection** and removal of old stories
- **Keyword-based category classifier** with each feed's category as the fallback
- Self-upgrading database (new columns are added automatically)

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python, Flask, Flask-Login, Flask-SQLAlchemy |
| Database | SQLite (any SQLAlchemy database also works) |
| News collection | feedparser, APScheduler |
| Frontend | Jinja2 templates, custom CSS, vanilla JavaScript, Bootstrap Icons |
| Configuration | python-dotenv |

## Project Structure

```
the-daily-grid/
├── run.py                    # Flask app: routes, models, RSS collector, admin
├── requirements.txt          # Python dependencies
├── .env.example              # Configuration template
├── frontend/
│   ├── templates/
│   │   ├── base.html         # Shared layout
│   │   ├── index.html        # Homepage
│   │   ├── components/       # Navbar, footer, story card, pagination...
│   │   ├── categories/       # One page per news desk
│   │   ├── articles/         # Article detail page
│   │   ├── search/           # Search & latest-news results
│   │   ├── auth/             # Login and registration
│   │   ├── user/             # Profile and saved stories
│   │   ├── pages/            # About, contact, privacy, editorial policy
│   │   └── admin/            # Admin panel screens
│   └── static/
│       ├── css/              # Design system and page styles
│       ├── js/               # Navigation, search, bookmarks, newsletter, admin
│       ├── img/              # Placeholder image and favicon
│       └── uploads/          # Images uploaded through the admin panel
└── instance/                 # SQLite database (created automatically)
```

## Getting Started

### Requirements
- **Python 3.10 or newer**
- `pip` (comes with Python)

### 1. Get the code

```bash
git clone https://github.com/<your-username>/the-daily-grid.git
cd the-daily-grid
```

### 2. Create a virtual environment and install dependencies

**Windows**
```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

**macOS / Linux**
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Create your configuration file

```bash
# Windows
copy .env.example .env

# macOS / Linux
cp .env.example .env
```

Open `.env` and set a long random `SECRET_KEY` and your admin details
(see [Configuration](#configuration)).

> **Tip:** generate a secret key with
> `python -c "import secrets; print(secrets.token_hex(32))"`

### 4. Run the website

```bash
python run.py
```

Open **http://127.0.0.1:5000** in your browser.

The database, the starter RSS feeds and your admin account are created
automatically the first time you run the app, and the first collection of news
starts immediately.

## Configuration

All settings live in the `.env` file. See `.env.example` for the full list.

| Variable | Description | Default |
|----------|-------------|---------|
| `SECRET_KEY` | Signs login sessions. Keep it private and constant. | random each start |
| `DATABASE_URL` | Database connection string | `sqlite:///the_daily_grid.db` |
| `ADMIN_USERNAME` | Admin display name (created on first run) | — |
| `ADMIN_EMAIL` | Admin sign-in email | — |
| `ADMIN_PASSWORD` | Admin sign-in password | — |
| `RSS_REFRESH_MINUTES` | How often feeds are collected | `30` |
| `ENABLE_SCHEDULER` | Turn automatic collection on or off | `true` |
| `ARTICLE_RETENTION_DAYS` | Remove collected stories older than this (`0` keeps all) | `90` |
| `FEED_TIMEOUT_SECONDS` | Wait time for a publisher's server | `12` |
| `HOST` / `PORT` | Where the server listens | `127.0.0.1` / `5000` |
| `FLASK_DEBUG` | Developer mode — keep `false` in production | `false` |

> **Important:** `.env` and the database are listed in `.gitignore` so your
> secrets and data are never uploaded. Never commit your real `.env` file.

## Admin Panel

Sign in at **`/login`** with the `ADMIN_EMAIL` and `ADMIN_PASSWORD` from your
`.env`, then open **`/admin`**.

| Section | What you can do |
|---------|-----------------|
| **Dashboard** | See article, reader and view counts, feed health and the latest stories |
| **Articles** | Search and filter all stories; feature, hide, edit or delete your own |
| **+ New Article** | Write and publish original stories, or save them as drafts |
| **Categories** | Review the six desks with story and feed counts |
| **RSS Sources** | Add, enable, disable, delete and refresh feeds |
| **Users** | Promote, demote or remove accounts |
| **Messages** | Read contact messages and manage newsletter subscribers |
| **Media** | Upload and manage images (PNG, JPG, GIF, WEBP — up to 5 MB) |
| **Settings** | Change the website name and tagline |

Only accounts with the `admin` role can open these pages.

## How the News Works

1. **Collect** — on start-up and then every `RSS_REFRESH_MINUTES`, each enabled feed is downloaded with a timeout so one slow publisher can never freeze the site.
2. **Clean** — HTML is stripped, tracking parameters are removed from links, the best available image is chosen and duplicates are skipped.
3. **Classify** — stories from general feeds are sorted into a desk by headline keywords; specialist feeds (for example a technology feed) keep their own category.
4. **Publish** — stories appear immediately on the homepage, category pages, search and article pages.
5. **Protect edits** — if an editor changes a collected story, later refreshes will not overwrite it.
6. **Tidy up** — stories older than `ARTICLE_RETENTION_DAYS` are removed (bookmarked and featured stories are kept).

Every story links back to the original publisher.

## Useful Commands

```bash
flask --app run init-db        # Create tables and add the starter RSS feeds
flask --app run refresh-news   # Collect all feeds right now
flask --app run create-admin   # Create or reset the admin from your .env
```

## Security

- Passwords are **hashed** (never stored in plain text)
- **CSRF protection** on every form and API call
- **Login rate limiting** to slow down password guessing
- Uploaded images are **verified by content**, not by file name; SVG is rejected
- All page output is **escaped** to prevent script injection
- Open-redirect protection on the sign-in `next` parameter
- Safe response headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`)

## Deployment Notes

- Use a production server — for example **Waitress** (Windows) or **Gunicorn** (Linux) — instead of the built-in development server.
- Run **one worker process**, so the RSS scheduler does not run twice.
- Set a strong, permanent `SECRET_KEY` and keep `FLASK_DEBUG=false`.
- Serve the site over **HTTPS**.
- **Change the default admin password** immediately after first sign-in.

## Roadmap

- [ ] Email delivery for the newsletter
- [ ] Reader comments
- [ ] Detailed analytics
- [ ] Editable categories
- [ ] PostgreSQL deployment guide

## Contributing

Contributions are welcome.

1. Fork the repository
2. Create a branch: `git checkout -b feature/your-feature`
3. Commit your changes: `git commit -m "Add your feature"`
4. Push the branch: `git push origin feature/your-feature`
5. Open a Pull Request

## License

Add your preferred license here (for example MIT) and include a `LICENSE` file.

---

<div align="center">

**THE DAILY GRID** — Independent journalism. Est. 2026.

</div>
