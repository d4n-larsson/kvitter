// sign-up.html
"use strict";
const form = document.getElementById("signup");
form.addEventListener("submit", (event) => {
    event.preventDefault();
    attempt(async () => {
        await api("POST", "/api/users", {
            name: document.getElementById("name").value,
            password: document.getElementById("password").value,
            email: document.getElementById("email").value,
            language
        });
        form.submit();
    });
});
signedIn();
