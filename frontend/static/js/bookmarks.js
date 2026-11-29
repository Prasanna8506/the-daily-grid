
document.addEventListener("DOMContentLoaded", () => {
    const STORAGE_KEY = "dailyGridBookmarks";

    function getBookmarks() {
        try {
            const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
            return Array.isArray(saved) ? saved : [];
        } catch {
            return [];
        }
    }

    function saveBookmarks(bookmarks) {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(bookmarks));
    }

    function renderBookmarkButtons() {
        const bookmarks = getBookmarks();

        document.querySelectorAll("[data-bookmark]").forEach(button => {
            const slug = button.dataset.bookmark;
            const active = bookmarks.includes(slug);

            button.classList.toggle("active", active);
            button.setAttribute("aria-pressed", String(active));

            button.innerHTML = active
                ? '<i class="bi bi-bookmark-fill"></i>'
                : '<i class="bi bi-bookmark"></i>';
        });
    }

    document.addEventListener("click", event => {
        const button = event.target.closest("[data-bookmark]");

        if (!button) return;

        const slug = button.dataset.bookmark;

        if (!slug) return;

        let bookmarks = getBookmarks();

        if (bookmarks.includes(slug)) {
            bookmarks = bookmarks.filter(item => item !== slug);
        } else {
            bookmarks.push(slug);
        }

        saveBookmarks(bookmarks);
        renderBookmarkButtons();
    });

    renderBookmarkButtons();
});
