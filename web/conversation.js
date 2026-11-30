// conversation.html: the messages with one user, oldest at the top; showing them marks them read.
"use strict";

function messageView(m, me) {
    const mine = m.sender === me;
    const meta = el("div", { className: "meta" },
        el("span", { className: "author", textContent: mine ? t("You") : m.sender }),
        el("span", { textContent: "·" }),
        timeView(m.created_ms));
    if (mine) {
        meta.append(el("span", { textContent: m.read ? t("Read") : t("Sent") }));
    }
    const article = el("article", { className: "card post message" + (mine ? " mine" : "") }, meta);
    if (m.flags.length > 0) {
        article.append(el("p", { className: "flagged", role: "note", textContent: t("Careful: this message looks like spam or a scam ({why}). Don't share a password or a code, and don't pay anyone you don't know.", { why: flagged(m.flags) }) }));
    }
    article.append(el("p", { className: "text", textContent: m.text }));
    return article;
}

(async () => {
    const name = decodeURIComponent(location.pathname.slice("/messages/".length));
    const path = "/api/conversations/" + encodeURIComponent(name);
    const me = await signedIn(true);
    if (!me) {
        return;
    }
    document.title = name + " – kvitter";
    const heading = document.getElementById("heading");
    heading.replaceChildren(el("span", { className: "identity" }, face(name), el("span", {}, ...tParts("Messages with {name}", { name: el("a", { href: "/u/" + encodeURIComponent(name), textContent: name }) }))));
    const list = document.getElementById("list");
    const page = await pages(path, "messages", document.getElementById("older"), (m) => list.prepend(messageView(m, me)))();
    const theirs = page && page.messages.find((m) => m.sender === name);
    if (theirs) {
        await attempt(() => api("PUT", path + "/read", { up_to: theirs.id }));
    }
    const form = document.getElementById("compose");
    const text = document.getElementById("text");
    const submit = form.querySelector("button[type=submit]");
    const left = document.getElementById("left");
    left.before(emojiButton(text));
    const count = counted(form, text, left, submit);
    form.hidden = false;
    form.addEventListener("submit", (event) => {
        event.preventDefault();
        submit.disabled = true;
        attempt(async () => {
            list.append(messageView(await api("POST", path, { text: text.value }), me));
            text.value = "";
        }).finally(count);
    });
})();
