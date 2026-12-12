// The acceptance tests (voke build accept; the api's own tests are vo tests in src/tests/, voke build test).
// The pages in a real browser (Chromium, headless) against the running stack (voke build up): two people,
// ann and bea, sign up, post, follow, like, reply (and reply to replies), edit (within its limits),
// search, quote, write a stack, bookmark, pin, message (a scam is flagged), mute, report and block,
// and the live counts and timeline change on the other's page; a moderator, mod, acts on bea's
// reports of a third, sam (made one with kvitter moderator); pia shapes her profile, and is followed and
// follows back from its lists; and cai uses every part of the settings from two browsers (an email
// address is confirmed through Mailpit, development's mail server). The tests run in order, each
// using what those before made, and stop at the first that fails, as does any script error on a page.
const { test, expect } = require("@playwright/test");
const { URL, MAILPIT, SUFFIX, PASSWORD, sleep, png, operator, operatorInvite, totp } = require("./helpers");

test.describe.configure({ mode: "serial" });

const errors = []; // script errors of any page: each fails its test
test.afterEach(() => {
    expect(errors, "a script error on a page").toEqual([]);
});

// The tests read the pages in English, chosen as in the footer, unless a test chooses otherwise.
const IN_ENGLISH = "if (!localStorage.getItem('language')) localStorage.setItem('language', 'en')";

// A page of its own browser context: its own cookies and storage, as another person.
async function visitor(browser, { english = true, locale = "en-US" } = {}) {
    const context = await browser.newContext({ locale });
    if (english) {
        await context.addInitScript(IN_ENGLISH);
    }
    const page = await context.newPage();
    page.setDefaultTimeout(5_000);
    page.on("pageerror", (e) => errors.push(String(e)));
    return page;
}

async function signUp(page, name, invite) {
    await page.goto(`${URL}/sign-up#${invite || operatorInvite()}`);
    await page.fill("#name", name);
    await page.fill("#password", PASSWORD);
    await page.click("#signup button[type=submit]");
    await page.waitForURL(`${URL}/`);
    await expect(page.locator("#compose")).toBeVisible();
}

async function signIn(page, name, password) {
    await page.goto(`${URL}/sign-in`);
    await page.fill("#name", name);
    await page.fill("#password", password);
    await page.click("button[type=submit]");
}

// Whether the page's browser is signed out: Settings sends it to sign in.
async function signedOut(page) {
    await page.goto(`${URL}/settings`);
    await page.waitForURL(`${URL}/sign-in?next=*`);
}

