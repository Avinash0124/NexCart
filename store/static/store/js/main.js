document.addEventListener("DOMContentLoaded", () => {
    // Smooth scrolling for elements linked with data-scroll.
    document.querySelectorAll("[data-scroll]").forEach((button) => {
        button.addEventListener("click", () => {
            const target = document.querySelector(button.dataset.scroll);

            if (target) {
                target.scrollIntoView({ behavior: "smooth" });
            }
        });
    });

    // Dismiss temporary notification messages.
    document.querySelectorAll(".message").forEach((message) => {
        setTimeout(() => {
            message.classList.add("message-hidden");

            setTimeout(() => message.remove(), 300);
        }, 5000);
    });

    // Prevent duplicate submissions on forms marked as one-time.
    document.querySelectorAll("form[data-prevent-double-submit]").forEach((form) => {
        form.addEventListener("submit", () => {
            const submitButton = form.querySelector('button[type="submit"]');

            if (submitButton) {
                submitButton.disabled = true;
                submitButton.textContent = "Processing...";
            }
        });
    });
});
