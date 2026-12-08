// profile.html
"use strict";

// The caller's picture in the edit dialog: change it at once, or take it away.
function pictureChooser(p, saved) {
    const shown = el("span", { className: "picture-now" }, face(p.name, "large"));
    const input = el("input", { id: "picture-file", type: "file", accept: "image/jpeg,image/png", className: "visually-hidden" });
    const choose = el("label", { className: "button", htmlFor: "picture-file", textContent: t("Choose picture") });
    const remove = el("button", { type: "button", textContent: t("Remove") });
    remove.hidden = !p.avatar;
    const refresh = () => {
        avatarChanged();
        shown.replaceChildren(face(p.name, "large"));
    };
    input.addEventListener("change", () => attempt(async () => {
        if (input.files.length > 0) {
            await api("PUT", "/api/me/avatar", input.files[0]);
            remove.hidden = false;
            refresh();
            await saved();
        }
    }));
    remove.addEventListener("click", () => attempt(async () => {
        await api("DELETE", "/api/me/avatar");
        remove.hidden = true;
        refresh();
        await saved();
    }));
    return el("div", { className: "picture-chooser" }, shown, el("div", {}, choose, input, remove,
        el("p", { className: "left", textContent: t("A JPEG or PNG. Without one, your bird stands in.") })));
}

// The caller's display name and bio in a dialog; saved runs after they are saved.
function editProfile(p, saved) {
    const shown = el("input", { id: "display-name", maxLength: 50, value: p.display_name, autocomplete: "name" });
    const bio = el("textarea", { id: "bio-text", maxLength: 160, rows: 3, value: p.bio });
    const problem = el("p", { className: "problem", role: "alert" });
    const cancel = el("button", { type: "button", textContent: t("Cancel") });
    const form = el("form", {},
        el("h2", { textContent: t("Edit profile") }),
        el("p", { className: "label", textContent: t("Picture") }), pictureChooser(p, saved),
        el("label", { htmlFor: "display-name", textContent: t("Display name") }), shown,
        el("label", { htmlFor: "bio-text", textContent: t("Bio") }), bio, problem,
        el("div", { className: "row" }, cancel, el("button", { type: "submit", className: "primary", textContent: t("Save") })));
    const dialog = modal("picker", form);
    cancel.addEventListener("click", () => dialog.close());
    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
            await api("PUT", "/api/me/profile", { display_name: shown.value, bio: bio.value });
            dialog.close();
            await saved();
        } catch (err) {
            problem.textContent = err.message;
        }
    });
}

