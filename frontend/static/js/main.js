
document.addEventListener("DOMContentLoaded", () => {
    const currentPath = window.location.pathname;

    document.querySelectorAll(".nav-link").forEach(link => {
        if (link.getAttribute("href") === currentPath) {
            link.classList.add("active");
        }
    });

    document.querySelectorAll("[data-current-year]").forEach(element => {
        element.textContent = new Date().getFullYear();
    });

    document.querySelectorAll("[data-share]").forEach(button => {
        button.addEventListener("click", async () => {
            const shareData = {
                title: document.title,
                url: window.location.href
            };

            try {
                if (navigator.share) {
                    await navigator.share(shareData);
                } else if (navigator.clipboard) {
                    await navigator.clipboard.writeText(shareData.url);
                    button.textContent = "LINK COPIED";
                } else {
                    window.prompt("Copy this link:", shareData.url);
                }
            } catch (error) {
                if (error.name !== "AbortError") {
                    console.error("Sharing failed:", error);
                }
            }
        });
    });
});


/* Broken or blocked remote images: try the original URL, then the site placeholder. */
(function () {
    const PLACEHOLDER = "/static/img/placeholder.svg";

    function recover(img) {
        if (!img || img.dataset.recovered === "done") return;

        const original = img.dataset.original;

        if (original && img.dataset.recovered !== "original" && img.src !== original) {
            img.dataset.recovered = "original";
            img.src = original;
            return;
        }

        img.dataset.recovered = "done";
        img.src = PLACEHOLDER;
    }

    document.addEventListener("error", event => {
        if (event.target && event.target.tagName === "IMG" && event.target.hasAttribute("data-original")) {
            recover(event.target);
        }
    }, true);

    document.addEventListener("DOMContentLoaded", () => {
        document.querySelectorAll("img[data-original]").forEach(img => {
            if (img.complete && img.naturalWidth === 0 && img.getAttribute("src")) {
                recover(img);
            }
        });
    });
})();
