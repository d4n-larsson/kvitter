// kvitter's pages: every call goes to the API with the session cookie; text from the API reaches
// the page only through textContent.
"use strict";

// The pages' language: the one chosen (in Settings or the footer), else the browser's first that
// kvitter has, else English. Each language's text is in languages.js (translations), by its English.
const language = (() => {
    const known = (code) => code === "en" || Object.hasOwn(translations, code);
    let chosen = null;
    try {
        chosen = localStorage.getItem("language");
    } catch (e) {
        chosen = null;
    }
    if (known(chosen)) {
        return chosen;
    }
    const asked = (navigator.languages || [navigator.language || ""]).map((tag) => tag.toLowerCase().split("-")[0]);
    return asked.find(known) || "en";
})();

// Shows the pages in code from now on, in this browser.
function chooseLanguage(code) {
    try {
        localStorage.setItem("language", code);
        location.reload();
    } catch (e) {
        showError(t("This browser does not keep the choice."));
    }
}
const words = Object.assign(Object.create(null), translations[language]);
document.documentElement.lang = language;
// The text that style.css shows in an empty list.
document.documentElement.style.setProperty("--no-kvitter", JSON.stringify(t("No posts yet.")));
document.documentElement.style.setProperty("--nothing-yet", JSON.stringify(t("Nothing yet.")));

// english in the page's language (english itself when it has no translation), each {key} of it
// replaced by values[key].
function t(english, values) {
    return (words[english] ?? english).replace(/\{(\w+)\}/g, (m, k) => (values && k in values ? String(values[k]) : m));
}

// As t, for text with nodes in it (a link): the parts to append, each {key} replaced by values[key].
function tParts(english, values) {
    return (words[english] ?? english).split(/(\{\w+\})/).filter(Boolean)
        .map((part) => (/^\{\w+\}$/.test(part) ? values[part.slice(1, -1)] : part));
}

// What the page says for each of the api's own problems, by its code (src/vo.spec: problems). A
// problem's detail may name values (a name, an id); the page's text needs none of them.
const problems = {
    name_format: t("a name is 3 to 15 of a-z, 0-9 and _"),
    name_taken: t("that name is taken"),
    invite_needed: t("kvitter is invite-only, and this invite link is used, withdrawn or too old"),
    invites_used: t("all 5 of your invites are used or open"),
    no_invite: t("that invite is used or gone"),
    password_length: t("a password is at least 8 characters"),
    wrong_password: t("the password is wrong"),
    email_format: t("not an email address"),
    email_taken: t("another account has that email address"),
    link_expired: t("the link is used or too old; ask for a new one"),
    text_length: t("a post is 1 to 280 characters"),
    search_length: t("a search is 1 to 200 characters"),
    hashtag_format: t("that is not a hashtag"),
    display_name_length: t("a display name is at most 50 characters"),
    display_name_format: t("a display name is one line, without control characters"),
    bio_length: t("a bio is at most 160 characters"),
    bio_format: t("a bio has no control characters but line breaks"),
    picture_too_large: t("the picture is too large"),
    edit_limit: t("a post can be edited at most 5 times"),
    edit_window: t("a post can be edited for an hour after it is published"),
    not_yours: t("not your post"),
    pin_not_yours: t("you can pin only your own posts"),
    blocked: t("there is a block between you"),
    follow_self: t("you cannot follow yourself"),
    mute_self: t("you cannot mute yourself"),
    block_self: t("you cannot block yourself"),
    message_self: t("you cannot message yourself"),
    message_not_allowed: t("you can message them once they follow you or have messaged you"),
    pace_kvitter: t("too many posts in a short time; try again in a few minutes"),
    pace_messages: t("too many messages in a short time; try again in a few minutes"),
    note_length: t("a note is at most 500 characters"),
    report_reason: t("a reason is spam, abuse or other"),
    report_action: t("an action is dismiss, remove or suspend"),
    report_target: t("report a post (post_id) or an account (user)"),
    report_no_post: t("a report of an account has no post to remove"),
    report_self: t("you cannot report yourself"),
    report_closed: t("the report is closed already"),
    suspend_moderator: t("a moderator cannot be suspended"),
    no_kvitter: t("that post does not exist"),
    no_user: t("that account does not exist"),
    no_report: t("that report does not exist"),
    no_image: t("that picture does not exist"),
    no_unused_image: t("that picture is used already, or does not exist"),
    request_note: t("at most 280 characters about yourself"),
    requests_full: t("too many people are waiting for an invite; try again later"),
    no_request: t("that request is answered already"),
    question_length: t("a question is 1 to 280 characters, in Swedish, English or both"),
    no_question: t("there is no question today, or it is asked already"),
    answered: t("you have answered today's question already"),
    answer_first: t("you see the answers once you have answered"),
    stack_reply: t("a reply cannot be part of a stack"),
    no_stack: t("you can add only to a post of your own that is not a reply"),
    stack_full: t("a stack has at most 10 posts"),
    stack_closed: t("a stack can be added to for an hour after it begins")
};

// Why a direct message looks like spam or a scam, by its flags (src/flags.vo), as a phrase in a list.
const flagTexts = {
    shortened_link: t("a shortened link, which hides where it goes"),
    address_link: t("a link to a bare address, not a name"),
    lookalike_link: t("a link whose name may imitate another site's"),
    disguised_link: t("a link that hides its real site after an @"),
    many_links: t("many links"),
    words: t("words that scams use"),
    repeated: t("the same text sent to many people")
};

// A message's flags as one phrase: "a shortened link, which hides where it goes; many links".
function flagged(flags) {
    return flags.map((f) => flagTexts[f] || f).join("; ");
}

// A message of the api without a code (std.security's, std.image's, the mail server's) in the page's
// language: a {key} of a translation's English stands for any text in the message, and goes to the
// same {key} of the translation.
function tApi(message) {
    for (const [english, text] of Object.entries(words)) {
        const parts = english.split(/\{(\w+)\}/);
        const m = new RegExp("^" + parts.map((p, i) => (i % 2 ? "(.+?)" : p.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))).join("") + "$").exec(message);
        if (m) {
            const names = parts.filter((p, i) => i % 2);
            return text.replace(/\{(\w+)\}/g, (all, k) => (names.includes(k) ? m[names.indexOf(k) + 1] : all));
        }
    }
    return message;
}

// The page's own text (not what scripts add) in the page's language: text, titles, placeholders,
// labels and alternative text; an element with translate="no" stays as it is.
function translatePage() {
    if (language === "en") {
        return;
    }
    document.title = t(document.title);
    const description = document.querySelector('meta[name="description"]');
    if (description) {
        description.content = t(description.content);
    }
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT,
        { acceptNode: (n) => (n.translate === false ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT) });
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
        if (n.nodeType === Node.TEXT_NODE) {
            const text = n.nodeValue.trim();
            if (text in words) {
                n.nodeValue = n.nodeValue.replace(text, () => words[text]);
            }
            continue;
        }
        for (const a of ["placeholder", "title", "aria-label", "alt"]) {
            if (n.hasAttribute(a)) {
                n.setAttribute(a, t(n.getAttribute(a)));
            }
        }
    }
}

const errorBox = () => document.getElementById("error");

// A failure shows at the bottom of the window until it is clicked, the next action, or 8 seconds.
let errorTimer = null;
function showError(message) {
    const box = errorBox();
    box.classList.remove("notice");
    box.textContent = message;
    clearTimeout(errorTimer);
    if (message) {
        box.onclick = () => showError("");
        errorTimer = setTimeout(() => showError(""), 8000);
    }
}

