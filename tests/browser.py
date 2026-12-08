#!/usr/bin/env python3
"""The pages in a real browser (Chromium, headless) against the running stack (make up): two people,
ann and bea, sign up, post, follow, like, reply (and reply to replies), edit (within its limits), search, quote, write a stack, bookmark, pin, message (a scam is flagged), mute, report and block, and the
live counts and timeline change on the other's page; a moderator, mod, acts on bea's reports of a
third, sam (made one with make moderator); pia shapes her profile, and is followed and follows
back from its lists; and cai uses every part of the settings from two browsers
(an email address is confirmed through Mailpit, development's mail server). Each step prints `ok NAME`; the first that fails prints
`FAIL NAME: ...` and exits 1, as does any script error on a page. The users it makes have fresh names,
so it needs no make reset."""
import base64
import datetime
import hmac
import json
import os
import re
import secrets
import struct
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import zlib

from playwright.sync_api import expect, sync_playwright

URL = "http://localhost:8080"
MAILPIT = "http://localhost:8025/api/v1"
SUFFIX = secrets.token_hex(3)
PASSWORD = "browser-test-password"
errors = []  # script errors of any page: each is a failure


def step(name, fn):
    try:
        fn()
    except Exception as e:  # an assertion or a timeout: what it says before Playwright's call log
        print("FAIL %s: %s" % (name, " ".join(str(e).split("Call log:")[0].split())[:500]))
        sys.exit(1)
    if errors:
        print("FAIL %s: a script error: %s" % (name, errors[0]))
        sys.exit(1)
    print("ok " + name)


def png(width, height):
    """A PNG of one colour."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    raw = b"".join(b"\x00" + b"\x20\x80\xc0" * width for _ in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


# The tests read the pages in English, chosen as in the footer, unless a test chooses otherwise.
IN_ENGLISH = "if (!localStorage.getItem('language')) localStorage.setItem('language', 'en')"


def visitor(browser, english=True, locale="en-US"):
    """A page of its own browser context: its own cookies and storage, as another person."""
    context = browser.new_context(locale=locale)
    if english:
        context.add_init_script(IN_ENGLISH)
    page = context.new_page()
    page.set_default_timeout(5000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    return page


def operator_invite():
    """The token of a new invite of the operator's, made by make invite (kvitter is invite-only)."""
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    link = subprocess.run(["make", "-s", "invite"], cwd=root, check=True, capture_output=True, text=True).stdout.strip()
    return link.split("#")[-1]


