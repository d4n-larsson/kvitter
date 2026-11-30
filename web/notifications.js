// notifications.html: what others did, newest first; showing them marks them read.
"use strict";
const said = { reply: t("{name} replied to you"), mention: t("{name} mentioned you"), like: t("{name} liked your kvitter"), follow: t("{name} followed you"), repost: t("{name} reposted your kvitter"), quote: t("{name} quoted your kvitter") };

function notificationView(n) {
    const item = el("article", { className: "card post" + (n.unread ? " unread" : "") },
        avatar(n.actor),
        el("div", { className: "meta" },
            el("span", {}, ...tParts(said[n.kind] || "{name} " + n.kind,
                { name: el("a", { className: "author", href: "/u/" + encodeURIComponent(n.actor), textContent: n.actor }) })),
            el("span", { textContent: "·" }),
            timeView(n.created_ms)));
    if (n.post_id !== null) {
        item.append(el("p", { className: "text" }, el("a", { className: "quoted", href: "/p/" + n.post_id, textContent: n.text })));
    }
    return item;
}

(async () => {
    const me = await signedIn(true);
    if (!me) {
        return;
    }
    const list = document.getElementById("list");
    const page = await pages("/api/notifications", "notifications", document.getElementById("more"),
        (n) => list.append(notificationView(n)),
        () => list.append(el("p", { className: "empty", textContent: t("No notifications yet. When someone follows you, replies, mentions you, likes or reposts your kvitter, it shows here.") })))();
    if (page && page.notifications.length > 0) {
        await attempt(() => api("PUT", "/api/notifications/read", { up_to: page.notifications[0].id }));
        showUnread({ notifications: 0 });
    }
})();
