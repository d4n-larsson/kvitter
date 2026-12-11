#!/usr/bin/env python3
"""Acceptance checks against the running stack (make up): one line per check, exit 1 on any failure.

Each check counts for the requirement of src/vo.spec named by the req() above it. The end is a table
of every requirement: its state in the vo tests (vo spec status) and its checks here. A requirement
tested in neither is a failure too."""
import base64
import concurrent.futures
import hashlib
import hmac
import http.client
import json
import os
import re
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

URL = "http://localhost:8080"
SPEC = "src/vo.spec"
failed = 0
current = None
results = {}  # requirement -> [passed, failed]
known = {line.split(" ", 1)[0] for line in open(SPEC) if line[:1] not in ("#", " ", "\n")}


def req(requirement):
    """The requirement of src/vo.spec the checks after this prove."""
    global current
    assert requirement in known, "not in %s: %s" % (SPEC, requirement)
    current = requirement
    results.setdefault(requirement, [0, 0])


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


opener = urllib.request.build_opener(NoRedirect)


def call(method, path, body=None, token=None, headers=None, form=None):
    """(status, parsed JSON or text, headers)."""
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
    req = urllib.request.Request(URL + path, data=data, method=method, headers=h)
    try:
        resp = opener.open(req)
    except urllib.error.HTTPError as e:
        resp = e
    raw = resp.read().decode()
    try:
        parsed = json.loads(raw)
    except ValueError:
        parsed = raw
    return resp.status, parsed, resp.headers


def check(name, ok, got):
    global failed
    assert current, "a check before any req()"
    if ok:
        results[current][0] += 1
        print("ok " + name)
    else:
        results[current][1] += 1
        failed += 1
        print("FAIL %s: got %r" % (name, got))


def status_is(name, expected, method, path, **kw):
    status, body, _ = call(method, path, **kw)
    check(name, status == expected, (status, body))
    return body


def token(name, password):
    return call("POST", "/api/token", {"name": name, "password": password})[1]["token"]


