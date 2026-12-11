#!/usr/bin/env python3
"""The pages in a real browser (Chromium, headless) against the running stack (make up): two people,
ann and bea, sign up, post, follow, like, reply (and reply to replies), edit (within its limits), search, quote, write a stack, bookmark, pin, message (a scam is flagged), mute, report and block, and the
live counts and timeline change on the other's page; a moderator, mod, acts on bea's reports of a
third, sam (made one with make moderator); pia shapes her profile, and is followed and follows
back from its lists; and cai uses every part of the settings from two browsers
(an email address is confirmed through Mailpit, development's mail server). Each step prints `ok NAME`; the first that fails prints
`FAIL NAME: ...` and exits 1, as does any script error on a page. Then, over HTTP, what only the
whole stack shows (the section "The stack over HTTP" below), restarting the api, the database, nginx
and Mailpit; its last step fails on a requirement of src/vo.spec proven neither by a vo test nor by a
step here. The users it makes have fresh names, so it needs no make reset."""
import base64
import concurrent.futures
import datetime
import hmac
import http.client
import json
import os
import re
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

import languages

from playwright.sync_api import expect, sync_playwright

URL = "http://localhost:8080"
MAILPIT = "http://localhost:8025/api/v1"
SUFFIX = secrets.token_hex(3)
PASSWORD = "browser-test-password"
errors = []  # script errors of any page: each is a failure
VO = os.environ.get("VO", "vo")  # the last step runs vo spec status: found before the first
if not shutil.which(VO):
    sys.exit("FAIL vo: %r is not found; put vo on PATH or give its path: make accept VO=path/to/vo" % VO)


proven = set()  # the requirements of src/vo.spec the steps that passed prove (step's proves)


def step(name, fn, proves=()):
    try:
        fn()
    except Exception as e:  # an assertion or a timeout: what it says before Playwright's call log
        print("FAIL %s: %s" % (name, " ".join(str(e).split("Call log:")[0].split())[:500]))
        sys.exit(1)
    if errors:
        print("FAIL %s: a script error: %s" % (name, errors[0]))
        sys.exit(1)
    proven.update(proves)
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


# The stack over HTTP: what only the whole of it shows, and the vo tests cannot (src/tests/*.vo
# prove the api itself): the real pages and what nginx adds and limits, make moderator and make
# invite, link previews (which need the internet), Mailpit, restarts and the database's roles. Last,
# every requirement of src/vo.spec must be proven by a vo test or by a step here.
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


opener = urllib.request.build_opener(NoRedirect)


