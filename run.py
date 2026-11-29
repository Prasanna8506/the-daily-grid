
from flask import Flask, render_template, abort, request

app = Flask(
    __name__,
    template_folder="frontend/templates",
    static_folder="frontend/static",
    static_url_path="/static"
)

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


@app.context_processor
def inject_categories():
    return {"categories": CATEGORIES}


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/category/<slug>")
def category(slug):
    category_data = CATEGORIES.get(slug)

    if category_data is None:
        abort(404)

    return render_template(
        f"categories/{slug}.html",
        category=category_data
    )


@app.route("/article/<slug>")
def article(slug):
    return render_template(
        "articles/article_detail.html",
        slug=slug
    )


@app.route("/search")
def search():
    query = request.args.get("q", "").strip()

    return render_template(
        "search/results.html",
        query=query
    )


@app.route("/login")
def login():
    return render_template("auth/login.html")


@app.route("/register")
def register():
    return render_template("auth/register.html")


@app.route("/profile")
def profile():
    return render_template("user/profile.html")


@app.route("/bookmarks")
def bookmarks():
    return render_template("user/bookmarks.html")


@app.route("/admin")
def admin_dashboard():
    return render_template("admin/dashboard.html")


ADMIN_PAGES = {
    "articles": "admin/articles.html",
    "create": "admin/create_article.html",
    "edit": "admin/edit_article.html",
    "categories": "admin/categories.html",
    "users": "admin/users.html",
    "comments": "admin/comments.html",
    "media": "admin/media.html",
    "settings": "admin/settings.html"
}


@app.route("/admin/<page>")
def admin_page(page):
    template = ADMIN_PAGES.get(page)

    if template is None:
        abort(404)

    return render_template(template)


@app.route("/<page>")
def static_page(page):
    allowed_pages = {
        "about",
        "contact",
        "privacy",
        "editorial_policy"
    }

    if page not in allowed_pages:
        abort(404)

    return render_template(f"pages/{page}.html")


@app.errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404


if __name__ == "__main__":
    app.run(debug=True)
