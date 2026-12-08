// post.html: one kvitter in its thread: the posts above it, a box to reply, and its replies, each
// with the newest reply to it.
"use strict";

// A reply with the newest reply to it below, joined, and a link to the rest.
function replyThread(r, me) {
    const chain = el("div", { className: "chain" }, postView(r, me, true));
    if (r.replies > 0) {
        // ponytail: one request per reply that has replies; one query for a page of them if pages grow
        api("GET", "/api/posts/" + r.id + "/replies?limit=1").then((page) => {
            const next = page.posts[0];
            if (!next) {
                return;
            }
            const view = postView(next, me, true);
            if (r.replies > 1) {
                view.append(el("a", { className: "more-replies", href: "/p/" + r.id, textContent: r.replies === 2 ? t("Show 1 more reply") : t("Show {n} more replies", { n: r.replies - 1 }) }));
            }
            chain.append(view);
        }).catch((e) => showError(e.message));
    }
    return chain;
}

(async () => {
    const id = Number(location.pathname.slice("/p/".length));
    const me = await signedIn();
    const post = await attempt(() => api("GET", "/api/posts/" + id));
    if (!post) {
        return;
    }
    document.title = (post.author_display || post.author) + ": " + post.text.slice(0, 40) + " – kvitter";
    const above = (await attempt(() => api("GET", "/api/posts/" + id + "/ancestors"))) || { posts: [] };
    const thread = document.getElementById("thread");
    if (above.posts.length > 0 && above.posts[0].reply_to !== null) {
        thread.append(el("a", { className: "earlier", href: "/p/" + above.posts[0].reply_to, textContent: t("Show earlier posts") }));
    }
    const chain = el("div", { className: "chain" });
    for (const p of above.posts) {
        chain.append(postView(p, me, true));
    }
    const focused = postView(post, me, above.posts.length > 0);
    // in a stack, the post itself: the others are still empty
    const own = focused.querySelector(".post:not(:empty)") || focused;
    own.classList.add("focus");
    const time = own.querySelector("time");
    time.classList.remove("ago"); // the post's own time in full, not how long ago
    time.textContent = new Date(post.created_ms).toLocaleString(language, { dateStyle: "medium", timeStyle: "short" });
    chain.append(focused);
    thread.append(chain);
    if (above.posts.length > 0) {
        focused.scrollIntoView({ block: "start" });
    }
    const posts = document.getElementById("posts");
    const none = () => el("p", { className: "empty", textContent: t("No replies yet.") });
    const list = postList(posts, "/api/posts/" + id + "/replies", me, none, (r) => replyThread(r, me));
    if (me) {
        composer(me, id, (reply) => {
            if (!list.isConnected) {
                posts.querySelector(".empty").replaceWith(list);
            }
            list.prepend(replyThread(reply, me));
        });
    }
})();
