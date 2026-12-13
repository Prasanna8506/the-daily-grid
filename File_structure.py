
import os

structure = {
    "MY-NEWS": {
        "run.py": None,
        "requirements.txt": None,
        ".gitignore": None,
        "README.md": None,

        "frontend": {
            "templates": {
                "base.html": None,
                "index.html": None,
                "404.html": None,

                "components": {
                    "navbar.html": None,
                    "footer.html": None,
                    "breaking_news.html": None,
                    "article_card.html": None,
                    "trending_news.html": None,
                    "newsletter.html": None,
                },

                "categories": {
                    "global.html": None,
                    "indian.html": None,
                    "education_careers.html": None,
                    "technology.html": None,
                    "business_finance.html": None,
                    "sports.html": None,
                },

                "articles": {
                    "article_detail.html": None,
                },

                "pages": {
                    "about.html": None,
                    "contact.html": None,
                    "privacy.html": None,
                    "editorial_policy.html": None,
                },

                "auth": {
                    "login.html": None,
                    "register.html": None,
                },

                "user": {
                    "profile.html": None,
                    "bookmarks.html": None,
                },

                "search": {
                    "results.html": None,
                },

                "admin": {
                    "base.html": None,
                    "dashboard.html": None,
                    "articles.html": None,
                    "create_article.html": None,
                    "edit_article.html": None,
                    "categories.html": None,
                    "users.html": None,
                    "comments.html": None,
                    "media.html": None,
                    "settings.html": None,
                },
            },

            "static": {
                "css": {
                    "variables.css": None,
                    "reset.css": None,
                    "typography.css": None,
                    "global.css": None,
                    "layout.css": None,
                    "components.css": None,
                    "navbar.css": None,
                    "footer.css": None,
                    "homepage.css": None,
                    "article.css": None,
                    "category.css": None,
                    "search.css": None,
                    "auth.css": None,
                    "user.css": None,
                    "admin.css": None,
                    "responsive.css": None,
                },

                "js": {
                    "main.js": None,
                    "navbar.js": None,
                    "search.js": None,
                    "bookmarks.js": None,
                    "newsletter.js": None,
                    "admin.js": None,
                },

                "images": {
                    "logo": {},
                    "articles": {},
                    "authors": {},
                    "placeholders": {},
                },
            },
        },

        "docs": {
            "design_system.md": None,
        },
    },
}


def create_structure(base_path, structure):
    for name, content in structure.items():

        path = os.path.join(base_path, name)

        if content is None:
            # Create file
            open(path, "a").close()
            print("File created:", path)

        else:
            # Create folder
            os.makedirs(path, exist_ok=True)
            print("Folder created:", path)

            create_structure(path, content)


if __name__ == "__main__":
    create_structure(".", structure)

    print("\nMY-NEWS project structure created successfully!")
