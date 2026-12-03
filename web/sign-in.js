// sign-in.html
"use strict";
const query = new URLSearchParams(location.search);
if (query.get("failed")) {
    showError(t("Wrong name or password. After 10 wrong tries, an account waits 15 minutes."));
}
if (query.get("reset")) {
    showNotice(t("Your password is changed. Sign in with it."));
}
if (query.get("next")) {
    document.getElementById("next").value = query.get("next");
}
signedIn();
