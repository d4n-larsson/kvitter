// bookmarks.html: the kvitter the user keeps for later, the newest kept first.
"use strict";
(async () => {
    const me = await signedIn();
    if (!me) {
        location.href = "/sign-in?next=%2Fbookmarks";
        return;
    }
    const empty = () => el("p", { className: "empty", textContent: t("Nothing kept yet. Bookmark a kvitter with its bookmark button to find it here.") });
    postList(document.getElementById("posts"), "/api/me/bookmarks", me, empty);
})();
