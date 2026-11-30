// index.html: the timeline of the people one follows, or everyone's (/?everyone); signed out, everyone's.
"use strict";
(async () => {
    const me = await signedIn();
    const posts = document.getElementById("posts");
    if (!me) {
        document.getElementById("welcome").hidden = false;
        postList(posts, "/api/posts", me);
        return;
    }
    const everyone = new URLSearchParams(location.search).has("everyone");
    document.getElementById("tabs").hidden = false;
    document.getElementById(everyone ? "tab-everyone" : "tab-following").setAttribute("aria-current", "page");
    const heading = document.getElementById("heading");
    heading.textContent = everyone ? t("Everyone") : t("Following");
    heading.classList.add("visually-hidden");
    // An empty timeline says how to fill it.
    const empty = () => {
        const people = el("ul", { className: "people" });
        peopleToFollow(people);
        return el("section", { className: "card empty" },
            el("h2", { textContent: t("Your timeline is empty") }),
            el("p", {}, ...tParts("Follow people to see their kvitter here, or see what {everyone} writes.",
                { everyone: el("a", { href: "/?everyone", textContent: t("everyone") }) })),
            people);
    };
    const path = everyone ? "/api/posts" : "/api/timeline";
    let list = postList(posts, path, me, everyone ? null : empty);
    // New kvitter for this timeline gather in a pill above it; it shows them on a click, without
    // moving what is being read before that.
    const pill = el("button", { type: "button", className: "pill", hidden: true });
    pill.setAttribute("aria-live", "polite");
    posts.before(pill);
    let fresh = 0;
    document.addEventListener("newpost", (e) => {
        if (!(everyone ? e.detail.everyone : e.detail.following)) {
            return;
        }
        fresh += 1;
        pill.replaceChildren(icon("up"), fresh === 1 ? t("Show 1 new kvitter") : t("Show {n} new kvitter", { n: fresh }));
        pill.hidden = false;
    });
    pill.addEventListener("click", () => {
        fresh = 0;
        pill.hidden = true;
        posts.replaceChildren();
        list = postList(posts, path, me, everyone ? null : empty);
        scrollTo({ top: 0, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    });
    composer(me, null, (post) => {
        if (!list.isConnected) {
            posts.querySelector(".empty").replaceWith(list);
        }
        list.prepend(postView(post, me));
    });
    document.addEventListener("posted", (e) => {
        if (!list.isConnected) {
            posts.querySelector(".empty").replaceWith(list);
        }
        list.prepend(postView(e.detail, me));
    });
    const text = document.getElementById("text");
    document.querySelector(".write").addEventListener("click", (e) => {
        e.preventDefault();
        text.focus();
    });
    if (location.hash === "#compose") {
        text.focus();
    }
})();
