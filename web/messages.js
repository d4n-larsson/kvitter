// messages.html: the caller's conversations, the latest first.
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
    return el("article", { className: "card post conversation" + (c.unread > 0 ? " unread" : "") },
        avatar(c.with),
        meta,
        el("p", { className: "text", textContent: said }));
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
})();
