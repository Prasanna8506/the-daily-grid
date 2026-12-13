
document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("[data-admin-confirm]").forEach(button => {
        button.addEventListener("click", event => {
            const message = button.dataset.adminConfirm;

            if (message && !window.confirm(message)) {
                event.preventDefault();
            }
        });
    });
});


/* Copy an image URL from the media library. */
document.addEventListener("click", async event => {
    const button = event.target.closest("[data-copy]");
    if (!button) return;

    const value = window.location.origin + button.dataset.copy;
    const original = button.textContent;

    try {
        await navigator.clipboard.writeText(button.dataset.copy);
        button.textContent = "COPIED";
    } catch {
        window.prompt("Copy this URL:", button.dataset.copy);
        return;
    }

    setTimeout(() => { button.textContent = original; }, 1500);
});
