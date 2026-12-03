// reset-password.html: without a token, asks for a link to choose a new password; with the token of
// a mailed link (after the #, which no request carries), chooses it. The token leaves the address at
// once, so the browser's history does not keep it.
"use strict";
// a link opened where this page is open already changes only the part after the #
addEventListener("hashchange", () => location.reload());
const token = location.hash.slice(1);
if (token) {
    history.replaceState(null, "", location.pathname);
}
const ask = document.getElementById("ask");
const choose = document.getElementById("choose");
ask.hidden = Boolean(token);
choose.hidden = !token;
ask.addEventListener("submit", (e) => {
    e.preventDefault();
    attempt(async () => {
        await api("POST", "/api/password-reset", { account: document.getElementById("account").value, language });
        ask.hidden = true;
        document.getElementById("sent").hidden = false;
    });
});
choose.addEventListener("submit", (e) => {
    e.preventDefault();
    attempt(async () => {
        await api("PUT", "/api/password-reset", { token, password: document.getElementById("password").value, language });
        location.href = "/sign-in?reset=1";
    });
});
signedIn();