def api(method, path, body=None, token=None, headers=None, form=None):
    """(status, parsed JSON or text, headers) of a request, its redirects not followed."""
    h = dict(headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        h["Content-Type"] = "application/x-www-form-urlencoded"
    if token:
        h["Authorization"] = "Bearer " + token
    try:
        resp = opener.open(urllib.request.Request(URL + path, data=data, method=method, headers=h))
    except urllib.error.HTTPError as e:
        resp = e
    raw = resp.read().decode(errors="replace")
    try:
        return resp.status, json.loads(raw), resp.headers
    except ValueError:
        return resp.status, raw, resp.headers


def api_user(name, **more):
    """Signs name up (password PASSWORD) by an invite of the operator's: a token of theirs."""
    status, got, _ = api("POST", "/api/users", dict(invite=operator_invite(), name=name, password=PASSWORD, **more))
    assert status == 201, (name, status, got)
    return api("POST", "/api/token", {"name": name, "password": PASSWORD})[1]["token"]


def api_post(tok, text, **more):
    status, got, _ = api("POST", "/api/posts", dict(text=text, **more), token=tok)
    assert status == 201, (status, got)
    return got["id"]


def compose(*args):
    """Runs docker compose with args in the repository; what it printed."""
    return subprocess.run(["docker", "compose"] + list(args), cwd=ROOT, check=True, capture_output=True, text=True).stdout


def as_postgres(sql):
    """Runs sql in the database as postgres; its rows as text."""
    return compose("exec", "-T", "db", "psql", "-U", "postgres", "-d", "kvitter", "-v", "ON_ERROR_STOP=1", "-tAq", "-c", sql).strip()


def ready():
    """Waits for the api to answer /health/ready again."""
    for _ in range(60):
        try:
            if urllib.request.urlopen(URL + "/health/ready").status == 200:
                return
        except (urllib.error.URLError, ConnectionError):
            pass
        time.sleep(1)
    raise AssertionError("the api is not ready after a minute")


def letters_to(address):
    """The letters to address in Mailpit, newest first: (subject, text) each, once Mailpit's count
    has stayed the same for half a second (the api sends letters in the background)."""
    last = None
    for _ in range(20):
        total = json.load(urllib.request.urlopen(MAILPIT + "/messages?limit=1", timeout=5))["total"]
        if total == last:
            break
        last = total
        time.sleep(0.5)
    query = urllib.parse.quote("to:" + address)
    found = json.load(urllib.request.urlopen(MAILPIT + "/search?query=" + query, timeout=5))["messages"]
    return [(m["Subject"], json.load(urllib.request.urlopen(MAILPIT + "/message/" + m["ID"], timeout=5))["Text"]) for m in found]


def make(*args):
    done = subprocess.run(["make", "-s"] + list(args), cwd=ROOT, capture_output=True, text=True)
    return done.returncode, (done.stdout + done.stderr).strip()


owner = "own" + SUFFIX
owner_token = api_user(owner)
owner_post = api_post(owner_token, "a post whose page these steps open")


def heads():
    name = "max" + SUFFIX
    tok = api_user(name)
    r = urllib.request.Request(URL + "/api/images", data=png(2000, 10), method="POST", headers={"Authorization": "Bearer " + tok})
    image = json.load(opener.open(r))["id"]
    pic = api_post(tok, "wide", image=image)
    status, page, headers = api("GET", "/p/%d" % pic)
    assert status == 200 and headers.get("Content-Type", "").startswith("text/html"), (status, headers.get("Content-Type"))
    assert ('id="thread"' in page and "<title>%s: wide – kvitter</title>" % name in page
            and '<link rel="canonical" href="%s/p/%d">' % (URL, pic) in page), page[:1200]
    assert "noindex" not in page and '<script src="/app.js"></script>' in page, page[:600]
    assert "frame-ancestors 'none'" in headers.get("Content-Security-Policy", ""), dict(headers)
    status, page, _ = api("GET", "/p/999999999")
    assert status == 404 and 'name="robots" content="noindex"' in page and 'id="thread"' in page, (status, page[:400])
    status, page, _ = api("GET", "/u/" + name)
    assert status == 200 and "<title>%s – kvitter</title>" % name in page, (status, page[:1200])
    status, page, _ = api("GET", "/u/%s/followers" % name)
    assert status == 200 and "noindex" in page and "og:" not in page, (status, page[:400])
    assert api("GET", "/api/posts/%d" % pic)[2].get("X-Robots-Tag") == "noindex"
    status, xml, headers = api("GET", "/sitemap.xml")
    assert (status == 200 and headers.get("Content-Type", "").startswith("application/xml")
            and "<loc>%s/u/%s</loc>" % (URL, name) in xml), (status, xml[:600])
    status, robots, _ = api("GET", "/robots.txt")
    assert status == 200 and "Sitemap: %s/sitemap.xml" % URL in robots, (status, robots)
step("a post's and a profile's real page, their heads, the sitemap and robots.txt, through nginx", heads, ["heads", "sitemap"])


def next_unread(resp):
    """The data of the stream's next unread event, None when none comes in time."""
    name, data = "message", []
    try:
        while True:
            line = resp.readline().decode().rstrip("\n")
            if line == "" and data:
                if name == "unread":
                    return "\n".join(data)
                name, data = "message", []
            elif line.startswith("event: "):
                name = line[7:]
            elif line.startswith("data: "):
                data.append(line[6:])
    except TimeoutError:
        return None


def many_streams():
    dee, gus = api_user("dee" + SUFFIX), api_user("gus" + SUFFIX)
    many = []
    try:
        for _ in range(40):
            c = http.client.HTTPConnection(urllib.parse.urlsplit(URL).netloc, timeout=10)
            c.request("GET", "/api/notifications/live", headers={"Authorization": "Bearer " + dee})
            many.append((c, c.getresponse()))
        statuses = [r.status for _, r in many]
        assert statuses == [200] * 40, statuses
        assert api("GET", "/api/notifications/unread", token=dee)[0] == 200
        api_post(gus, "@dee%s all of them" % SUFFIX)
        count = api("GET", "/api/notifications/unread", token=dee)[1]["count"]
        now = json.dumps({"notifications": count, "messages": 0}, separators=(",", ":"))
        told = []
        for _, r in many:  # each stream's unread counts until the mention's, or None
            data = next_unread(r)
            while data is not None and data != now:
                data = next_unread(r)
            told.append(data)
        assert None not in told, told.count(None)
    finally:
        for c, _ in many:
            c.close()
step("40 live streams at once, more than the api's workers, each told; others answered meanwhile", many_streams, ["notifications/live"])


def served():
    for path in ["/", "/u/" + owner, "/u/%s/followers" % owner, "/u/%s/following" % owner, "/sign-in", "/sign-up",
                 "/p/%d" % owner_post, "/notifications", "/messages", "/messages/per", "/blocked", "/bookmarks",
                 "/settings", "/moderation", "/search?q=fika", "/about", "/privacy", "/terms"]:
        status, _, headers = api("GET", path)
        assert status == 200 and "text/html" in headers.get("Content-Type", ""), (path, status)
    for path in ["/settings", "/app.js", "/languages.js", "/style.css"]:
        assert api("GET", path)[2].get("Cache-Control") == "no-cache", path
step("every page is HTML, and a browser asks for the pages and their scripts again every time", served, ["web/served"])


def text_only():
    web = os.path.join(ROOT, "web")
    scripts = {f: open(os.path.join(web, f)).read() for f in os.listdir(web) if f.endswith(".js")}
    assert not [f for f, text in scripts.items() if "innerHTML" in text], sorted(scripts)
    missing = languages.problems()
    assert not missing, missing
step("no page script uses innerHTML, and every text of the pages has its translations", text_only, ["web/text", "web/languages"])


def headers_and_hosts():
    headers = api("GET", "/api/posts")[2]
    assert headers.get("X-Content-Type-Options") == "nosniff" and headers.get("X-Request-Id"), dict(headers)
    headers = api("GET", "/u/" + owner)[2]
    assert headers.get("X-Frame-Options") == "DENY", dict(headers)
    assert "default-src 'self'" in headers.get("Content-Security-Policy", ""), dict(headers)
    assert headers.get("Server") == "nginx", headers.get("Server")
    conn = http.client.HTTPConnection("localhost", 8080, timeout=5)
    try:
        conn.request("GET", "/api/posts", headers={"Host": "evil.example"})
        got = conn.getresponse().status
    except (http.client.RemoteDisconnected, ConnectionError) as e:
        got = type(e).__name__
    assert got in ("RemoteDisconnected", "ConnectionResetError"), got
step("nginx's headers, and no answer for another Host", headers_and_hosts, ["security/headers", "security/hosts"])


def form_sign_in():
    origin = {"Origin": URL}
    status, _, headers = api("POST", "/sign-in", form={"name": owner, "password": "nope", "next": "/"}, headers=origin)
    assert status == 303 and "failed=1" in headers.get("Location", ""), status
    status, _, headers = api("POST", "/sign-in", form={"name": owner, "password": PASSWORD, "next": "/"}, headers=origin)
    cookie = headers.get("Set-Cookie", "").split(";")[0]
    assert status == 303 and cookie, status
    me = api("GET", "/api/me", headers={"Cookie": cookie})
    assert me[:2] == (200, {"name": owner, "moderator": False, "second_factor": False, "two_factor": False}), me[:2]
    status = api("POST", "/api/posts", body={"text": "x"}, headers={"Cookie": cookie, "Origin": "http://evil.example"})[0]
    assert status == 403, status
    assert api("POST", "/sign-out", headers=dict(origin, Cookie=cookie))[0] == 303
    assert api("GET", "/api/me", headers={"Cookie": cookie})[0] == 401
step("the form's session cookie through nginx: it signs in, writes only from the site, and signs out", form_sign_in, ["accounts/browsers"])


def operator():
    name = "mod" + SUFFIX
    api_user(name)
    got = make("moderator", "NAME=" + name)
    assert got == (0, name + ": moderator"), got
    assert make("moderator", "NAME=nobody" + SUFFIX)[0] != 0
    code, link = make("invite")
    assert code == 0 and re.fullmatch(r"http://localhost:8080/sign-up#[0-9a-f]{64}", link), (code, link)
    status = api("POST", "/api/users", {"name": "opi" + SUFFIX, "password": PASSWORD, "invite": link.split("#")[-1]})[0]
    assert status == 201, status
step("make moderator makes a moderator (and says so of no one), and make invite a link that lets one in", operator,
     ["moderation/review", "moderation/invites"])


def previews():
    tok = api_user("pre" + SUFFIX)
    v1 = api_post(tok, "the example page https://example.com/.")
    assert api("GET", "/api/posts/%d" % v1)[0] == 200
    got = None
    for _ in range(50):  # read in the background, within 3 seconds
        got = api("GET", "/api/posts/%d" % v1)[1]["preview"]
        if got is not None:
            break
        time.sleep(0.1)
    assert got and (got["url"], got["title"], got["site"]) == ("https://example.com/", "Example Domain", "example.com"), got
    for text in ["plain http://example.com/", "inside https://localhost/admin", "inside https://db/x", "an address https://169.254.169.254/latest"]:
        got = api("GET", "/api/posts/%d" % api_post(tok, text))[1]["preview"]
        assert got is None, (text, got)
    e3 = api_post(tok, "no link yet")
    status, got, _ = api("PUT", "/api/posts/%d" % e3, {"text": "now with https://example.com/"}, token=tok)
    assert status == 200 and got["preview"] and got["preview"]["url"] == "https://example.com/", got
    status, got, _ = api("PUT", "/api/posts/%d" % e3, {"text": "and no link again"}, token=tok)
    assert status == 200 and got["preview"] is None, got
step("a post's first https link gets a preview of the page, which follows an edit (needs the internet)", previews,
     ["previews", "posts/edit"])


def asking():
    compose("restart", "web")  # a fresh nginx: the browser above spent some of its allowance
    ready()
    statuses = [api("POST", "/api/invite-requests", {"email": "ask%d%s@example.com" % (i, SUFFIX)})[0] for i in range(7)]
    assert statuses == [204] * 6 + [429], statuses
step("nginx lets 6 invite requests through at once from one client, not a seventh", asking, ["accounts/asking"])


def mail_and_jobs():
    name = "vex" + SUFFIX
    tok = api_user(name)
    address = name + "@example.com"
    compose("stop", "mailpit")
    try:
        status = api("PUT", "/api/me/email", {"email": address, "password": PASSWORD}, token=tok)[0]
        assert status == 204, status
        assert as_postgres("select count(*) from jobs where kind = 'mail'") == "1", as_postgres("select kind, tries from jobs")
        compose("restart", "api")
        ready()
        assert as_postgres("select count(*) from jobs where kind = 'mail'") == "1", as_postgres("select kind, tries from jobs")
    finally:
        compose("start", "mailpit")
    new = []
    for _ in range(60):
        try:
            new = letters_to(address)
        except OSError:  # Mailpit is not listening yet
            pass
        if new:
            break
        time.sleep(0.5)
    assert [s for s, _ in new] == ["Confirm your email address for kvitter"], new
    assert as_postgres("select count(*) from jobs") == "0", as_postgres("select kind, tries from jobs")
step("a letter does not keep its request waiting for a mail server that is away; it waits as a job through a restart, "
     "and goes once the server is back", mail_and_jobs, ["mail", "jobs"])


def hardening():
    mode = os.stat(os.path.join(ROOT, ".env")).st_mode
    assert mode & 0o077 == 0, oct(mode)
    role = as_postgres("select rolsuper from pg_roles where rolname = 'kvitter'")
    assert role == "f", role
    env = dict(line.strip().split("=", 1) for line in open(os.path.join(ROOT, ".env")) if "=" in line)
    secret = env["KVITTER_DB_PASSWORD"]
    assert as_postgres("select count(*) from pg_stat_statements where query like '%%%s%%'" % secret) == "0"
step(".env is its owner's alone, the api's database role is no superuser, and no kept statement holds its password",
     hardening, ["security/secrets", "security/database", "operations/secrets"])


def limits():
    with concurrent.futures.ThreadPoolExecutor(60) as pool:
        flood = list(pool.map(lambda _: api("POST", "/api/users", {"name": "X", "password": "x"},
                                            headers={"X-Forwarded-For": "203.0.113.8"})[0], range(60)))
    assert 429 in flood, sorted(set(flood))
    time.sleep(5)
    # a visitor from outside, as production's https names them; the tests' own address is not counted
    outside = {"X-Forwarded-For": "203.0.113.7"}
    reads = [api("GET", "/api/posts", headers=outside)[0] for _ in range(120)]
    assert reads[:50] == [200] * 50 and 429 in reads, sorted(set(reads))
    # 20 posts being written at once, their texts still on the way (nginx counts a request once its
    # headers are in): the next request from that client is 429
    held = []
    for _ in range(20):
        s = socket.create_connection(("localhost", 8080))
        s.sendall(b"POST /api/posts HTTP/1.1\r\nHost: localhost\r\nX-Forwarded-For: 203.0.113.8\r\n"
                  b"Content-Type: application/json\r\nContent-Length: 100\r\n\r\n{")
        held.append(s)
    time.sleep(0.5)
    busy = api("GET", "/api/posts", headers={"X-Forwarded-For": "203.0.113.8"})[0]
    for s in held:
        s.close()
    time.sleep(0.5)
    free = api("GET", "/api/posts", headers={"X-Forwarded-For": "203.0.113.8"})[0]
    assert (busy, free) == (429, 200), (busy, free)
    # 25 sign-ins at once from 25 addresses (each within its own limit) go through 5 a second together
    started = time.time()
    with concurrent.futures.ThreadPoolExecutor(25) as pool:
        signed = list(pool.map(lambda i: api("POST", "/api/token", {"name": owner, "password": PASSWORD},
                                             headers={"X-Forwarded-For": "198.51.100.%d" % (i + 1)})[0], range(25)))
    took = time.time() - started
    assert signed == [200] * 25 and took >= 3.5, (sorted(set(signed)), round(took, 1))
    others = api("GET", "/api/posts", headers={"X-Forwarded-For": "203.0.113.9"})[0]
    assert others == 200, others
    time.sleep(3)
step("floods of sign-ups and reads, and too many requests at once, are 429; sign-ins wait their turn, 5 a second",
     limits, ["security/limits"])


def logs():
    request_id = api("GET", "/api/posts")[2].get("X-Request-Id")
    lines = compose("logs", "--no-log-prefix", "api").splitlines()
    assert any('"request_id":"%s"' % request_id in line and '"message":"request"' in line for line in lines), request_id
step("a request is a log line with its X-Request-Id", logs, ["operations/logs"])


def restart():
    compose("restart", "api")
    ready()
    got = api("GET", "/api/posts/%d" % owner_post)[1]
    assert isinstance(got, dict) and got.get("text") == "a post whose page these steps open", got
    assert api("GET", "/api/me", token=owner_token)[0] == 200
step("after the api restarts, the posts are there and a token still signs in", restart, ["operations/restart"])


def reconnect():
    compose("restart", "db")
    for _ in range(60):
        if subprocess.run(["docker", "compose", "exec", "-T", "db", "pg_isready", "-h", "127.0.0.1", "-d", "kvitter"],
                          cwd=ROOT, capture_output=True).returncode == 0:
            break
        time.sleep(1)
    # 100 in a row, more than the api's 16 workers
    statuses = [api("GET", "/api/posts/%d" % owner_post)[0] for _ in range(100)]
    assert statuses == [200] * 100, {s: statuses.count(s) for s in set(statuses)}
step("after the database restarts, every request is answered as before", reconnect, ["operations/reconnect"])


def tested_somewhere():
    out = subprocess.run([VO, "spec", "status", "--json", "--timeout", "60", "src/main.vo"],
                         cwd=ROOT, capture_output=True, text=True)
    requirements = [r for r in map(json.loads, out.stdout.splitlines()) if r["kind"] == "requirement"]
    assert requirements, out.stderr[-500:]
    parents = {r.get("parent") for r in requirements}
    nowhere = [r["id"] for r in requirements if r["id"] not in parents and r["state"] != "proven" and r["id"] not in proven]
    assert not nowhere, "tested nowhere: " + ", ".join(nowhere)
step("every requirement of src/vo.spec is proven by a vo test or a step here", tested_somewhere)
