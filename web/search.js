// search.html: ?q=TEXT finds people and kvitter; ?tag=TAG (or a search of one #tag) lists that tag.
"use strict";
(async () => {
    const me = await signedIn();
    const query = new URLSearchParams(location.search);
    const q = (query.get("q") || "").trim();
    const single = /^#([^\s#]+)$/.exec(q);
    const tag = query.get("tag") || (single ? single[1].toLowerCase() : null);
    const posts = document.getElementById("posts");
    document.getElementById("q").value = q || (tag ? "#" + tag : "");
    if (tag) {
        document.getElementById("heading").textContent = "#" + tag;
        document.title = "#" + tag + " – kvitter";
        postList(posts, "/api/tags/" + encodeURIComponent(tag), me);
        return;
    }
    if (!q) {
        document.getElementById("trending").hidden = false;
        trending(document.getElementById("trends"));
        return;
    }
    document.title = q + " – kvitter";
    const found = await attempt(() => api("GET", "/api/search/users?q=" + encodeURIComponent(q)));
    if (found && found.users.length > 0) {
        const names = document.getElementById("names");
        for (const name of found.users) {
            names.append(el("li", {}, el("a", { href: "/u/" + encodeURIComponent(name) }, face(name, "small"), name)));
        }
        document.getElementById("people").hidden = false;
    }
    postList(posts, "/api/search?q=" + encodeURIComponent(q), me);
})();
