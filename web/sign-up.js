// sign-up.html: kvitter is invite-only, so the form shows only with an invite's token, the part of
// its link after the # (a browser does not send that part to the server). An invite link opened on
// this page changes only that part, so the page looks again then.
"use strict";
const form = document.getElementById("signup");
let invite = "";
const showForm = () => {
    invite = location.hash.slice(1);
    form.hidden = !invite;
    document.getElementById("invite-needed").hidden = Boolean(invite);
};
showForm();
addEventListener("hashchange", showForm);
form.addEventListener("submit", (event) => {
    event.preventDefault();
    attempt(async () => {
        await api("POST", "/api/users", {
            name: document.getElementById("name").value,
            password: document.getElementById("password").value,
            invite,
            email: document.getElementById("email").value,
            language
        });
        form.submit();
    });
});
signedIn();