(async () => {
    const name = decodeURIComponent(location.pathname.slice("/u/".length));
    const path = "/api/users/" + encodeURIComponent(name);
    document.title = name + " – kvitter";
    const me = await signedIn();
    const follow = document.getElementById("follow");
    let following = false;
    let profile = null;
    document.getElementById("edit").addEventListener("click", () => editProfile(profile, show));
    let muted = false;
    let blocked = false;
    const more = document.getElementById("more");
    const show = async () => {
        const p = await api("GET", path);
        document.getElementById("name").textContent = p.display_name || p.name;
        const handle = document.getElementById("handle");
        handle.textContent = "@" + p.name;
        handle.hidden = !p.display_name;
        const bio = document.getElementById("bio");
        bio.replaceChildren(textWithLinks(p.bio));
        bio.hidden = !p.bio;
        document.getElementById("followers").href = "/u/" + encodeURIComponent(p.name) + "/followers";
        document.getElementById("following").href = "/u/" + encodeURIComponent(p.name) + "/following";
        document.getElementById("edit").hidden = me !== p.name;
        document.getElementById("suspended").hidden = !p.suspended;
        document.title = (p.display_name ? p.display_name + " (@" + p.name + ")" : p.name) + " – kvitter";
        profile = p;
        document.getElementById("bird").replaceChildren(face(p.name, "large"));
        document.getElementById("joined").textContent = t("Joined {date}", { date: new Date(p.joined_ms).toLocaleDateString(language, { month: "long", year: "numeric" }) });
        document.getElementById("count-posts").textContent = p.posts;
        document.getElementById("posts-word").textContent = p.posts === 1 ? t("post") : t("posts");
        document.getElementById("count-followers").textContent = p.followers;
        document.getElementById("followers-word").textContent = p.followers === 1 ? t("follower") : t("followers");
        document.getElementById("count-following").textContent = p.following;
        following = p.followed_by_me;
        // the solid button is the one to follow; once following, the quiet one undoes it
        follow.textContent = following ? t("Unfollow") : t("Follow");
        follow.className = following ? "" : "primary";
        muted = p.muted_by_me;
        blocked = p.blocked_by_me;
        more.hidden = !me || me === p.name;
        follow.hidden = !me || me === p.name || blocked || p.suspended;
        const message = document.getElementById("message");
        message.href = "/messages/" + encodeURIComponent(p.name);
        message.hidden = follow.hidden;
        document.getElementById("profile").hidden = false;
        return p;
    };
    follow.addEventListener("click", () => attempt(async () => {
        await api(following ? "DELETE" : "PUT", path + "/follow");
        await show();
    }));
    // Mute, report, block, and for a moderator suspend: behind ⋯, as on a kvitter.
    const toggleMute = () => attempt(async () => {
        await api(muted ? "DELETE" : "PUT", path + "/mute");
        await show();
    });
    const toggleBlock = () => attempt(async () => {
        if (!blocked && !await confirmAction(t("Block {name}?", { name }), t("You stop following each other, and neither of you can follow, message or answer the other."), t("Block"))) {
            return;
        }
        await api(blocked ? "DELETE" : "PUT", path + "/block");
        await show();
    });
    const report = () => reportDialog({ user: name }, t("Report {name}", { name }));
    const toggleSuspension = () => attempt(async () => {
        const lift = profile.suspended;
        if (!lift && !await confirmAction(t("Suspend {name}?", { name }), t("They are signed out and cannot sign in, and their posts are hidden from everyone until the suspension is lifted."), t("Suspend"))) {
            return;
        }
        await api(lift ? "DELETE" : "PUT", "/api/moderation/users/" + encodeURIComponent(name) + "/suspension");
        location.reload();
    });
    more.addEventListener("click", () => openMenu(more, [
        [muted ? t("Unmute") : t("Mute"), toggleMute],
        [t("Report"), report],
        [blocked ? t("Unblock") : t("Block"), toggleBlock, !blocked],
        ...(moderator ? [[profile.suspended ? t("Lift suspension") : t("Suspend"), toggleSuspension, !profile.suspended]] : [])
    ]));
    const p = await attempt(show);
    // For moderators: who let this account in, nearest first, and whom it let in.
    if (p && moderator) {
        const c = await api("GET", "/api/moderation/users/" + encodeURIComponent(p.name) + "/invites").catch(() => null);
        if (c) {
            const names = (list) => list.flatMap((n, i) => [i ? " ← " : "", el("a", { href: "/u/" + encodeURIComponent(n), textContent: "@" + n })]);
            const down = c.invited.flatMap((n, i) => [i ? ", " : "", el("a", { href: "/u/" + encodeURIComponent(n), textContent: "@" + n })]);
            const chain = document.getElementById("chain");
            chain.replaceChildren(
                el("span", {}, t("Invited by") + " ", ...(c.invited_by.length ? names(c.invited_by) : [t("the operator")])),
                el("span", {}, t("Has invited") + " ", ...(c.invited.length ? down : [t("nobody")])));
            chain.hidden = false;
        }
    }
    if (p) {
        const posts = document.getElementById("posts");
        if (p.pinned !== null) {
            const pinned = await api("GET", "/api/posts/" + p.pinned).catch(() => null);
            if (pinned) {
                pinned.pinned = true;
                posts.append(el("div", { className: "posts pinned" }, postView(pinned, me)));
            }
        }
        postList(posts, path + "/posts", me);
    }
})();
