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
    return el("article", { className: "card post message" + (mine ? " mine" : "") }, meta, el("p", { className: "text", textContent: m.text }));
}

(async () => {
    const name = decodeURIComponent(location.pathname.slice("/messages/".length));
    const path = "/api/conversations/" + encodeURIComponent(name);
    const me = await signedIn();
    if (!me) {
        location.href = "/sign-in?next=" + encodeURIComponent(location.pathname);
        return;
    }
    document.title = name + " – kvitter";
    const heading = document.getElementById("heading");
    heading.replaceChildren(el("span", { className: "identity" }, face(name), el("span", {}, ...tParts("Messages with {name}", { name: el("a", { href: "/u/" + encodeURIComponent(name), textContent: name }) }))));
    const list = document.getElementById("list");
    const older = document.getElementById("older");
    let before = null;
    let marked = false;
    const load = () => attempt(async () => {
        const page = await api("GET", path + (before === null ? "" : "?before=" + before));
        for (const m of page.messages) {
            list.prepend(messageView(m, me));
        }
        const theirs = page.messages.find((m) => m.sender === name);
        if (!marked && theirs) {
            await api("PUT", path + "/read", { up_to: theirs.id });
        }
        marked = true;
        before = page.next;
        older.hidden = page.next === null;
    });
    older.addEventListener("click", load);
    await load();
    const form = document.getElementById("compose");
    const text = document.getElementById("text");
    const submit = form.querySelector("button[type=submit]");
    const count = counted(form, text, document.getElementById("left"), submit);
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
