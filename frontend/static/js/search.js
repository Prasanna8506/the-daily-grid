
document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".search-form").forEach(form => {
        form.addEventListener("submit", event => {
            const input = form.querySelector('input[name="q"]');

            if (!input || !input.value.trim()) {
                event.preventDefault();
                input?.focus();
            }
        });
    });
});