// The API's answer as JSON (null for 204); a failure throws the page's text for its problem's code,
// else its detail. A File is sent as it is, anything else as JSON.
// A request the server has not answered in 20 s fails instead of keeping the page waiting (a
// picture's upload has 2 minutes, for a slow phone).
const answerMs = 20000;
const uploadMs = 120000;

async function api(method, path, body) {
    const options = { method, credentials: "same-origin", headers: {} };
    options.signal = AbortSignal.timeout(body instanceof File ? uploadMs : answerMs);
    if (body instanceof File) {
        options.body = body;
    } else if (body !== undefined) {
        options.headers["Content-Type"] = "application/json";
        options.body = JSON.stringify(body);
    }
    let resp;
    try {
        resp = await fetch(path, options);
    } catch (e) {
        throw new Error(e.name === "TimeoutError" ? t("kvitter did not answer in time; try again.") : t("No connection to kvitter; try again."));
    }
    if (resp.status === 204) {
        return null;
    }
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
        const reasons = (data.errors || []).map((e) => e.field + ": " + e.reason).join(", ");
        throw new Error(problems[data.code] || (data.detail ? tApi(data.detail) : reasons || data.title || t("request failed ({status})", { status: resp.status })));
    }
    return data;
}

// Something done, in the same place as a failure, with a link to it (href) when there is one.
function showNotice(message, href) {
    showError(message);
    errorBox().classList.add("notice");
    if (href) {
        errorBox().append(" ", el("a", { href, textContent: t("View") }));
    }
}

// Runs an action; a failure is shown, never swallowed.
async function attempt(action) {
    showError("");
    try {
        return await action();
    } catch (e) {
        showError(e.message);
    }
}

function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    Object.assign(node, attrs || {});
    for (const c of children) {
        node.append(c);
    }
    return node;
}

// The unread counts as badges on the navigation; a count left out stays as it is.
function showUnread(u) {
    for (const [id, n] of [["bell", u.notifications], ["inbox", u.messages]]) {
        const badge = document.querySelector("#" + id + " .badge");
        if (badge && n !== undefined) {
            badge.hidden = n === 0;
            badge.replaceChildren(String(n), el("span", { className: "visually-hidden", textContent: " " + t("unread") }));
        }
    }
}

// Whether the signed-in user moderates, and their name (set by signedIn).
let moderator = false;
// a moderator whose session still needs a code (secondFactor), and whether two-factor login is on
let secondFactor = false;
let twoFactor = false;
let myName = null;

// The navigation: a bar at the bottom of a phone, a rail beside the page on wider screens. On wide
// screens a column with search and people to follow comes beside the page. Returns who is signed
// in (a name or null). The page's own text is put in the page's language first. A page only for the
// signed in (required) sends anyone else to sign in, and back here after; it gets null then too.
// The footer's way to the other language, named in itself, for visitors too.
function languageSwitch() {
    const other = language === "sv" ? "en" : "sv";
    const button = el("button", { type: "button", className: "language-switch", lang: other, textContent: other === "sv" ? "På svenska" : "In English" });
    button.addEventListener("click", () => chooseLanguage(other));
    return button;
}

// The navigation, the Write button and, on wide screens, the column beside the page, for who (the
// answer of GET /api/me, null for a visitor); sets myName and the rest.
function drawNav(who) {
    const me = who ? who.name : null;
    moderator = Boolean(who && who.moderator);
    secondFactor = Boolean(who && who.second_factor);
    twoFactor = Boolean(who && who.two_factor);
    myName = me;
    const nav = document.getElementById("who");
    const here = location.pathname;
    const link = (href, picture, label, id) => {
        const a = el("a", { className: "nav-link", href }, picture, el("span", { className: "label", textContent: label }));
        if (id) {
            a.id = id;
            a.append(el("span", { className: "badge", hidden: true }));
        }
        if (href === "/" ? here === "/" : here.startsWith(href)) {
            a.setAttribute("aria-current", "page");
        }
        return a;
    };
    nav.append(link("/", icon("home"), t("Home")), link("/search", icon("search"), t("Search")));
    if (!me) {
        nav.append(link("/sign-in", icon("user"), t("Sign in")));
        return;
    }
    // Write in the bar of a phone, between Search and Notifications; last in the rail (style.css)
    if (!location.pathname.startsWith("/messages/")) { // a conversation has its own box to write in
        nav.append(el("a", { className: "write", href: "/#compose" }, icon("write"), el("span", { className: "label", textContent: t("Write") })));
    }
    nav.append(
        link("/notifications", icon("bell"), t("Notifications"), "bell"),
        link("/messages", icon("mail"), t("Messages"), "inbox"));
    // Your account: your bird in the top right of a phone and at the foot of the rail (style.css),
    // opening a menu of what is yours: your profile, bookmarks, settings, moderating, signing out.
    const account = el("button", { type: "button", id: "account", className: "account" },
        face(me, "small"), el("span", { className: "label", textContent: me }));
    account.setAttribute("aria-label", me + ", " + t("Your account"));
    account.setAttribute("aria-haspopup", "true");
    const go = (href) => () => {
        location.href = href;
    };
    account.addEventListener("click", () => openMenu(account, [
        [t("Profile"), go("/u/" + encodeURIComponent(me))],
        [t("Bookmarks"), go("/bookmarks")],
        [t("Settings"), go("/settings")],
        ...(moderator || secondFactor ? [[t("Moderation"), go("/moderation")]] : []),
        [t("Sign out"), () => { // the form the sign-out is (POST /sign-out), sent as a click would
            const form = el("form", { method: "post", action: "/sign-out" });
            document.body.append(form);
            form.requestSubmit();
        }]
    ], "account-menu"));
    document.querySelector("header").append(account);
    // not beside a conversation or the settings, where it only takes the eye
    if (matchMedia("(min-width: 1100px)").matches && !/^\/(messages\/|settings)/.test(location.pathname)) {
        const q = el("input", { id: "side-q", name: "q", type: "search", maxLength: 200, required: true, placeholder: t("Search posts, #tags and people") });
        const search = el("form", { className: "card", action: "/search", method: "get" },
            el("label", { className: "visually-hidden", htmlFor: "side-q", textContent: t("Search") }), q);
        search.setAttribute("role", "search");
        const people = el("ul", { className: "people" });
        const trends = el("ul", { className: "trends" });
        // shown once both lists are in, so that the second card does not move down as the first fills
        const side = el("aside", { className: "side", hidden: true }, search,
            el("section", { className: "card" }, el("h2", { textContent: t("Trending today") }), trends),
            el("section", { className: "card" }, el("h2", { textContent: t("People to follow") }), people));
        document.body.append(side);
        Promise.all([trending(trends), peopleToFollow(people)]).finally(() => side.hidden = false);
    }
}

// Signing in or out (the forms to /sign-in and /sign-out) changes who is signed in: the next page
// draws its navigation from the api's answer, not from who was signed in before.
document.addEventListener("submit", (e) => {
    if (/^\/sign-(in|out)$/.test(new URL(e.target.action).pathname)) {
        sessionStorage.removeItem("me");
    }
});

// The footer's Feedback: a dialog offering a message to the account kvitter, which only the two see,
// or a public kvitter with #feedback, which others can like and answer; and the contact address.
const feedbackAccount = "kvitter";

