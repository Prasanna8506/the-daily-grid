
document.addEventListener("DOMContentLoaded", () => {
    const menuToggle = document.getElementById("menuToggle");
    const mainNav = document.getElementById("mainNav");
    const searchToggle = document.getElementById("searchToggle");
    const searchPanel = document.getElementById("searchPanel");

    if (menuToggle && mainNav) {
        menuToggle.addEventListener("click", () => {
            const isOpen = mainNav.classList.toggle("open");

            menuToggle.setAttribute("aria-expanded", String(isOpen));
        });

        mainNav.querySelectorAll("a").forEach(link => {
            link.addEventListener("click", () => {
                mainNav.classList.remove("open");
                menuToggle.setAttribute("aria-expanded", "false");
            });
        });
    }

    if (searchToggle && searchPanel) {
        searchToggle.addEventListener("click", () => {
            const isOpen = searchPanel.classList.toggle("open");

            searchToggle.setAttribute("aria-expanded", String(isOpen));

            if (isOpen) {
                searchPanel.querySelector("input")?.focus();
            }
        });
    }
});
