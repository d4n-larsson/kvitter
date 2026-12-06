// conversation.html: the messages with one user, oldest at the top; showing them marks them read.
// Theirs come in as they are sent (the live stream's dm events), and while they write, it says so.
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
    const page = await pages(path, "messages", document.getElementById("older"), (m) => list.prepend(messageView(m, me)), null, false)();
    const theirs = page && page.messages.find((m) => m.sender === name);
    if (theirs) {
        await attempt(() => api("PUT", path + "/read", { up_to: theirs.id }));
    }
    // a typing event comes every 3 s while they write: quiet for 6 s, they have stopped
    const typing = el("p", { className: "typing", hidden: true, textContent: t("{name} is writing…", { name }) });
    list.after(typing);
    let quiet = null;
    document.addEventListener("typing", (e) => {
        if (e.detail.name === name) {
            typing.hidden = false;
            clearTimeout(quiet);
            quiet = setTimeout(() => { typing.hidden = true; }, 6000);
        }
    });
    document.addEventListener("dm", (e) => {
        if (e.detail.sender === name) {
            clearTimeout(quiet);
            typing.hidden = true;
            list.append(messageView(e.detail, me));
            attempt(() => api("PUT", path + "/read", { up_to: e.detail.id }));
        }
    });
    const form = document.getElementById("compose");
    const text = document.getElementById("text");
    const submit = form.querySelector("button[type=submit]");
    const left = document.getElementById("left");
    left.before(emojiButton(text));
    const count = counted(form, text, left, submit);
    form.hidden = false;
    let told = 0;
    text.addEventListener("input", () => {
        if (text.value.trim() && Date.now() - told > 3000) {
            told = Date.now();
            api("POST", path + "/typing").catch(() => {});
        }
    });
    form.addEventListener("submit", (event) => {
        event.preventDefault();
        submit.disabled = true;
        attempt(async () => {
            list.append(messageView(await api("POST", path, { text: text.value }), me));
            text.value = "";
        }).finally(count);
    });
})();
