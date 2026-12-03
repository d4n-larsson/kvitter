// verify-email.html: opens a mailed link that confirms an email address (its token after the #),
// signed in or not.
"use strict";
// a link opened where this page is open already changes only the part after the #
addEventListener("hashchange", () => location.reload());
(async () => {
    const token = location.hash.slice(1);
    history.replaceState(null, "", location.pathname);
    await signedIn();
    const done = token && await attempt(async () => {
        await api("POST", "/api/email/verify", { token, language });
        return true;
    });
    document.getElementById(done ? "done" : "failed").hidden = false;
})();