def totp(secret, at=None):
    """The 6-digit code of an authenticator app for secret (base32) at the time at (RFC 6238)."""
    key = base64.b32decode(secret.replace(" ", "") + "=" * (-len(secret.replace(" ", "")) % 8))
    digest = hmac.new(key, struct.pack(">Q", int((time.time() if at is None else at) // 30)), "sha1").digest()
    o = digest[19] & 15
    return "%06d" % ((int.from_bytes(digest[o:o + 4], "big") & 0x7FFFFFFF) % 1000000)


def as_postgres(sql):
    """Runs sql in the database as postgres (what make invite and make moderator do); its rows as text."""
    done = subprocess.run(["docker", "compose", "exec", "-T", "db", "psql", "-U", "postgres", "-d", "kvitter",
                           "-v", "ON_ERROR_STOP=1", "-tAq", "-c", sql], check=True, capture_output=True, text=True)
    return done.stdout.strip()


# kvitter is invite-only: the accounts made here come by invites of the operator's, made as make
# invite makes them (no inviter), all at once.
spare = [os.urandom(32).hex() for _ in range(200)]
as_postgres("".join("insert into invites (hash, expires_at) values ('%s', now() + interval '14 days');"
                    % hashlib.sha256(t.encode()).hexdigest() for t in spare))


def invite():
    return spare.pop()


def post(tok, text):
    status, body, _ = call("POST", "/api/posts", {"text": text}, token=tok)
    assert status == 201, (status, body)
    return body["id"]


# 1. and 2. accounts and signing in: vo tests (src/tests/accounts.vo). The accounts the checks below
# use: ada, bob and cyd by invites of the operator's, ola by one of ada's and pip by one of ola's.
for n in ["ada", "bob", "cyd"]:
    call("POST", "/api/users", {"invite": invite(), "name": n, "password": "password-" + n})
ola_link = call("POST", "/api/me/invites", token=token("ada", "password-ada"))[1]["link"]
call("POST", "/api/users", {"name": "ola", "password": "password-ola", "invite": ola_link.split("#")[1]})
ola = token("ola", "password-ola")
pip_link = call("POST", "/api/me/invites", token=ola)[1]["link"]
call("POST", "/api/users", {"name": "pip", "password": "password-pip", "invite": pip_link.split("#")[1]})
ada, bob, cyd = (token(n, "password-" + n) for n in ["ada", "bob", "cyd"])

# 3. to 7. posts, follows, profiles, timelines, pages, likes and replies: vo tests
# (src/tests/posts.vo, src/tests/people.vo). A post of ada's whose page the checks below open:
a2 = post(ada, "a2")

# Mentions, notifications, the live stream and reposts: vo tests (src/tests/notifications.vo,
# src/tests/live.vo, src/tests/posts.vo). Here only what needs the whole stack: many live streams at
# once through nginx, more than the api's workers.
for n in ["dee", "gus"]:
    call("POST", "/api/users", {"invite": invite(), "name": n, "password": "password-" + n})
dee, gus = (token(n, "password-" + n) for n in ["dee", "gus"])


def notes(tok):
    return call("GET", "/api/notifications", token=tok)[1]["notifications"]


def unread(tok):
    return call("GET", "/api/notifications/unread", token=tok)[1]["count"]


def next_event(resp):
    """The next event of a stream as (name, data), skipping comments."""
    name, data = "message", []
    while True:
        line = resp.readline().decode().rstrip("\n")
        if line == "" and data:
            return name, "\n".join(data)
        if line.startswith("event: "):
            name = line[7:]
        elif line.startswith("data: "):
            data.append(line[6:])


def next_named(resp, wanted):
    """The data of the stream's next event named wanted, skipping the others; None when none comes in time."""
    try:
        while True:
            name, data = next_event(resp)
            if name == wanted:
                return data
    except TimeoutError:
        return None


def next_unread_not(resp, before):
    """The stream's next unread counts other than before (the same counts may come again: the
    relay sends them when it learns of a stream); None when none comes in time."""
    while True:
        data = next_named(resp, "unread")
        if data != before:
            return data


req("notifications/live")
many = []
for _ in range(40):
    c = http.client.HTTPConnection(urllib.parse.urlsplit(URL).netloc, timeout=10)
    c.request("GET", "/api/notifications/live", headers={"Authorization": "Bearer " + dee})
    many.append((c, c.getresponse()))
statuses = [r.status for _, r in many]
check("40 streams are open at once, more than the api's workers, and it answers others meanwhile",
      statuses == [200] * 40 and call("GET", "/api/notifications/unread", token=dee)[0] == 200, statuses)
if statuses == [200] * 40:
    post(gus, "@dee all of them")
    now = json.dumps({"notifications": unread(dee), "messages": 0}, separators=(",", ":"))
    told = []
    for _, r in many:  # each stream's unread counts until the mention's, or None
        data = next_named(r, "unread")
        while data is not None and data != now:
            data = next_named(r, "unread")
        told.append(data)
    check("and each of them is told", None not in told, told.count(None))
for c, _ in many:
    c.close()

# Hashtags, search and pictures: vo tests (src/tests/search.vo, src/tests/images.vo). The helpers
# the checks below use, and a post of max's with a picture, whose page they open.
def listed(path):
    return [p["id"] for p in call("GET", path)[1]["posts"]]


def found(q):
    return listed("/api/search?q=" + urllib.parse.quote(q))


def png(width, height, note=b""):
    """A PNG of one colour, with a tEXt chunk of note when it is given."""
    def chunk(kind, data):
        return len(data).to_bytes(4, "big") + kind + data + zlib.crc32(kind + data).to_bytes(4, "big")
    raw = b"".join(b"\0" + b"\x10\x20\x30" * width for _ in range(height))
    ihdr = width.to_bytes(4, "big") + height.to_bytes(4, "big") + bytes([8, 2, 0, 0, 0])
    text = chunk(b"tEXt", b"Comment\0" + note) if note else b""
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + text + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def upload(tok, data):
    """(status, parsed JSON or text) of POST /api/images with these bytes."""
    r = urllib.request.Request(URL + "/api/images", data=data, method="POST",
                               headers={"Authorization": "Bearer " + tok} if tok else {})
    try:
        resp = opener.open(r)
    except urllib.error.HTTPError as e:
        resp = e
    raw = resp.read().decode(errors="replace")
    try:
        return resp.status, json.loads(raw)
    except ValueError:
        return resp.status, raw


call("POST", "/api/users", {"invite": invite(), "name": "max", "password": "password-max"})
mx = token("max", "password-max")
png_id = upload(mx, png(2000, 10))[1]["id"]
with_png = call("POST", "/api/posts", {"text": "wide", "image": png_id}, token=mx)[1]["id"]

# A post's and a profile's page and the sitemap: vo tests (src/tests/pages.vo), with pages that are
# only their title. Here the real pages (post.html, profile.html in the image) and what nginx adds.
req("heads")
status, page, headers = call("GET", "/p/%d" % with_png)
check("a post's page: 200, HTML", status == 200 and headers.get("Content-Type", "").startswith("text/html"), (status, headers.get("Content-Type")))
check("it is post.html, with its head filled in",
      'id="thread"' in page and "<title>max: wide – kvitter</title>" in page
      and '<link rel="canonical" href="%s/p/%d">' % (URL, with_png) in page, page[:1200])
check("it may be indexed, and its script still runs", "noindex" not in page and '<script src="/app.js"></script>' in page, page[:600])
check("it has the pages' Content-Security-Policy", "frame-ancestors 'none'" in headers.get("Content-Security-Policy", ""), dict(headers))
status, page, _ = call("GET", "/p/999999")
check("no such post: 404, the page with noindex", status == 404 and 'name="robots" content="noindex"' in page and 'id="thread"' in page, (status, page[:400]))
status, page, _ = call("GET", "/u/max")
check("a profile's page is profile.html with its head", status == 200 and "<title>max – kvitter</title>" in page, (status, page[:1200]))
status, page, _ = call("GET", "/u/max/followers")
check("a list of followers is still its own page, not indexed", status == 200 and "noindex" in page and "og:" not in page, (status, page[:400]))
_, _, headers = call("GET", "/api/posts/%d" % with_png)
check("the api's answers are not indexed", headers.get("X-Robots-Tag") == "noindex", dict(headers))
req("sitemap")
status, xml, headers = call("GET", "/sitemap.xml")
check("the sitemap is the api's: 200, XML, with max's profile",
      status == 200 and headers.get("Content-Type", "").startswith("application/xml") and "<loc>%s/u/max</loc>" % URL in xml, (status, xml[:600]))
status, robots, _ = call("GET", "/robots.txt")
check("robots.txt is the api's, naming the sitemap", status == 200 and "Sitemap: %s/sitemap.xml" % URL in robots, (status, robots))

# Direct messages, their live events and typing: vo tests (src/tests/messages.vo).

# Muting and blocking: vo tests (src/tests/mutes.vo). tor and uma, whom the export below blocks and mutes:
for n in ["tor", "uma"]:
    call("POST", "/api/users", {"invite": invite(), "name": n, "password": "password-" + n})

# Suggestions, the live timeline, profiles, threads and quotes: vo tests (src/tests/people.vo,
# src/tests/live.vo, src/tests/profiles.vo, src/tests/threads.vo).
def reply(tok, text, to):
    status, body, _ = call("POST", "/api/posts", {"text": text, "reply_to": to}, token=tok)
    assert status == 201, (status, body)
    return body["id"]


# Stacks: vo tests (src/tests/stacks.vo).

# 8. pages and headers
req("web/served")
for path in ["/", "/u/ada", "/u/ada/followers", "/u/ada/following", "/sign-in", "/sign-up", "/p/%d" % a2, "/notifications", "/messages", "/messages/per", "/blocked", "/bookmarks", "/settings", "/moderation", "/search?q=fika", "/about", "/privacy", "/terms"]:
    status, body, headers = call("GET", path)
    check("GET %s is HTML" % path, status == 200 and "text/html" in headers.get("Content-Type", ""), status)
for path in ["/settings", "/app.js", "/languages.js", "/style.css"]:
    status, _, headers = call("GET", path)
    check("a browser asks for %s again every time" % path, headers.get("Cache-Control") == "no-cache", dict(headers))
req("web/text")
scripts = {f: open("web/" + f).read() for f in os.listdir("web") if f.endswith(".js")}
check("no page script uses innerHTML", not [f for f, text in scripts.items() if "innerHTML" in text], sorted(scripts))
req("web/languages")
missing = languages.problems()
check("every text of the pages has its translations", not missing, missing)
req("security/headers")
status, _, headers = call("GET", "/api/posts")
check("a response has X-Content-Type-Options", headers.get("X-Content-Type-Options") == "nosniff", dict(headers))
check("a response has X-Request-Id", headers.get("X-Request-Id"), dict(headers))
status, _, headers = call("GET", "/u/ada")
check("pages may not be framed", headers.get("X-Frame-Options") == "DENY", dict(headers))
check("pages forbid inline script", "default-src 'self'" in headers.get("Content-Security-Policy", ""), dict(headers))
check("nginx does not name its version", headers.get("Server") == "nginx", headers.get("Server"))
req("security/hosts")
conn = http.client.HTTPConnection("localhost", 8080, timeout=5)
try:
    conn.request("GET", "/api/posts", headers={"Host": "evil.example"})
    got = conn.getresponse().status
except (http.client.RemoteDisconnected, ConnectionError) as e:
    got = type(e).__name__
check("another Host gets no answer", got in ("RemoteDisconnected", "ConnectionResetError"), got)

# Browsers: the form sign-in through nginx gives a session cookie that signs in.
req("accounts/browsers")
origin = {"Origin": URL}
status, _, headers = call("POST", "/sign-in", form={"name": "bob", "password": "nope", "next": "/"}, headers=origin)
check("a failed browser sign-in goes to ?failed=1", status == 303 and "failed=1" in headers.get("Location", ""), status)
status, _, headers = call("POST", "/sign-in", form={"name": "bob", "password": "password-bob", "next": "/"}, headers=origin)
cookie = headers.get("Set-Cookie", "").split(";")[0]
check("a browser signs in with the form", status == 303 and cookie, (status, cookie))
me = call("GET", "/api/me", headers={"Cookie": cookie})
check("the session cookie signs in", me[:2] == (200, {"name": "bob", "moderator": False, "second_factor": False, "two_factor": False}), me[:2])
status_is("a cross-site write with the cookie is 403", 403, "POST", "/api/posts", body={"text": "x"},
          headers={"Cookie": cookie, "Origin": "http://evil.example"})
status, _, _ = call("POST", "/sign-out", headers=dict(origin, Cookie=cookie))
check("signing out", status == 303, status)
status_is("the cookie no longer signs in", 401, "GET", "/api/me", headers={"Cookie": cookie})

# Browser sessions, for the checks below.
def browser_session(name, password):
    status, _, headers = call("POST", "/sign-in", form={"name": name, "password": password, "next": "/"}, headers=origin)
    assert status == 303, status
    return headers.get("Set-Cookie", "").split(";")[0]


def me_status(**kw):
    return call("GET", "/api/me", **kw)[0]


# Sessions, a new password, signing out everywhere else, the export and deleting an account: vo
# tests (src/tests/settings.vo).

# Moderation: vo tests (src/tests/moderation.vo, src/tests/suspension.vo). Here make moderator and
# make invite, which the operator runs, and the people the checks below use: mia, a moderator with
# two-factor login on, rob, sue and tim, who has written his 30 posts for these 10 minutes.
def make(*args):
    done = subprocess.run(["make", "-s"] + list(args), capture_output=True, text=True)
    return done.returncode, (done.stdout + done.stderr).strip()


for n in ["mia", "rob", "sue", "tim"]:
    call("POST", "/api/users", {"invite": invite(), "name": n, "password": "password-" + n})
mia, rob, sue, tim = (token(n, "password-" + n) for n in ["mia", "rob", "sue", "tim"])
req("moderation/review")
got = make("moderator", "NAME=mia")
check("make moderator makes an account a moderator", got == (0, "mia: moderator"), got)
check("and says so of an unknown name", make("moderator", "NAME=nobody")[0] != 0, make("moderator", "NAME=nobody"))
mia_secret = call("POST", "/api/me/two-factor", {"password": "password-mia"}, token=mia)[1]["secret"]
call("PUT", "/api/me/two-factor", {"code": totp(mia_secret)}, token=mia)
req("moderation/invites")
code, link = make("invite")
check("make invite prints a link of the operator's", code == 0 and re.fullmatch(r"http://localhost:8080/sign-up#[0-9a-f]{64}", link), (code, link))
status_is("which lets one in", 201, "POST", "/api/users", body={"name": "opi", "password": "password-opi", "invite": link.split("#")[-1]})
for i in range(30):
    post(tim, "post %d" % i)

# The daily question: vo tests (src/tests/questions.vo).

# Bookmarks, profile pictures, pinned posts and trending hashtags: vo tests (src/tests/posts.vo,
# src/tests/images.vo, src/tests/profiles.vo, src/tests/search.vo). Link previews need the internet.

req("previews")
# (needs the internet: the api reads https://example.com/)
v1 = post(sue, "the example page https://example.com/.")
check("the post is answered before its page is read", call("GET", "/api/posts/%d" % v1)[0] == 200, "")
for _ in range(50):  # read in the background, within 3 seconds
    got = call("GET", "/api/posts/%d" % v1)[1]["preview"]
    if got is not None:
        break
    time.sleep(0.1)
check("a post's first https link gets a preview of the page", got is not None and got["url"] == "https://example.com/"
      and got["title"] == "Example Domain" and got["site"] == "example.com", got)
for text in ["plain http://example.com/", "inside https://localhost/admin", "inside https://db/x", "an address https://169.254.169.254/latest"]:
    got = call("GET", "/api/posts/%d" % post(mia, text), token=mia)[1]["preview"]
    check("none for " + text.split()[-1], got is None, got)

# Email addresses, account recovery, its notices, asking for an invite and the moderators' log: vo
# tests (src/tests/recovery.vo, src/tests/asking.vo). Here what needs the stack: nginx's allowance
# of invite requests, and a letter that waits through Mailpit's absence and the api's restart.
# Letters go to Mailpit, whose API (on 8025) shows them.
MAILPIT = "http://localhost:8025/api/v1"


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


req("accounts/asking")
for i in range(6):
    status_is("nginx lets 6 invite requests through at once from one client", 204, "POST", "/api/invite-requests", body={"email": "ask%d@example.com" % i})
status_is("a seventh is 429", 429, "POST", "/api/invite-requests", body={"email": "wim@example.com"})

status_is("vex signs up", 201, "POST", "/api/users", body={"invite": invite(), "name": "vex", "password": "password-vex"})
vex = token("vex", "password-vex")
req("mail")
before = letters_to("vex@example.com")
subprocess.run(["docker", "compose", "stop", "mailpit"], check=True, capture_output=True)
status_is("a request does not wait for a mail server that is away", 204, "PUT", "/api/me/email",
          body={"email": "vex@example.com", "password": "password-vex"}, token=vex)
req("jobs")
check("its letter waits in the database", as_postgres("select count(*) from jobs where kind = 'mail'") == "1",
      as_postgres("select kind, tries from jobs"))
subprocess.run(["docker", "compose", "restart", "api"], check=True, capture_output=True)
for _ in range(60):
    try:
        if urllib.request.urlopen(URL + "/health/ready").status == 200:
            break
    except (urllib.error.URLError, ConnectionError):
        pass
    time.sleep(1)
check("and still waits after the api restarts", as_postgres("select count(*) from jobs where kind = 'mail'") == "1",
      as_postgres("select kind, tries from jobs"))
subprocess.run(["docker", "compose", "start", "mailpit"], check=True, capture_output=True)
new = []
for _ in range(60):
    try:
        new = [l for l in letters_to("vex@example.com") if l not in before]
    except OSError:  # Mailpit is not listening yet
        pass
    if new:
        break
    time.sleep(0.5)
req("mail")
check("its letter goes once the server is back, tried again", [s for s, _ in new] == ["Confirm your email address for kvitter"], new)
req("jobs")
check("and the job is gone once it is done", as_postgres("select count(*) from jobs") == "0", as_postgres("select kind, tries from jobs"))

# Editing a kvitter: by its author, within an hour, 5 times; its earlier texts stay to be seen.
def edit(tok, post_id, text):
    return call("PUT", "/api/posts/%d" % post_id, {"text": text}, token=tok)


def texts_of(post_id):
    return [v["text"] for v in call("GET", "/api/posts/%d/edits" % post_id)[1]["versions"]]


req("posts/edit")
e1 = post(mia, "smörgåstårta at three #fika")
check("a post never edited says so", call("GET", "/api/posts/%d" % e1)[1]["edited_ms"] is None, call("GET", "/api/posts/%d" % e1)[1])
status_is("editing needs a user", 401, "PUT", "/api/posts/%d" % e1, body={"text": "x"})
status_is("only its author edits a post", 403, "PUT", "/api/posts/%d" % e1, body={"text": "x"}, token=sue)
status_is("editing no post is 404", 404, "PUT", "/api/posts/999999", body={"text": "x"}, token=mia)
status_is("a new text is 1 to 280 characters too", 422, "PUT", "/api/posts/%d" % e1, body={"text": "   "}, token=mia)
status, got, _ = edit(mia, e1, "prinsesstårta at four #kaffe, @sue?")
check("mia edits her post: 200 with the post and when it was edited",
      status == 200 and got["text"] == "prinsesstårta at four #kaffe, @sue?" and isinstance(got["edited_ms"], int) and got["edited_ms"] >= got["created_ms"], (status, got))
check("its hashtags follow the text", e1 in [p["id"] for p in call("GET", "/api/tags/kaffe")[1]["posts"]]
      and e1 not in [p["id"] for p in call("GET", "/api/tags/fika?limit=100")[1]["posts"]], "")
check("and search", found("prinsesstårta") == [e1] and e1 not in found("smörgåstårta"), found("prinsesstårta"))
check("a user it newly mentions is told", [n["kind"] for n in notes(sue) if n["post_id"] == e1] == ["mention"], notes(sue)[:3])
check("anyone sees the texts it has had, the one it has now first",
      texts_of(e1) == ["prinsesstårta at four #kaffe, @sue?", "smörgåstårta at three #fika"], texts_of(e1))
status, again, _ = edit(mia, e1, "prinsesstårta at four #kaffe, @sue?")
check("the same text again changes nothing", status == 200 and again["edited_ms"] == got["edited_ms"] and len(texts_of(e1)) == 2, (status, texts_of(e1)))
edit(mia, e1, "prinsesstårta at four #kaffe, @sue? and @sue again")
check("nobody is told twice", len([n for n in notes(sue) if n["post_id"] == e1]) == 1, notes(sue)[:3])
statuses = [edit(mia, e1, "version %d" % i)[0] for i in range(4)]
check("a post is edited at most 5 times, then 403", statuses == [200, 200, 200, 403], statuses)
check("each text kept", len(texts_of(e1)) == 6, texts_of(e1))
e2 = post(mia, "an old one")
subprocess.run(["docker", "compose", "exec", "-T", "db", "psql", "-U", "postgres", "-d", "kvitter", "-c",
                "update posts set created_at = now() - interval '61 minutes' where id = %d" % e2], check=True, capture_output=True)
status_is("an hour after posting it is 403", 403, "PUT", "/api/posts/%d" % e2, body={"text": "too late"}, token=mia)
# (needs the internet, as previews: the api reads https://example.com/)
e3 = post(mia, "no link yet")
status, got, _ = edit(mia, e3, "now with https://example.com/")
check("the link and its preview follow the text", status == 200 and got["preview"] is not None and got["preview"]["url"] == "https://example.com/", got)
status, got, _ = edit(mia, e3, "and no link again")
check("and go with it", status == 200 and got["preview"] is None, got)
status_is("the texts of no post are 404", 404, "GET", "/api/posts/999999/edits")

# Hardening: secrets readable only by their owner; the api's database role is no superuser; a flood of
# requests to a password route is refused.
req("security/secrets")
check(".env is readable only by its owner", os.stat(".env").st_mode & 0o077 == 0, oct(os.stat(".env").st_mode))
req("security/database")
role = subprocess.run(["docker", "compose", "exec", "-T", "db", "psql", "-U", "postgres", "-d", "kvitter", "-tAc",
                       "select rolsuper from pg_roles where rolname = 'kvitter'"], capture_output=True, text=True)
check("the api's database role is no superuser", role.stdout.strip() == "f", (role.stdout, role.stderr))
req("security/limits")
with concurrent.futures.ThreadPoolExecutor(60) as pool:
    flood = list(pool.map(lambda _: call("POST", "/api/users", {"name": "X", "password": "x"},
                                         headers={"X-Forwarded-For": "203.0.113.8"})[0], range(60)))
check("a flood of sign-ups from one client is refused with 429", 429 in flood, sorted(set(flood)))
time.sleep(5)
# a visitor from outside, as production's https names them; the tests' own address is not counted
outside = {"X-Forwarded-For": "203.0.113.7"}
reads = [call("GET", "/api/posts", headers=outside)[0] for _ in range(120)]
check("a flood of reads from one client is refused with 429", reads[:50] == [200] * 50 and 429 in reads, sorted(set(reads)))
# 20 kvitter being written at once, their texts still on the way (nginx counts a request once its
# headers are in): the next request from that client is 429
held = []
for _ in range(20):
    s = socket.create_connection(("localhost", 8080))
    s.sendall(b"POST /api/posts HTTP/1.1\r\nHost: localhost\r\nX-Forwarded-For: 203.0.113.8\r\n"
              b"Content-Type: application/json\r\nContent-Length: 100\r\n\r\n{")
    held.append(s)
time.sleep(0.5)
busy = call("GET", "/api/posts", headers={"X-Forwarded-For": "203.0.113.8"})[0]
for s in held:
    s.close()
time.sleep(0.5)
free = call("GET", "/api/posts", headers={"X-Forwarded-For": "203.0.113.8"})[0]
check("so is one past 20 at once, until those end", (busy, free) == (429, 200), (busy, free))
# 25 sign-ins at once from 25 addresses (each within its own limit) go through 5 a second together
started = time.time()
with concurrent.futures.ThreadPoolExecutor(25) as pool:
    signed = list(pool.map(lambda i: call("POST", "/api/token", {"name": "ada", "password": "password-ada"},
                                          headers={"X-Forwarded-For": "198.51.100.%d" % (i + 1)})[0], range(25)))
took = time.time() - started
check("sign-ins from everyone together wait their turn, 5 a second", signed == [200] * 25 and took >= 3.5, (sorted(set(signed)), round(took, 1)))
others = call("GET", "/api/posts", headers={"X-Forwarded-For": "203.0.113.9"})[0]
check("while another client is answered", others == 200, others)
time.sleep(3)

req("operations/health")
for path in ["/health/live", "/health/ready"]:
    status_is("GET %s is 200" % path, 200, "GET", path)
req("operations/logs")
request_id = call("GET", "/api/posts")[2].get("X-Request-Id")
logs = subprocess.run(["docker", "compose", "logs", "--no-log-prefix", "api"], capture_output=True, text=True).stdout
check("a request is a log line with its X-Request-Id",
      any('"request_id":"%s"' % request_id in line and '"message":"request"' in line for line in logs.splitlines()), request_id)

# kvitter's own account, made last and deleted again, so that no other account here or in the
# browser tests begins with its welcome.
req("messages/welcome")
status_is("the account kvitter signs up, welcoming none", 201, "POST", "/api/users",
          body={"invite": invite(), "name": "kvitter", "password": "password-kvitter"})
team = token("kvitter", "password-kvitter")
status_is("sign up wil, in Swedish", 201, "POST", "/api/users",
          body={"invite": invite(), "name": "wil", "password": "password-wil", "language": "sv"})
wil = token("wil", "password-wil")
got = call("GET", "/api/conversations/kvitter", token=wil)[1]
check("kvitter welcomes wil in Swedish", [(m["sender"], m["text"][:29]) for m in got["messages"]]
      == [("kvitter", "Välkommen till kvitter, wil! ")], got)
status_is("and wil may answer", 201, "POST", "/api/conversations/kvitter", body={"text": "tack!"}, token=wil)
req("messages/send")
status_is("anyone may message kvitter, unfollowed and unwelcomed", 201, "POST", "/api/conversations/kvitter",
          body={"text": "an idea"}, token=ada)
status_is("kvitter goes again", 204, "DELETE", "/api/me/account", body={"password": "password-kvitter"}, token=team)

# The api's database password: migrate sets it on every make up, and the statement statistics
# keep no statement that holds it.
req("operations/secrets")
secret = dict(line.strip().split("=", 1) for line in open(".env") if "=" in line)["KVITTER_DB_PASSWORD"]
check("the statement statistics hold no statement with the api's password",
      as_postgres("select count(*) from pg_stat_statements where query like '%%%s%%'" % secret) == "0", "")

# 9. a restart keeps the data
req("operations/restart")
subprocess.run(["docker", "compose", "restart", "api"], check=True, capture_output=True)
for _ in range(60):
    try:
        if urllib.request.urlopen(URL + "/health/ready").status == 200:
            break
    except (urllib.error.URLError, ConnectionError):
        pass
    time.sleep(1)
p = call("GET", "/api/posts/%d" % a2)[1]
check("after a restart the posts are still there", isinstance(p, dict) and p.get("text") == "a2", p)
check("after a restart the token still signs in", call("GET", "/api/me", token=ada)[0] == 200, "")

# 10. the api connects again after the database restarts, and no request after it fails: 100 in a
# row, more than the api's 16 workers
req("operations/reconnect")
subprocess.run(["docker", "compose", "restart", "db"], check=True, capture_output=True)
for _ in range(60):
    if subprocess.run(["docker", "compose", "exec", "-T", "db", "pg_isready", "-h", "127.0.0.1", "-d", "kvitter"],
                      capture_output=True).returncode == 0:
        break
    time.sleep(1)
statuses = [call("GET", "/api/posts/%d" % a2)[0] for _ in range(100)]
check("after the database restarts every request is answered as before",
      statuses == [200] * 100, {s: statuses.count(s) for s in set(statuses)})

# Every requirement: its state in the vo tests, its checks here.
out = subprocess.run([os.environ.get("VO", "vo"), "spec", "status", "--json", "--timeout", "60", "src/main.vo"], capture_output=True, text=True)
requirements = [r for r in map(json.loads, out.stdout.splitlines()) if r["kind"] == "requirement"]
check_spec = requirements != []
parents = {r.get("parent") for r in requirements}
print("\n%-22s %-9s %s" % ("requirement", "vo test", "acceptance"))
for r in requirements:
    passed, fails = results.get(r["id"], [0, 0])
    here = "FAIL %d of %d" % (fails, passed + fails) if fails else ("ok %d" % passed if passed else "-")
    print("%-22s %-9s %s" % (r["id"], r["state"], here))
    if r["id"] not in parents and r["state"] != "proven" and passed == 0:
        failed += 1
        print("FAIL %s: tested nowhere" % r["id"])
if not check_spec:
    failed += 1
    print("FAIL vo spec status: got %r" % out.stderr[-500:])

sys.exit(1 if failed else 0)
