// moderation.html: the open reports, for moderators, each with what can be done about it.
"use strict";

const why = { spam: t("Spam"), abuse: t("Abuse or harassment"), other: t("Something else") };

// One report: whom it is about, the kvitter as it was reported (or the account), why, and by whom.
function reportView(r, done) {
    const meta = el("div", { className: "meta" }, ...byline(r.user, ""));
    if (r.suspended) {
        meta.append(el("span", { className: "badge", textContent: t("Suspended") }));
    }
    meta.append(el("span", { textContent: "·" }), timeView(r.created_ms));
    const item = el("article", { className: "card post report" }, avatar(r.user), meta);
    if (r.post_id === null) {
        item.append(el("p", { className: "context", textContent: t("The account was reported.") }));
    } else {
        const quoted = el("blockquote", { className: "quote reported" }, el("p", { className: "text", textContent: r.post_text }));
        item.append(quoted);
        if (r.post_gone) {
            item.append(el("p", { className: "context", textContent: t("Deleted since.") }));
        }
    }
    item.append(el("p", {}, el("strong", { textContent: why[r.reason] || r.reason }),
        r.note ? el("span", { textContent: ": " + r.note }) : "",
        el("span", { className: "left", textContent: " — " + t("reported by {name}", { name: r.reporter }) })));
    const act = (action) => attempt(async () => {
        await api("PUT", "/api/moderation/reports/" + r.id, { action });
        done();
    });
    const buttons = [el("button", { type: "button", textContent: t("Dismiss") })];
    buttons[0].addEventListener("click", () => act("dismiss"));
    if (r.post_id !== null && !r.post_gone) {
        const remove = el("button", { type: "button", textContent: t("Remove kvitter") });
        remove.addEventListener("click", () => act("remove"));
        buttons.push(remove);
    }
    if (!r.suspended) {
        const suspend = el("button", { type: "button", className: "danger", textContent: t("Suspend account") });
        suspend.addEventListener("click", async () => {
            if (await confirmAction(t("Suspend {name}?", { name: r.user }), t("They are signed out and cannot sign in, and their posts are hidden from everyone until the suspension is lifted on their profile."), t("Suspend"))) {
                act("suspend");
            }
        });
        buttons.push(suspend);
    }
    item.append(el("div", { className: "row end" }, ...buttons));
    return item;
}

(async () => {
    const me = await signedIn();
    if (!me) {
        location.href = "/sign-in?next=%2Fmoderation";
        return;
    }
    const list = document.getElementById("list");
    const more = document.getElementById("more");
    let before = null;
    // the first page again: an action may close several reports
    const reload = () => {
        before = null;
        list.replaceChildren();
        load();
    };
    const load = () => attempt(async () => {
        const page = await api("GET", "/api/moderation/reports" + (before === null ? "" : "?before=" + before));
        for (const r of page.reports) {
            list.append(reportView(r, reload));
        }
        if (before === null && page.reports.length === 0) {
            list.append(el("p", { className: "empty", textContent: t("No open reports.") }));
        }
        before = page.next;
        more.hidden = page.next === null;
    });
    more.addEventListener("click", load);
    load();
})();
