#!/usr/bin/env python3
"""The pages in a real browser (Chromium, headless) against the running stack (make up): signing up,
posting, following, messages and the language. Each step prints `ok NAME`; the first that fails prints
`FAIL NAME: ...` and exits 1, as does any script error on a page. The users it makes have fresh names,
so it needs no make reset."""
import secrets
import sys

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


with sync_playwright() as p:
    browser = p.chromium.launch()
    ann, bea = "ann_" + SUFFIX, "bea_" + SUFFIX
    a, b = visitor(browser), visitor(browser)

    step("signing up signs in", lambda: sign_up(a, ann))

    def post():
        a.fill("#text", "hello from a browser " + SUFFIX)
        a.click("#compose button[type=submit]")
        expect(a.locator("#posts")).to_contain_text("hello from a browser " + SUFFIX)
        expect(a.locator("#text")).to_have_value("")
    step("a post shows at the top of the timeline", post)

    def follow():
        sign_up(b, bea)
        b.goto(URL + "/u/" + ann)
        b.click("#follow")
        expect(b.locator("#follow")).to_have_text("Unfollow")
        expect(b.locator("#count-followers")).to_have_text("1")
    step("following from a profile", follow)

    def send():
        a.goto(URL + "/messages/" + bea)
        for text in ("first " + SUFFIX, "second " + SUFFIX):
            a.fill("#text", text)
            a.click("#compose button[type=submit]")
            expect(a.locator("#list")).to_contain_text(text)
    step("messages to a follower", send)

    def open_thread():
        b.goto(URL + "/messages")
        card = b.locator(".conversation", has_text=ann)
        expect(card).to_contain_text("second " + SUFFIX)
        card.locator(".text").click(force=True)  # the card, not the name: its link covers the card
        b.wait_for_url(URL + "/messages/" + ann)
        expect(b.locator("#list .message")).to_have_count(2)
        expect(b.locator("#list")).to_contain_text("first " + SUFFIX)
    step("a conversation's card opens the whole thread", open_thread)

    def language():
        a.goto(URL + "/settings")
        a.select_option("#language", "sv")
        expect(a.locator("h1")).to_have_text("Inställningar")
        a.goto(URL + "/")
        expect(a.locator("#compose button[type=submit]")).to_have_text("Publicera")
    step("choosing Swedish translates the pages", language)

    browser.close()
