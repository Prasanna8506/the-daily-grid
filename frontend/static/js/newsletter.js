
document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("[data-newsletter-form]").forEach(form => {
        form.addEventListener("submit", event => {
            event.preventDefault();

            const input = form.querySelector('input[type="email"]');
            const message = form.parentElement.querySelector(
                ".newsletter-message"
            );

            if (!input || !input.checkValidity()) {
                input?.reportValidity();
                return;
            }

            if (message) {
                message.textContent =
                    "THANK YOU! NEWSLETTER SIGNUP WILL BE ENABLED SOON.";
            }

            form.reset();
        });
    });
});
