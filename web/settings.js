// settings.html: a new password, the email address, invites, where the user is signed in, the
// language, and deleting the account.
"use strict";

function day(ms) {
    return new Date(ms).toLocaleDateString(language, { day: "numeric", month: "short", year: "numeric" });
}

// The sessions as a list, this one first; the button signs out the others when there are any.
async function showSessions() {
    const found = (await api("GET", "/api/me/sessions")).sessions;
    found.sort((a, b) => b.current - a.current);
    const list = document.getElementById("sessions");
    list.replaceChildren(...found.map((s) => el("li", {},
        el("span", {}, el("strong", { textContent: s.current ? t("This browser") : t("Another browser") }),
            el("span", { className: "left", textContent: " · " + t("signed in {day}, until {until}", { day: day(s.created_ms), until: day(s.expires_ms) }) })))));
    if (found.length === 0) {
        list.append(el("li", { textContent: t("Only programs with a token.") }));
    }
    document.getElementById("sign-out-others").disabled = !found.some((s) => !s.current);
}

// The caller's invites: whom each let in, or until when an open one works (and withdrawing it), and
// how many of 5 are left.
async function showInvites() {
    const found = await api("GET", "/api/me/invites");
    document.getElementById("invites-left").textContent = t("kvitter is invite-only. You have {n} of 5 invites left; one withdrawn or unused for 14 days comes back.", { n: found.left });
    document.getElementById("make-invite").disabled = found.left === 0;
    document.getElementById("invites").replaceChildren(...found.invites.map((i) => {
        if (i.used) {
            return el("li", {}, i.used_by
                ? el("span", {}, t("Used by") + " ", el("a", { href: "/u/" + encodeURIComponent(i.used_by), textContent: "@" + i.used_by }))
                : el("span", { textContent: t("Used by an account deleted since") }));
        }
        const withdraw = el("button", { type: "button", textContent: t("Withdraw") });
        withdraw.addEventListener("click", () => attempt(async () => {
            await api("DELETE", "/api/me/invites/" + i.id);
            await showInvites();
        }));
        return el("li", {}, el("span", { className: "left", textContent: t("Open until {day}", { day: day(i.expires_ms) }) }), withdraw);
    }));
}

// Makes an invite and shows its link, this once, to copy.
function inviteMaker() {
    const link = document.getElementById("invite-link");
    document.getElementById("make-invite").addEventListener("click", () => attempt(async () => {
        const made = await api("POST", "/api/me/invites");
        link.value = made.link;
        document.getElementById("invite-made").hidden = false;
        link.select();
        await showInvites();
    }));
    document.getElementById("invite-copy").addEventListener("click", () => attempt(async () => {
        await navigator.clipboard.writeText(link.value);
        showNotice(t("The link is copied."));
    }));
}

// The languages of the pages, each named in itself; a choice is kept in this browser, and the page
// is shown again in it.
function languageChooser() {
    const select = document.getElementById("language");
    for (const code of ["en", ...Object.keys(translations)]) {
        const name = new Intl.DisplayNames([code], { type: "language" }).of(code);
        select.append(el("option", { value: code, lang: code, selected: code === language, textContent: name[0].toUpperCase() + name.slice(1) }));
    }
    select.addEventListener("change", () => chooseLanguage(select.value));
}

// Whether the day's question shows on the home page; the box answers once the choice is loaded.
function questionChooser() {
    const box = document.getElementById("question-shown");
    box.disabled = true;
    attempt(async () => {
        box.checked = (await api("GET", "/api/me/question")).shown;
        box.disabled = false;
    });
    box.addEventListener("change", () => attempt(async () => {
        try {
            await api("PUT", "/api/me/question", { shown: box.checked });
        } catch (e) {
            box.checked = !box.checked;
            throw e;
        }
    }));
}

// The QR code of text (the otpauth address of a key), black on white whatever the theme, as apps
// read it best, with the 4 modules of white around it that the standard asks for.
function qrPicture(text) {
    const qr = qrcode(0, "M");
    qr.addData(text);
    qr.make();
    const n = qr.getModuleCount();
    let d = "";
    for (let r = 0; r < n; r += 1) {
        for (let c = 0; c < n; c += 1) {
            if (qr.isDark(r, c)) {
                d += "M" + c + " " + r + "h1v1h-1z";
            }
        }
    }
    const picture = svg("svg", { class: "qr", viewBox: "-4 -4 " + (n + 8) + " " + (n + 8), role: "img", "aria-label": t("The QR code of the key") });
    picture.append(svg("rect", { x: -4, y: -4, width: n + 8, height: n + 8, fill: "#fff" }), svg("path", { d, fill: "#000" }));
    return picture;
}

