
document.addEventListener("DOMContentLoaded", () => {
    const STORAGE_KEY = "dailyGridBookmarks";
    const isAuth = document.body.dataset.auth === "true";
    const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";

    /* ---------- browser storage (visitors who are not signed in) ---------- */

    function getLocal() {
        try {
            const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
            return Array.isArray(saved) ? saved : [];
        } catch {
            return [];
        }
    }

    function saveLocal(list) {
        try {
            localStorage.setItem(STORAGE_KEY, JSON.stringify(list));
        } catch {
            /* storage unavailable (private mode) - bookmarks just won't persist */
        }
    }

    /* ---------- shared helpers ---------- */

    function paint(slug, active) {
        document.querySelectorAll("[data-bookmark]").forEach(button => {
            if (button.dataset.bookmark !== slug) return;
            button.classList.toggle("active", active);
            button.setAttribute("aria-pressed", String(active));
            button.innerHTML = active
                ? '<i class="bi bi-bookmark-fill"></i>'
                : '<i class="bi bi-bookmark"></i>';
        });
    }

    function paintAllFromLocal() {
        const saved = getLocal();
        document.querySelectorAll("[data-bookmark]").forEach(button => {
            paint(button.dataset.bookmark, saved.includes(button.dataset.bookmark));
        });
    }

    function updateEmptyMessage() {
        const list = document.querySelector("[data-bookmarks-page]");
        const empty = document.querySelector("[data-bookmarks-empty]");
        if (!list || !empty) return;
        empty.style.display = list.querySelector(".article-card") ? "none" : "";
    }

    function removeFromBookmarksPage(slug) {
        const list = document.querySelector("[data-bookmarks-page]");
        if (!list) return;
        list.querySelectorAll("[data-bookmark]").forEach(button => {
            if (button.dataset.bookmark === slug) {
                button.closest(".article-card")?.remove();
            }
        });
        updateEmptyMessage();
    }

    /* ---------- toggling ---------- */

    async function toggleOnServer(slug) {
        const response = await fetch("/api/bookmark/" + encodeURIComponent(slug), {
            method: "POST",
            headers: { "X-CSRF-Token": csrf, "Accept": "application/json" },
            credentials: "same-origin"
        });

        if (response.status === 401) {
            window.location.href = "/login?next=" + encodeURIComponent(window.location.pathname);
            return;
        }
        if (!response.ok) throw new Error("Bookmark request failed");

        const data = await response.json();
        paint(slug, data.bookmarked);
        if (!data.bookmarked) removeFromBookmarksPage(slug);
    }

    function toggleLocally(slug) {
        let saved = getLocal();
        const active = !saved.includes(slug);
        saved = active ? [...saved, slug] : saved.filter(item => item !== slug);
        saveLocal(saved);
        paint(slug, active);
        if (!active) removeFromBookmarksPage(slug);
    }

    document.addEventListener("click", async event => {
        const button = event.target.closest("[data-bookmark]");
        if (!button) return;

        const slug = button.dataset.bookmark;
        if (!slug) return;

        event.preventDefault();

        try {
            if (isAuth) {
                await toggleOnServer(slug);
            } else {
                toggleLocally(slug);
            }
        } catch (error) {
            console.error(error);
        }
    });

    /* ---------- start-up ---------- */

    async function syncGuestBookmarks() {
        const saved = getLocal();
        if (!saved.length) return;

        try {
            const response = await fetch("/api/bookmarks/sync", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRF-Token": csrf
                },
                credentials: "same-origin",
                body: JSON.stringify({ slugs: saved })
            });

            if (!response.ok) return;

            const data = await response.json();
            saveLocal([]);

            if (data.added > 0 && document.querySelector("[data-bookmarks-page]")) {
                window.location.reload();      // the saved-stories list needs the new cards
            } else {
                saved.forEach(slug => paint(slug, true));
            }
        } catch (error) {
            console.error(error);
        }
    }

    async function loadGuestBookmarksPage() {
        const holder = document.querySelector("[data-guest-bookmarks]");
        if (!holder) return;

        const saved = getLocal();
        if (!saved.length) {
            updateEmptyMessage();
            return;
        }

        try {
            const response = await fetch(
                "/bookmarks/fragment?slugs=" + encodeURIComponent(saved.join(",")),
                { credentials: "same-origin" }
            );
            holder.innerHTML = response.ok ? await response.text() : "";
        } catch (error) {
            console.error(error);
        }

        paintAllFromLocal();
        updateEmptyMessage();
    }

    if (isAuth) {
        syncGuestBookmarks();     // server renders the saved state itself
    } else {
        paintAllFromLocal();
        loadGuestBookmarksPage();
    }
});