function feedbackLink() {
    const link = el("a", { href: "/messages/" + feedbackAccount, textContent: t("Feedback") });
    link.addEventListener("click", (e) => {
        e.preventDefault();
        const way = (href, label, hint) => el("li", {},
            el("a", { href, textContent: label }), el("span", { className: "left", textContent: hint }));
        const ways = el("ul", { className: "ways" });
        if (myName) {
            ways.append(
                way("/messages/" + feedbackAccount, t("Tell kvitter privately"), t("A message only you and kvitter read.")),
                way("/?text=" + encodeURIComponent("#feedback "), t("Post it publicly with #feedback"), t("Others can read it, like it and reply.")),
                way("/search?q=" + encodeURIComponent("#feedback"), t("See what others have said"), t("Everything tagged #feedback.")));
        } else {
            ways.append(way("/sign-in", t("Sign in"), t("to send it on kvitter, privately or publicly.")));
        }
        const address = "kontakt@kvitter.online";
        const form = el("form", { method: "dialog" },
            el("h2", { textContent: t("Feedback") }),
            el("p", { textContent: t("An idea, a wish, or something that doesn't work? We'd like to hear it.") }),
            ways,
            el("p", {}, ...tParts("Or write to {address}.", { address: el("a", { href: "mailto:" + address, textContent: address }) })),
            el("div", { className: "row" }, el("button", { textContent: t("Close") })));
        modal("feedback", form);
    });
    return link;
}

async function signedIn(required) {
    translatePage();
    // Every page ends with where kvitter comes from, what it is (About), and the privacy policy and terms. The flag is
    // drawn, not an emoji: Windows shows the emoji as the letters SE.
    const flag = svg("svg", { class: "flag", viewBox: "0 0 16 10", "aria-hidden": "true" });
    flag.append(svg("rect", { width: 16, height: 10, fill: "#006aa7" }),
        svg("rect", { x: 5, width: 2, height: 10, fill: "#fecc02" }),
        svg("rect", { y: 4, width: 16, height: 2, fill: "#fecc02" }));
    // vo's logo, as in volang's docs/vo.svg
    const vo = svg("svg", { class: "vo", viewBox: "0 0 32 32", "aria-hidden": "true" });
    vo.append(svg("path", { d: "M5 6.5 L10.3 23.9 L14.42 12.61 A7 7 0 1 1 17.5 21.06", fill: "none", stroke: "#5e81ac", "stroke-width": 3.6 }));
    document.querySelector("main").after(el("footer", { className: "site-footer left" },
        flag, " ", ...tParts("Made in Sweden, powered by {vo}", { vo: el("a", { href: "https://d4n-larsson.github.io/volang/" }, "vo ", vo) }), " · ",
        el("a", { href: "/about", textContent: t("About") }), " · ",
        el("a", { href: "/privacy", textContent: t("Privacy policy") }), " · ",
        el("a", { href: "/terms", textContent: t("Terms") }), " · ", feedbackLink(), " · ", languageSwitch()));
    // Who is signed in is what the page before in this tab learnt (kept in sessionStorage): the
    // navigation is there when the page first shows, and the page asks for its own content at once.
    // Should the api answer otherwise (signed out elsewhere, a role changed), the page loads again.
    // The first page of a tab waits for the answer.
    const remembered = sessionStorage.getItem("me");
    const asked = fetch("/api/me", { credentials: "same-origin", signal: AbortSignal.timeout(answerMs) }).then(async (resp) => {
        const answer = JSON.stringify(resp.ok ? await resp.json() : null);
        sessionStorage.setItem("me", answer);
        return answer;
    });
    if (remembered === null) {
        drawNav(JSON.parse(await asked));
    } else {
        drawNav(JSON.parse(remembered));
        asked.then((answer) => {
            if (answer !== remembered) {
                location.reload();
            }
        });
    }
    const me = myName;
    if (!me && required) {
        location.href = "/sign-in?next=" + encodeURIComponent(location.pathname + location.search);
        return me;
    }
    if (!me) {
        return me;
    }
    // The counts as they change, and each new kvitter for the caller's timelines as a "newpost"
    // event of the document (its detail says which: following, everyone); a message to the caller
    // as a "dm" event (its detail the message), and one writing to them as "typing" ({name}). "again" asks for a new
    // stream (every 5 minutes, and when the api's relay started again), within 10 s so that pages
    // do not all come at once. A stream the api refused (it holds up to 1,000 at once) gives way to
    // one fetch of the counts, and is tried again after 30 s.
    const live = () => {
        const source = new EventSource("/api/notifications/live");
        source.addEventListener("unread", (e) => showUnread(JSON.parse(e.data)));
        source.addEventListener("post", (e) => document.dispatchEvent(new CustomEvent("newpost", { detail: JSON.parse(e.data) })));
        for (const name of ["dm", "typing"]) {
            source.addEventListener(name, (e) => document.dispatchEvent(new CustomEvent(name, { detail: JSON.parse(e.data) })));
        }
        source.addEventListener("again", () => setTimeout(() => {
            source.close();
            live();
        }, Math.random() * 10000));
        source.onerror = async () => {
            if (source.readyState !== EventSource.CLOSED) {
                return;
            }
            const unread = await api("GET", "/api/notifications/unread").catch(() => null);
            const talks = await api("GET", "/api/conversations?limit=1").catch(() => null);
            if (unread && talks) {
                showUnread({ notifications: unread.count, messages: talks.unread });
            }
            setTimeout(live, 30000);
        };
    };
    // A page prerendered (see speculation-rules.json) opens its stream only once it is shown.
    if (document.prerendering) {
        document.addEventListener("prerenderingchange", () => live(), { once: true });
    } else {
        live();
    }
    return me;
}

// Follows name, or stops: "Follow" stands out, "Following" does not.
function followButton(name, following) {
    const button = el("button", { type: "button" });
    const show = () => {
        button.textContent = following ? t("Following") : t("Follow");
        button.classList.toggle("primary", !following);
        button.setAttribute("aria-pressed", String(following));
        button.setAttribute("aria-label", t("Follow {name}", { name }));
    };
    show();
    button.addEventListener("click", () => attempt(async () => {
        await api(following ? "DELETE" : "PUT", "/api/users/" + encodeURIComponent(name) + "/follow");
        following = !following;
        show();
    }));
    return button;
}

// The hashtags of the last day used by the most people (GET /api/tags) in list.
async function trending(list) {
    const found = await api("GET", "/api/tags").catch(() => ({ tags: [] }));
    for (const tag of found.tags) {
        list.append(el("li", {}, el("a", { href: "/search?tag=" + encodeURIComponent(tag.tag), textContent: "#" + tag.tag }),
            el("span", { className: "left", textContent: tag.people === 1 ? t("1 person") : t("{n} people", { n: tag.people }) })));
    }
    if (found.tags.length === 0) {
        list.append(el("li", { className: "left", textContent: t("No hashtags today yet.") }));
    }
}

// The people the api suggests (GET /api/me/suggestions) in list, each with a Follow button; not the
// one whose profile this is, who has a Follow button of their own.
async function peopleToFollow(list) {
    const found = await api("GET", "/api/me/suggestions").catch(() => ({ users: [] }));
    const here = location.pathname.match(/^\/u\/([^/]+)$/);
    found.users = found.users.filter((name) => !here || name !== decodeURIComponent(here[1]));
    for (const name of found.users) {
        list.append(el("li", {}, el("a", { href: "/u/" + encodeURIComponent(name) }, face(name, "small"), name), followButton(name, false)));
    }
    if (found.users.length === 0) {
        list.append(el("li", { textContent: t("No suggestions right now.") }));
    }
    return found.users.length;
}

const svgNS = "http://www.w3.org/2000/svg";

function svg(tag, attrs) {
    const node = document.createElementNS(svgNS, tag);
    for (const [k, v] of Object.entries(attrs || {})) {
        node.setAttribute(k, String(v));
    }
    return node;
}

