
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
