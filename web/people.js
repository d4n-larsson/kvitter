// people.html: /u/NAME/followers and /u/NAME/following, the newest follow first.
"use strict";

function personView(p, me) {
    const meta = el("div", { className: "meta" }, ...byline(p.name, p.display_name));
    if (me && me !== p.name) {
        meta.append(el("span", { className: "end" }, followButton(p.name, p.followed_by_me)));
    }
    const item = el("article", { className: "card post" }, avatar(p.name), meta);
    if (p.bio) {
        item.append(textWithLinks(p.bio));
    }
    return item;
}

(async () => {
    const [, raw, which] = /^\/u\/([^/]+)\/(followers|following)$/.exec(location.pathname);
    const name = decodeURIComponent(raw);
    const path = "/api/users/" + encodeURIComponent(name);
    const me = await signedIn();
    for (const tab of ["followers", "following"]) {
        const a = document.getElementById("tab-" + tab);
        a.href = "/u/" + encodeURIComponent(name) + "/" + tab;
        if (tab === which) {
            a.setAttribute("aria-current", "page");
        }
    }
    const profile = await attempt(() => api("GET", path));
    if (!profile) {
        return;
    }
    const shown = profile.display_name || profile.name;
    const title = which === "followers" ? t("People following {name}", { name: shown }) : t("People {name} follows", { name: shown });
    document.title = title + " – kvitter";
    document.getElementById("heading").replaceChildren(face(name),
        el("span", {}, el("a", { href: "/u/" + encodeURIComponent(name), textContent: shown }),
            el("span", { className: "handle", textContent: "@" + name })));
    const list = document.getElementById("list");
    list.setAttribute("aria-label", title);
    const more = document.getElementById("more");
    let before = null;
    const load = () => attempt(async () => {
        const page = await api("GET", path + "/" + which + (before === null ? "" : "?before=" + before));
        for (const p of page.users) {
            list.append(personView(p, me));
        }
        if (before === null && page.users.length === 0) {
            list.append(el("p", { className: "empty", textContent: which === "followers" ? t("Nobody follows {name} yet.", { name: shown }) : t("{name} follows nobody yet.", { name: shown }) }));
        }
        before = page.next;
        more.hidden = page.next === null;
    });
    more.addEventListener("click", load);
    load();
})();