// Two-factor login, for moderators: a key for an authenticator app, turned on with a code of it, and
// off with the password and a code.
function twoFactorChooser() {
    const section = document.getElementById("two-factor");
    section.hidden = !(moderator || secondFactor);
    const start = document.getElementById("two-factor-start");
    const fresh = document.getElementById("two-factor-new");
    const stop = document.getElementById("two-factor-stop");
    const show = () => {
        document.getElementById("two-factor-state").textContent = twoFactor ? t("On.") : t("Off: moderating is closed to you until it is on.");
        start.hidden = twoFactor;
        stop.hidden = !twoFactor;
        fresh.hidden = true;
    };
    start.addEventListener("submit", (e) => {
        e.preventDefault();
        attempt(async () => {
            const got = await api("POST", "/api/me/two-factor", { password: document.getElementById("two-factor-password").value });
            start.reset();
            document.getElementById("two-factor-secret").textContent = got.secret.match(/.{1,4}/g).join(" ");
            document.getElementById("two-factor-qr").replaceChildren(qrPicture(got.uri));
            document.getElementById("two-factor-link").href = got.uri;
            start.hidden = true;
            fresh.hidden = false;
        });
    });
    document.getElementById("two-factor-confirm").addEventListener("submit", (e) => {
        e.preventDefault();
        attempt(async () => {
            await api("PUT", "/api/me/two-factor", { code: document.getElementById("two-factor-code").value });
            document.getElementById("two-factor-confirm").reset();
            twoFactor = true;
            show();
            showNotice(t("Two-factor login is on."));
        });
    });
    stop.addEventListener("submit", (e) => {
        e.preventDefault();
        attempt(async () => {
            await api("DELETE", "/api/me/two-factor", {
                password: document.getElementById("two-factor-stop-password").value,
                code: document.getElementById("two-factor-stop-code").value
            });
            stop.reset();
            twoFactor = false;
            show();
            showNotice(t("Two-factor login is off."));
        });
    });
    show();
}

// The caller's email address: the confirmed one, and the one waiting for its link to be opened.
async function showEmail() {
    const found = await api("GET", "/api/me/email");
    document.getElementById("email-now").textContent = found.email
        ? t("Confirmed: {email}", { email: found.email })
        : t("None yet. Without one, a forgotten password cannot be replaced.");
    const pending = document.getElementById("email-pending");
    pending.hidden = !found.pending;
    pending.textContent = found.pending ? t("A link is on its way to {email}. Open it to confirm the address.", { email: found.pending }) : "";
    document.getElementById("email-remove").hidden = !found.email && !found.pending;
}

// A new address (a link to confirm it is mailed), or none; both take the password.
function emailForm() {
    const form = document.getElementById("email-form");
    const password = document.getElementById("email-password");
    form.addEventListener("submit", (e) => {
        e.preventDefault();
        attempt(async () => {
            const email = document.getElementById("email").value;
            await api("PUT", "/api/me/email", { email, password: password.value, language });
            form.reset();
            showNotice(t("A link is on its way to {email}. Open it to confirm the address.", { email }));
            await showEmail();
        });
    });
    document.getElementById("email-remove").addEventListener("click", () => attempt(async () => {
        if (!password.reportValidity()) {
            return;
        }
        await api("DELETE", "/api/me/email", { password: password.value, language });
        form.reset();
        showNotice(t("Your email address is removed."));
        await showEmail();
    }));
}

// Asks for the password before deleting the account; then the browser is signed out with it.
function deleteAccount() {
    const password = el("input", { id: "delete-password", type: "password", autocomplete: "current-password", required: true });
    const problem = el("p", { className: "problem", role: "alert" });
    const cancel = el("button", { type: "button", textContent: t("Cancel") });
    const form = el("form", {},
        el("h2", { textContent: t("Delete your account?") }),
        el("p", { textContent: t("Everything of yours is deleted for good. This cannot be undone.") }),
        el("label", { htmlFor: "delete-password", textContent: t("Your password") }), password, problem,
        el("div", { className: "row" }, cancel, el("button", { type: "submit", className: "danger", textContent: t("Delete account") })));
    const dialog = modal("", form);
    cancel.addEventListener("click", () => dialog.close());
    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
            await api("DELETE", "/api/me/account", { password: password.value });
            sessionStorage.removeItem("me");
            location.href = "/";
        } catch (err) {
            problem.textContent = err.message;
        }
    });
}

(async () => {
    const me = await signedIn(true);
    if (!me) {
        return;
    }
    for (const name of document.querySelectorAll(".username")) {
        name.value = me.name;
    }
    // every form answers before anything loads: a submit without its handler would reload the page
    languageChooser();
    questionChooser();
    twoFactorChooser();
    emailForm();
    inviteMaker();
    const form = document.getElementById("password-form");
    form.addEventListener("submit", (e) => {
        e.preventDefault();
        attempt(async () => {
            await api("PUT", "/api/me/password", {
                current: document.getElementById("current").value,
                password: document.getElementById("new-password").value,
                language
            });
            form.reset();
            showNotice(t("Your password is changed. You're signed out everywhere else."));
            await showSessions();
        });
    });
    document.getElementById("sign-out-others").addEventListener("click", () => attempt(async () => {
        await api("DELETE", "/api/me/sessions");
        showNotice(t("You're signed out everywhere else."));
        await showSessions();
    }));
    document.getElementById("delete").addEventListener("click", deleteAccount);
    await attempt(showEmail);
    await attempt(showInvites);
    await attempt(showSessions);
})();