// An icon of /icons.svg, for a control that names itself otherwise.
function icon(name) {
    const s = svg("svg", { class: "icon", "aria-hidden": "true" });
    s.append(svg("use", { href: "/icons.svg#" + name }));
    return s;
}

// A user's bird: hue, direction, head, body, tail and crest come from the name, so a name always
// has the same bird. size is "", "small" or "large".
function bird(name, size) {
    let h = 2166136261;
    for (const c of name) {
        h = Math.imul(h ^ c.codePointAt(0), 16777619);
    }
    // mixed (murmur3's finaliser), so that names alike get birds unlike
    h = Math.imul(h ^ (h >>> 16), 0x85ebca6b);
    h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35);
    h = (h ^ (h >>> 16)) >>> 0;
    const pick = (shift, n) => (h >>> shift) % n;
    const s = svg("svg", { class: "bird " + (size || ""), viewBox: "0 0 32 32", "aria-hidden": "true" });
    s.style.setProperty("--hue", String(pick(0, 12) * 30));
    const g = svg("g", pick(9, 2) ? { transform: "translate(32 0) scale(-1 1)" } : {});
    const r = 3.8 + pick(10, 4) * 0.4;
    const x = 20.5;
    const y = 12.5;
    g.append(
        svg("line", { class: "perch", x1: 4, y1: 27.5, x2: 28, y2: 27.5 }),
        svg("path", { class: "legs", d: "M13 23v4.5M16.5 23v4.5" }),
        svg("path", { d: pick(13, 2) ? "M10 18 3 11.5 5 20Z" : "M10 20 3 25.5 9.5 23.5Z" }),
        svg("ellipse", { cx: 14.5, cy: 19, rx: 8, ry: 6 + pick(15, 3) * 0.6 }),
        svg("ellipse", { class: "wing", cx: 12.5, cy: 18.5, rx: 5, ry: 3, transform: "rotate(-15 12.5 18.5)" }),
        svg("circle", { cx: x, cy: y, r }),
        svg("path", { d: `M${x + r - 0.6} ${y - 1.2} ${x + r + 3.2} ${y + 0.2} ${x + r - 0.6} ${y + 1.4}Z` }));
    if (pick(17, 2)) {
        g.append(svg("path", { d: `M${x - 2.2} ${y - r + 0.9} ${x - 0.6} ${y - r - 3} ${x + 1.2} ${y - r + 0.6}Z` }));
    }
    g.append(svg("circle", { class: "eye", cx: x + 1.4, cy: y - 0.8, r: 0.9 }));
    s.append(g);
    return s;
}

// A user's face: their picture (GET /api/users/NAME/avatar) when they have one, else their bird,
// both as a stamp; size as for bird. The caller's own picture is asked for anew after they change it.
// ponytail: one request per user shown, kept by the browser for 5 minutes; picture ids in the api's
// answers if that grows
function face(name, size) {
    const span = el("span", { className: "face " + (size || "") }, bird(name, size));
    const img = el("img", { alt: "", decoding: "async" });
    img.addEventListener("load", () => span.classList.add("pictured"));
    img.addEventListener("error", () => img.remove());
    let version = null;
    try {
        version = name === myName ? sessionStorage.getItem("avatar-changed") : null;
    } catch (e) {
        version = null;
    }
    img.src = "/api/users/" + encodeURIComponent(name) + "/avatar" + (version ? "?v=" + version : "");
    span.append(img);
    return span;
}

// Remembers that the caller's picture changed, so that face asks for it anew.
function avatarChanged() {
    try {
        sessionStorage.setItem("avatar-changed", String(Date.now()));
    } catch (e) {
        // without storage the browser shows the old picture for up to 5 minutes
    }
}

// A user's bird as a link to their profile, beside a name that is the link for assistive technology.
function avatar(name) {
    const a = el("a", { className: "avatar", href: "/u/" + encodeURIComponent(name), tabIndex: -1 }, face(name));
    a.setAttribute("aria-hidden", "true");
    return a;
}

// When, as people say it at a glance: now, 5 min, 3 h, then the date; the full time on hover.
function ago(ms) {
    const s = (Date.now() - ms) / 1000;
    if (s < 60) {
        return t("now");
    }
    if (s < 3600) {
        return t("{n} min", { n: Math.floor(s / 60) });
    }
    if (s < 86400) {
        return t("{n} h", { n: Math.floor(s / 3600) });
    }
    const d = new Date(ms);
    const options = { day: "numeric", month: "short" };
    if (d.getFullYear() !== new Date().getFullYear()) {
        options.year = "numeric";
    }
    return d.toLocaleDateString(language, options);
}

function timeView(ms) {
    const d = new Date(ms);
    return el("time", { className: "ago", dateTime: d.toISOString(), textContent: ago(ms), title: d.toLocaleString(language) });
}

// How long ago, said again every minute: "now" does not stay now on a page left open.
setInterval(() => {
    for (const time of document.querySelectorAll("time.ago")) {
        time.textContent = ago(Date.parse(time.dateTime));
    }
}, 60000);

// Asks before an action that cannot be undone: true when it was confirmed. Cancel has the focus.
// A modal dialog of content (className: its look), open until it is closed; then it leaves the page.
function modal(className, ...content) {
    const dialog = el("dialog", { className }, ...content);
    dialog.addEventListener("close", () => dialog.remove());
    document.body.append(dialog);
    dialog.showModal();
    return dialog;
}

function confirmAction(question, detail, action) {
    return new Promise((resolve) => {
        const form = el("form", { method: "dialog" },
            el("h2", { textContent: question }),
            el("p", { textContent: detail }),
            el("div", { className: "row" },
                el("button", { value: "cancel", textContent: t("Cancel") }),
                el("button", { value: "ok", className: "danger", textContent: action })));
        const dialog = modal("", form);
        dialog.addEventListener("close", () => resolve(dialog.returnValue === "ok"));
    });
}

// Likes or reposts (kind) the post, and takes it back. The button changes at once and changes
// back if the api refuses; one request at a time. With choose, a click calls choose(button, on, flip)
// to offer the change (flip) among other things.
function toggle(post, me, kind, label, count, mine, choose) {
    const state = { n: count ? post[count] : 0, on: post[mine] };
    const number = el("span", { className: "count" });
    const button = el("button", { type: "button", className: "action " + kind }, icon(kind), number);
    const show = () => {
        number.textContent = count && state.n > 0 ? String(state.n) : "";
        button.setAttribute("aria-pressed", String(state.on));
        button.setAttribute("aria-label", count ? label + ", " + state.n : label);
    };
    show();
    button.disabled = !me;
    let busy = false;
    const flip = async () => {
        if (busy) {
            return;
        }
        busy = true;
        const was = { ...state };
        state.on = !was.on;
        state.n = was.n + (state.on ? 1 : -1);
        show();
        try {
            await api(was.on ? "DELETE" : "PUT", "/api/posts/" + post.id + "/" + kind);
        } catch (e) {
            Object.assign(state, was);
            show();
            showError(e.message);
        }
        busy = false;
    };
    button.addEventListener("click", () => (choose ? choose(button, state.on, flip) : flip()));
    return button;
}

