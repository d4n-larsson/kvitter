// moderation.html: the open reports, for moderators, each with what can be done about it, and the
// requests for an invite, the daily questions waiting, and the statistics.
"use strict";

const statNames = {
    "accounts": t("Accounts made"), "kvitter": t("Kvitter written"), "authors": t("Accounts that wrote"),
    "messages": t("Messages sent"), "invites used": t("Invites used"),
    "question hidden": t("Accounts that hid today's question"), "reports": t("Reports made"),
};

const why = { spam: t("Spam"), abuse: t("Abuse or harassment"), other: t("Something else") };

// One action of the moderators' log, in words; a deleted account has no name.
function actionView(a) {
    const who = (name) => name === null ? t("a deleted account") : name;
    const words = {
        dismissed: t("{moderator} dismissed a report about {user}"),
        removed: t("{moderator} removed a kvitter by {user}"),
        suspended: t("{moderator} suspended {user}"),
        lifted: t("{moderator} lifted the suspension of {user}"),
        invited: t("{moderator} sent an invite to someone who asked"),
        declined: t("{moderator} declined an invite request"),
        queued: t("{moderator} queued a question: {note}"),
        dropped: t("{moderator} deleted a question: {note}"),
    }[a.action] || a.action;
    const text = words.replace("{moderator}", who(a.moderator)).replace("{user}", who(a.user)).replace("{note}", a.note);
    return el("li", { className: "meta" }, el("span", { textContent: text }), el("span", { textContent: "·" }), timeView(a.at_ms));
}

// One report: whom it is about, the kvitter as it was reported (or the account), why, and by whom.
function reportView(r, done) {
    const meta = el("div", { className: "meta" }, ...byline(r.user, ""));
    if (r.suspended) {
        meta.append(el("span", { className: "badge", textContent: t("Suspended") }));
    }
    meta.append(el("span", { textContent: "·" }), timeView(r.created_ms));
    const item = el("article", { className: "card post report" }, avatar(r.user), meta);
    if (r.message_id !== null) {
        item.append(el("p", { className: "context", textContent: t("A direct message, flagged: {why}.", { why: flagged(r.flags) }) }),
            el("blockquote", { className: "quote reported" }, el("p", { className: "text", textContent: r.message_text })));
    } else if (r.post_id === null) {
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
        el("span", { className: "left", textContent: " — " + (r.reporter === null ? t("flagged by kvitter's own check") : t("reported by {name}", { name: r.reporter })) })));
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

// One request for an invite: the address, when, the few words, and the two answers.
function requestView(r, done) {
    const item = el("article", { className: "card post" },
        el("div", { className: "meta" }, el("strong", { textContent: r.email }), el("span", { textContent: "·" }), timeView(r.created_ms)));
    if (r.note) {
        item.append(el("p", { className: "text", textContent: r.note }));
    }
    const answer = (method, path) => attempt(async () => {
        await api(method, path);
        done();
    });
    const decline = el("button", { type: "button", textContent: t("Decline") });
    decline.addEventListener("click", () => answer("DELETE", "/api/moderation/invite-requests/" + r.id));
    const send = el("button", { type: "button", className: "primary", textContent: t("Send invite") });
    send.addEventListener("click", () => answer("POST", "/api/moderation/invite-requests/" + r.id + "/invite"));
    item.append(el("div", { className: "row end" }, decline, send));
    return item;
}

// A moderator's session without a code yet: the page asks for one (or for two-factor login to be
// turned on first) and shows nothing else.
function askCode() {
    const card = document.getElementById("second-factor");
    for (const part of document.querySelector("main").children) {
        part.hidden = !(part === card || part.id === "error" || part.tagName === "H1" || part.classList.contains("site-footer"));
    }
    card.hidden = false;
    const form = document.getElementById("second-factor-form");
    form.hidden = !twoFactor;
    document.getElementById("second-factor-setup").hidden = twoFactor;
    form.addEventListener("submit", (e) => {
        e.preventDefault();
        attempt(async () => {
            await api("POST", "/api/me/second-factor", { code: document.getElementById("second-factor-code").value });
            location.reload();
        });
    });
}

(async () => {
    const me = await signedIn(true);
    if (!me) {
        return;
    }
    if (secondFactor) {
        askCode();
        return;
    }
    const list = document.getElementById("list");
    // the first page again: an action may close several reports
    const reload = () => {
        list.replaceChildren();
        load(true);
    };
    const load = pages("/api/moderation/reports", "reports", document.getElementById("more"),
        (r) => list.append(reportView(r, reload)),
        () => list.append(el("p", { className: "empty", textContent: t("No open reports.") })));
    load();
    const actions = document.getElementById("actions");
    pages("/api/moderation/log", "actions", document.getElementById("actions-more"),
        (a) => actions.append(actionView(a)),
        () => actions.append(el("li", { className: "empty", textContent: t("Nothing yet.") })))();
    const requests = document.getElementById("requests");
    const loadRequests = () => attempt(async () => {
        const found = (await api("GET", "/api/moderation/invite-requests")).requests;
        requests.replaceChildren(...(found.length ? found.map((r) => requestView(r, loadRequests))
            : [el("p", { className: "empty", textContent: t("No one is asking for an invite.") })]));
    });
    loadRequests();
    const queue = document.getElementById("questions");
    const loadQuestions = () => attempt(async () => {
        const found = (await api("GET", "/api/moderation/questions")).questions;
        queue.replaceChildren(...(found.length ? found.map((q) => {
            const drop = el("button", { type: "button", textContent: t("Delete") });
            drop.addEventListener("click", () => attempt(async () => {
                await api("DELETE", "/api/moderation/questions/" + q.id);
                loadQuestions();
            }));
            return el("div", { className: "row waiting" },
                el("span", { textContent: [q.text_sv, q.text].filter(Boolean).join(" / ") }), drop);
        }) : [el("p", { className: "empty", textContent: t("No question is waiting: tomorrow has none.") })]));
    });
    const asking = document.getElementById("new-question");
    asking.addEventListener("submit", (e) => {
        e.preventDefault();
        attempt(async () => {
            const input = document.getElementById("question-text");
            const sv = document.getElementById("question-sv");
            await api("POST", "/api/moderation/questions", { text: input.value, text_sv: sv.value });
            input.value = "";
            sv.value = "";
            loadQuestions();
        });
    });
    loadQuestions();
    attempt(async () => {
        const rows = (await api("GET", "/api/moderation/stats")).stats.map((s) => el("tr", {},
            el("th", { scope: "row", textContent: statNames[s.what] || s.what }),
            ...[s.total, s.month, s.week].map((n) => el("td", { textContent: n.toLocaleString(language) }))));
        document.querySelector("#stats tbody").replaceChildren(...rows);
    });
})();
