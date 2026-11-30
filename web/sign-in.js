// sign-in.html
"use strict";
const query = new URLSearchParams(location.search);
if (query.get("failed")) {
    showError(t("Wrong name or password."));
}
if (query.get("reset")) {
    showNotice(t("Your password is changed. Sign in with it."));
}
if (query.get("next")) {
    document.getElementById("next").value = query.get("next");
}
signedIn();