// A menu under button: items are [label, action, destructive]. It closes on a choice, Escape or a
// click elsewhere, and gives the focus back to button. It follows button while the page moves (a
// picture above that loads, a scroll). kind is a class of its own look ("emoji": a grid).
function openMenu(button, items, kind) {
    const menu = el("div", { className: "menu " + (kind || "") });
    menu.popover = "auto";
    for (const [label, action, destructive] of items) {
        const item = el("button", { type: "button", className: destructive ? "destructive" : "", textContent: label });
        item.addEventListener("click", () => {
            menu.hidePopover();
            action();
        });
        menu.append(item);
    }
    // under the button, or above it where there is no room under it (at the foot of the rail)
    const place = () => {
        const r = button.getBoundingClientRect();
        const below = r.bottom + 4 + menu.offsetHeight <= innerHeight - 8;
        menu.style.top = (below ? r.bottom + 4 : r.top - 4 - menu.offsetHeight) + "px";
        menu.style.left = Math.max(8, Math.min(r.left, innerWidth - menu.offsetWidth - 8)) + "px";
    };
    menu.addEventListener("toggle", (e) => {
        if (e.newState === "closed") {
            removeEventListener("scroll", place);
            removeEventListener("resize", place);
            menu.remove();
            if (document.activeElement === document.body) {
                button.focus();
            }
        }
    });
    document.body.append(menu);
    menu.showPopover();
    place();
    addEventListener("scroll", place, { passive: true });
    addEventListener("resize", place);
    menu.querySelector("button").focus({ preventScroll: true });
}

// The ⋯ button of a kvitter: Delete behind it for the caller's own, Report for others'.
function postMenu(post, article, me) {
    const button = el("button", { type: "button", className: "icon-button" }, icon("more"));
    button.setAttribute("aria-label", t("More"));
    button.setAttribute("aria-haspopup", "true");
    const remove = [t("Delete"), () => attempt(async () => {
        if (await confirmAction(t("Delete this post?"), t("It goes from your profile, the timelines and search. Its replies and quotes stay."), t("Delete"))) {
            await api("DELETE", "/api/posts/" + post.id);
            article.remove();
        }
    }), true];
    const report = [t("Report"), () => reportDialog({ post_id: post.id }, t("Report this post by {name}", { name: post.author_display || post.author }))];
    const pin = [post.pinned ? t("Unpin from profile") : t("Pin to your profile"), () => attempt(async () => {
        await api(post.pinned ? "DELETE" : "PUT", "/api/posts/" + post.id + "/pin");
        showNotice(post.pinned ? t("Unpinned from your profile.") : t("Pinned to your profile."), "/u/" + encodeURIComponent(me));
        post.pinned = !post.pinned;
    })];
    // as the api allows: within an hour of posting (it says so when the 5 edits are used)
    const edit = [t("Edit"), () => editDialog(post, article)];
    const own = Date.now() - post.created_ms < 3600 * 1000 ? [edit, pin, remove] : [pin, remove];
    button.addEventListener("click", () => openMenu(button, me === post.author ? own : [report]));
    return button;
}

// "Edited", after a post's time when its text changed: it opens the texts the post has had.
function editedMark(post) {
    const mark = el("button", { type: "button", className: "edited", textContent: t("Edited") });
    mark.title = new Date(post.edited_ms).toLocaleString(language);
    mark.addEventListener("click", () => attempt(() => versionsDialog(post.id)));
    return mark;
}

// The texts a post has had, the one it has now first, each with when it was written.
async function versionsDialog(id) {
    const found = await api("GET", "/api/posts/" + id + "/edits");
    const close = el("button", { type: "button", textContent: t("Close") });
    const dialog = modal("picker",
        el("h2", { textContent: t("Edit history") }),
        el("ol", { className: "versions" }, ...found.versions.map((v, i) => el("li", {},
            el("p", { className: "left", textContent: (i === 0 ? t("Now") + " · " : "")
                + new Date(v.created_ms).toLocaleString(language, { dateStyle: "medium", timeStyle: "short" }) }),
            el("p", { className: "text", textContent: v.text })))),
        el("div", { className: "row end" }, close));
    close.addEventListener("click", () => dialog.close());
}

// A new text for the caller's own post, in a dialog; the post on the page shows it at once (its
// text, its link's card and "Edited").
function editDialog(post, article) {
    const text = el("textarea", { id: "edit-text", required: true, value: post.text });
    text.setAttribute("aria-describedby", "edit-left");
    const left = el("span", { id: "edit-left", className: "left" });
    const submit = el("button", { type: "submit", className: "primary", textContent: t("Save") });
    const problem = el("p", { className: "problem", role: "alert" });
    const cancel = el("button", { type: "button", textContent: t("Cancel") });
    const form = el("form", { className: "composer" },
        el("h2", { textContent: t("Edit post") }),
        el("label", { className: "visually-hidden", htmlFor: "edit-text", textContent: t("Edit post") }), text,
        el("p", { className: "left", textContent: t("Anyone who sees it can see what it said before.") }),
        problem, el("div", { className: "row" }, cancel, left, submit));
    const count = counted(form, text, left, submit);
    const dialog = modal("picker", form);
    cancel.addEventListener("click", () => dialog.close());
    text.focus();
    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        submit.disabled = true;
        try {
            const changed = await api("PUT", "/api/posts/" + post.id, { text: text.value });
            Object.assign(post, { text: changed.text, edited_ms: changed.edited_ms, preview: changed.preview });
            article.querySelector(":scope > .text").replaceWith(textWithLinks(post.text));
            article.querySelector(":scope > .link-card")?.remove();
            if (post.preview !== null) {
                (article.querySelector(":scope > .picture") || article.querySelector(":scope > .text")).after(linkCard(post.preview));
            }
            const mark = article.querySelector(":scope > .meta .edited");
            if (mark) {
                mark.replaceWith(editedMark(post));
            } else if (post.edited_ms !== null) {
                article.querySelector(":scope > .meta time").parentNode.after(el("span", { textContent: "·" }), editedMark(post));
            }
            dialog.close();
        } catch (err) {
            problem.textContent = err.message;
            count();
        }
    });
}

// Asks why a post or an account (target: {post_id} or {user}) is reported, and sends it; heading
// names it.
function reportDialog(target, heading) {
    const reasons = [["spam", t("Spam"), t("Ads, scams, or the same thing over and over")],
        ["abuse", t("Abuse or harassment"), t("Threats, hate, or attacks on someone")],
        ["other", t("Something else"), t("Say what in the note")]];
    const choices = el("fieldset", {}, el("legend", { textContent: t("Why?") }),
        ...reasons.map(([value, label, hint], i) => el("label", { className: "choice" },
            el("input", { type: "radio", name: "reason", value, required: true, checked: i === 0 }),
            el("span", {}, el("strong", { textContent: label }), el("span", { className: "left", textContent: hint })))));
    const note = el("textarea", { id: "report-note", maxLength: 500, rows: 3, placeholder: t("Anything a moderator should know (optional)") });
    const problem = el("p", { className: "problem", role: "alert" });
    const cancel = el("button", { type: "button", textContent: t("Cancel") });
    const form = el("form", {},
        el("h2", { textContent: heading }),
        choices,
        el("label", { htmlFor: "report-note", textContent: t("Note") }), note, problem,
        el("div", { className: "row" }, cancel, el("button", { type: "submit", className: "primary", textContent: t("Send report") })));
    const dialog = modal("picker", form);
    cancel.addEventListener("click", () => dialog.close());
    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
            await api("POST", "/api/reports", { ...target, reason: form.elements.reason.value, note: note.value });
            dialog.close();
            showNotice(t("Thanks for reporting. A moderator will look at it."));
        } catch (err) {
            problem.textContent = err.message;
        }
    });
}

// What a post's link says of itself, as a card that opens it (in a new tab, telling it nothing).
function linkCard(p) {
    const card = el("a", { className: "link-card", href: p.url, target: "_blank", rel: "noopener noreferrer nofollow ugc" },
        el("span", { className: "site", textContent: p.site }),
        el("strong", { className: "title", textContent: p.title }));
    if (p.description) {
        card.append(el("span", { className: "description", textContent: p.description }));
    }
    return card;
}

