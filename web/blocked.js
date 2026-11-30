// blocked.html: the users the caller mutes and blocks, each with a button that takes it back.
"use strict";

// The names one list route gives, each with its undo button (verb is mute or block).
async function people(id, verb, label) {
    const list = document.getElementById(id);
    const found = await api("GET", "/api/me/" + verb + "s");
    for (const name of found.users) {
        const undo = el("button", { type: "button", textContent: label });
        undo.setAttribute("aria-label", label + " " + name);
        const item = el("li", {}, el("a", { href: "/u/" + encodeURIComponent(name) }, face(name, "small"), name), undo);
        undo.addEventListener("click", () => attempt(async () => {
            await api("DELETE", "/api/users/" + encodeURIComponent(name) + "/" + verb);
            item.remove();
            if (list.children.length === 0) {
                list.append(el("li", { textContent: t("Nobody.") }));
            }
        }));
        list.append(item);
    }
    if (found.users.length === 0) {
        list.append(el("li", { textContent: t("Nobody.") }));
    }
}

(async () => {
    const me = await signedIn();
    if (!me) {
        location.href = "/sign-in?next=%2Fblocked";
        return;
    }
    await attempt(() => people("mutes", "mute", t("Unmute")));
    await attempt(() => people("blocks", "block", t("Unblock")));
})();
