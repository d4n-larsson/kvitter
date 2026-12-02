// index.html: the timeline of the people one follows, or everyone's (/?everyone); signed out, everyone's.
// Signed in, the day's question above it.
"use strict";

// The day's question: the others' answers show once one has answered it oneself.
function dailyQuestion(me) {
    const card = document.getElementById("question");
    const form = document.getElementById("answer");
    const text = document.getElementById("answer-text");
    const count = document.getElementById("answer-count");
    const answers = document.getElementById("answers");
    const answerView = (a) => {
        const item = el("article", { className: "post answer" }, avatar(a.author),
            el("div", { className: "meta" }, ...byline(a.author, a.author_display), el("span", { textContent: "·" }), timeView(a.created_ms)),
            el("p", { className: "text", textContent: a.text }));
        if (a.author === me || moderator) {
            const remove = el("button", { type: "button", textContent: t("Delete") });
            remove.addEventListener("click", () => attempt(async () => {
                if (await confirmAction(t("Delete this answer?"), a.author === me ? t("You can answer again.") : t("{name} can answer again.", { name: a.author }), t("Delete"))) {
                    await api("DELETE", "/api/question/answers/" + a.id);
                    load();
                }
            }));
            item.append(el("div", { className: "row end" }, remove));
        }
        return item;
    };
    const show = (q, open) => {
        card.hidden = false;
        document.getElementById("question-text").textContent = q.text;
        form.hidden = q.answered;
        count.hidden = q.answered;
        count.textContent = q.count === 0 ? t("Be the first to answer.")
            : q.count === 1 ? t("1 person has answered. Answer to see what they wrote.")
                : t("{n} people have answered. Answer to see what they wrote.", { n: q.count });
        answers.hidden = !q.answered;
        answers.open = open;
        answers.querySelector("summary").textContent = q.answers.length === 1 ? t("1 answer") : t("{n} answers", { n: q.answers.length });
        document.getElementById("answer-list").replaceChildren(...q.answers.map(answerView));
    };
    const load = () => attempt(async () => {
        const q = await api("GET", "/api/question?language=" + language);
        if (q) {
            show(q, answers.open);
        }
    });
    const submit = form.querySelector("button[type=submit]");
    const recount = counted(form, text, document.getElementById("answer-left"), submit);
    form.addEventListener("submit", (e) => {
        e.preventDefault();
        attempt(async () => {
            submit.disabled = true;
            try {
                show(await api("POST", "/api/question/answers?language=" + language, { text: text.value }), true);
                text.value = "";
            } finally {
                recount();
            }
        });
    });
    load();
}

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
    dailyQuestion(me);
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
