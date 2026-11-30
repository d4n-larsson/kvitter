#!/usr/bin/env python3
"""The pages in a real browser (Chromium, headless) against the running stack (make up): two people,
ann and bea, sign up, post, follow, like, reply, message, report and block, and the live counts and
timeline change on the other's page. Each step prints `ok NAME`; the first that fails prints
`FAIL NAME: ...` and exits 1, as does any script error on a page. The users it makes have fresh names,
so it needs no make reset."""
import secrets
import struct
import sys
import zlib

from playwright.sync_api import expect, sync_playwright

URL = "http://localhost:8080"
SUFFIX = secrets.token_hex(3)
PASSWORD = "browser-test-password"
errors = []  # script errors of any page: each is a failure


def step(name, fn):
    try:
        fn()
    except Exception as e:  # an assertion or a timeout: the first line says which
        print("FAIL %s: %s" % (name, str(e).splitlines()[0]))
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


def visitor(browser):
    """A page of its own browser context: its own cookies and storage, as another person."""
    page = browser.new_context(locale="en-US").new_page()
    page.set_default_timeout(5000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    return page


def sign_up(page, name):
    page.goto(URL + "/sign-up")
    page.fill("#name", name)
    page.fill("#password", PASSWORD)
    page.click("button[type=submit]")
    page.wait_for_url(URL + "/")
    expect(page.locator("#compose")).to_be_visible()


def home(page):
    """The home page, once its live stream (counts, new kvitter) is open."""
    with page.expect_response(lambda r: r.url.endswith("/api/notifications/live")):
        page.goto(URL + "/")


def write(page, text):
    page.fill("#text", text)
    page.click("#compose button[type=submit]")


def card(page, text):
    return page.locator("article.post", has_text=text)


def menu(page, post, item):
    """Chooses item in the ⋯ menu of post."""
    post.get_by_role("button", name="More").click()
    page.locator(".menu button", has_text=item).click()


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

    def post():
        write(a, first)
        expect(card(a, first).first).to_be_visible()
        expect(a.locator("#text")).to_have_value("")
    step("a post shows at the top of the timeline", post)

    def as_text():
        text = card(a, first).first.locator("p.text")
        expect(text).to_contain_text("<b>hi</b>")
        expect(text.locator("b")).to_have_count(0)
        expect(text.locator('a[href="/u/%s"]' % bea)).to_have_text("@" + bea)
        expect(text.locator('a[href="/search?tag=fika%s"]' % SUFFIX)).to_have_count(1)
    step("a post's text stays text; mentions and tags are links", as_text)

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
        b.goto(URL + "/u/" + ann)
        b.click("#follow")
        expect(b.locator("#follow")).to_have_text("Unfollow")
        expect(b.locator("#count-followers")).to_have_text("1")
        # ann's page has not been loaded since before: the count comes over the live stream
        expect(a.locator("#bell .badge")).to_be_visible()
    step("following from a profile; the bell counts it live", follow)

    def new_kvitter():
        home(b)
        write(a, live)
        pill = b.locator(".pill")
        expect(pill).to_have_text("Show 1 new kvitter")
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
        for said in ("replied to you", "liked your kvitter", "reposted your kvitter", "followed you"):
            expect(a.locator("main")).to_contain_text("%s %s" % (bea, said))
    step("a reply, and the notifications of it all", reply)

    def tag():
        a.goto(URL + "/u/" + ann)
        card(a, first).locator('a[href^="/search?tag="]').click()
        a.wait_for_url(URL + "/search?tag=fika" + SUFFIX)
        expect(a.locator("h1")).to_have_text("#fika" + SUFFIX)
        expect(card(a, first)).to_be_visible()
    step("a tag opens its kvitter", tag)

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

    def send():
        home(b)
        a.goto(URL + "/messages/" + bea)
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
        conversation.locator(".text").click(force=True)  # the card, not the name: its link covers the card
        b.wait_for_url(URL + "/messages/" + ann)
        expect(b.locator("#list .message")).to_have_count(2)
        expect(b.locator("#list")).to_contain_text("first " + SUFFIX)
        expect(b.locator("#inbox .badge")).to_be_hidden()
    step("a conversation's card opens the whole thread and reads it", open_thread)

    def report():
        b.goto(URL + "/u/" + ann)
        menu(b, card(b, first), "Report")
        b.locator("dialog button[type=submit]").click()
        expect(b.locator("#error.notice")).to_contain_text("Thanks for reporting")
    step("reporting a kvitter", report)

    def block():
        b.goto(URL + "/u/" + ann)
        b.click("#block")
        b.click("dialog button[value=ok]")
        expect(b.locator("#block")).to_have_text("Unblock")
        expect(b.locator("#follow")).to_be_hidden()
        expect(b.locator("#message")).to_be_hidden()
    step("blocking from a profile", block)

    def wrong_password():
        c = visitor(browser)
        c.goto(URL + "/sign-in")
        c.fill("#name", ann)
        c.fill("#password", "not the password")
        c.click("button[type=submit]")
        c.wait_for_url(URL + "/sign-in?failed=1*")
        expect(c.locator("#error")).to_have_text("Wrong name or password.")
    step("a wrong password says so", wrong_password)

    def language():
        a.goto(URL + "/settings")
        a.select_option("#language", "sv")
        expect(a.locator("h1")).to_have_text("Inställningar")
        a.goto(URL + "/")
        expect(a.locator("#compose button[type=submit]")).to_have_text("Publicera")
    step("choosing Swedish translates the pages", language)

    browser.close()