// A post quoted inside another: who, when and what, in a frame that opens it (unless still).
function quoteView(q, still) {
    const block = el("div", { className: "quote" },
        el("div", { className: "meta" }, face(q.author, "small"), ...byline(q.author, q.author_display),
            el("span", { textContent: "·" }), el("a", { href: "/p/" + q.id }, timeView(q.created_ms))),
        el("p", { className: "text", textContent: q.text }));
    if (q.image !== null) {
        block.append(el("img", { className: "picture", src: "/api/images/" + q.image, alt: q.image_description || t("Picture posted by {name}", { name: q.author }), loading: "lazy" }));
    }
    block.addEventListener("click", (e) => {
        if (!still && !e.target.closest("a")) {
            location.href = "/p/" + q.id;
        }
    });
    return block;
}

// Writes a kvitter that quotes post, in a dialog; the new post goes to a "posted" event of the
// document (the home page shows it) and a notice links to it.
function quoteDialog(post) {
    const text = el("textarea", { id: "quote-text", required: true, placeholder: t("Add a comment") });
    text.setAttribute("aria-describedby", "quote-left");
    const left = el("span", { id: "quote-left", className: "left" });
    const submit = el("button", { type: "submit", className: "primary", textContent: t("Post") });
    const problem = el("p", { className: "problem", role: "alert" });
    const cancel = el("button", { type: "button", textContent: t("Cancel") });
    const form = el("form", { className: "composer" },
        el("h2", { textContent: t("Quote") }),
        el("label", { className: "visually-hidden", htmlFor: "quote-text", textContent: t("Add a comment") }), text,
        quoteView({ id: post.id, author: post.author, author_display: post.author_display, text: post.text, created_ms: post.created_ms, image: post.image }, true),
        problem, el("div", { className: "row" }, cancel, left, submit));
    const count = counted(form, text, left, submit);
    const dialog = modal("picker", form);
    cancel.addEventListener("click", () => dialog.close());
    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        submit.disabled = true;
        try {
            const made = await api("POST", "/api/posts", { text: text.value, quote_of: post.id });
            dialog.close();
            document.dispatchEvent(new CustomEvent("posted", { detail: made }));
            showNotice(t("Your post is published."), "/p/" + made.id);
        } catch (err) {
            problem.textContent = err.message;
            count();
        }
    });
}

// Who wrote something: the display name (or the name) as the link to the profile, then @name when
// the display name is not the name.
function byline(name, display) {
    const parts = [el("a", { className: "author", href: "/u/" + encodeURIComponent(name), textContent: display || name })];
    if (display) {
        parts.push(el("span", { className: "handle", textContent: "@" + name }));
    }
    return parts;
}

// A post as a card; in a thread (inThread) it does not say what it replies to, the post above does.
// A post of a stack comes as the stack, open at it, unless it is one of the stack's own (inStack).
function postView(post, me, inThread, inStack) {
    if (!inStack && post.stack !== null && post.stack.length > 1) {
        return stackView(post, me, inThread);
    }
    const article = el("article", { className: "card post" });
    // A tap anywhere on the card opens the post, as its time does: not one on a link, a button, a
    // picture, a box to write in or a quoted post (which opens that one), nor the end of selecting
    // text. The post's own page opens nothing.
    if (location.pathname !== "/p/" + post.id) {
        article.classList.add("opens");
        article.addEventListener("click", (e) => {
            if (e.target.closest("a, button, input, textarea, label, img, form, details, .quote") || String(getSelection()) !== "") {
                return;
            }
            location.href = "/p/" + post.id;
        });
    }
    const replies = el("a", { className: "action reply", href: "/p/" + post.id }, icon("reply"),
        el("span", { className: "count", textContent: post.replies > 0 ? String(post.replies) : "" }));
    replies.setAttribute("aria-label", post.replies === 1 ? t("Reply, 1 reply") : t("Reply, {n} replies", { n: post.replies }));
    if (post.pinned) {
        article.append(el("p", { className: "context" }, icon("pin"), t("Pinned")));
    }
    if (post.reposted_by !== null) {
        article.append(el("p", { className: "context" }, icon("repost"), ...tParts("{name} reposted",
            { name: el("a", { href: "/u/" + encodeURIComponent(post.reposted_by), textContent: post.reposted_by }) })));
    }
    const meta = el("div", { className: "meta" }, ...byline(post.author, post.author_display),
        el("span", { textContent: "·" }),
        el("a", { href: "/p/" + post.id }, timeView(post.created_ms)));
    if (post.edited_ms !== null) {
        meta.append(el("span", { textContent: "·" }), editedMark(post));
    }
    article.append(avatar(post.author), meta);
    if (me) {
        meta.append(el("span", { className: "end" }, postMenu(post, article, me)));
    }
    if (post.reply_to !== null && !inThread) {
        article.append(el("p", { className: "context" }, ...tParts("Replying to {name}",
            { name: el("a", { href: "/p/" + post.reply_to, textContent: post.reply_to_author }) })));
    }
    if (post.question) {
        const q = post.question;
        const asked = (language === "sv" && q.text_sv) || !q.text ? q.text_sv : q.text;
        article.append(el("p", { className: "context" }, icon("reply"), ...tParts("Answer to the daily question: {question}",
            { question: el("a", { href: "/search?tag=" + encodeURIComponent("dagensfråga"), textContent: asked }) })));
    }
    article.append(textWithLinks(post.text));
    if (post.image !== null) {
        article.append(el("img", { className: "picture", src: "/api/images/" + post.image, alt: post.image_description || t("Picture posted by {name}", { name: post.author }), loading: "lazy" }));
    }
    if (post.preview !== null) {
        article.append(linkCard(post.preview));
    }
    if (post.quote !== null) {
        article.append(quoteView(post.quote));
    }
    const repostOrQuote = (button, on, flip) => openMenu(button, [[on ? t("Undo repost") : t("Repost"), flip], [t("Quote"), () => quoteDialog(post)]]);
    article.append(el("div", { className: "actions" }, replies,
        toggle(post, me, "repost", t("Repost"), "reposts", "reposted_by_me", repostOrQuote),
        toggle(post, me, "like", t("Like"), "likes", "liked_by_me"),
        toggle(post, me, "bookmark", t("Bookmark"), null, "bookmarked_by_me")));
    return article;
}

