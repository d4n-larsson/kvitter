// index.html: the timeline of the people one follows, or everyone's (/?everyone); signed out, everyone's.
// Signed in, the day's question above it.
"use strict";

// The day's question, unless the user hid it (the API then answers 204): answering it writes a
// kvitter tagged #dagensfråga and #questionoftheday (counted with the tags), and shows the others' answers.
function dailyQuestion(me) {
    const card = document.getElementById("question");
    const hide = document.getElementById("question-hide");
    hide.append(icon("close"));
    hide.addEventListener("click", () => attempt(async () => {
        await api("PUT", "/api/me/question", { shown: false });
        card.hidden = true;
        showNotice(t("Today's question is hidden. You can show it again in Settings."), "/settings#question-heading");
    }));
    const form = document.getElementById("answer");
    const text = document.getElementById("answer-text");
    const count = document.getElementById("answer-count");
    const answers = document.getElementById("answers");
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
        answers.querySelector("summary").textContent = q.count === 1 ? t("1 answer") : t("{n} answers", { n: q.count });
        const list = document.getElementById("answer-list");
        list.replaceChildren();
        if (q.answered) {
            postList(list, "/api/question/answers", me);
        }
    };
    const load = (open) => attempt(async () => {
        const q = await api("GET", "/api/question?language=" + language);
        if (q) {
            show(q, open);
        }
    });
    const submit = form.querySelector("button[type=submit]");
    const recount = counted(form, text, document.getElementById("answer-left"), submit, 280 - " #dagensfråga #questionoftheday".length);
    foldable(form, text);
    form.addEventListener("submit", (e) => {
        e.preventDefault();
        attempt(async () => {
            submit.disabled = true;
            try {
                const post = await api("POST", "/api/question/answers", { text: text.value });
                text.value = "";
                document.dispatchEvent(new CustomEvent("posted", { detail: post }));
                await load(true);
            } finally {
                recount();
            }
        });
    });
    return load(false);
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
    // The question comes first: arriving after the posts, it would push them down.
    await dailyQuestion(me);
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
    // A link may start the kvitter (?text=, as the footer's Feedback does), the cursor after it.
    const given = new URLSearchParams(location.search).get("text");
    if (given) {
        text.value = given;
        text.dispatchEvent(new Event("input"));
        text.focus();
        text.setSelectionRange(given.length, given.length);
    }
})();