def totp(secret, at=None):
    """The 6-digit code of an authenticator app for secret (base32) at the time at (RFC 6238)."""
    key = base64.b32decode(secret.replace(" ", "") + "=" * (-len(secret.replace(" ", "")) % 8))
    digest = hmac.new(key, struct.pack(">Q", int((time.time() if at is None else at) // 30)), "sha1").digest()
    o = digest[19] & 15
    return "%06d" % ((int.from_bytes(digest[o:o + 4], "big") & 0x7FFFFFFF) % 1000000)


def sign_up(page, name, invite=None):
    page.goto(URL + "/sign-up#" + (invite or operator_invite()))
    page.fill("#name", name)
    page.fill("#password", PASSWORD)
    page.click("#signup button[type=submit]")
    page.wait_for_url(URL + "/")
    expect(page.locator("#compose")).to_be_visible()


def sign_in(page, name, password):
    page.goto(URL + "/sign-in")
    page.fill("#name", name)
    page.fill("#password", password)
    page.click("button[type=submit]")


def signed_out(page):
    """Whether the page's browser is signed out: Settings sends it to sign in."""
    page.goto(URL + "/settings")
    page.wait_for_url(URL + "/sign-in?next=*")


def mailed_link(address):
    """The link of the newest letter to address in Mailpit, waiting up to 5 s for it."""
    query = MAILPIT + "/search?query=" + urllib.parse.quote("to:" + address)
    for _ in range(50):
        found = json.load(urllib.request.urlopen(query, timeout=5))["messages"]
        if found:
            text = json.load(urllib.request.urlopen(MAILPIT + "/message/" + found[0]["ID"], timeout=5))["Text"]
            return re.search(r"http://localhost:8080/\S+#[0-9a-f]{64}", text).group(0)
        time.sleep(0.1)
    raise AssertionError("no letter to " + address)


def home(page, path="/"):
    """The home page (or path), once its live stream (counts, new kvitter, messages) is open. The
    api holds up to 1,000 (src/notifications.vo; the rest get 503 and the page fetches the counts once)."""
    for _ in range(20):
        with page.expect_response(lambda r: r.url.endswith("/api/notifications/live")) as stream:
            page.goto(URL + path)
        if stream.value.status == 200:
            return
        time.sleep(2)
    raise AssertionError("no live stream for 40 s")


def write(page, text):
    page.fill("#text", text)
    page.click("#compose button[type=submit]")


def card(page, text):
    return page.locator("article.post", has_text=text)


def menu(page, post, item):
    """Chooses item in the ⋯ menu of post."""
    post.get_by_role("button", name="More").click()
    page.locator(".menu button", has_text=item).click()


def profile_menu(page, item, choose=True):
    """The item named exactly item in the ⋯ menu of the profile shown; chosen, or the menu closed again."""
    page.click("#more")
    found = page.locator(".menu").get_by_role("button", name=item, exact=True)
    expect(found).to_be_visible()
    if choose:
        found.click()
    else:
        page.keyboard.press("Escape")


with sync_playwright() as p:
    browser = p.chromium.launch()
    ann, bea = "ann_" + SUFFIX, "bea_" + SUFFIX
    a, b = visitor(browser), visitor(browser)
    first = "<b>hi</b> #fika%s @%s" % (SUFFIX, bea)
    pictured = "a picture " + SUFFIX
    live = "live " + SUFFIX

    def both():
        sign_up(b, bea)
        sign_up(a, ann)
        expect(a.locator('link[rel="icon"]')).to_have_attribute("href", "/logo.svg")
        expect(a.locator("footer")).to_contain_text("Made in Sweden, powered by vo")
        expect(a.locator('footer a[href="https://d4n-larsson.github.io/volang/"]')).to_have_text("vo")
        expect(a.locator('footer a[href="/about"]')).to_have_text("About")
        logo = a.request.get(URL + "/logo.svg")
        assert logo.ok and logo.headers["content-type"] == "image/svg+xml", (logo.status, logo.headers)
    step("signing up signs in", both)

    def counter():
        submit = a.locator("#compose button[type=submit]")
        a.fill("#text", "x" * 281)
        expect(submit).to_be_disabled()
        a.fill("#text", "x" * 280)
        expect(submit).to_be_enabled()
        a.fill("#text", "")
        expect(submit).to_be_disabled()
    step("the composer refuses more than 280 characters", counter)

    def emoji():
        a.fill("#text", "ab")
        a.locator("#text").evaluate("t => t.setSelectionRange(1, 1)")
        button = a.locator("#compose").get_by_role("button", name="Add an emoji")
        button.click()
        expect(a.locator(".menu.emoji button")).to_have_count(40)
        a.locator(".menu.emoji button", has_text="🎉").click()
        expect(a.locator(".menu")).to_have_count(0)
        expect(a.locator("#text")).to_have_value("a🎉b")  # at the cursor
        expect(a.locator("#text")).to_be_focused()
        expect(a.locator("#left")).to_contain_text("277 characters left")
        button.click()
        a.keyboard.press("Escape")
        expect(a.locator(".menu")).to_have_count(0)
        expect(button).to_be_focused()
        expect(a.locator("#text")).to_have_value("a🎉b")
        a.click("#compose button[type=submit]")
        expect(card(a, "a🎉b")).to_be_visible()
    step("the emoji picker puts an emoji at the cursor", emoji)

    def post():
        write(a, first)
        expect(card(a, first).first).to_be_visible()
        expect(a.locator("#text")).to_have_value("")
    step("a post shows at the top of the timeline", post)

    def feedback():
        a.locator('footer a', has_text="Feedback").click()
        dialog = a.locator("dialog.feedback")
        expect(dialog.get_by_role("link", name="Tell kvitter privately")).to_have_attribute("href", "/messages/kvitter")
        expect(dialog.get_by_role("link", name="kontakt@kvitter.online")).to_be_visible()
        dialog.get_by_role("link", name="Post it publicly with #feedback").click()
        expect(a.locator("#text")).to_have_value("#feedback ")
        expect(a.locator("#text")).to_be_focused()
        a.keyboard.type("more emoji " + SUFFIX)
        a.click("#compose button[type=submit]")
        expect(card(a, "more emoji " + SUFFIX)).to_be_visible()
    step("Feedback offers a private message, or starts a public #feedback kvitter", feedback)

    def as_text():
        text = card(a, first).first.locator("p.text")
        expect(text).to_contain_text("<b>hi</b>")
        expect(text.locator("b")).to_have_count(0)
        expect(text.locator('a[href="/u/%s"]' % bea)).to_have_text("@" + bea)
        expect(text.locator('a[href="/search?tag=fika%s"]' % SUFFIX)).to_have_count(1)
    step("a post's text stays text; mentions and tags are links", as_text)

    def code():
        write(a, "code%s `#kod @%s https://example.com/` #kodtips%s" % (SUFFIX, bea, SUFFIX))
        text = card(a, "code" + SUFFIX).first.locator("p.text")
        expect(text.locator("code")).to_have_text("#kod @%s https://example.com/" % bea)
        expect(text).not_to_contain_text("`")
        expect(text.locator("code a")).to_have_count(0)
        expect(text.locator('a[href="/search?tag=kodtips%s"]' % SUFFIX)).to_have_count(1)
    step("text between backticks is code, without links", code)

    def picture():
        a.set_input_files("#picture", files=[{"name": "dot.png", "mimeType": "image/png", "buffer": png(8, 8)}])
        expect(a.locator("#preview img")).to_be_visible()
        write(a, pictured)
        img = card(a, pictured).first.locator("img.picture")
        expect(img).to_be_visible()
        a.wait_for_function("img => img.complete && img.naturalWidth === 8", arg=img.element_handle())
        expect(a.locator("#preview")).to_be_hidden()
    step("a post with a picture", picture)

    def follow():
        home(a)
        expect(a.locator("#bell .badge")).to_be_hidden()
        b.goto(URL + "/u/" + ann)
        b.click("#follow")
        expect(b.locator("#follow")).to_have_text("Unfollow")
        expect(b.locator("#followers")).to_have_text("1 follower")  # one, not "1 followers"
        expect(b.locator("#count-followers")).to_have_text("1")
        # ann's page was loaded before: the count comes over the live stream
        expect(a.locator("#bell .badge")).to_be_visible()
    step("following from a profile; the bell counts it live", follow)

    def new_kvitter():
        home(b)
        write(a, live)
        pill = b.locator(".pill")
        expect(pill).to_have_text("Show 1 new post")
        pill.click()
        expect(card(b, live)).to_be_visible()
    step("a new kvitter comes to a follower's timeline live", new_kvitter)

    def like_and_repost():
        post = card(b, live)
        post.locator(".action.like").click()
        expect(post.locator(".action.like")).to_have_attribute("aria-pressed", "true")
        post.locator(".action.repost").click()
        b.locator(".menu button", has_text="Repost").click()
        expect(post.locator(".action.repost .count")).to_have_text("1")
        b.reload()
        post = card(b, live).first
        expect(post.locator(".action.like")).to_have_attribute("aria-pressed", "true")
        expect(post.locator(".action.like .count")).to_have_text("1")
        expect(post.locator(".action.repost")).to_have_attribute("aria-pressed", "true")
    step("liking and reposting stay after a reload", like_and_repost)

    def reply():
        card(b, live).first.locator(".action.reply").click()
        b.wait_for_url(URL + "/p/*")
        write(b, "a reply " + SUFFIX)
        expect(b.locator("#posts")).to_contain_text("a reply " + SUFFIX)
        a.goto(URL + "/notifications")
        for said in ("replied to you", "liked your post", "reposted your post", "followed you"):
            expect(a.locator("main")).to_contain_text("%s %s" % (bea, said))
        expect(a.locator("#list .post.unread").first).to_have_css("border-left-width", "3px")
    step("a reply, and the notifications of it all", reply)

    def replies_to_replies():
        trunk, branch, leaf1, leaf2, twig = ("%s %s" % (w, SUFFIX) for w in ("trunk", "branch", "leaf one", "leaf two", "twig"))
        a.goto(URL + "/")
        write(a, trunk)
        card(a, trunk).locator(".action.reply").click()
        a.wait_for_url(URL + "/p/*")
        trunk_url = a.url
        b.goto(trunk_url)
        write(b, branch)
        card(b, branch).locator(".action.reply").click()
        b.wait_for_url(URL + "/p/*")
        write(b, leaf1)
        expect(card(b, leaf1)).to_be_visible()
        a.goto(b.url)
        write(a, leaf2)
        expect(card(a, leaf2)).to_be_visible()
        # the first post: each reply with its newest reply below it, and a link to the rest
        a.goto(trunk_url)
        expect(card(a, branch).locator(".action.reply .count")).to_have_text("2")
        expect(a.locator("#posts")).to_contain_text(leaf2)
        expect(a.locator("#posts")).not_to_contain_text(leaf1)
        a.get_by_role("link", name="Show 1 more reply").click()
        a.wait_for_url(URL + "/p/*")
        expect(a.locator("#thread article.post")).to_have_count(2)
        expect(a.locator("#thread article.post").first).to_contain_text(trunk)
        expect(a.locator("#thread article.post.focus")).to_contain_text(branch)
        expect(card(a, leaf1)).to_be_visible()
        expect(card(a, leaf2)).to_be_visible()
        # deeper: the thread above a reply, the first post first
        card(a, leaf2).locator(".action.reply").click()
        a.wait_for_url(URL + "/p/*")
        write(a, twig)
        card(a, twig).locator(".action.reply").click()
        a.wait_for_url(URL + "/p/*")
        thread = a.locator("#thread article.post")
        expect(thread).to_have_count(4)
        for i, text in enumerate((trunk, branch, leaf2, twig)):
            expect(thread.nth(i)).to_contain_text(text)
        expect(thread.nth(3)).to_have_class(re.compile(r"\bfocus\b"))
    step("replies to replies, and the thread above one", replies_to_replies)

    def edit_limits():
        text = "edit me " + SUFFIX
        a.goto(URL + "/")
        write(a, text)
        post = card(a, text)
        for n in range(1, 6):
            menu(a, post, "Edit")
            a.fill("#edit-text", "%s v%d" % (text, n))
            a.click("dialog button[type=submit]")
            expect(post).to_contain_text("%s v%d" % (text, n))
        menu(a, post, "Edit")
        a.fill("#edit-text", text + " v6")
        a.click("dialog button[type=submit]")
        expect(a.locator("dialog .problem")).to_contain_text("at most 5 times")
        a.locator("dialog button", has_text="Cancel").click()
        expect(post).to_contain_text(text + " v5")
        post.locator(".edited").click()
        expect(a.locator("dialog .versions li")).to_have_count(6)
        a.locator("dialog button", has_text="Close").click()
        # an hour on, the menu offers no Edit (the api refuses too; its clock cannot be moved here)
        # a context of its own, signed in as ann: a clock is the whole context's
        context = browser.new_context(locale="en-US", storage_state=a.context.storage_state())
        context.add_init_script(IN_ENGLISH)
        later = context.new_page()
        later.on("pageerror", lambda e: errors.append(str(e)))
        later.clock.install(time=datetime.datetime.now() + datetime.timedelta(hours=1, minutes=1))
        later.goto(URL + "/u/" + ann)
        card(later, text).get_by_role("button", name="More").click()
        expect(later.locator(".menu button", has_text="Delete")).to_be_visible()
        expect(later.locator(".menu button", has_text="Edit")).to_have_count(0)
        context.close()
    step("a kvitter is edited 5 times at most, and not after an hour", edit_limits)

    def tag():
        a.goto(URL + "/u/" + ann)
        card(a, first).locator('a[href^="/search?tag="]').click()
        a.wait_for_url(URL + "/search?tag=fika" + SUFFIX)
        expect(a.locator("h1")).to_have_text("#fika" + SUFFIX)
        expect(card(a, first)).to_be_visible()
    step("a tag opens its kvitter", tag)

    quokka = "quokka" + SUFFIX
    by_ann = "%s likes fika #browsertest" % quokka
    by_bea = "%s likes tea #BrowserTest" % quokka

    def search(page, q):
        """Searches q with the form, as a person would, until the kvitter found have come."""
        page.goto(URL + "/search")
        page.fill("#q", q)
        with page.expect_response(lambda r: "/api/search?" in r.url or "/api/tags/" in r.url):
            page.press("#q", "Enter")
        page.wait_for_url(URL + "/search?q=*")

    def search_posts():
        a.goto(URL + "/")
        write(a, by_ann)
        expect(card(a, by_ann)).to_be_visible()
        b.goto(URL + "/")
        write(b, by_bea)
        expect(card(b, by_bea)).to_be_visible()
        search(a, quokka)
        found = a.locator("#posts article.post")
        expect(found).to_have_count(2)
        expect(found.nth(0)).to_contain_text(by_bea)  # the newest first
        expect(found.nth(1)).to_contain_text(by_ann)
        expect(a.locator("#people")).to_be_hidden()
        for q, only in (
                (quokka + " fika", by_ann),
                (quokka + " -fika", by_bea),
                ('"%s likes tea"' % quokka, by_bea)):
            search(a, q)
            expect(card(a, only)).to_be_visible()
            expect(found).to_have_count(1)
        search(a, "nothing" + SUFFIX)
        expect(found).to_have_count(0)
    step("searching kvitter: words, -word and a phrase", search_posts)

    def search_people():
        search(a, bea)
        expect(a.locator("#people")).to_be_visible()
        a.locator("#names a", has_text=bea).click()
        a.wait_for_url(URL + "/u/" + bea)
    step("searching people opens a profile", search_people)

    def search_tags():
        search(a, "#BrowserTest")
        expect(a.locator("h1")).to_have_text("#browsertest")
        expect(card(a, by_ann)).to_be_visible()
        expect(card(a, by_bea)).to_be_visible()
        expect(a.locator("#q")).to_have_value("#BrowserTest")
        a.goto(URL + "/search")
        expect(a.locator("#trending")).to_be_visible()
        trend = a.locator("#trends li", has=a.locator('a[href="/search?tag=browsertest"]'))
        expect(trend).to_contain_text(" people")
        trend.locator("a").click()
        a.wait_for_url(URL + "/search?tag=browsertest")
        expect(card(a, by_bea)).to_be_visible()
    step("a #tag search, and trending tags", search_tags)

    pia = "pia_" + SUFFIX
    shown = "Pia <i>P</i>"
    v = visitor(browser)

    def own_profile():
        sign_up(v, pia)
        v.goto(URL + "/u/" + pia)
        expect(v.locator("h1")).to_have_text(pia)
        expect(v.locator("#handle")).to_be_hidden()
        expect(v.locator("#bio")).to_be_hidden()
        expect(v.locator("#joined")).to_contain_text("Joined ")
        for count in ("posts", "followers", "following"):
            expect(v.locator("#count-" + count)).to_have_text("0")
        expect(v.locator("#edit")).to_be_visible()
        expect(v.locator("#follow")).to_be_hidden()
        expect(v.locator("#manage")).to_be_hidden()
        v.click("#edit")
        v.fill("#display-name", shown)
        v.fill("#bio-text", "fika lover #fika%s, friend of @%s" % (SUFFIX, ann))
        v.click("dialog button[type=submit]")
        expect(v.locator("h1")).to_have_text(shown)
        expect(v.locator("h1 i")).to_have_count(0)
        expect(v.locator("#handle")).to_have_text("@" + pia)
        expect(v).to_have_title("%s (@%s) – kvitter" % (shown, pia))
        bio = v.locator("#bio")
        expect(bio).to_contain_text("fika lover")
        expect(bio.locator('a[href="/u/%s"]' % ann)).to_have_count(1)
        expect(bio.locator('a[href="/search?tag=fika%s"]' % SUFFIX)).to_have_count(1)
        v.goto(URL + "/")
        write(v, "hello from pia " + SUFFIX)
        byline = card(v, "hello from pia " + SUFFIX).locator(".meta")
        expect(byline.locator("a.author")).to_have_text(shown)
        expect(byline).to_contain_text("@" + pia)
        v.goto(URL + "/u/" + pia)
        expect(v.locator("#count-posts")).to_have_text("1")
        expect(v.locator("#posts-word")).to_have_text("post")
        expect(card(v, "hello from pia " + SUFFIX)).to_be_visible()
    step("one's own profile: display name, bio, and kvitter count", own_profile)

    def profile_picture():
        v.click("#edit")
        v.set_input_files("#picture-file", files=[{"name": "me.png", "mimeType": "image/png", "buffer": png(64, 64)}])
        expect(v.locator("dialog .picture-now .face")).to_have_class(re.compile(r"\bpictured\b"))
        expect(v.locator("dialog").get_by_role("button", name="Remove", exact=True)).to_be_visible()
        v.locator("dialog button", has_text="Cancel").click()
        expect(v.locator("#bird .face")).to_have_class(re.compile(r"\bpictured\b"))
        v.reload()
        expect(v.locator("#bird .face")).to_have_class(re.compile(r"\bpictured\b"))
        v.click("#edit")
        v.locator("dialog").get_by_role("button", name="Remove", exact=True).click()
        expect(v.locator("dialog").get_by_role("button", name="Remove", exact=True)).to_be_hidden()
        expect(v.locator("dialog .picture-now .face")).not_to_have_class(re.compile(r"\bpictured\b"))
        v.locator("dialog button", has_text="Cancel").click()
        v.reload()
        expect(v.locator("#bird .face svg.bird")).to_be_visible()
        expect(v.locator("#bird .face")).not_to_have_class(re.compile(r"\bpictured\b"))
    step("a profile picture, chosen and removed", profile_picture)

    def follow_lists():
        v.click("#following")
        v.wait_for_url(URL + "/u/%s/following" % pia)
        expect(v.locator("#list")).to_contain_text("%s follows nobody yet." % shown)
        a.goto(URL + "/u/" + pia)
        a.click("#follow")
        expect(a.locator("#count-followers")).to_have_text("1")
        v.goto(URL + "/u/" + pia)
        expect(v.locator("#count-followers")).to_have_text("1")
        v.click("#followers")
        v.wait_for_url(URL + "/u/%s/followers" % pia)
        back = v.locator("#list").get_by_role("button", name="Follow " + ann)  # not the one beside, to follow
        expect(back).to_have_text("Follow")
        back.click()
        expect(back).to_have_text("Following")
        v.goto(URL + "/u/" + pia)
        expect(v.locator("#count-following")).to_have_text("1")
        v.click("#following")
        expect(v.locator("#list")).to_contain_text(ann)
    step("followers and following: counts, lists, and following back", follow_lists)

    def paging():
        def send(page, path, text):
            r = page.request.post(URL + path, data={"text": text}, headers={"Origin": URL})
            assert r.ok, (path, r.status, r.text())
        for i in range(20):  # a page is 20; pia has 1 kvitter already
            send(v, "/api/posts", "kvitter %d of pia %s" % (i, SUFFIX))
        v.goto(URL + "/u/" + pia)
        posts = v.locator("#posts article.post")
        expect(posts).to_have_count(20)
        v.locator("#posts > button.more").scroll_into_view_if_needed()  # the next page comes by itself
        expect(posts).to_have_count(21)
        expect(posts.last).to_contain_text("hello from pia " + SUFFIX)
        expect(v.locator("#posts > button.more")).to_be_hidden()
        for i in range(21):
            send(a, "/api/conversations/" + pia, "message %d %s" % (i, SUFFIX))
        v.goto(URL + "/messages/" + ann)
        found = v.locator("#list .message")
        expect(found).to_have_count(20)
        expect(found.last).to_contain_text("message 20 " + SUFFIX)  # the newest at the bottom
        v.click("#older")
        expect(found).to_have_count(21)
        expect(found.first).to_contain_text("message 0 " + SUFFIX)
        expect(v.locator("#older")).to_be_hidden()
    step("More and Older load the next page of a list", paging)

    def message_button():
        a.goto(URL + "/u/" + pia)
        a.click("#message")
        a.wait_for_url(URL + "/messages/" + pia)
        expect(a.locator("#heading")).to_contain_text("Messages with " + pia)
    step("the Message button of a profile", message_button)

    def unknown():
        a.goto(URL + "/u/nobody_" + SUFFIX)
        expect(a.locator("#error")).not_to_be_empty()
        expect(a.locator("#profile")).to_be_hidden()
    step("a profile of no one says so", unknown)

    def sign_out():
        v.goto(URL + "/u/" + pia)
        v.click("#account")
        v.locator(".menu.account-menu button", has_text="Sign out").click()
        signed_out(v)
    step("signing out from the account menu", sign_out)

    def account_menu():
        c = visitor(browser)
        sign_up(c, "acct_" + SUFFIX[:8])
        c.click("#account")
        items = c.locator(".menu.account-menu button")
        expect(items).to_have_text(["Profile", "Bookmarks", "Settings", "Sign out"])
        items.filter(has_text="Settings").click()
        c.wait_for_url(URL + "/settings")
        c.click("#account")
        items.filter(has_text="Sign out").click()
        c.wait_for_url(URL + "/sign-in*")
        expect(c.locator("#account")).to_have_count(0)
        signed_out(c)
        c.context.close()
    step("the account menu leads to one's settings, and signs out", account_menu)

    def edit():
        a.goto(URL + "/u/" + ann)
        post = card(a, pictured)
        menu(a, post, "Edit")
        a.fill("#edit-text", "an edited picture " + SUFFIX)
        a.click("dialog button[type=submit]")
        post = card(a, "an edited picture " + SUFFIX)
        expect(post.locator(".edited")).to_be_visible()
        post.locator(".edited").click()
        expect(a.locator("dialog .versions li")).to_have_count(2)
        expect(a.locator("dialog")).to_contain_text(pictured)
        a.locator("dialog button", has_text="Close").click()
    step("editing a kvitter keeps its history", edit)

    def delete():
        post = card(a, "an edited picture " + SUFFIX)
        menu(a, post, "Delete")
        a.click("dialog button[value=ok]")
        expect(post).to_have_count(0)
        a.reload()
        expect(card(a, first)).to_be_visible()
        expect(card(a, "an edited picture " + SUFFIX)).to_have_count(0)
    step("deleting a kvitter", delete)

    def pin():
        a.goto(URL + "/u/" + ann)
        menu(a, card(a, first), "Pin to your profile")
        expect(a.locator("#error.notice")).to_contain_text("Pinned to your profile.")
        a.reload()
        pinned = a.locator(".posts.pinned article.post")
        expect(pinned).to_contain_text("<b>hi</b>")
        expect(pinned.locator(".context")).to_contain_text("Pinned")
        expect(a.locator("article.post").first).to_contain_text("<b>hi</b>")  # above newer kvitter
        menu(a, card(a, live).last, "Pin to your profile")  # in place of the one before
        expect(a.locator("#error.notice")).to_contain_text("Pinned to your profile.")
        a.reload()
        expect(pinned).to_have_count(1)
        expect(pinned).to_contain_text(live)
        menu(a, pinned, "Unpin from profile")
        expect(a.locator("#error.notice")).to_contain_text("Unpinned from your profile.")
        a.reload()
        expect(a.locator(".posts.pinned")).to_have_count(0)
    step("pinning a kvitter to the profile, another in its place, and unpinning", pin)

    def quote():
        b.goto(URL + "/u/" + ann)
        card(b, first).locator(".action.repost").click()
        b.locator(".menu button", has_text="Quote").click()
        expect(b.locator("dialog .quote")).to_contain_text("<b>hi</b>")
        b.fill("#quote-text", "quoting " + SUFFIX)
        b.click("dialog button[type=submit]")
        expect(b.locator("#error.notice")).to_contain_text("Your post is published.")
        b.locator("#error.notice a", has_text="View").click()
        b.wait_for_url(URL + "/p/*")
        quoted = card(b, "quoting " + SUFFIX).locator(".quote")
        expect(quoted).to_contain_text(ann)
        expect(quoted.locator("b")).to_have_count(0)
        quoted.locator("p.text").click()  # the quoted kvitter opens from anywhere on it
        expect(b.locator("article.post.focus")).to_contain_text("<b>hi</b>")
    step("quoting a kvitter", quote)

    def stack():
        home(a)
        for text in ("stack one " + SUFFIX, "stack two " + SUFFIX):
            a.fill("#text", text)
            a.get_by_role("button", name="Add another post").click()
        expect(a.locator(".drafts li")).to_have_count(2)
        write(a, "stack three " + SUFFIX)
        expect(a.locator(".drafts li")).to_have_count(0)
        shown = a.locator(".stack", has_text="stack one " + SUFFIX)
        expect(shown.locator(".steps")).to_contain_text("1 / 3")
        widths = shown.evaluate("(s) => [s.querySelector('.track').clientWidth, s.querySelector('.track > .post').getBoundingClientRect().width]")
        assert widths[0] == widths[1], "a kvitter of a stack is as wide as the stack: %r" % widths
        shown.get_by_role("button", name="Next").click()
        expect(shown.locator(".steps")).to_contain_text("2 / 3")
        expect(card(a, "stack two " + SUFFIX)).to_be_in_viewport()
        a.reload()
        expect(shown).to_have_count(1)  # the timeline lists it once
    step("a stack: written in a row, posted as one, swiped through", stack)

    def bookmark():
        b.goto(URL + "/u/" + ann)
        button = card(b, first).locator(".action.bookmark")
        button.click()
        expect(button).to_have_attribute("aria-pressed", "true")
        b.goto(URL + "/bookmarks")
        kept = card(b, first)
        expect(kept).to_be_visible()
        kept.locator(".action.bookmark").click()
        expect(kept.locator(".action.bookmark")).to_have_attribute("aria-pressed", "false")
        b.reload()
        expect(b.locator("main")).to_contain_text("Nothing kept yet.")
    step("bookmarking a kvitter and taking it back", bookmark)

    def send():
        home(b)
        a.goto(URL + "/messages/" + bea)
        expect(a.locator("#compose").get_by_role("button", name="Add an emoji")).to_be_visible()
        for text in ("first " + SUFFIX, "second " + SUFFIX):
            write(a, text)
            expect(a.locator("#list")).to_contain_text(text)
        expect(b.locator("#inbox .badge")).to_contain_text("2")
    step("messages to a follower; the inbox counts them live", send)

    def open_thread():
        b.goto(URL + "/messages")
        conversation = b.locator(".conversation", has_text=ann)
        expect(conversation).to_contain_text("second " + SUFFIX)
        expect(conversation).to_contain_text("2 new")
        expect(conversation).to_have_css("border-left-width", "3px")  # unread is marked
        conversation.locator(".said").click(force=True)  # the card, not the name: its link covers the card
        b.wait_for_url(URL + "/messages/" + ann)
        expect(b.locator("#list .message")).to_have_count(2)
        expect(b.locator("#list")).to_contain_text("first " + SUFFIX)
        expect(b.locator("#inbox .badge")).to_be_hidden()
    step("a conversation's card opens the whole thread and reads it", open_thread)

    def live_conversation():
        a.goto(URL + "/messages/" + bea)
        a.locator("#text").fill("on its way")
        expect(b.locator(".typing")).to_have_text(ann + " is writing…")
        write(a, "live " + SUFFIX)
        expect(b.locator("#list .message").last).to_contain_text("live " + SUFFIX)
        expect(b.locator(".typing")).to_be_hidden()
        expect(b.locator("#inbox .badge")).to_be_hidden()  # shown, so read
    step("an open conversation shows their message as it comes, and that they write", live_conversation)

    def live_inbox():
        home(b, "/messages")
        a.reload()
        a.locator("#text").fill("on its way")
        conversation = b.locator(".conversation", has_text=ann)
        expect(conversation.locator(".typing")).to_be_visible()
        expect(conversation.locator(".said")).to_be_hidden()
        write(a, "inbox " + SUFFIX)
        expect(b.locator(".conversation").first).to_contain_text("inbox " + SUFFIX)
        expect(b.locator(".conversation").first).to_contain_text("1 new")
        expect(b.locator(".conversation", has_text=ann)).to_have_count(1)
    step("the inbox says who writes, and brings their message to the top", live_inbox)

    scam = "claim your prize %s https://bit.ly/x" % SUFFIX

    def flagged_message():
        a.goto(URL + "/messages/" + bea)
        write(a, scam)
        mine = a.locator("#list .message", has_text=scam)
        expect(mine).to_be_visible()
        expect(mine.locator(".flagged")).to_have_count(0)  # its sender is not told
        b.goto(URL + "/messages/" + ann)
        theirs = b.locator("#list .message", has_text=scam)
        expect(theirs.locator(".flagged")).to_contain_text("a shortened link, which hides where it goes")
        expect(theirs.locator(".flagged")).to_contain_text("words that scams use")
        expect(b.locator("#list .message", has_text="first " + SUFFIX).locator(".flagged")).to_have_count(0)
    step("a message that looks like a scam warns its recipient, not its sender", flagged_message)

    def mute():
        quiet = "words to mute " + SUFFIX
        a.goto(URL + "/")
        write(a, quiet)
        expect(card(a, quiet)).to_be_visible()
        b.goto(URL + "/")
        expect(card(b, quiet)).to_be_visible()
        b.goto(URL + "/u/" + ann)
        profile_menu(b, "Mute")
        profile_menu(b, "Unmute", choose=False)
        expect(card(b, quiet)).to_be_visible()  # the profile still shows their kvitter
        b.goto(URL + "/")
        expect(b.locator("#posts article.post").first).to_be_visible()
        expect(card(b, quiet)).to_have_count(0)
        b.goto(URL + "/blocked")
        b.get_by_role("button", name="Unmute " + ann).click()
        expect(b.locator("#mutes")).to_have_text("Nobody.")
        b.goto(URL + "/")
        expect(card(b, quiet)).to_be_visible()
    step("muting hides their kvitter from the timeline, not the profile; unmuting", mute)

    def report():
        b.goto(URL + "/u/" + ann)
        menu(b, card(b, first), "Report")
        b.locator("dialog button[type=submit]").click()
        expect(b.locator("#error.notice")).to_contain_text("Thanks for reporting")
    step("reporting a kvitter", report)

    def block():
        b.goto(URL + "/u/" + ann)
        profile_menu(b, "Block")
        b.click("dialog button[value=ok]")
        profile_menu(b, "Unblock", choose=False)
        expect(b.locator("#follow")).to_be_hidden()
        expect(b.locator("#message")).to_be_hidden()
    step("blocking from a profile", block)

    mod, sam = "mod_" + SUFFIX, "sam_" + SUFFIX
    m, s = visitor(browser), visitor(browser)

    def report_post(text, note):
        b.goto(URL + "/u/" + sam)
        menu(b, card(b, text), "Report")
        b.fill("#report-note", note)
        b.locator("dialog button[type=submit]").click()
        expect(b.locator("#error.notice")).to_contain_text("Thanks for reporting")

    def reported(text):
        return m.locator("article.report", has_text=text)

    def moderators_only():
        sign_up(s, sam)
        for text in ("spam one " + SUFFIX, "spam two " + SUFFIX):
            write(s, text)
            expect(card(s, text)).to_be_visible()
        sign_up(m, mod)
        m.goto(URL + "/moderation")
        expect(m.locator("#error")).not_to_be_empty()
        m.click("#account")  # the account menu: no Moderation for one who does not moderate
        expect(m.locator(".menu.account-menu")).to_be_visible()
        expect(m.locator(".menu.account-menu button", has_text="Moderation")).to_have_count(0)
        m.keyboard.press("Escape")
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        subprocess.run(["make", "-s", "moderator", "NAME=" + mod], cwd=root, check=True, capture_output=True)
        m.reload()
        m.click("#account")
        expect(m.locator(".menu.account-menu button", has_text="Moderation")).to_be_visible()
        m.keyboard.press("Escape")
        # moderating takes two-factor login: off, the page says where to turn it on
        expect(m.locator("#second-factor-setup")).to_be_visible()
        expect(m.locator("#list")).to_be_hidden()
        m.click("#second-factor-setup a")
        expect(m.locator("#two-factor")).to_be_visible()  # its script has run
        m.fill("#two-factor-password", PASSWORD)
        m.click("#two-factor-start button[type=submit]")
        expect(m.locator("#two-factor-secret")).not_to_be_empty()
        secret = m.locator("#two-factor-secret").inner_text()
        expect(m.locator("#two-factor-qr svg path")).to_have_attribute("d", re.compile(r"^M\d"))  # its QR code, drawn
        m.fill("#two-factor-code", totp(secret))
        m.click("#two-factor-confirm button[type=submit]")
        expect(m.locator("#error.notice")).to_contain_text("Two-factor login is on.")
        m.goto(URL + "/moderation")
        expect(m.locator("#error")).to_be_empty()
        expect(m.locator("#second-factor")).to_be_hidden()
        expect(m.locator("#stats tbody tr")).to_have_count(7)
    step("only a moderator sees the reports and the statistics, after a code of their app", moderators_only)

    def remove():
        report_post("spam one " + SUFFIX, "buy now " + SUFFIX)
        report_post("spam two " + SUFFIX, "")
        m.goto(URL + "/moderation")
        expect(m.locator("article.report").first).to_contain_text("spam two " + SUFFIX)  # the newest first
        one = reported("spam one " + SUFFIX)
        expect(one).to_contain_text("buy now " + SUFFIX)
        expect(one).to_contain_text("reported by " + bea)
        one.get_by_role("button", name="Remove post").click()
        expect(one).to_have_count(0)
        b.goto(URL + "/u/" + sam)
        expect(card(b, "spam two " + SUFFIX)).to_be_visible()
        expect(card(b, "spam one " + SUFFIX)).to_have_count(0)
    step("a moderator removes a reported kvitter", remove)

    def dismiss():
        reported("spam two " + SUFFIX).get_by_role("button", name="Dismiss").click()
        expect(reported("spam two " + SUFFIX)).to_have_count(0)
        b.goto(URL + "/u/" + sam)
        expect(card(b, "spam two " + SUFFIX)).to_be_visible()
    step("a moderator dismisses a report; the kvitter stays", dismiss)

    def flagged_report():
        m.goto(URL + "/moderation")
        item = reported(scam)
        expect(item).to_contain_text("A direct message, flagged: a shortened link")
        expect(item).to_contain_text("flagged by kvitter's own check")
        expect(item.get_by_role("button", name="Remove post")).to_have_count(0)
        item.get_by_role("button", name="Dismiss").click()
        expect(reported(scam)).to_have_count(0)
    step("a flagged message is a report for the moderators", flagged_report)

    def suspend():
        b.goto(URL + "/u/" + sam)
        profile_menu(b, "Report")
        b.locator("dialog button[type=submit]").click()
        expect(b.locator("#error.notice")).to_contain_text("Thanks for reporting")
        m.goto(URL + "/moderation")
        account = m.locator("article.report", has_text="The account was reported.").filter(has_text=sam)
        account.get_by_role("button", name="Suspend account").click()
        m.click("dialog button[value=ok]")
        expect(account).to_have_count(0)
        signed_out(s)
        sign_in(s, sam, PASSWORD)
        s.wait_for_url(URL + "/sign-in?failed=1*")
        b.goto(URL + "/u/" + sam)
        expect(b.locator("#suspended")).to_be_visible()
        expect(card(b, "spam two " + SUFFIX)).to_have_count(0)
    step("a moderator suspends a reported account", suspend)

    def lift():
        m.goto(URL + "/u/" + sam)
        profile_menu(m, "Lift suspension")
        expect(m.locator("#suspended")).to_be_hidden()
        expect(card(m, "spam two " + SUFFIX)).to_be_visible()
        sign_in(s, sam, PASSWORD)
        s.wait_for_url(URL + "/")
    step("lifting a suspension from the profile", lift)

    ivy = "ivy_" + SUFFIX

    def invites():
        v = visitor(browser)
        v.goto(URL + "/sign-up")
        expect(v.locator("#invite-needed")).to_be_visible()  # no invite, no form
        expect(v.locator("#signup")).to_be_hidden()
        asker = "ask_" + SUFFIX + "@example.com"
        v.fill("#ask-email", asker)
        v.fill("#ask-note", "a friend of bea's")
        v.click("#ask button[type=submit]")
        expect(v.locator("#asked")).to_be_visible()
        expect(v.locator("#ask")).to_be_hidden()
        m.goto(URL + "/moderation")
        request = m.locator("#requests article", has_text=asker)
        expect(request).to_contain_text("a friend of bea's")
        request.get_by_role("button", name="Decline").click()
        expect(m.locator("#requests")).not_to_contain_text(asker)
        a.goto(URL + "/settings")
        expect(a.locator("#invites-left")).to_contain_text("5 of 5")
        a.click("#make-invite")
        link = a.locator("#invite-link")
        expect(link).to_have_value(re.compile(r"/sign-up#[0-9a-f]{64}$"))
        expect(a.locator("#invites-left")).to_contain_text("4 of 5")
        sign_up(v, ivy, link.input_value().split("#")[-1])
        a.reload()
        expect(a.locator("#invites")).to_contain_text("Used by @" + ivy)
        m.goto(URL + "/u/" + ivy)
        expect(m.locator("#chain")).to_contain_text("Invited by @" + ann)
        m.goto(URL + "/u/" + ann)
        expect(m.locator("#chain")).to_contain_text("Has invited @" + ivy)
    step("asking for an invite reaches the moderators; an invite from Settings lets one in, and a moderator sees the chain", invites)

    def daily_question():
        m.goto(URL + "/moderation")
        m.fill("#question-text", "What is on your desk? " + SUFFIX)
        m.click("#new-question button[type=submit]")
        expect(m.locator("#questions")).to_contain_text("What is on your desk? " + SUFFIX)
        a.goto(URL + "/")  # the day's question: this one, or one asked before it today
        expect(a.locator("#question-text")).not_to_be_empty()
        expect(a.locator("#answers")).to_be_hidden()
        a.fill("#answer-text", "a cup " + SUFFIX)
        a.click("#answer button[type=submit]")
        expect(a.locator("#answer")).to_be_hidden()
        expect(a.locator("#answer-list")).to_contain_text("a cup " + SUFFIX)
    step("a moderator queues a question; answering the day's shows the others' answers", daily_question)

    def hide_question():
        a.click("#question-hide")
        expect(a.locator("#question")).to_be_hidden()
        with a.expect_response("**/api/question?*"):
            a.reload()
        expect(a.locator("#question")).to_be_hidden()
        a.goto(URL + "/settings")
        expect(a.locator("#question-shown")).to_be_enabled()
        expect(a.locator("#question-shown")).not_to_be_checked()
        with a.expect_response("**/api/me/question"):
            a.check("#question-shown")
        a.goto(URL + "/")
        expect(a.locator("#question-text")).not_to_be_empty()
    step("the day's question hides with its button, and shows again from Settings", hide_question)

    cai = "cai_" + SUFFIX
    c1, c2 = visitor(browser), visitor(browser)
    cai_password = "a new password " + SUFFIX  # after the first settings step

    def change_password():
        sign_up(c1, cai)
        sign_in(c2, cai, PASSWORD)
        c2.wait_for_url(URL + "/")
        c1.goto(URL + "/settings")
        c1.fill("#current", PASSWORD)
        c1.fill("#new-password", cai_password)
        c1.click("#password-form button[type=submit]")
        expect(c1.locator("#error.notice")).to_contain_text("Your password is changed.")
        signed_out(c2)
        sign_in(c2, cai, PASSWORD)
        c2.wait_for_url(URL + "/sign-in?failed=1*")
        sign_in(c2, cai, cai_password)
        c2.wait_for_url(URL + "/")
    step("changing the password signs out the other browsers", change_password)

    def sessions():
        c1.goto(URL + "/settings")
        expect(c1.locator("#sessions li")).to_have_count(2)
        expect(c1.locator("#sessions li").first).to_contain_text("This browser")
        c1.click("#sign-out-others")
        expect(c1.locator("#error.notice")).to_contain_text("You're signed out everywhere else.")
        expect(c1.locator("#sessions li")).to_have_count(1)
        expect(c1.locator("#sign-out-others")).to_be_disabled()
        signed_out(c2)
    step("signing out the other browsers", sessions)

    def email():
        address = cai + "@example.com"
        c1.fill("#email", address)
        c1.fill("#email-password", cai_password)
        c1.click("#email-form button[type=submit]")
        expect(c1.locator("#email-pending")).to_contain_text(address)
        c1.goto(mailed_link(address))
        expect(c1.locator("#done")).to_be_visible()
        c1.goto(URL + "/settings")
        expect(c1.locator("#email-now")).to_have_text("Confirmed: " + address)
        c1.fill("#email-password", cai_password)
        c1.click("#email-remove")
        expect(c1.locator("#email-now")).to_contain_text("None yet.")
    step("an email address confirmed by its mailed link, and removed", email)

    def delete_account():
        c1.click("#delete")
        c1.fill("#delete-password", "not the password")
        c1.click("dialog button[type=submit]")
        expect(c1.locator("dialog .problem")).not_to_be_empty()
        c1.fill("#delete-password", cai_password)
        c1.click("dialog button[type=submit]")
        c1.wait_for_url(URL + "/")
        expect(c1.locator("#welcome")).to_be_visible()
        sign_in(c2, cai, cai_password)
        c2.wait_for_url(URL + "/sign-in?failed=1*")
    step("deleting the account, with its password", delete_account)

    def wrong_password():
        c = visitor(browser)
        c.goto(URL + "/sign-in")
        c.fill("#name", ann)
        c.fill("#password", "not the password")
        c.click("button[type=submit]")
        c.wait_for_url(URL + "/sign-in?failed=1*")
        expect(c.locator("#error")).to_contain_text("Wrong name or password.")
    step("a wrong password says so", wrong_password)

    def problem_codes():
        r = a.request.post(URL + "/api/posts", data={"text": "  "}, headers={"Origin": URL})
        assert r.status == 422 and r.json().get("code") == "text_length", (r.status, r.text())
        c = visitor(browser)
        c.goto(URL + "/sign-up#" + operator_invite())
        c.fill("#name", ann)
        c.fill("#password", PASSWORD)
        c.click("#signup button[type=submit]")
        # the api's detail names the name; the page says its own text for the code
        expect(c.locator("#error")).to_have_text("that name is taken")
    step("a problem's code gives the page's own text", problem_codes)

    def language():
        a.goto(URL + "/settings")
        a.select_option("#language", "sv")
        expect(a.locator("h1")).to_have_text("Inställningar")
        a.goto(URL + "/")
        expect(a.locator("#compose button[type=submit]")).to_have_text("Publicera")
        a.goto(URL + "/settings")
        expect(a.locator("#sessions li").first).to_be_visible()  # loaded
        a.fill("#current", "not the password")
        a.fill("#new-password", "a new password " + SUFFIX)
        a.click("#password-form button[type=submit]")
        expect(a.locator("#error")).to_have_text("lösenordet är fel")  # wrong_password, in Swedish
        expect(a.locator("footer")).to_contain_text("Gjord i Sverige, drivs av vo")
        expect(a.locator('footer a[href="https://d4n-larsson.github.io/volang/"]')).to_have_text("vo")
    step("choosing Swedish translates the pages", language)

    def browsers_language():
        v = visitor(browser, english=False)  # an English browser that has chosen nothing
        v.goto(URL + "/about")
        expect(v.locator("html")).to_have_attribute("lang", "en")
        expect(v.locator("footer")).to_contain_text("Made in Sweden")
        s = visitor(browser, english=False, locale="sv-SE")  # a Swedish one
        s.goto(URL + "/about")
        expect(s.locator("html")).to_have_attribute("lang", "sv")
        expect(s.locator("footer")).to_contain_text("Gjord i Sverige")
        s.locator("footer .language-switch").click()
        expect(s.locator("footer")).to_contain_text("Made in Sweden")
        expect(s.locator("footer .language-switch")).to_have_text("På svenska")
        s.reload()
        expect(s.locator("html")).to_have_attribute("lang", "en")
    step("the pages are in the browser's language, Swedish or else English, until one chooses in the footer", browsers_language)

    browser.close()