// A stack: its kvitter side by side in one frame, one in view, swiped (or stepped through with the
// arrows) in the order they were written; it opens at post. Under it a dot for each, the one in view
// filled; the frame is as tall as that one. Each of the others is read as it comes near the view.
function stackView(post, me, inThread) {
    const track = el("div", { className: "track" });
    const start = post.stack.indexOf(post.id);
    for (const id of post.stack) {
        const slide = id === post.id ? postView(post, me, inThread, true) : el("article", { className: "card post" });
        slide.dataset.id = id;
        track.append(slide);
    }
    const back = el("button", { type: "button", className: "icon-button" }, icon("left"));
    back.setAttribute("aria-label", t("Previous"));
    const forth = el("button", { type: "button", className: "icon-button" }, icon("right"));
    forth.setAttribute("aria-label", t("Next"));
    const where = el("span", { className: "visually-hidden" });
    const dots = el("span", { className: "dots" });
    dots.setAttribute("aria-hidden", "true");
    const at = () => (track.clientWidth > 0 ? Math.round(track.scrollLeft / track.clientWidth) : start);
    const show = () => {
        const n = track.children.length;
        const i = Math.min(at(), n - 1);
        where.textContent = (i + 1) + " / " + n;
        dots.replaceChildren(...[...track.children].map((_, j) => el("span", { className: j === i ? "on" : "" })));
        back.disabled = i === 0;
        forth.disabled = i >= n - 1;
        if (track.clientWidth > 0 && n > 0) {
            track.style.height = track.children[i].offsetHeight + "px";
        }
    };
    const fit = new ResizeObserver(show); // a kvitter read, a picture loaded, a narrower page
    [...track.children].forEach((a) => fit.observe(a));
    const step = (by) => track.scrollBy({ left: by * track.clientWidth, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    back.addEventListener("click", () => step(-1));
    forth.addEventListener("click", () => step(1));
    track.addEventListener("scroll", show, { passive: true });
    // A kvitter of it deleted (or read): the last one deleted takes the stack with it, and the one left
    // of two stands as a post of its own, once read.
    new MutationObserver(() => {
        const left = track.children;
        if (left.length === 0) {
            stack.remove();
        } else if (left.length === 1 && left[0].hasChildNodes()) {
            stack.replaceWith(left[0]);
        } else {
            if (left.length === 1) {
                read(left[0]);
            }
            show();
        }
    }).observe(track, { childList: true });
    // A kvitter not read yet, read; one that could not be (a 429 when many are read at once) is read
    // again when it is scrolled to.
    const read = (slide) => {
        if (slide.hasChildNodes() || slide.dataset.reading) {
            return;
        }
        slide.dataset.reading = "1";
        api("GET", "/api/posts/" + slide.dataset.id)
            .then((p) => {
                near.unobserve(slide);
                const view = postView(p, me, inThread, true);
                slide.replaceWith(view);
                fit.observe(view);
            })
            .catch((e) => {
                delete slide.dataset.reading;
                showError(e.message);
            });
    };
    const near = new IntersectionObserver((seen) => seen.filter((s) => s.isIntersecting).forEach((s) => read(s.target)),
        { root: track, rootMargin: "0px 100%" });
    track.addEventListener("scroll", () => read(track.children[Math.min(at(), track.children.length - 1)]), { passive: true });
    // once on the page and laid out: at post, then the ones beside it read
    const placed = new ResizeObserver(() => {
        if (track.clientWidth > 0) {
            placed.disconnect();
            track.scrollLeft = start * track.clientWidth;
            show();
            track.querySelectorAll("article:empty").forEach((a) => near.observe(a));
        }
    });
    placed.observe(track);
    show();
    const stack = el("section", { className: "stack" }, track, el("div", { className: "steps" }, back, dots, where, forth));
    stack.setAttribute("aria-label", t("A stack of {n} posts", { n: post.stack.length }));
    return stack;
}

// The pages of a page route (path), its items under key: show(item) for each, and empty() when the
// first page has none. The more button asks for the next page, shows once there is one and hides
// after the last; it asks by itself as it comes near the screen (onScroll, unless false: a list that
// grows upwards would jump), and stays for the keyboard. Returns the function that loads the next
// page (load(true): the first again) and gives the page.
function pages(path, key, more, show, empty, onScroll = true) {
    let before = null;
    let busy = false;
    more.hidden = true;
    const near = onScroll && new IntersectionObserver((seen) => {
        if (seen.some((s) => s.isIntersecting) && !more.hidden) {
            load();
        }
    }, { rootMargin: "0px 0px 600px 0px" });
    const load = async (first) => {
        if (busy && first !== true) {
            return null;
        }
        busy = true;
        try {
            return await attempt(async () => {
                if (first === true) {
                    before = null;
                }
                const sep = path.includes("?") ? "&" : "?";
                const page = await api("GET", path + (before === null ? "" : sep + "before=" + before));
                page[key].forEach(show);
                if (before === null && page[key].length === 0 && empty) {
                    empty();
                }
                before = page.next;
                more.hidden = page.next === null;
                return page;
            });
        } finally {
            busy = false;
            if (near) { // looks again: a page too short to move the button off the screen asks for the next
                near.unobserve(more);
                near.observe(more);
            }
        }
    };
    more.addEventListener("click", load);
    return load;
}

// A list of posts from a page route, with a "More" button for the next page; empty() gives what
// shows in its place when there is none, view(post) each item (postView by default).
function postList(container, path, me, empty, view) {
    const list = el("div", { className: "posts" });
    const more = el("button", { type: "button", className: "more", textContent: t("More") });
    container.append(list, more);
    pages(path, "posts", more, (p) => list.append(view ? view(p) : postView(p, me)), empty && (() => list.replaceWith(empty())))();
    return list;
}

// On a phone the box to write in is one line while it is empty (style.css .composer.folded): it
// opens when it gets the focus, and folds again on a tap elsewhere while still empty (with no
// picture chosen). Folding on a tap, not on losing the focus: a tap on one of its buttons takes
// the focus from the text on some phones, and folding then would move the button away.
function foldable(form, text) {
    const fold = () => form.classList.toggle("folded", text.value.trim() === "" && form.querySelector(".preview:not([hidden])") === null);
    form.addEventListener("focusin", () => form.classList.remove("folded"));
    document.addEventListener("pointerdown", (e) => {
        if (!form.contains(e.target)) {
            fold();
        }
    });
    fold();
}

// The characters left in text (most, 280 unless given) on the ring left, with the number from 20
// left; submit is allowed for 1 to most. Ctrl or Cmd+Enter submits. Returns the function that counts
// again.
function counted(form, text, left, submit, most = 280) {
    const count = () => {
        const used = [...text.value.trim()].length;
        const n = most - used;
        left.style.setProperty("--used", String(Math.min(used / most, 1)));
        left.classList.toggle("empty", used === 0);
        left.classList.toggle("near", n <= 20 && n >= 0);
        left.classList.toggle("over", n < 0);
        const shown = el("span", { textContent: n <= 20 ? String(n) : "" });
        shown.setAttribute("aria-hidden", "true");
        left.replaceChildren(shown, el("span", { className: "visually-hidden", textContent: t("{n} characters left", { n }) }));
        submit.disabled = used === 0 || n < 0;
    };
    text.addEventListener("input", count);
    text.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
            e.preventDefault();
            if (!submit.disabled) {
                form.requestSubmit();
            }
        }
    });
    count();
    return count;
}