// The link of the newest letter to address in Mailpit, waiting up to 5 s for it.
async function mailedLink(address) {
    const query = `${MAILPIT}/search?query=${encodeURIComponent("to:" + address)}`;
    for (let i = 0; i < 50; i++) {
        const found = (await (await fetch(query)).json()).messages;
        if (found.length) {
            const text = (await (await fetch(`${MAILPIT}/message/${found[0].ID}`)).json()).Text;
            return text.match(/http:\/\/localhost:8080\/\S+#[0-9a-f]{64}/)[0];
        }
        await sleep(100);
    }
    throw new Error("no letter to " + address);
}

// The home page (or path), once its live stream (counts, new posts, messages) is open. The api holds
// up to 1,000 (src/notifications.vo; the rest get 503 and the page fetches the counts once).
async function home(page, path = "/") {
    for (let i = 0; i < 20; i++) {
        const [stream] = await Promise.all([
            page.waitForResponse((r) => r.url().endsWith("/api/notifications/live")),
            page.goto(URL + path),
        ]);
        if (stream.status() === 200) {
            return;
        }
        await sleep(2_000);
    }
    throw new Error("no live stream for 40 s");
}

async function write(page, text) {
    await page.fill("#text", text);
    await page.click("#compose button[type=submit]");
}

const card = (page, text) => page.locator("article.post", { hasText: text });

// Chooses item in the ⋯ menu of post.
async function menu(page, post, item) {
    await post.getByRole("button", { name: "More" }).click();
    await page.locator(".menu button", { hasText: item }).click();
}

// The item named exactly item in the ⋯ menu of the profile shown; chosen, or the menu closed again.
async function profileMenu(page, item, choose = true) {
    await page.click("#more");
    const found = page.locator(".menu").getByRole("button", { name: item, exact: true });
    await expect(found).toBeVisible();
    if (choose) {
        await found.click();
    } else {
        await page.keyboard.press("Escape");
    }
}

// Searches q with the form, as a person would, until the posts found have come.
async function search(page, q) {
    await page.goto(`${URL}/search`);
    await page.fill("#q", q);
    await Promise.all([
        page.waitForResponse((r) => r.url().includes("/api/search?") || r.url().includes("/api/tags/")),
        page.press("#q", "Enter"),
    ]);
    await page.waitForURL(`${URL}/search?q=*`);
}

const ann = "ann_" + SUFFIX;
const bea = "bea_" + SUFFIX;
const first = `<b>hi</b> #fika${SUFFIX} @${bea}`;
const pictured = "a picture " + SUFFIX;
const live = "live " + SUFFIX;
let a, b;

test("signing up signs in", async ({ browser }) => {
    a = await visitor(browser);
    b = await visitor(browser);
    await signUp(b, bea);
    await signUp(a, ann);
    await expect(a.locator('link[rel="icon"]')).toHaveAttribute("href", "/logo.svg");
    await expect(a.locator("footer")).toContainText("Made in Sweden, powered by vo");
    await expect(a.locator('footer a[href="https://d4n-larsson.github.io/volang/"]')).toHaveText("vo");
    await expect(a.locator('footer a[href="/about"]')).toHaveText("About");
    const logo = await a.request.get(`${URL}/logo.svg`);
    expect(logo.ok()).toBe(true);
    expect(logo.headers()["content-type"]).toBe("image/svg+xml");
});

test("the composer refuses more than 280 characters", async () => {
    const submit = a.locator("#compose button[type=submit]");
    await a.fill("#text", "x".repeat(281));
    await expect(submit).toBeDisabled();
    await a.fill("#text", "x".repeat(280));
    await expect(submit).toBeEnabled();
    await a.fill("#text", "");
    await expect(submit).toBeDisabled();
});

test("the emoji picker puts an emoji at the cursor", async () => {
    await a.fill("#text", "ab");
    await a.locator("#text").evaluate((t) => t.setSelectionRange(1, 1));
    const button = a.locator("#compose").getByRole("button", { name: "Add an emoji" });
    await button.click();
    await expect(a.locator(".menu.emoji button")).toHaveCount(40);
    await a.locator(".menu.emoji button", { hasText: "🎉" }).click();
    await expect(a.locator(".menu")).toHaveCount(0);
    await expect(a.locator("#text")).toHaveValue("a🎉b"); // at the cursor
    await expect(a.locator("#text")).toBeFocused();
    await expect(a.locator("#left")).toContainText("277 characters left");
    await button.click();
    await a.keyboard.press("Escape");
    await expect(a.locator(".menu")).toHaveCount(0);
    await expect(button).toBeFocused();
    await expect(a.locator("#text")).toHaveValue("a🎉b");
    await a.click("#compose button[type=submit]");
    await expect(card(a, "a🎉b")).toBeVisible();
});

test("a post shows at the top of the timeline", async () => {
    await write(a, first);
    await expect(card(a, first).first()).toBeVisible();
    await expect(a.locator("#text")).toHaveValue("");
});

test("Feedback offers a private message, or starts a public #feedback post", async () => {
    await a.locator("footer a", { hasText: "Feedback" }).click();
    const dialog = a.locator("dialog.feedback");
    await expect(dialog.getByRole("link", { name: "Tell kvitter privately" })).toHaveAttribute("href", "/messages/kvitter");
    await expect(dialog.getByRole("link", { name: "kontakt@kvitter.online" })).toBeVisible();
    await dialog.getByRole("link", { name: "Post it publicly with #feedback" }).click();
    await expect(a.locator("#text")).toHaveValue("#feedback ");
    await expect(a.locator("#text")).toBeFocused();
    await a.keyboard.type("more emoji " + SUFFIX);
    await a.click("#compose button[type=submit]");
    await expect(card(a, "more emoji " + SUFFIX)).toBeVisible();
});

test("a post's text stays text; mentions and tags are links", async () => {
    const text = card(a, first).first().locator("p.text");
    await expect(text).toContainText("<b>hi</b>");
    await expect(text.locator("b")).toHaveCount(0);
    await expect(text.locator(`a[href="/u/${bea}"]`)).toHaveText("@" + bea);
    await expect(text.locator(`a[href="/search?tag=fika${SUFFIX}"]`)).toHaveCount(1);
});

test("text between backticks is code, without links", async () => {
    await write(a, `code${SUFFIX} \`#kod @${bea} https://example.com/\` #kodtips${SUFFIX}`);
    const text = card(a, "code" + SUFFIX).first().locator("p.text");
    await expect(text.locator("code")).toHaveText(`#kod @${bea} https://example.com/`);
    await expect(text).not.toContainText("`");
    await expect(text.locator("code a")).toHaveCount(0);
    await expect(text.locator(`a[href="/search?tag=kodtips${SUFFIX}"]`)).toHaveCount(1);
});

test("a post with a picture", async () => {
    await a.setInputFiles("#picture", { name: "dot.png", mimeType: "image/png", buffer: png(8, 8) });
    await expect(a.locator("#preview img")).toBeVisible();
    await write(a, pictured);
    const img = card(a, pictured).first().locator("img.picture");
    await expect(img).toBeVisible();
    await a.waitForFunction((i) => i.complete && i.naturalWidth === 8, await img.elementHandle());
    await expect(a.locator("#preview")).toBeHidden();
});

test("following from a profile; the bell counts it live", async () => {
    await home(a);
    await expect(a.locator("#bell .badge")).toBeHidden();
    await b.goto(`${URL}/u/${ann}`);
    await b.click("#follow");
    await expect(b.locator("#follow")).toHaveText("Unfollow");
    await expect(b.locator("#followers")).toHaveText("1 follower"); // one, not "1 followers"
    await expect(b.locator("#count-followers")).toHaveText("1");
    // ann's page was loaded before: the count comes over the live stream
    await expect(a.locator("#bell .badge")).toBeVisible();
});

test("a new post comes to a follower's timeline live", async () => {
    await home(b);
    await write(a, live);
    const pill = b.locator(".pill");
    await expect(pill).toHaveText("Show 1 new post");
    await pill.click();
    await expect(card(b, live)).toBeVisible();
});

test("liking and reposting stay after a reload", async () => {
    let post = card(b, live);
    await post.locator(".action.like").click();
    await expect(post.locator(".action.like")).toHaveAttribute("aria-pressed", "true");
    await post.locator(".action.repost").click();
    await b.locator(".menu button", { hasText: "Repost" }).click();
    await expect(post.locator(".action.repost .count")).toHaveText("1");
    await b.reload();
    post = card(b, live).first();
    await expect(post.locator(".action.like")).toHaveAttribute("aria-pressed", "true");
    await expect(post.locator(".action.like .count")).toHaveText("1");
    await expect(post.locator(".action.repost")).toHaveAttribute("aria-pressed", "true");
});

test("a reply, and the notifications of it all", async () => {
    await card(b, live).first().locator(".action.reply").click();
    await b.waitForURL(`${URL}/p/*`);
    await write(b, "a reply " + SUFFIX);
    await expect(b.locator("#posts")).toContainText("a reply " + SUFFIX);
    await a.goto(`${URL}/notifications`);
    for (const said of ["replied to you", "liked your post", "reposted your post", "followed you"]) {
        await expect(a.locator("main")).toContainText(`${bea} ${said}`);
    }
    await expect(a.locator("#list .post.unread").first()).toHaveCSS("border-left-width", "3px");
});

test("replies to replies, and the thread above one", async () => {
    const [trunk, branch, leaf1, leaf2, twig] = ["trunk", "branch", "leaf one", "leaf two", "twig"].map((w) => `${w} ${SUFFIX}`);
    await a.goto(`${URL}/`);
    await write(a, trunk);
    await card(a, trunk).locator(".action.reply").click();
    await a.waitForURL(`${URL}/p/*`);
    const trunkURL = a.url();
    await b.goto(trunkURL);
    await write(b, branch);
    await card(b, branch).locator(".action.reply").click();
    await b.waitForURL(`${URL}/p/*`);
    await write(b, leaf1);
    await expect(card(b, leaf1)).toBeVisible();
    await a.goto(b.url());
    await write(a, leaf2);
    await expect(card(a, leaf2)).toBeVisible();
    // the first post: each reply with its newest reply below it, and a link to the rest
    await a.goto(trunkURL);
    await expect(card(a, branch).locator(".action.reply .count")).toHaveText("2");
    await expect(a.locator("#posts")).toContainText(leaf2);
    await expect(a.locator("#posts")).not.toContainText(leaf1);
    await a.getByRole("link", { name: "Show 1 more reply" }).click();
    await a.waitForURL(`${URL}/p/*`);
    await expect(a.locator("#thread article.post")).toHaveCount(2);
    await expect(a.locator("#thread article.post").first()).toContainText(trunk);
    await expect(a.locator("#thread article.post.focus")).toContainText(branch);
    await expect(card(a, leaf1)).toBeVisible();
    await expect(card(a, leaf2)).toBeVisible();
    // deeper: the thread above a reply, the first post first
    await card(a, leaf2).locator(".action.reply").click();
    await a.waitForURL(`${URL}/p/*`);
    await write(a, twig);
    await card(a, twig).locator(".action.reply").click();
    await a.waitForURL(`${URL}/p/*`);
    const thread = a.locator("#thread article.post");
    await expect(thread).toHaveCount(4);
    for (const [i, text] of [trunk, branch, leaf2, twig].entries()) {
        await expect(thread.nth(i)).toContainText(text);
    }
    await expect(thread.nth(3)).toHaveClass(/\bfocus\b/);
});

test("a post is edited 5 times at most, and not after an hour", async ({ browser }) => {
    const text = "edit me " + SUFFIX;
    await a.goto(`${URL}/`);
    await write(a, text);
    const post = card(a, text);
    for (let n = 1; n <= 5; n++) {
        await menu(a, post, "Edit");
        await a.fill("#edit-text", `${text} v${n}`);
        await a.click("dialog button[type=submit]");
        await expect(post).toContainText(`${text} v${n}`);
    }
    await menu(a, post, "Edit");
    await a.fill("#edit-text", text + " v6");
    await a.click("dialog button[type=submit]");
    await expect(a.locator("dialog .problem")).toContainText("at most 5 times");
    await a.locator("dialog button", { hasText: "Cancel" }).click();
    await expect(post).toContainText(text + " v5");
    await post.locator(".edited").click();
    await expect(a.locator("dialog .versions li")).toHaveCount(6);
    await a.locator("dialog button", { hasText: "Close" }).click();
    // an hour on, the menu offers no Edit (the api refuses too; its clock cannot be moved here)
    // a context of its own, signed in as ann: a clock is the whole context's
    const context = await browser.newContext({ locale: "en-US", storageState: await a.context().storageState() });
    await context.addInitScript(IN_ENGLISH);
    const later = await context.newPage();
    later.on("pageerror", (e) => errors.push(String(e)));
    await later.clock.install({ time: new Date(Date.now() + 61 * 60_000) });
    await later.goto(`${URL}/u/${ann}`);
    await card(later, text).getByRole("button", { name: "More" }).click();
    await expect(later.locator(".menu button", { hasText: "Delete" })).toBeVisible();
    await expect(later.locator(".menu button", { hasText: "Edit" })).toHaveCount(0);
    await context.close();
});

test("a tag opens its posts", async () => {
    await a.goto(`${URL}/u/${ann}`);
    await card(a, first).locator('a[href^="/search?tag="]').click();
    await a.waitForURL(`${URL}/search?tag=fika${SUFFIX}`);
    await expect(a.locator("h1")).toHaveText("#fika" + SUFFIX);
    await expect(card(a, first)).toBeVisible();
});

const quokka = "quokka" + SUFFIX;
const byAnn = `${quokka} likes fika #browsertest`;
const byBea = `${quokka} likes tea #BrowserTest`;

test("searching posts: words, -word and a phrase", async () => {
    await a.goto(`${URL}/`);
    await write(a, byAnn);
    await expect(card(a, byAnn)).toBeVisible();
    await b.goto(`${URL}/`);
    await write(b, byBea);
    await expect(card(b, byBea)).toBeVisible();
    await search(a, quokka);
    const found = a.locator("#posts article.post");
    await expect(found).toHaveCount(2);
    await expect(found.nth(0)).toContainText(byBea); // the newest first
    await expect(found.nth(1)).toContainText(byAnn);
    await expect(a.locator("#people")).toBeHidden();
    for (const [q, only] of [[quokka + " fika", byAnn], [quokka + " -fika", byBea], [`"${quokka} likes tea"`, byBea]]) {
        await search(a, q);
        await expect(card(a, only)).toBeVisible();
        await expect(found).toHaveCount(1);
    }
    await search(a, "nothing" + SUFFIX);
    await expect(found).toHaveCount(0);
});

test("searching people opens a profile", async () => {
    await search(a, bea);
    await expect(a.locator("#people")).toBeVisible();
    await a.locator("#names a", { hasText: bea }).click();
    await a.waitForURL(`${URL}/u/${bea}`);
});

test("a #tag search, and trending tags", async () => {
    await search(a, "#BrowserTest");
    await expect(a.locator("h1")).toHaveText("#browsertest");
    await expect(card(a, byAnn)).toBeVisible();
    await expect(card(a, byBea)).toBeVisible();
    await expect(a.locator("#q")).toHaveValue("#BrowserTest");
    await a.goto(`${URL}/search`);
    await expect(a.locator("#trending")).toBeVisible();
    const trend = a.locator("#trends li", { has: a.locator('a[href="/search?tag=browsertest"]') });
    await expect(trend).toContainText(" people");
    await trend.locator("a").click();
    await a.waitForURL(`${URL}/search?tag=browsertest`);
    await expect(card(a, byBea)).toBeVisible();
});

const pia = "pia_" + SUFFIX;
const shown = "Pia <i>P</i>";
let v;

test("one's own profile: display name, bio, and post count", async ({ browser }) => {
    v = await visitor(browser);
    await signUp(v, pia);
    await v.goto(`${URL}/u/${pia}`);
    await expect(v.locator("h1")).toHaveText(pia);
    await expect(v.locator("#handle")).toBeHidden();
    await expect(v.locator("#bio")).toBeHidden();
    await expect(v.locator("#joined")).toContainText("Joined ");
    for (const count of ["posts", "followers", "following"]) {
        await expect(v.locator("#count-" + count)).toHaveText("0");
    }
    await expect(v.locator("#edit")).toBeVisible();
    await expect(v.locator("#follow")).toBeHidden();
    await expect(v.locator("#manage")).toBeHidden();
    await v.click("#edit");
    await v.fill("#display-name", shown);
    await v.fill("#bio-text", `fika lover #fika${SUFFIX}, friend of @${ann}`);
    await v.click("dialog button[type=submit]");
    await expect(v.locator("h1")).toHaveText(shown);
    await expect(v.locator("h1 i")).toHaveCount(0);
    await expect(v.locator("#handle")).toHaveText("@" + pia);
    await expect(v).toHaveTitle(`${shown} (@${pia}) – kvitter`);
    const bio = v.locator("#bio");
    await expect(bio).toContainText("fika lover");
    await expect(bio.locator(`a[href="/u/${ann}"]`)).toHaveCount(1);
    await expect(bio.locator(`a[href="/search?tag=fika${SUFFIX}"]`)).toHaveCount(1);
    await v.goto(`${URL}/`);
    await write(v, "hello from pia " + SUFFIX);
    const byline = card(v, "hello from pia " + SUFFIX).locator(".meta");
    await expect(byline.locator("a.author")).toHaveText(shown);
    await expect(byline).toContainText("@" + pia);
    await v.goto(`${URL}/u/${pia}`);
    await expect(v.locator("#count-posts")).toHaveText("1");
    await expect(v.locator("#posts-word")).toHaveText("post");
    await expect(card(v, "hello from pia " + SUFFIX)).toBeVisible();
});

test("a profile picture, chosen and removed", async () => {
    await v.click("#edit");
    await v.setInputFiles("#picture-file", { name: "me.png", mimeType: "image/png", buffer: png(64, 64) });
    await expect(v.locator("dialog .picture-now .face")).toHaveClass(/\bpictured\b/);
    await expect(v.locator("dialog").getByRole("button", { name: "Remove", exact: true })).toBeVisible();
    await v.locator("dialog button", { hasText: "Cancel" }).click();
    await expect(v.locator("#bird .face")).toHaveClass(/\bpictured\b/);
    await v.reload();
    await expect(v.locator("#bird .face")).toHaveClass(/\bpictured\b/);
    await v.click("#edit");
    await v.locator("dialog").getByRole("button", { name: "Remove", exact: true }).click();
    await expect(v.locator("dialog").getByRole("button", { name: "Remove", exact: true })).toBeHidden();
    await expect(v.locator("dialog .picture-now .face")).not.toHaveClass(/\bpictured\b/);
    await v.locator("dialog button", { hasText: "Cancel" }).click();
    await v.reload();
    await expect(v.locator("#bird .face svg.bird")).toBeVisible();
    await expect(v.locator("#bird .face")).not.toHaveClass(/\bpictured\b/);
});

test("followers and following: counts, lists, and following back", async () => {
    await v.click("#following");
    await v.waitForURL(`${URL}/u/${pia}/following`);
    await expect(v.locator("#list")).toContainText(`${shown} follows nobody yet.`);
    await a.goto(`${URL}/u/${pia}`);
    await a.click("#follow");
    await expect(a.locator("#count-followers")).toHaveText("1");
    await v.goto(`${URL}/u/${pia}`);
    await expect(v.locator("#count-followers")).toHaveText("1");
    await v.click("#followers");
    await v.waitForURL(`${URL}/u/${pia}/followers`);
    const back = v.locator("#list").getByRole("button", { name: "Follow " + ann }); // not the one beside, to follow
    await expect(back).toHaveText("Follow");
    await back.click();
    await expect(back).toHaveText("Following");
    await v.goto(`${URL}/u/${pia}`);
    await expect(v.locator("#count-following")).toHaveText("1");
    await v.click("#following");
    await expect(v.locator("#list")).toContainText(ann);
});

test("More and Older load the next page of a list", async () => {
    const send = async (page, path, text) => {
        const r = await page.request.post(URL + path, { data: { text }, headers: { Origin: URL } });
        expect(r.ok(), `${path}: ${r.status()} ${await r.text()}`).toBe(true);
    };
    for (let i = 0; i < 20; i++) { // a page is 20; pia has 1 post already
        await send(v, "/api/posts", `post ${i} of pia ${SUFFIX}`);
    }
    await v.goto(`${URL}/u/${pia}`);
    const posts = v.locator("#posts article.post");
    await expect(posts).toHaveCount(20);
    await v.locator("#posts > button.more").scrollIntoViewIfNeeded(); // the next page comes by itself
    await expect(posts).toHaveCount(21);
    await expect(posts.last()).toContainText("hello from pia " + SUFFIX);
    await expect(v.locator("#posts > button.more")).toBeHidden();
    for (let i = 0; i < 21; i++) {
        await send(a, "/api/conversations/" + pia, `message ${i} ${SUFFIX}`);
    }
    await v.goto(`${URL}/messages/${ann}`);
    const found = v.locator("#list .message");
    await expect(found).toHaveCount(20);
    await expect(found.last()).toContainText(`message 20 ${SUFFIX}`); // the newest at the bottom
    await v.click("#older");
    await expect(found).toHaveCount(21);
    await expect(found.first()).toContainText(`message 0 ${SUFFIX}`);
    await expect(v.locator("#older")).toBeHidden();
});

test("the Message button of a profile", async () => {
    await a.goto(`${URL}/u/${pia}`);
    await a.click("#message");
    await a.waitForURL(`${URL}/messages/${pia}`);
    await expect(a.locator("#heading")).toContainText("Messages with " + pia);
});

test("a profile of no one says so", async () => {
    await a.goto(`${URL}/u/nobody_${SUFFIX}`);
    await expect(a.locator("#error")).not.toBeEmpty();
    await expect(a.locator("#profile")).toBeHidden();
});

test("signing out from the account menu", async () => {
    await v.goto(`${URL}/u/${pia}`);
    await v.click("#account");
    await v.locator(".menu.account-menu button", { hasText: "Sign out" }).click();
    await signedOut(v);
});

test("the account menu leads to one's settings, and signs out", async ({ browser }) => {
    const c = await visitor(browser);
    await signUp(c, "acct_" + SUFFIX);
    await c.click("#account");
    const items = c.locator(".menu.account-menu button");
    await expect(items).toHaveText(["Profile", "Bookmarks", "Settings", "Sign out"]);
    await items.filter({ hasText: "Settings" }).click();
    await c.waitForURL(`${URL}/settings`);
    await c.click("#account");
    await items.filter({ hasText: "Sign out" }).click();
    await c.waitForURL(`${URL}/sign-in*`);
    await expect(c.locator("#account")).toHaveCount(0);
    await signedOut(c);
    await c.context().close();
});

test("editing a post keeps its history", async () => {
    await a.goto(`${URL}/u/${ann}`);
    await menu(a, card(a, pictured), "Edit");
    await a.fill("#edit-text", "an edited picture " + SUFFIX);
    await a.click("dialog button[type=submit]");
    const post = card(a, "an edited picture " + SUFFIX);
    await expect(post.locator(".edited")).toBeVisible();
    await post.locator(".edited").click();
    await expect(a.locator("dialog .versions li")).toHaveCount(2);
    await expect(a.locator("dialog")).toContainText(pictured);
    await a.locator("dialog button", { hasText: "Close" }).click();
});

test("deleting a post", async () => {
    const post = card(a, "an edited picture " + SUFFIX);
    await menu(a, post, "Delete");
    await a.click("dialog button[value=ok]");
    await expect(post).toHaveCount(0);
    await a.reload();
    await expect(card(a, first)).toBeVisible();
    await expect(card(a, "an edited picture " + SUFFIX)).toHaveCount(0);
});

test("pinning a post to the profile, another in its place, and unpinning", async () => {
    await a.goto(`${URL}/u/${ann}`);
    await menu(a, card(a, first), "Pin to your profile");
    await expect(a.locator("#error.notice")).toContainText("Pinned to your profile.");
    await a.reload();
    const pinned = a.locator(".posts.pinned article.post");
    await expect(pinned).toContainText("<b>hi</b>");
    await expect(pinned.locator(".context")).toContainText("Pinned");
    await expect(a.locator("article.post").first()).toContainText("<b>hi</b>"); // above newer posts
    await menu(a, card(a, live).last(), "Pin to your profile"); // in place of the one before
    await expect(a.locator("#error.notice")).toContainText("Pinned to your profile.");
    await a.reload();
    await expect(pinned).toHaveCount(1);
    await expect(pinned).toContainText(live);
    await menu(a, pinned, "Unpin from profile");
    await expect(a.locator("#error.notice")).toContainText("Unpinned from your profile.");
    await a.reload();
    await expect(a.locator(".posts.pinned")).toHaveCount(0);
});

test("quoting a post", async () => {
    await b.goto(`${URL}/u/${ann}`);
    await card(b, first).locator(".action.repost").click();
    await b.locator(".menu button", { hasText: "Quote" }).click();
    await expect(b.locator("dialog .quote")).toContainText("<b>hi</b>");
    await b.fill("#quote-text", "quoting " + SUFFIX);
    await b.click("dialog button[type=submit]");
    await expect(b.locator("#error.notice")).toContainText("Your post is published.");
    await b.locator("#error.notice a", { hasText: "View" }).click();
    await b.waitForURL(`${URL}/p/*`);
    const quoted = card(b, "quoting " + SUFFIX).locator(".quote");
    await expect(quoted).toContainText(ann);
    await expect(quoted.locator("b")).toHaveCount(0);
    await quoted.locator("p.text").click(); // the quoted post opens from anywhere on it
    await expect(b.locator("article.post.focus")).toContainText("<b>hi</b>");
});

test("a stack: written in a row, posted as one, swiped through", async () => {
    await home(a);
    for (const text of ["stack one " + SUFFIX, "stack two " + SUFFIX]) {
        await a.fill("#text", text);
        await a.getByRole("button", { name: "Add another post" }).click();
    }
    await expect(a.locator(".drafts li")).toHaveCount(2);
    await write(a, "stack three " + SUFFIX);
    await expect(a.locator(".drafts li")).toHaveCount(0);
    const stack = a.locator(".stack", { hasText: "stack one " + SUFFIX });
    await expect(stack.locator(".steps")).toContainText("1 / 3");
    const widths = await stack.evaluate((s) => [s.querySelector(".track").clientWidth, s.querySelector(".track > .post").getBoundingClientRect().width]);
    expect(widths[1], "a post of a stack is as wide as the stack").toBe(widths[0]);
    await stack.getByRole("button", { name: "Next" }).click();
    await expect(stack.locator(".steps")).toContainText("2 / 3");
    await expect(card(a, "stack two " + SUFFIX)).toBeInViewport();
    await a.reload();
    await expect(stack).toHaveCount(1); // the timeline lists it once
});

test("bookmarking a post and taking it back", async () => {
    await b.goto(`${URL}/u/${ann}`);
    const button = card(b, first).locator(".action.bookmark");
    await button.click();
    await expect(button).toHaveAttribute("aria-pressed", "true");
    await b.goto(`${URL}/bookmarks`);
    const kept = card(b, first);
    await expect(kept).toBeVisible();
    await kept.locator(".action.bookmark").click();
    await expect(kept.locator(".action.bookmark")).toHaveAttribute("aria-pressed", "false");
    await b.reload();
    await expect(b.locator("main")).toContainText("Nothing kept yet.");
});

test("messages to a follower; the inbox counts them live", async () => {
    await home(b);
    await a.goto(`${URL}/messages/${bea}`);
    await expect(a.locator("#compose").getByRole("button", { name: "Add an emoji" })).toBeVisible();
    for (const text of ["first " + SUFFIX, "second " + SUFFIX]) {
        await write(a, text);
        await expect(a.locator("#list")).toContainText(text);
    }
    await expect(b.locator("#inbox .badge")).toContainText("2");
});

test("a conversation's card opens the whole thread and reads it", async () => {
    await b.goto(`${URL}/messages`);
    const conversation = b.locator(".conversation", { hasText: ann });
    await expect(conversation).toContainText("second " + SUFFIX);
    await expect(conversation).toContainText("2 new");
    await expect(conversation).toHaveCSS("border-left-width", "3px"); // unread is marked
    await conversation.locator(".said").click({ force: true }); // the card, not the name: its link covers the card
    await b.waitForURL(`${URL}/messages/${ann}`);
    await expect(b.locator("#list .message")).toHaveCount(2);
    await expect(b.locator("#list")).toContainText("first " + SUFFIX);
    await expect(b.locator("#inbox .badge")).toBeHidden();
});

test("an open conversation shows their message as it comes, and that they write", async () => {
    await a.goto(`${URL}/messages/${bea}`);
    await a.locator("#text").fill("on its way");
    await expect(b.locator(".typing")).toHaveText(ann + " is writing…");
    await write(a, "live " + SUFFIX);
    await expect(b.locator("#list .message").last()).toContainText("live " + SUFFIX);
    await expect(b.locator(".typing")).toBeHidden();
    await expect(b.locator("#inbox .badge")).toBeHidden(); // shown, so read
});

test("the inbox says who writes, and brings their message to the top", async () => {
    await home(b, "/messages");
    await a.reload();
    await a.locator("#text").fill("on its way");
    const conversation = b.locator(".conversation", { hasText: ann });
    await expect(conversation.locator(".typing")).toBeVisible();
    await expect(conversation.locator(".said")).toBeHidden();
    await write(a, "inbox " + SUFFIX);
    await expect(b.locator(".conversation").first()).toContainText("inbox " + SUFFIX);
    await expect(b.locator(".conversation").first()).toContainText("1 new");
    await expect(b.locator(".conversation", { hasText: ann })).toHaveCount(1);
});

const scam = `claim your prize ${SUFFIX} https://bit.ly/x`;

test("a message that looks like a scam warns its recipient, not its sender", async () => {
    await a.goto(`${URL}/messages/${bea}`);
    await write(a, scam);
    const mine = a.locator("#list .message", { hasText: scam });
    await expect(mine).toBeVisible();
    await expect(mine.locator(".flagged")).toHaveCount(0); // its sender is not told
    await b.goto(`${URL}/messages/${ann}`);
    const theirs = b.locator("#list .message", { hasText: scam });
    await expect(theirs.locator(".flagged")).toContainText("a shortened link, which hides where it goes");
    await expect(theirs.locator(".flagged")).toContainText("words that scams use");
    await expect(b.locator("#list .message", { hasText: "first " + SUFFIX }).locator(".flagged")).toHaveCount(0);
});

test("muting hides their posts from the timeline, not the profile; unmuting", async () => {
    const quiet = "words to mute " + SUFFIX;
    await a.goto(`${URL}/`);
    await write(a, quiet);
    await expect(card(a, quiet)).toBeVisible();
    await b.goto(`${URL}/`);
    await expect(card(b, quiet)).toBeVisible();
    await b.goto(`${URL}/u/${ann}`);
    await profileMenu(b, "Mute");
    await profileMenu(b, "Unmute", false);
    await expect(card(b, quiet)).toBeVisible(); // the profile still shows their posts
    await b.goto(`${URL}/`);
    await expect(b.locator("#posts article.post").first()).toBeVisible();
    await expect(card(b, quiet)).toHaveCount(0);
    await b.goto(`${URL}/blocked`);
    await b.getByRole("button", { name: "Unmute " + ann }).click();
    await expect(b.locator("#mutes")).toHaveText("Nobody.");
    await b.goto(`${URL}/`);
    await expect(card(b, quiet)).toBeVisible();
});

test("reporting a post", async () => {
    await b.goto(`${URL}/u/${ann}`);
    await menu(b, card(b, first), "Report");
    await b.locator("dialog button[type=submit]").click();
    await expect(b.locator("#error.notice")).toContainText("Thanks for reporting");
});

test("blocking from a profile", async () => {
    await b.goto(`${URL}/u/${ann}`);
    await profileMenu(b, "Block");
    await b.click("dialog button[value=ok]");
    await profileMenu(b, "Unblock", false);
    await expect(b.locator("#follow")).toBeHidden();
    await expect(b.locator("#message")).toBeHidden();
});

const mod = "mod_" + SUFFIX;
const sam = "sam_" + SUFFIX;
let m, s;

async function reportPost(text, note) {
    await b.goto(`${URL}/u/${sam}`);
    await menu(b, card(b, text), "Report");
    await b.fill("#report-note", note);
    await b.locator("dialog button[type=submit]").click();
    await expect(b.locator("#error.notice")).toContainText("Thanks for reporting");
}

const reported = (text) => m.locator("article.report", { hasText: text });

test("only a moderator sees the reports and the statistics, after a code of their app", async ({ browser }) => {
    m = await visitor(browser);
    s = await visitor(browser);
    await signUp(s, sam);
    for (const text of ["spam one " + SUFFIX, "spam two " + SUFFIX]) {
        await write(s, text);
        await expect(card(s, text)).toBeVisible();
    }
    await signUp(m, mod);
    await m.goto(`${URL}/moderation`);
    await expect(m.locator("#error")).not.toBeEmpty();
    await m.click("#account"); // the account menu: no Moderation for one who does not moderate
    await expect(m.locator(".menu.account-menu")).toBeVisible();
    await expect(m.locator(".menu.account-menu button", { hasText: "Moderation" })).toHaveCount(0);
    await m.keyboard.press("Escape");
    expect(operator("moderator", mod)).toEqual({ status: 0, output: mod + ": moderator" });
    await m.reload();
    await m.click("#account");
    await expect(m.locator(".menu.account-menu button", { hasText: "Moderation" })).toBeVisible();
    await m.keyboard.press("Escape");
    // moderating takes two-factor login: off, the page says where to turn it on
    await expect(m.locator("#second-factor-setup")).toBeVisible();
    await expect(m.locator("#list")).toBeHidden();
    await m.click("#second-factor-setup a");
    await expect(m.locator("#two-factor")).toBeVisible(); // its script has run
    await m.fill("#two-factor-password", PASSWORD);
    await m.click("#two-factor-start button[type=submit]");
    await expect(m.locator("#two-factor-secret")).not.toBeEmpty();
    const secret = await m.locator("#two-factor-secret").innerText();
    await expect(m.locator("#two-factor-qr svg path")).toHaveAttribute("d", /^M\d/); // its QR code, drawn
    await m.fill("#two-factor-code", totp(secret));
    await m.click("#two-factor-confirm button[type=submit]");
    await expect(m.locator("#error.notice")).toContainText("Two-factor login is on.");
    await m.goto(`${URL}/moderation`);
    await expect(m.locator("#error")).toBeEmpty();
    await expect(m.locator("#second-factor")).toBeHidden();
    await expect(m.locator("#stats tbody tr")).toHaveCount(7);
});

test("a moderator removes a reported post", async () => {
    await reportPost("spam one " + SUFFIX, "buy now " + SUFFIX);
    await reportPost("spam two " + SUFFIX, "");
    await m.goto(`${URL}/moderation`);
    await expect(m.locator("article.report").first()).toContainText("spam two " + SUFFIX); // the newest first
    const one = reported("spam one " + SUFFIX);
    await expect(one).toContainText("buy now " + SUFFIX);
    await expect(one).toContainText("reported by " + bea);
    await one.getByRole("button", { name: "Remove post" }).click();
    await expect(one).toHaveCount(0);
    await b.goto(`${URL}/u/${sam}`);
    await expect(card(b, "spam two " + SUFFIX)).toBeVisible();
    await expect(card(b, "spam one " + SUFFIX)).toHaveCount(0);
});

test("a moderator dismisses a report; the post stays", async () => {
    await reported("spam two " + SUFFIX).getByRole("button", { name: "Dismiss" }).click();
    await expect(reported("spam two " + SUFFIX)).toHaveCount(0);
    await b.goto(`${URL}/u/${sam}`);
    await expect(card(b, "spam two " + SUFFIX)).toBeVisible();
});

test("a flagged message is a report for the moderators", async () => {
    await m.goto(`${URL}/moderation`);
    const item = reported(scam);
    await expect(item).toContainText("A direct message, flagged: a shortened link");
    await expect(item).toContainText("flagged by kvitter's own check");
    await expect(item.getByRole("button", { name: "Remove post" })).toHaveCount(0);
    await item.getByRole("button", { name: "Dismiss" }).click();
    await expect(reported(scam)).toHaveCount(0);
});

test("a moderator suspends a reported account", async () => {
    await b.goto(`${URL}/u/${sam}`);
    await profileMenu(b, "Report");
    await b.locator("dialog button[type=submit]").click();
    await expect(b.locator("#error.notice")).toContainText("Thanks for reporting");
    await m.goto(`${URL}/moderation`);
    const account = m.locator("article.report", { hasText: "The account was reported." }).filter({ hasText: sam });
    await account.getByRole("button", { name: "Suspend account" }).click();
    await m.click("dialog button[value=ok]");
    await expect(account).toHaveCount(0);
    await signedOut(s);
    await signIn(s, sam, PASSWORD);
    await s.waitForURL(`${URL}/sign-in?failed=1*`);
    await b.goto(`${URL}/u/${sam}`);
    await expect(b.locator("#suspended")).toBeVisible();
    await expect(card(b, "spam two " + SUFFIX)).toHaveCount(0);
});

test("lifting a suspension from the profile", async () => {
    await m.goto(`${URL}/u/${sam}`);
    await profileMenu(m, "Lift suspension");
    await expect(m.locator("#suspended")).toBeHidden();
    await expect(card(m, "spam two " + SUFFIX)).toBeVisible();
    await signIn(s, sam, PASSWORD);
    await s.waitForURL(`${URL}/`);
});

test("asking for an invite reaches the moderators; an invite from Settings lets one in, and a moderator sees the chain", async ({ browser }) => {
    const ivy = "ivy_" + SUFFIX;
    const w = await visitor(browser);
    await w.goto(`${URL}/sign-up`);
    await expect(w.locator("#invite-needed")).toBeVisible(); // no invite, no form
    await expect(w.locator("#signup")).toBeHidden();
    const asker = `ask_${SUFFIX}@example.com`;
    await w.fill("#ask-email", asker);
    await w.fill("#ask-note", "a friend of bea's");
    await w.click("#ask button[type=submit]");
    await expect(w.locator("#asked")).toBeVisible();
    await expect(w.locator("#ask")).toBeHidden();
    await m.goto(`${URL}/moderation`);
    const request = m.locator("#requests article", { hasText: asker });
    await expect(request).toContainText("a friend of bea's");
    await request.getByRole("button", { name: "Decline" }).click();
    await expect(m.locator("#requests")).not.toContainText(asker);
    await a.goto(`${URL}/settings`);
    await expect(a.locator("#invites-left")).toContainText("5 of 5");
    await a.click("#make-invite");
    const link = a.locator("#invite-link");
    await expect(link).toHaveValue(/\/sign-up#[0-9a-f]{64}$/);
    await expect(a.locator("#invites-left")).toContainText("4 of 5");
    await signUp(w, ivy, (await link.inputValue()).split("#").pop());
    await a.reload();
    await expect(a.locator("#invites")).toContainText("Used by @" + ivy);
    await m.goto(`${URL}/u/${ivy}`);
    await expect(m.locator("#chain")).toContainText("Invited by @" + ann);
    await m.goto(`${URL}/u/${ann}`);
    await expect(m.locator("#chain")).toContainText("Has invited @" + ivy);
});

test("a moderator queues a question; answering the day's shows the others' answers", async () => {
    await m.goto(`${URL}/moderation`);
    await m.fill("#question-text", "What is on your desk? " + SUFFIX);
    await m.click("#new-question button[type=submit]");
    await expect(m.locator("#questions")).toContainText("What is on your desk? " + SUFFIX);
    await a.goto(`${URL}/`); // the day's question: this one, or one asked before it today
    await expect(a.locator("#question-text")).not.toBeEmpty();
    await expect(a.locator("#answers")).toBeHidden();
    await a.fill("#answer-text", "a cup " + SUFFIX);
    await a.click("#answer button[type=submit]");
    await expect(a.locator("#answer")).toBeHidden();
    await expect(a.locator("#answer-list")).toContainText("a cup " + SUFFIX);
});

test("the day's question hides with its button, and shows again from Settings", async () => {
    await a.click("#question-hide");
    await expect(a.locator("#question")).toBeHidden();
    await Promise.all([a.waitForResponse("**/api/question?*"), a.reload()]);
    await expect(a.locator("#question")).toBeHidden();
    await a.goto(`${URL}/settings`);
    await expect(a.locator("#question-shown")).toBeEnabled();
    await expect(a.locator("#question-shown")).not.toBeChecked();
    await Promise.all([a.waitForResponse("**/api/me/question"), a.check("#question-shown")]);
    await a.goto(`${URL}/`);
    await expect(a.locator("#question-text")).not.toBeEmpty();
});

const cai = "cai_" + SUFFIX;
const caiPassword = "a new password " + SUFFIX; // after the first settings test
let c1, c2;

test("changing the password signs out the other browsers", async ({ browser }) => {
    c1 = await visitor(browser);
    c2 = await visitor(browser);
    await signUp(c1, cai);
    await signIn(c2, cai, PASSWORD);
    await c2.waitForURL(`${URL}/`);
    await c1.goto(`${URL}/settings`);
    await c1.fill("#current", PASSWORD);
    await c1.fill("#new-password", caiPassword);
    await c1.click("#password-form button[type=submit]");
    await expect(c1.locator("#error.notice")).toContainText("Your password is changed.");
    await signedOut(c2);
    await signIn(c2, cai, PASSWORD);
    await c2.waitForURL(`${URL}/sign-in?failed=1*`);
    await signIn(c2, cai, caiPassword);
    await c2.waitForURL(`${URL}/`);
});

test("signing out the other browsers", async () => {
    await c1.goto(`${URL}/settings`);
    await expect(c1.locator("#sessions li")).toHaveCount(2);
    await expect(c1.locator("#sessions li").first()).toContainText("This browser");
    await c1.click("#sign-out-others");
    await expect(c1.locator("#error.notice")).toContainText("You're signed out everywhere else.");
    await expect(c1.locator("#sessions li")).toHaveCount(1);
    await expect(c1.locator("#sign-out-others")).toBeDisabled();
    await signedOut(c2);
});

test("an email address confirmed by its mailed link, and removed", async () => {
    const address = cai + "@example.com";
    await c1.fill("#email", address);
    await c1.fill("#email-password", caiPassword);
    await c1.click("#email-form button[type=submit]");
    await expect(c1.locator("#email-pending")).toContainText(address);
    await c1.goto(await mailedLink(address));
    await expect(c1.locator("#done")).toBeVisible();
    await c1.goto(`${URL}/settings`);
    await expect(c1.locator("#email-now")).toHaveText("Confirmed: " + address);
    await c1.fill("#email-password", caiPassword);
    await c1.click("#email-remove");
    await expect(c1.locator("#email-now")).toContainText("None yet.");
});

test("deleting the account, with its password", async () => {
    await c1.click("#delete");
    await c1.fill("#delete-password", "not the password");
    await c1.click("dialog button[type=submit]");
    await expect(c1.locator("dialog .problem")).not.toBeEmpty();
    await c1.fill("#delete-password", caiPassword);
    await c1.click("dialog button[type=submit]");
    await c1.waitForURL(`${URL}/`);
    await expect(c1.locator("#welcome")).toBeVisible();
    await signIn(c2, cai, caiPassword);
    await c2.waitForURL(`${URL}/sign-in?failed=1*`);
});

test("a wrong password says so", async ({ browser }) => {
    const c = await visitor(browser);
    await c.goto(`${URL}/sign-in`);
    await c.fill("#name", ann);
    await c.fill("#password", "not the password");
    await c.click("button[type=submit]");
    await c.waitForURL(`${URL}/sign-in?failed=1*`);
    await expect(c.locator("#error")).toContainText("Wrong name or password.");
});

test("a problem's code gives the page's own text", async ({ browser }) => {
    const r = await a.request.post(`${URL}/api/posts`, { data: { text: "  " }, headers: { Origin: URL } });
    expect(r.status()).toBe(422);
    expect((await r.json()).code).toBe("text_length");
    const c = await visitor(browser);
    await c.goto(`${URL}/sign-up#${operatorInvite()}`);
    await c.fill("#name", ann);
    await c.fill("#password", PASSWORD);
    await c.click("#signup button[type=submit]");
    // the api's detail names the name; the page says its own text for the code
    await expect(c.locator("#error")).toHaveText("that name is taken");
});

test("choosing Swedish translates the pages", async () => {
    await a.goto(`${URL}/settings`);
    await a.selectOption("#language", "sv");
    await expect(a.locator("h1")).toHaveText("Inställningar");
    await a.goto(`${URL}/`);
    await expect(a.locator("#compose button[type=submit]")).toHaveText("Publicera");
    await a.goto(`${URL}/settings`);
    await expect(a.locator("#sessions li").first()).toBeVisible(); // loaded
    await a.fill("#current", "not the password");
    await a.fill("#new-password", "a new password " + SUFFIX);
    await a.click("#password-form button[type=submit]");
    await expect(a.locator("#error")).toHaveText("lösenordet är fel"); // wrong_password, in Swedish
    await expect(a.locator("footer")).toContainText("Gjord i Sverige, drivs av vo");
    await expect(a.locator('footer a[href="https://d4n-larsson.github.io/volang/"]')).toHaveText("vo");
});

test("the pages are in the browser's language, Swedish or else English, until one chooses in the footer", async ({ browser }) => {
    const en = await visitor(browser, { english: false }); // an English browser that has chosen nothing
    await en.goto(`${URL}/about`);
    await expect(en.locator("html")).toHaveAttribute("lang", "en");
    await expect(en.locator("footer")).toContainText("Made in Sweden");
    const sv = await visitor(browser, { english: false, locale: "sv-SE" }); // a Swedish one
    await sv.goto(`${URL}/about`);
    await expect(sv.locator("html")).toHaveAttribute("lang", "sv");
    await expect(sv.locator("footer")).toContainText("Gjord i Sverige");
    await sv.locator("footer .language-switch").click();
    await expect(sv.locator("footer")).toContainText("Made in Sweden");
    await expect(sv.locator("footer .language-switch")).toHaveText("På svenska");
    await sv.reload();
    await expect(sv.locator("html")).toHaveAttribute("lang", "en");
});
