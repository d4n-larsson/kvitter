// messages.html: the caller's conversations, the latest first. A message to the caller (the live
// stream's dm event) brings its conversation to the top, and while someone writes, their card says so.
"use strict";

function conversationView(c) {
    const said = c.last.sender === c.with ? c.last.text : t("You: {text}", { text: c.last.text });
    const meta = el("div", { className: "meta" },
        el("a", { className: "author", href: "/messages/" + encodeURIComponent(c.with), textContent: c.with }),
        el("span", { textContent: "·" }),
        timeView(c.last.created_ms));
    if (c.unread > 0) {
        meta.append(el("span", { className: "badge end", textContent: t("{n} new", { n: c.unread }) }));
    }
    const card = el("article", { className: "card post conversation" + (c.unread > 0 ? " unread" : "") },
        avatar(c.with),
        meta,
        el("p", { className: "text said", textContent: said }),
        el("p", { className: "text typing", hidden: true, textContent: t("{name} is writing…", { name: c.with }) }));
    card.dataset.with = c.with;
    card.dataset.unread = c.unread;
    return card;
}

// The card of the conversation with name, if it is listed.
function cardOf(list, name) {
    return [...list.querySelectorAll(".conversation")].find((card) => card.dataset.with === name);
}

// A typing event comes every 3 s while they write: quiet for 6 s, they have stopped.
function showTyping(card, on) {
    card.querySelector(".typing").hidden = !on;
    card.querySelector(".said").hidden = on;
}

// Asks whom to message: names as they are typed, each a link to the conversation.
function newMessage(me) {
    const to = el("input", { id: "to", type: "search", autocomplete: "off", placeholder: t("Their name") });
    const results = el("ul", { className: "people" });
    const cancel = el("button", { type: "button", textContent: t("Cancel") });
    const dialog = modal("picker",
        el("h2", { textContent: t("New message") }),
        el("label", { htmlFor: "to", textContent: t("To") }), to, results,
        el("div", { className: "row" }, cancel));
    cancel.addEventListener("click", () => dialog.close());
    let timer = null;
    to.addEventListener("input", () => {
        clearTimeout(timer);
        timer = setTimeout(() => attempt(async () => {
            const asked = to.value.trim().replace(/^@/, "");
            if (!asked) {
                results.replaceChildren();
                return;
            }
            const found = await api("GET", "/api/search/users?q=" + encodeURIComponent(asked));
            if (to.value.trim().replace(/^@/, "") !== asked) {
                return;
            }
            results.replaceChildren(...found.users.filter((n) => n !== me).map((name) =>
                el("li", {}, el("a", { href: "/messages/" + encodeURIComponent(name) }, face(name, "small"), name))));
            if (results.children.length === 0) {
                results.append(el("li", { textContent: t("Nobody by that name.") }));
            }
        }), 200);
    });
}

(async () => {
    const me = await signedIn(true);
    if (!me) {
        return;
    }
    document.getElementById("new").addEventListener("click", () => newMessage(me));
    const list = document.getElementById("list");
    pages("/api/conversations", "conversations", document.getElementById("more"),
        (c) => list.append(conversationView(c)),
        () => list.append(el("p", { className: "empty", textContent: t("No conversations yet. Start one with New message.") })))();
    const quiet = {};
    document.addEventListener("typing", (e) => {
        const name = e.detail.name;
        const card = cardOf(list, name);
        if (card) {
            showTyping(card, true);
            clearTimeout(quiet[name]);
            quiet[name] = setTimeout(() => showTyping(card, false), 6000);
        }
    });
    document.addEventListener("dm", (e) => {
        const m = e.detail;
        const old = cardOf(list, m.sender);
        clearTimeout(quiet[m.sender]);
        list.querySelector(".empty")?.remove();
        old?.remove();
        list.prepend(conversationView({ with: m.sender, last: m, unread: (old ? Number(old.dataset.unread) : 0) + 1 }));
    });
})();