// The box to write a kvitter (or a reply to replyTo, a post's id), each new post handed to posted.
// A picture comes from the button, a paste or a drop, and shows before it is posted.
function composer(me, replyTo, posted) {
    const form = document.getElementById("compose");
    const text = document.getElementById("text");
    const picture = document.getElementById("picture");
    const preview = document.getElementById("preview");
    const submit = form.querySelector("button[type=submit]");
    const count = counted(form, text, document.getElementById("left"), submit);
    // A stack (not in a reply): Add another keeps what is written as the stack's next kvitter (at
    // most 10 in all), and Post posts them in order, each after the first joining its stack.
    const drafts = [];
    const kept = el("ol", { className: "drafts" });
    const another = el("button", { type: "button", className: "icon-button" }, icon("plus"));
    another.setAttribute("aria-label", t("Add another post"));
    another.title = t("Add another post");
    const recount = () => {
        count();
        another.disabled = submit.disabled || drafts.length >= 9;
        if (drafts.length > 0 && text.value.trim() === "") {
            submit.disabled = false;
        }
    };
    if (replyTo === null) {
        form.prepend(kept);
        document.getElementById("left").before(another);
        text.addEventListener("input", recount);
        recount();
    }
    foldable(form, text);
    // what the chosen picture shows, in the poster's words: its alternative text for those who cannot see it
    const said = el("input", { id: "picture-description", type: "text", maxLength: 1000, placeholder: t("What the picture shows, for those who cannot see it (optional)") });
    const describe = el("div", { className: "describe", hidden: true },
        el("label", { className: "visually-hidden", htmlFor: "picture-description", textContent: t("Describe the picture") }), said);
    preview.after(describe);
    let chosen = null;
    const choose = (file) => {
        if (preview.firstChild) {
            URL.revokeObjectURL(preview.querySelector("img").src);
        }
        preview.replaceChildren();
        chosen = null;
        picture.value = "";
        said.value = "";
        describe.hidden = true;
        if (!file) {
            preview.hidden = true;
            return;
        }
        if (file.type !== "image/jpeg" && file.type !== "image/png") {
            showError(t("A picture must be a JPEG or PNG file."));
            preview.hidden = true;
            return;
        }
        chosen = file;
        const remove = el("button", { type: "button", className: "icon-button" }, icon("close"));
        remove.setAttribute("aria-label", t("Remove the picture"));
        remove.addEventListener("click", () => choose(null));
        preview.append(el("img", { src: URL.createObjectURL(file), alt: t("The picture to post") }), remove);
        preview.hidden = false;
        describe.hidden = false;
    };
    picture.closest("label").after(emojiButton(text));
    picture.addEventListener("change", () => choose(picture.files[0] || null));
    text.addEventListener("paste", (e) => {
        const file = [...e.clipboardData.files].find((f) => f.type.startsWith("image/"));
        if (file) {
            e.preventDefault();
            choose(file);
        }
    });
    form.addEventListener("dragover", (e) => {
        if (e.dataTransfer.types.includes("Files")) {
            e.preventDefault();
            form.classList.add("dragging");
        }
    });
    form.addEventListener("dragleave", () => form.classList.remove("dragging"));
    form.addEventListener("drop", (e) => {
        form.classList.remove("dragging");
        if (e.dataTransfer.files.length > 0) {
            e.preventDefault();
            choose(e.dataTransfer.files[0]);
        }
    });
    another.addEventListener("click", () => {
        const draft = { text: text.value, file: chosen, said: said.value };
        const remove = el("button", { type: "button", className: "icon-button" }, icon("close"));
        remove.setAttribute("aria-label", t("Remove"));
        draft.item = el("li", {}, el("span", { className: "text", textContent: draft.text }),
            ...(draft.file ? [icon("image"), el("span", { className: "visually-hidden", textContent: t("with a picture") })] : []), remove);
        remove.addEventListener("click", () => {
            drafts.splice(drafts.indexOf(draft), 1);
            draft.item.remove();
            recount();
        });
        drafts.push(draft);
        kept.append(draft.item);
        text.value = "";
        choose(null);
        recount();
        text.focus();
    });
    let stack = 0; // the first kvitter's id, once the first of a stack is posted
    const publish = async (words, file, alt) => {
        const body = { text: words };
        if (replyTo !== null) {
            body.reply_to = replyTo;
        }
        if (file) {
            body.image = (await api("POST", "/api/images", file)).id;
            body.image_description = alt;
        }
        if (stack !== 0) {
            body.stack = stack;
        }
        return api("POST", "/api/posts", body);
    };
    form.hidden = false;
    form.addEventListener("submit", (event) => {
        event.preventDefault();
        submit.disabled = true;
        attempt(async () => {
            // one that fails stays, with those after it, and Post again goes on with the same stack
            while (drafts.length > 0) {
                const d = drafts[0];
                const made = await publish(d.text, d.file, d.said);
                stack = stack || made.id;
                drafts.shift();
                d.item.remove();
            }
            let made = null;
            if (text.value.trim() !== "") {
                made = await publish(text.value, chosen, said.value);
                text.value = "";
                choose(null);
            }
            posted(stack !== 0 ? await api("GET", "/api/posts/" + stack) : made);
            stack = 0;
        }).finally(recount);
    });
}

// The emoji offered beside a box to write in; any other can still be typed or pasted. No flags:
// Windows shows them as letters.
const emoji = ["😀", "😂", "😅", "🥲", "😊", "😍", "🥰", "😘", "😉", "😎", "🤗", "🤔", "🙄", "😮", "🤯", "😢",
    "😭", "😡", "🥳", "😴", "👍", "👎", "👏", "🙌", "🙏", "💪", "👋", "❤️", "💚", "🔥", "✨", "🎉",
    "☕", "🌸", "🌷", "🌲", "🐦", "☀️", "🌧️", "❄️"];

// A button that offers the emoji and puts the one chosen into text where its cursor is (in place of
// what is selected), as if typed: the count of characters follows.
function emojiButton(text) {
    const button = el("button", { type: "button", className: "icon-button" }, icon("smile"));
    button.setAttribute("aria-label", t("Add an emoji"));
    button.setAttribute("aria-haspopup", "true");
    button.addEventListener("click", () => openMenu(button, emoji.map((e) => [e, () => {
        text.setRangeText(e, text.selectionStart, text.selectionEnd, "end");
        text.dispatchEvent(new Event("input"));
        text.focus();
    }]), "emoji"));
    return button;
}

// Words: letters (ASCII and Latin-1), digits and _, as in src/words.vo. An @ or # starts a word when
// it begins the text or follows anything else but such a character or &.
const word = "A-Za-z0-9_À-ÖØ-öø-ÿ";
const linkable = new RegExp("(^|[^" + word + "&])([@#])([" + word + "]+)", "g");

// A post's text in a paragraph: each code span (what is between a pair of backticks, as
// src/words.vo's outside_code) in a code element, without the backticks and nothing in it a link;
// elsewhere each web address a link (http and https only, opened in a new tab), each @name a link to
// that profile and each #tag to its posts; text nodes, code and links only.
const codeSpan = /`([^`]+)`/g;
function textWithLinks(text) {
    const p = el("p", { className: "text" });
    let at = 0;
    for (const m of text.matchAll(codeSpan)) {
        p.append(...webLinks(text.slice(at, m.index)).childNodes, el("code", { textContent: m[1] }));
        at = m.index + m[0].length;
    }
    p.append(...webLinks(text.slice(at)).childNodes);
    return p;
}

const webAddress = /https?:\/\/[^\s<>"'(){}[\]]+/g;
function webLinks(text) {
    const p = el("p", { className: "text" });
    let at = 0;
    for (const m of text.matchAll(webAddress)) {
        const url = m[0].replace(/[.,;:!?]+$/, "");
        p.append(...wordsWithLinks(text.slice(at, m.index)).childNodes,
            el("a", { href: url, target: "_blank", rel: "noopener noreferrer nofollow ugc", textContent: shortUrl(url) }));
        at = m.index + url.length;
    }
    p.append(...wordsWithLinks(text.slice(at)).childNodes);
    return p;
}

// A web address as a post shows it: without the scheme, at most 40 characters.
function shortUrl(url) {
    const bare = url.replace(/^https?:\/\//, "");
    return [...bare].length > 40 ? [...bare].slice(0, 39).join("") + "…" : bare;
}

function wordsWithLinks(text) {
    const p = el("p", { className: "text" });
    let at = 0;
    for (const m of text.matchAll(linkable)) {
        const [, before, sign, run] = m;
        let href = null;
        if (sign === "@" && /^[a-z0-9_]{3,15}$/.test(run)) {
            href = "/u/" + run;
        } else if (sign === "#" && /[A-Za-zÀ-ÖØ-öø-ÿ]/.test(run) && [...run].length <= 50) {
            href = "/search?tag=" + encodeURIComponent(run.toLowerCase());
        }
        if (href) {
            const start = m.index + before.length;
            p.append(text.slice(at, start), el("a", { href, textContent: sign + run }));
            at = start + 1 + run.length;
        }
    }
    p.append(text.slice(at));
    return p;
}
