
document.addEventListener("DOMContentLoaded", () => {
    const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";

    document.querySelectorAll("[data-newsletter-form]").forEach(form => {
        form.addEventListener("submit", async event => {
            event.preventDefault();

            const input = form.querySelector('input[type="email"]');
            const button = form.querySelector('button[type="submit"]');
            const message = form.parentElement.querySelector(".newsletter-message");

            if (!input || !input.checkValidity()) {
                input?.reportValidity();
                return;
            }

            if (button) button.disabled = true;

            try {
                const response = await fetch("/newsletter", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRF-Token": csrf
                    },
                    credentials: "same-origin",
                    body: JSON.stringify({ email: input.value.trim() })
                });

                const data = await response.json().catch(() => ({}));

                if (message) {
                    message.textContent = data.message ||
                        (response.ok ? "THANK YOU! YOU ARE NOW SUBSCRIBED."
                                     : "SOMETHING WENT WRONG. PLEASE TRY AGAIN.");
                }

                if (response.ok) form.reset();
            } catch (error) {
                if (message) {
                    message.textContent = "COULD NOT CONNECT. PLEASE TRY AGAIN.";
                }
            } finally {
                if (button) button.disabled = false;
            }
        });
    });
});
