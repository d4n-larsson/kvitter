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


# 1. accounts (the spec names bo and cy, but a name is 3 to 15 characters and "ab" is refused:
# bob and cyd stand in for them)
req("accounts/names")
for n in ["ada", "bob", "cyd"]:
    status_is("sign up " + n, 201, "POST", "/api/users", body={"invite": invite(), "name": n, "password": "password-" + n})
status_is("a taken name is 409", 409, "POST", "/api/users", body={"invite": invite(), "name": "ada", "password": "12345678"})
status_is("Ada is refused", 422, "POST", "/api/users", body={"invite": invite(), "name": "Ada", "password": "12345678"})
status_is("ab is refused", 422, "POST", "/api/users", body={"invite": invite(), "name": "ab", "password": "12345678"})
req("accounts/passwords")
status_is("a 7-character password is refused", 422, "POST", "/api/users", body={"invite": invite(), "name": "dee", "password": "1234567"})

# Invites: ada (let in by the operator) lets in ola, who lets in pip.
req("accounts/invites")
status_is("signing up without an invite is 403", 403, "POST", "/api/users", body={"name": "nan", "password": "password-nan"})
got = call("POST", "/api/users", {"name": "nan", "password": "password-nan", "invite": "0" * 64})
check("and with a made-up one, saying why", got[0] == 403 and got[1].get("code") == "invite_needed", got[:2])
kept = invite()
status_is("a sign-up refused for its name", 409, "POST", "/api/users", body={"name": "ada", "password": "password-ada", "invite": kept})
status_is("leaves its invite open", 201, "POST", "/api/users", body={"name": "nan", "password": "password-nan", "invite": kept})
status_is("which then is used", 403, "POST", "/api/users", body={"name": "nat", "password": "password-nat", "invite": kept})
ada_ = token("ada", "password-ada")
made = [call("POST", "/api/me/invites", token=ada_) for _ in range(5)]
check("ada makes 5 invites, each a link to the sign-up page with its token",
      all(m[0] == 201 and re.fullmatch(r"http://localhost:8080/sign-up#[0-9a-f]{64}", m[1]["link"]) for m in made), [m[:2] for m in made])
got = call("POST", "/api/me/invites", token=ada_)
check("a sixth is 409", got[0] == 409 and got[1].get("code") == "invites_used", got[:2])
mine = call("GET", "/api/me/invites", token=ada_)[1]
check("ada's invites: 5 open, newest first, none left",
      mine["left"] == 0 and [i["id"] for i in mine["invites"]] == sorted((m[1]["id"] for m in made), reverse=True)
      and not any(i["used"] for i in mine["invites"]), mine)
status_is("bob cannot withdraw ada's invite", 404, "DELETE", "/api/me/invites/%d" % made[0][1]["id"], token=token("bob", "password-bob"))
status_is("ada withdraws one", 204, "DELETE", "/api/me/invites/%d" % made[0][1]["id"], token=ada_)
status_is("its link stops working", 403, "POST", "/api/users",
          body={"name": "nat", "password": "password-nat", "invite": made[0][1]["link"].split("#")[1]})
check("and the invite comes back", call("GET", "/api/me/invites", token=ada_)[1]["left"] == 1, call("GET", "/api/me/invites", token=ada_)[1])
status_is("withdrawing it again is 404", 404, "DELETE", "/api/me/invites/%d" % made[0][1]["id"], token=ada_)
status_is("ola signs up with ada's invite", 201, "POST", "/api/users",
          body={"name": "ola", "password": "password-ola", "invite": made[1][1]["link"].split("#")[1]})
got = [i for i in call("GET", "/api/me/invites", token=ada_)[1]["invites"] if i["id"] == made[1][1]["id"]]
check("ada sees who used it", got and got[0]["used"] and got[0]["used_by"] == "ola", got)
as_postgres("update invites set expires_at = now() - interval '1 second' where id = %d" % made[2][1]["id"])
status_is("an invite 14 days old is 403", 403, "POST", "/api/users",
          body={"name": "nat", "password": "password-nat", "invite": made[2][1]["link"].split("#")[1]})
check("and comes back too", call("GET", "/api/me/invites", token=ada_)[1]["left"] == 2, call("GET", "/api/me/invites", token=ada_)[1])
ola = token("ola", "password-ola")
pip_link = call("POST", "/api/me/invites", token=ola)[1]["link"]
status_is("pip signs up with ola's", 201, "POST", "/api/users", body={"name": "pip", "password": "password-pip", "invite": pip_link.split("#")[1]})
check("only each invite's hash is kept", as_postgres("select count(*) from invites where hash = '%s'" % pip_link.split("#")[1]) == "0"
      and as_postgres("select count(*) from invites where hash = '%s'" % hashlib.sha256(pip_link.split("#")[1].encode()).hexdigest()) == "1", "")
status_is("invites need a user", 401, "GET", "/api/me/invites")

# 2. signing in
req("accounts/tokens")
wrong = call("POST", "/api/token", {"name": "ada", "password": "password-bob"})
unknown = call("POST", "/api/token", {"name": "nobody", "password": "password-bob"})
check("a wrong password is 401", wrong[0] == 401, wrong[:2])
check("an unknown name is 401, the same answer", unknown[0] == 401 and unknown[1] == wrong[1], unknown[:2])
req("accounts/guessing")
status_is("jak signs up", 201, "POST", "/api/users", body={"invite": invite(), "name": "jak", "password": "password-jak"})
jak = token("jak", "password-jak")
jak_cookie = call("POST", "/sign-in", form={"name": "jak", "password": "password-jak", "next": "/"},
                  headers={"Origin": URL})[2].get("Set-Cookie", "").split(";")[0]
guessed = [call("POST", "/api/token", {"name": "jak", "password": "guess-%d" % i})[0] for i in range(10)]
check("ten wrong passwords for jak are 401", guessed == [401] * 10, guessed)
held = call("POST", "/api/token", {"name": "jak", "password": "password-jak"})
check("then the right one is refused too, with the same answer", held[0] == 401 and held[1] == wrong[1], held[:2])
held = call("POST", "/sign-in", form={"name": "jak", "password": "password-jak", "next": "/"}, headers={"Origin": URL})
check("in the sign-in form as well", "failed=1" in held[2].get("Location", ""), (held[0], held[2].get("Location")))
status_is("a token given before goes on working", 200, "GET", "/api/me", token=jak)
status_is("and a browser's session given before", 200, "GET", "/api/me", headers={"Cookie": jak_cookie})
check("only jak is held: ada signs in", call("POST", "/api/token", {"name": "ada", "password": "password-ada"})[0] == 200, "")
as_postgres("update sign_in_failures set at = at - interval '15 minutes' where name = 'jak'")
status_is("once they are 15 minutes old, jak signs in", 200, "POST", "/api/token", body={"name": "jak", "password": "password-jak"})
call("POST", "/api/token", {"name": "jak", "password": "one-more-guess"})
got = as_postgres("select count(*) from sign_in_failures where name = 'jak'")
check("and the old ones are gone at the next wrong password", got == "1", got)
call("POST", "/api/token", {"name": "nobody", "password": "a-guess"})
got = as_postgres("select count(*) from sign_in_failures where name = 'nobody'")
check("an unknown name is not kept", got == "0", got)
req("accounts/me")
status_is("/api/me without a token is 401", 401, "GET", "/api/me")
ada, bob, cyd = (token(n, "password-" + n) for n in ["ada", "bob", "cyd"])
me = status_is("/api/me with a token", 200, "GET", "/api/me", token=ada)
check("/api/me names ada, who does not moderate", me == {"name": "ada", "moderator": False, "second_factor": False, "two_factor": False}, me)

# 3. texts
req("posts/text")
status_is("280 å are accepted", 201, "POST", "/api/posts", body={"text": "å" * 280}, token=ada)
status_is("281 å are refused", 422, "POST", "/api/posts", body={"text": "å" * 281}, token=ada)
status_is("only spaces are refused", 422, "POST", "/api/posts", body={"text": "   "}, token=ada)
status, body, headers = call("POST", "/api/posts", {"text": "  hej <script>alert(1)</script> \n"}, token=ada)
check("a posted text comes back trimmed", status == 201 and body["text"] == "hej <script>alert(1)</script>", body)
req("posts/write")
check("Location names the post", headers.get("Location") == "/api/posts/%d" % body["id"], headers.get("Location"))
mine = body["id"]
req("posts/shape")
check("a post has exactly its fields", set(body) == {"id", "author", "author_display", "bookmarked_by_me", "preview", "text", "created_ms", "reply_to", "reply_to_author", "likes",
                                                    "replies", "reposts", "liked_by_me", "reposted_by_me", "reposted_by", "image", "image_description", "quote", "edited_ms", "question", "stack"}, sorted(body))

# 4. deleting
req("posts/delete")
status_is("bob deleting ada's post is 403", 403, "DELETE", "/api/posts/%d" % mine, token=bob)
status_is("the post is still there", 200, "GET", "/api/posts/%d" % mine)
status_is("ada deleting it is 204", 204, "DELETE", "/api/posts/%d" % mine, token=ada)
req("posts/read")
status_is("then it is 404", 404, "GET", "/api/posts/%d" % mine)

# 5. follows and the timeline
a1, b1, c1, a2 = post(ada, "a1"), post(bob, "b1"), post(cyd, "c1"), post(ada, "a2")
req("follows")
status_is("ada follows bob", 204, "PUT", "/api/users/bob/follow", token=ada)
status_is("ada follows bob again", 204, "PUT", "/api/users/bob/follow", token=ada)
req("profiles/show")
profile = call("GET", "/api/users/bob", token=ada)[1]
check("bob has 1 follower, followed by ada", profile["followers"] == 1 and profile["followed_by_me"], profile)
profile = call("GET", "/api/users/bob")[1]
check("followed_by_me is false for nobody", profile["followed_by_me"] is False, profile)
check("a profile has exactly its fields", set(profile) == {"name", "display_name", "bio", "joined_ms", "posts", "followers", "following", "followed_by_me",
                                                         "blocked_by_me", "muted_by_me", "suspended", "avatar", "pinned"}, sorted(profile))
req("follows")
status_is("following yourself is 422", 422, "PUT", "/api/users/ada/follow", token=ada)
status_is("following an unknown name is 404", 404, "PUT", "/api/users/nobody/follow", token=ada)
req("profiles/show")
status_is("/api/users/nobody is 404", 404, "GET", "/api/users/nobody")
req("timelines/own")
ids = [p["id"] for p in call("GET", "/api/timeline?limit=100", token=ada)[1]["posts"]]
authors = {p["author"] for p in call("GET", "/api/timeline?limit=100", token=ada)[1]["posts"]}
check("the timeline has ada's and bob's posts", {a1, b1, a2} <= set(ids) and authors == {"ada", "bob"}, ids)
check("the timeline has none of cyd's", c1 not in ids, ids)
check("the timeline is newest first", ids == sorted(ids, reverse=True), ids)
status_is("ada unfollows bob", 204, "DELETE", "/api/users/bob/follow", token=ada)
status_is("ada unfollows bob again", 204, "DELETE", "/api/users/bob/follow", token=ada)
authors = {p["author"] for p in call("GET", "/api/timeline?limit=100", token=ada)[1]["posts"]}
check("after unfollowing, none of bob's", authors == {"ada"}, authors)
status_is("the timeline needs a user", 401, "GET", "/api/timeline")

# 6. paging
req("pages")
status_is("sign up eve", 201, "POST", "/api/users", body={"invite": invite(), "name": "eve", "password": "password-eve"})
eve = token("eve", "password-eve")
# (25, not more: an account writes at most 30 posts in 10 minutes)
made = [post(eve, "post %d" % i) for i in range(25)]
seen, sizes, before, last = [], [], "", None
while True:
    page = call("GET", "/api/users/eve/posts?limit=10" + before)[1]
    sizes.append(len(page["posts"]))
    seen += [p["id"] for p in page["posts"]]
    last = page["next"]
    if last is None or len(sizes) > 5:
        break
    before = "&before=%d" % last
check("25 posts come as pages of 10, 10 and 5", sizes == [10, 10, 5], sizes)
check("no post twice or missing, newest first", seen == sorted(made, reverse=True), seen)
check("the last next is null", last is None, last)
status_is("limit=0 is refused", 422, "GET", "/api/posts?limit=0")
status_is("limit=101 is refused", 422, "GET", "/api/posts?limit=101")
req("timelines/user")
status_is("an unknown user's posts are 404", 404, "GET", "/api/users/nobody/posts")

# 7. likes
req("likes")
status_is("bob likes a1", 204, "PUT", "/api/posts/%d/like" % a1, token=bob)
status_is("bob likes a1 again", 204, "PUT", "/api/posts/%d/like" % a1, token=bob)
p = call("GET", "/api/posts/%d" % a1, token=bob)[1]
check("liking twice counts once", p["likes"] == 1, p)
check("liked_by_me is true for the liker", p["liked_by_me"] is True, p)
p = call("GET", "/api/posts/%d" % a1, token=cyd)[1]
check("liked_by_me is false for others", p["liked_by_me"] is False, p)
p = call("GET", "/api/posts/%d" % a1)[1]
check("liked_by_me is false for nobody", p["liked_by_me"] is False, p)
status_is("liking an unknown post is 404", 404, "PUT", "/api/posts/999999/like", token=bob)
req("posts/delete")
status_is("deleting a liked post is 204", 204, "DELETE", "/api/posts/%d" % a1, token=ada)
status_is("bob unlikes a deleted post: 404", 404, "DELETE", "/api/posts/%d/like" % a1, token=bob)

# Replies (beyond the spec's list)
req("replies")
status, reply, headers = call("POST", "/api/posts", {"text": " re: b1 ", "reply_to": b1}, token=cyd)
check("a reply is 201 and names its post and author",
      status == 201 and reply["reply_to"] == b1 and reply["reply_to_author"] == "bob" and reply["text"] == "re: b1",
      (status, reply))
check("a post is not a reply", call("GET", "/api/posts/%d" % b1)[1]["reply_to"] is None, "")
check("the post counts its reply", call("GET", "/api/posts/%d" % b1)[1]["replies"] == 1, "")
page = call("GET", "/api/posts/%d/replies" % b1)[1]
check("the replies of a post", [p["id"] for p in page["posts"]] == [reply["id"]] and page["next"] is None, page)
status_is("a reply to no post is 422", 422, "POST", "/api/posts", body={"text": "x", "reply_to": 999999}, token=cyd)
status_is("a reply of only spaces is 422", 422, "POST", "/api/posts", body={"text": "  ", "reply_to": b1}, token=cyd)
status_is("the replies of no post are 404", 404, "GET", "/api/posts/999999/replies")
status_is("nobody may reply", 401, "POST", "/api/posts", body={"text": "x", "reply_to": b1})
status_is("bob deletes the post replied to", 204, "DELETE", "/api/posts/%d" % b1, token=bob)
kept = call("GET", "/api/posts/%d" % reply["id"])[1]
check("its reply stays, naming no post", kept.get("reply_to", 0) is None and kept["reply_to_author"] is None, kept)

# Mentions and notifications (beyond the spec's list)
req("accounts/names")
for n in ["dee", "fay", "gus"]:
    status_is("sign up " + n, 201, "POST", "/api/users", body={"invite": invite(), "name": n, "password": "password-" + n})
dee, fay, gus = (token(n, "password-" + n) for n in ["dee", "fay", "gus"])


def notes(tok):
    return call("GET", "/api/notifications", token=tok)[1]["notifications"]


def unread(tok):
    return call("GET", "/api/notifications/unread", token=tok)[1]["count"]


req("mentions")
d1 = post(dee, "hello @fay and @gus, @nobody and @fay again")
got = notes(fay)
check("a mention tells the user once", [(n["kind"], n["actor"], n["post_id"]) for n in got] == [("mention", "dee", d1)], got)
check("each user mentioned is told", [n["kind"] for n in notes(gus)] == ["mention"], notes(gus))
req("notifications/kinds")
status, r1, _ = call("POST", "/api/posts", {"text": "@dee thanks", "reply_to": d1}, token=fay)
req("likes")
status_is("gus likes d1", 204, "PUT", "/api/posts/%d/like" % d1, token=gus)
status_is("gus likes d1 again", 204, "PUT", "/api/posts/%d/like" % d1, token=gus)
status_is("gus unlikes d1", 204, "DELETE", "/api/posts/%d/like" % d1, token=gus)
status_is("gus likes d1 a third time", 204, "PUT", "/api/posts/%d/like" % d1, token=gus)
status_is("dee likes her own post", 204, "PUT", "/api/posts/%d/like" % d1, token=dee)
status_is("gus follows dee", 204, "PUT", "/api/users/dee/follow", token=gus)
status_is("gus follows dee again", 204, "PUT", "/api/users/dee/follow", token=gus)
req("notifications/kinds")
got = notes(dee)
check("a reply, a like and a follow, each once, newest first, nothing of her own doing",
      [(n["kind"], n["actor"]) for n in got] == [("follow", "gus"), ("like", "gus"), ("reply", "fay")], got)
check("a reply that mentions its post's author tells it once, as a reply",
      got[2]["post_id"] == r1["id"] and got[2]["text"] == "@dee thanks", got[2])
check("a follow names no post", got[0]["post_id"] is None and got[0]["text"] is None, got[0])
req("notifications/read")
check("new notifications are unread", unread(dee) == 3 and all(n["unread"] for n in got), unread(dee))
status_is("marking read", 204, "PUT", "/api/notifications/read", body={"up_to": got[0]["id"]}, token=dee)
check("then none is unread", unread(dee) == 0 and not any(n["unread"] for n in notes(dee)), notes(dee))
post(fay, "@dee one more")
check("a newer one is unread", unread(dee) == 1 and notes(dee)[0]["unread"], notes(dee)[0])
status_is("marking read up to an older one", 204, "PUT", "/api/notifications/read", body={"up_to": got[2]["id"]}, token=dee)
check("does not unread or read the newer one", unread(dee) == 1, unread(dee))
status_is("dee deletes d1", 204, "DELETE", "/api/posts/%d" % d1, token=dee)
req("posts/delete")
check("the liked post's notification goes with it",
      [n["kind"] for n in notes(dee)] == ["mention", "follow", "reply"], notes(dee))
req("notifications/read")
status_is("notifications need a user", 401, "GET", "/api/notifications")
status_is("marking read needs a user", 401, "PUT", "/api/notifications/read", body={"up_to": 1})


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
status_is("the live stream needs a user", 401, "GET", "/api/notifications/live")
stream = http.client.HTTPConnection(urllib.parse.urlsplit(URL).netloc, timeout=10)
stream.request("GET", "/api/notifications/live", headers={"Authorization": "Bearer " + dee})
resp = stream.getresponse()
check("the live stream is an event stream", resp.status == 200 and resp.getheader("Content-Type") == "text/event-stream",
      (resp.status, resp.getheader("Content-Type")))
first = next_event(resp)
check("it sends the unread counts at first", first == ("unread", json.dumps({"notifications": unread(dee), "messages": 0}, separators=(",", ":"))), first)
post(gus, "@dee live")
started = time.monotonic()
then = next_unread_not(resp, first[1])
check("and again when they change, within seconds",
      then is not None and json.loads(then)["notifications"] == json.loads(first[1])["notifications"] + 1
      and time.monotonic() - started < 5, then)
newest = notes(dee)[0]["id"]
call("PUT", "/api/notifications/read", body={"up_to": newest}, token=dee)
started = time.monotonic()
read = next_unread_not(resp, then)
check("and when they are read", read is not None and json.loads(read)["notifications"] == 0
      and time.monotonic() - started < 2, read)
stream.close()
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

# Reposts (beyond the spec's list)
req("accounts/names")
for n in ["hal", "ivy", "jon"]:
    status_is("sign up " + n, 201, "POST", "/api/users", body={"invite": invite(), "name": n, "password": "password-" + n})
hal, ivy, jon = (token(n, "password-" + n) for n in ["hal", "ivy", "jon"])
req("reposts")
h1 = post(hal, "h1")
status_is("ivy follows jon", 204, "PUT", "/api/users/jon/follow", token=ivy)
j1 = post(jon, "j1")
status_is("jon reposts h1", 204, "PUT", "/api/posts/%d/repost" % h1, token=jon)
status_is("jon reposts h1 again", 204, "PUT", "/api/posts/%d/repost" % h1, token=jon)
j2 = post(jon, "j2")


def walk(path, tok=None):
    """Every item of a feed, read one page of one at a time: (id, reposted_by)."""
    items, before = [], ""
    for _ in range(20):
        sep = "&" if "?" in path else "?"
        page = call("GET", path + sep + "limit=1" + before, token=tok)[1]
        items += [(p["id"], p["reposted_by"]) for p in page["posts"]]
        if page["next"] is None:
            return items
        before = "&before=%d" % page["next"]
    return items


feed = walk("/api/timeline", ivy)
check("a repost comes in followers' timelines when it was made, paged with posts",
      feed[:3] == [(j2, None), (h1, "jon"), (j1, None)], feed)
check("the reposter's profile lists the repost", walk("/api/users/jon/posts") == [(j2, None), (h1, "jon"), (j1, None)],
      walk("/api/users/jon/posts"))
req("profiles/show")
check("a profile counts posts, not reposts", call("GET", "/api/users/jon")[1]["posts"] == 2, call("GET", "/api/users/jon")[1])
req("reposts")
p = call("GET", "/api/posts/%d" % h1, token=jon)[1]
check("reposting twice counts once; the reposter sees it", p["reposts"] == 1 and p["reposted_by_me"] is True, p)
check("others do not", call("GET", "/api/posts/%d" % h1, token=ivy)[1]["reposted_by_me"] is False, "")
check("a post by itself names no reposter", p["reposted_by"] is None, p)
req("timelines/everyone")
everyone = [q["id"] for q in call("GET", "/api/posts?limit=100")[1]["posts"]]
check("everyone's posts show each post once", everyone.count(h1) == 1, everyone)
req("notifications/kinds")
got = notes(hal)
check("a repost tells the author once", [(n["kind"], n["actor"], n["post_id"]) for n in got] == [("repost", "jon", h1)], got)
status_is("hal reposts his own post", 204, "PUT", "/api/posts/%d/repost" % h1, token=hal)
check("which tells nobody", len(notes(hal)) == 1, notes(hal))
req("reposts")
status_is("hal takes it back", 204, "DELETE", "/api/posts/%d/repost" % h1, token=hal)
status_is("jon takes his repost back", 204, "DELETE", "/api/posts/%d/repost" % h1, token=jon)
status_is("and again", 204, "DELETE", "/api/posts/%d/repost" % h1, token=jon)
check("then it leaves the timeline", walk("/api/timeline", ivy)[:2] == [(j2, None), (j1, None)], walk("/api/timeline", ivy))
check("and the count", call("GET", "/api/posts/%d" % h1)[1]["reposts"] == 0, "")
status_is("reposting no post is 404", 404, "PUT", "/api/posts/999999/repost", token=jon)
status_is("nobody may repost", 401, "PUT", "/api/posts/%d/repost" % h1)
status_is("jon reposts h1 once more", 204, "PUT", "/api/posts/%d/repost" % h1, token=jon)
status_is("hal deletes h1", 204, "DELETE", "/api/posts/%d" % h1, token=hal)
check("its reposts go with it", walk("/api/users/jon/posts") == [(j2, None), (j1, None)], walk("/api/users/jon/posts"))

# Hashtags and search (beyond the spec's list)
req("accounts/names")
for n in ["kim", "lea"]:
    status_is("sign up " + n, 201, "POST", "/api/users", body={"invite": invite(), "name": n, "password": "password-" + n})
kim, lea = (token(n, "password-" + n) for n in ["kim", "lea"])


def listed(path):
    return [p["id"] for p in call("GET", path)[1]["posts"]]


req("hashtags/posts")
k1 = post(kim, "fika #Fika #måndag and #FIKA, not #123")
k2 = post(lea, "more #fika")
post(kim, "no tags here")
check("a tag lists its posts, newest first", listed("/api/tags/fika") == [k2, k1], listed("/api/tags/fika"))
check("in any case", listed("/api/tags/FIKA") == [k2, k1], listed("/api/tags/FIKA"))
check("a tag with å", listed("/api/tags/" + urllib.parse.quote("måndag")) == [k1], listed("/api/tags/m%C3%A5ndag"))
check("a tag of no post is an empty page", call("GET", "/api/tags/nothing")[1] == {"posts": [], "next": None}, "")
req("posts/code")
k3 = post(kim, "`#kod @lea https://example.com/` but #kodtips")
check("a tag in code tags nothing; one after it does", (listed("/api/tags/kod"), listed("/api/tags/kodtips")) == ([], [k3]), listed("/api/tags/kodtips"))
check("a mention in code tells nobody", [n for n in notes(lea) if n["post_id"] == k3] == [], notes(lea))
check("a link in code gets no preview", call("GET", "/api/posts/%d" % k3)[1]["preview"] is None, "")
status_is("a tag of digits only is 422", 422, "GET", "/api/tags/123")
status_is("two words are no tag: 422", 422, "GET", "/api/tags/a%20b")
status_is("kim deletes k1", 204, "DELETE", "/api/posts/%d" % k1, token=kim)
check("a deleted post leaves its tags", listed("/api/tags/fika") == [k2], listed("/api/tags/fika"))
req("search/posts")
s1, s2 = post(lea, "the quick brown fox"), post(lea, "a lazy dog naps")


def found(q):
    return listed("/api/search?q=" + urllib.parse.quote(q))


check("a word finds its posts", found("quick") == [s1], found("quick"))
check("in any case", found("QUICK") == [s1], found("QUICK"))
check("a phrase", found('"brown fox"') == [s1] and found('"fox brown"') == [], found('"fox brown"'))
check("or", found("fox or naps") == [s2, s1], found("fox or naps"))
check("-word", found("fox -quick") == [] and found("fox -naps") == [s1], found("fox -quick"))
check("a #tag is a word too", found("fika") == [k2], found("fika"))
req("search/query")
status_is("an empty search is 422", 422, "GET", "/api/search?q=%20%20")
status_is("a search of 201 characters is 422", 422, "GET", "/api/search?q=" + "x" * 201)
req("search/users")
users = call("GET", "/api/search/users?q=le")[1]["users"]
check("people whose names start with the search", "lea" in users and all(u.startswith("le") for u in users), users)
check("in any case", call("GET", "/api/search/users?q=LE")[1]["users"] == users, "")
check("by name", users == sorted(users), users)
check("nobody", call("GET", "/api/search/users?q=zzzz")[1] == {"users": []}, "")
status_is("an empty user search is 422", 422, "GET", "/api/search/users?q=")

# Images: uploaded as the body, kept as a new picture without metadata, put on one post.
def png(width, height, note=b""):
    """A PNG of one colour, with a tEXt chunk of note when it is given."""
    def chunk(kind, data):
        return len(data).to_bytes(4, "big") + kind + data + zlib.crc32(kind + data).to_bytes(4, "big")
    raw = b"".join(b"\0" + b"\x10\x20\x30" * width for _ in range(height))
    ihdr = width.to_bytes(4, "big") + height.to_bytes(4, "big") + bytes([8, 2, 0, 0, 0])
    text = chunk(b"tEXt", b"Comment\0" + note) if note else b""
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + text + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


# An 8 by 6 JPEG whose comment is secret-place.
JPEG = base64.b64decode("/9j/4AAQSkZJRgABAQAAAAAAAAD//gAOc2VjcmV0LXBsYWNl/9sAQwADAgICAgIDAgICAwMDAwQGBAQEBAQIBgYFBgkICgoJCAkJCgwPDAoL"
                        "DgsJCQ0RDQ4PEBAREAoMEhMSEBMPEBAQ/9sAQwEDAwMEAwQIBAQIEAsJCxAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQ"
                        "EBAQEBAQEBAQEBAQ/8AAEQgABgAIAwERAAIRAQMRAf/EABQAAQAAAAAAAAAAAAAAAAAAAAj/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFQEB"
                        "AQAAAAAAAAAAAAAAAAAABwn/xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oADAMBAAIRAxEAPwA6AxVN/9k=")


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


def picture(image_id):
    """(status, Content-Type, bytes) of GET /api/images/ID."""
    try:
        resp = opener.open(URL + "/api/images/%d" % image_id)
    except urllib.error.HTTPError as e:
        resp = e
    return resp.status, resp.headers.get("Content-Type"), resp.read()


for n in ["max", "ned"]:
    status_is("sign up " + n, 201, "POST", "/api/users", body={"invite": invite(), "name": n, "password": "password-" + n})
mx, ned = (token(n, "password-" + n) for n in ["max", "ned"])
req("images/fit")
status, body = upload(mx, JPEG)
check("a JPEG is taken: 201", status == 201 and isinstance(body, dict), (status, body))
jpeg_id = body["id"]
status, body = upload(mx, png(2000, 10, b"secret-place"))
check("a PNG is taken: 201", status == 201, (status, body))
png_id = body["id"]
check("text is no picture: 415", upload(mx, b"hello")[0] == 415, upload(mx, b"hello"))
check("a GIF is no picture here: 415", upload(mx, b"GIF89a\x01\x00\x01\x00")[0] == 415, "")
check("a damaged PNG is 422", upload(mx, png(4, 4)[:40])[0] == 422, upload(mx, png(4, 4)[:40]))
check("a picture over 4096 a side is 422", upload(mx, png(4097, 1))[0] == 422, upload(mx, png(4097, 1)))
req("images/posts")
check("uploading needs a sign-in: 401", upload(None, png(1, 1))[0] == 401, "")
check("more than 5 MB is 413", upload(mx, b"\0" * 5100000)[0] == 413, "")
check("an upload on no post is not shown: 404", picture(jpeg_id)[0] == 404, picture(jpeg_id)[:2])
status, body, _ = call("POST", "/api/posts", {"text": "my picture", "image": jpeg_id}, token=mx)
check("a post with the picture: 201 and its image", status == 201 and body["image"] == jpeg_id, body)
with_jpeg = body["id"]
status_is("the same picture on a second post is 422", 422, "POST", "/api/posts", body={"text": "again", "image": jpeg_id}, token=mx)
status_is("another's picture is 422", 422, "POST", "/api/posts", body={"text": "mine", "image": png_id}, token=ned)
status_is("no such picture is 422", 422, "POST", "/api/posts", body={"text": "none", "image": 999999}, token=mx)
check("a post without one has image null", call("GET", "/api/posts/%d" % post(mx, "plain"))[1]["image"] is None, "")
with_png = call("POST", "/api/posts", {"text": "wide", "image": png_id, "image_description": "  a wide white line "}, token=mx)[1]["id"]
req("images/describe")
check("a picture says what it shows, trimmed", call("GET", "/api/posts/%d" % with_png)[1]["image_description"] == "a wide white line", "")
check("a post quoting it shows that too",
      call("POST", "/api/posts", {"text": "look", "quote_of": with_png}, token=ned)[1]["quote"]["image_description"] == "a wide white line", "")
check("a picture without one says \"\"", call("GET", "/api/posts/%d" % with_jpeg)[1]["image_description"] == "", "")
status_is("a description over 1000 characters is 422", 422, "POST", "/api/posts", body={"text": "long", "image_description": "x" * 1001}, token=mx)
req("images/posts")
status, kind, data = picture(jpeg_id)
check("the picture is served as a JPEG", status == 200 and kind == "image/jpeg" and data[:2] == b"\xff\xd8", (status, kind))
req("images/fit")
check("a kept JPEG has no comment of the upload", b"secret-place" not in data, data[:40])
status, kind, data = picture(png_id)
check("a PNG is served as a PNG", status == 200 and kind == "image/png" and data[:8] == b"\x89PNG\r\n\x1a\n", (status, kind))
check("scaled down to 1600 wide", int.from_bytes(data[16:20], "big") == 1600, data[16:24])
check("a kept PNG has no text of the upload", b"secret-place" not in data, len(data))
req("images/posts")
status_is("max deletes the post with the JPEG", 204, "DELETE", "/api/posts/%d" % with_jpeg, token=mx)
check("its picture goes with it: 404", picture(jpeg_id)[0] == 404, picture(jpeg_id)[:2])
check("the other picture is still there", picture(png_id)[0] == 200, picture(png_id)[:2])

# A post's and a profile's page, with their heads filled in for search engines and link previews.
req("heads")
status, page, headers = call("GET", "/p/%d" % with_png)
check("a post's page: 200, HTML", status == 200 and headers.get("Content-Type", "").startswith("text/html"), (status, headers.get("Content-Type")))
check("it is post.html, with the post's title, canonical address and picture",
      'id="thread"' in page and "<title>max: wide – kvitter</title>" in page
      and '<link rel="canonical" href="%s/p/%d">' % (URL, with_png) in page
      and '<meta property="og:image" content="%s/api/images/%d">' % (URL, png_id) in page, page[:1200])
check("it may be indexed, and its script still runs", "noindex" not in page and '<script src="/app.js"></script>' in page, page[:600])
check("it has the pages' Content-Security-Policy", "frame-ancestors 'none'" in headers.get("Content-Security-Policy", ""), dict(headers))
odd = post(mx, '<b>"odd"</b> & co')
page = call("GET", "/p/%d" % odd)[1]
check("the text is escaped", "&lt;b&gt;&quot;odd&quot;&lt;/b&gt; &amp; co" in page and "<b>" not in page, page[:1200])
status, page, _ = call("GET", "/p/999999")
check("no such post: 404, the page with noindex", status == 404 and 'name="robots" content="noindex"' in page and 'id="thread"' in page, (status, page[:400]))
status, page, _ = call("GET", "/u/max")
check("a profile's page: 200, its title and description",
      status == 200 and "<title>max – kvitter</title>" in page and '<meta name="description" content="Posts by max.">' in page, (status, page[:1200]))
status, page, _ = call("GET", "/u/nobody")
check("no such user: 404 with noindex", status == 404 and "noindex" in page, (status, page[:400]))
status, page, _ = call("GET", "/u/max/followers")
check("a list of followers is still its own page, not indexed", status == 200 and "noindex" in page and "og:" not in page, (status, page[:400]))
_, _, headers = call("GET", "/api/posts/%d" % with_png)
check("the api's answers are not indexed", headers.get("X-Robots-Tag") == "noindex", dict(headers))
req("sitemap")
status_is("sign up quiet, who posts nothing", 201, "POST", "/api/users", body={"invite": invite(), "name": "quiet", "password": "password-quiet"})
status, xml, headers = call("GET", "/sitemap.xml")
check("the sitemap: 200, XML", status == 200 and headers.get("Content-Type", "").startswith("application/xml"), (status, headers.get("Content-Type")))
check("it lists the front page and about", "<loc>%s/</loc>" % URL in xml and "<loc>%s/about</loc>" % URL in xml, xml[:600])
check("and max's profile, with the day of the latest kvitter",
      re.search(r"<loc>%s/u/max</loc><lastmod>\d{4}-\d{2}-\d{2}</lastmod>" % re.escape(URL), xml) is not None, xml[:600])
check("not the profile of someone without a kvitter", "/u/quiet<" not in xml, xml[:600])
status, robots, _ = call("GET", "/robots.txt")
check("robots.txt lets every page be read and names the sitemap",
      status == 200 and "Allow: /" in robots and "Sitemap: %s/sitemap.xml" % URL in robots, (status, robots))

# Direct messages: allowed to someone who follows you or has messaged you; only the two see them.
for n in ["oda", "per", "rut"]:
    status_is("sign up " + n, 201, "POST", "/api/users", body={"invite": invite(), "name": n, "password": "password-" + n})
oda, per, rut = (token(n, "password-" + n) for n in ["oda", "per", "rut"])
req("messages/send")
status_is("a stranger may not message: 403", 403, "POST", "/api/conversations/per", body={"text": "hi"}, token=oda)
status_is("per follows oda", 204, "PUT", "/api/users/oda/follow", token=per)
status, m1, headers = call("POST", "/api/conversations/per", {"text": "  hi per <b>!</b> "}, token=oda)
check("oda messages per, whom she is followed by: 201", status == 201 and m1.get("text") == "hi per <b>!</b>", (status, m1))
check("a message has exactly its fields", set(m1) == {"id", "sender", "recipient", "text", "created_ms", "read", "flags"}, sorted(m1))
check("it is unread", m1["sender"] == "oda" and m1["recipient"] == "per" and m1["read"] is False, m1)
status, m2, _ = call("POST", "/api/conversations/oda", {"text": "hi oda"}, token=per)
check("per may answer, though oda does not follow per: 201", status == 201, (status, m2))
m3 = call("POST", "/api/conversations/per", {"text": "how are you?"}, token=oda)[1]
status_is("an empty message is 422", 422, "POST", "/api/conversations/per", body={"text": "  "}, token=oda)
status_is("281 characters are 422", 422, "POST", "/api/conversations/per", body={"text": "x" * 281}, token=oda)
status_is("messaging oneself is 422", 422, "POST", "/api/conversations/oda", body={"text": "me"}, token=oda)
status_is("an unknown name is 404", 404, "POST", "/api/conversations/nobody", body={"text": "x"}, token=oda)
req("messages/read")
status_is("conversations need a sign-in: 401", 401, "GET", "/api/conversations")
status_is("a conversation needs a sign-in: 401", 401, "GET", "/api/conversations/per")
talk = call("GET", "/api/conversations/per", token=oda)[1]
check("a conversation lists its messages, newest first", [m["id"] for m in talk["messages"]] == [m3["id"], m2["id"], m1["id"]], talk)
same = call("GET", "/api/conversations/oda", token=per)[1]
check("the same for the other user", same["messages"] == talk["messages"], same)
check("a third user sees nothing of it", call("GET", "/api/conversations/per", token=rut)[1]["messages"] == [], "")
check("nor among their conversations", call("GET", "/api/conversations", token=rut)[1] == {"conversations": [], "next": None, "unread": 0}, "")
paged = call("GET", "/api/conversations/per?limit=2", token=oda)[1]
rest = call("GET", "/api/conversations/per?limit=2&before=%s" % paged["next"], token=oda)[1]
check("messages are paged", [m["id"] for m in paged["messages"] + rest["messages"]] == [m3["id"], m2["id"], m1["id"]] and rest["next"] is None, (paged, rest))
inbox = call("GET", "/api/conversations", token=per)[1]
check("per's conversation with oda: the latest message and 2 unread", inbox["conversations"] == [{"with": "oda", "last": m3, "unread": 2}] and inbox["unread"] == 2, inbox)
status_is("rut follows oda", 204, "PUT", "/api/users/oda/follow", token=rut)
m4 = call("POST", "/api/conversations/rut", {"text": "hej rut"}, token=oda)[1]
check("conversations are listed by their latest message", [c["with"] for c in call("GET", "/api/conversations", token=oda)[1]["conversations"]] == ["rut", "per"], "")
status_is("per reads up to m1", 204, "PUT", "/api/conversations/oda/read", body={"up_to": m1["id"]}, token=per)
inbox = call("GET", "/api/conversations", token=per)[1]
check("a newer one stays unread", inbox["unread"] == 1 and inbox["conversations"][0]["unread"] == 1, inbox)
status_is("per reads up to m3", 204, "PUT", "/api/conversations/oda/read", body={"up_to": m3["id"]}, token=per)
status_is("marking read up to an older one", 204, "PUT", "/api/conversations/oda/read", body={"up_to": m1["id"]}, token=per)
check("never unreads", call("GET", "/api/conversations", token=per)[1]["unread"] == 0, "")
talk = call("GET", "/api/conversations/per", token=oda)[1]["messages"]
check("oda sees that per read hers", [m["read"] for m in talk] == [True, False, True], talk)
status_is("oda marking per's messages read does not read her own", 204, "PUT", "/api/conversations/rut/read", body={"up_to": m4["id"]}, token=oda)
check("rut's message from oda stays unread", call("GET", "/api/conversations", token=rut)[1]["unread"] == 1, "")

req("messages/live")
stream = http.client.HTTPConnection(urllib.parse.urlsplit(URL).netloc, timeout=10)
stream.request("GET", "/api/notifications/live", headers={"Authorization": "Bearer " + per})
resp = stream.getresponse()
next_event(resp)
m5 = call("POST", "/api/conversations/per", {"text": "live hej"}, token=oda)[1]
got = json.loads(next_named(resp, "dm") or "{}")
check("a message comes to its recipient's stream as a dm event, as their conversation shows it",
      got.get("id") == m5["id"] and got == call("GET", "/api/conversations/oda?limit=1", token=per)[1]["messages"][0], got)
req("messages/typing")
status_is("saying one is writing needs a sign-in: 401", 401, "POST", "/api/conversations/per/typing")
status_is("oda says she is writing to per: 204", 204, "POST", "/api/conversations/per/typing", token=oda)
got = next_named(resp, "typing")
check("per's stream gets a typing event naming oda", got == json.dumps({"name": "oda"}, separators=(",", ":")), got)
status_is("not to one the caller may not message: 403", 403, "POST", "/api/conversations/rut/typing", token=per)
status_is("not to oneself: 422", 422, "POST", "/api/conversations/oda/typing", token=oda)
status_is("not to an unknown name: 404", 404, "POST", "/api/conversations/nobody/typing", token=oda)
stream.close()

# Muting and blocking.
for n in ["sam", "tor", "uma"]:
    status_is("sign up " + n, 201, "POST", "/api/users", body={"invite": invite(), "name": n, "password": "password-" + n})
sam, tor, uma = (token(n, "password-" + n) for n in ["sam", "tor", "uma"])
for a_, b_ in [(sam, "tor"), (tor, "sam"), (sam, "uma")]:
    call("PUT", "/api/users/%s/follow" % b_, token=a_)
s0 = post(sam, "sam was here #hush")
t1 = post(tor, "tor was here #hush")
u1 = post(uma, "uma was here #hush")


def seen(path, tok):
    return [p["id"] for p in call("GET", path, token=tok)[1]["posts"]]


def notes_from(tok, actor):
    return [n for n in call("GET", "/api/notifications", token=tok)[1]["notifications"] if n["actor"] == actor]


req("mutes")
status_is("sam mutes uma: 204", 204, "PUT", "/api/users/uma/mute", token=sam)
status_is("again: 204", 204, "PUT", "/api/users/uma/mute", token=sam)
status_is("muting oneself is 422", 422, "PUT", "/api/users/sam/mute", token=sam)
status_is("muting nobody is 404", 404, "PUT", "/api/users/nobody/mute", token=sam)
status_is("muting needs a sign-in", 401, "PUT", "/api/users/uma/mute")
check("a muted user's posts leave the muter's list of everyone's", u1 not in seen("/api/posts", sam) and t1 in seen("/api/posts", sam), "")
check("others still see them", u1 in seen("/api/posts", None) and u1 in seen("/api/posts", tor), "")
check("nor in the muter's timeline", u1 not in seen("/api/timeline", sam) and t1 in seen("/api/timeline", sam), "")
check("nor by tag", seen("/api/tags/hush", sam) == [t1, s0], seen("/api/tags/hush", sam))
check("nor in search", u1 not in seen("/api/search?q=here", sam), "")
call("POST", "/api/posts", {"text": "uma answers", "reply_to": s0}, token=uma)
check("nor among replies", seen("/api/posts/%d/replies" % s0, sam) == [] and len(seen("/api/posts/%d/replies" % s0, None)) == 1, "")
status_is("uma reposts t1", 204, "PUT", "/api/posts/%d/repost" % t1, token=uma)
check("nor their reposts", [p["reposted_by"] for p in call("GET", "/api/timeline", token=sam)[1]["posts"] if p["id"] == t1] == [None], "")
status_is("a muted user may still like", 204, "PUT", "/api/posts/%d/like" % s0, token=uma)
check("the muter is not told", notes_from(sam, "uma") == [], notes_from(sam, "uma"))
check("their profile still shows their posts", u1 in seen("/api/users/uma/posts", sam), "")
profile = call("GET", "/api/users/uma", token=sam)[1]
check("muted_by_me", profile["muted_by_me"] is True and profile["blocked_by_me"] is False, profile)
status_is("sam mutes tor too", 204, "PUT", "/api/users/tor/mute", token=sam)
check("the muter's list of muted users, by name", call("GET", "/api/me/mutes", token=sam)[1] == {"users": ["tor", "uma"]}, call("GET", "/api/me/mutes", token=sam)[1])
check("nobody else's", call("GET", "/api/me/mutes", token=uma)[1] == {"users": []}, "")
status_is("the list needs a sign-in", 401, "GET", "/api/me/mutes")
status_is("sam unmutes tor", 204, "DELETE", "/api/users/tor/mute", token=sam)
status_is("sam unmutes uma: 204", 204, "DELETE", "/api/users/uma/mute", token=sam)
status_is("again: 204", 204, "DELETE", "/api/users/uma/mute", token=sam)
check("then the posts are back", u1 in seen("/api/posts", sam), "")
check("and the list is empty", call("GET", "/api/me/mutes", token=sam)[1] == {"users": []}, "")
check("and the notifications", [n["kind"] for n in notes_from(sam, "uma")] == ["like", "reply"], notes_from(sam, "uma"))
req("blocks")
status_is("tor blocks sam: 204", 204, "PUT", "/api/users/sam/block", token=tor)
status_is("again: 204", 204, "PUT", "/api/users/sam/block", token=tor)
status_is("blocking oneself is 422", 422, "PUT", "/api/users/tor/block", token=tor)
status_is("blocking nobody is 404", 404, "PUT", "/api/users/nobody/block", token=tor)
check("the follows both ways are gone", call("GET", "/api/users/tor", token=sam)[1]["followed_by_me"] is False
      and call("GET", "/api/users/sam", token=tor)[1]["followed_by_me"] is False, "")
check("blocked_by_me", call("GET", "/api/users/sam", token=tor)[1]["blocked_by_me"] is True
      and call("GET", "/api/users/tor", token=sam)[1]["blocked_by_me"] is False, "")
check("the blocker's list of blocked users", call("GET", "/api/me/blocks", token=tor)[1] == {"users": ["sam"]}, call("GET", "/api/me/blocks", token=tor)[1])
check("not the blocked user's", call("GET", "/api/me/blocks", token=sam)[1] == {"users": []}, "")
status_is("the list needs a sign-in", 401, "GET", "/api/me/blocks")
for who, tok_, other_, post_ in [("the blocked", sam, "tor", t1), ("the blocker", tor, "sam", s0)]:
    status_is(who + " may not follow: 403", 403, "PUT", "/api/users/%s/follow" % other_, token=tok_)
    status_is(who + " may not like: 403", 403, "PUT", "/api/posts/%d/like" % post_, token=tok_)
    status_is(who + " may not repost: 403", 403, "PUT", "/api/posts/%d/repost" % post_, token=tok_)
    status_is(who + " may not reply: 403", 403, "POST", "/api/posts", body={"text": "hi", "reply_to": post_}, token=tok_)
    status_is(who + " may not message: 403", 403, "POST", "/api/conversations/" + other_, body={"text": "hi"}, token=tok_)
    status_is(who + " may not say they are writing: 403", 403, "POST", "/api/conversations/%s/typing" % other_, token=tok_)
check("neither sees the other's posts", t1 not in seen("/api/posts", sam) and s0 not in seen("/api/posts", tor), "")
check("by tag neither", seen("/api/tags/hush", sam) == [u1, s0] and seen("/api/tags/hush", tor) == [u1, t1], "")
post(tor, "hello @sam")
check("nor is told of the other's doings", notes_from(sam, "tor") == [], notes_from(sam, "tor"))
check("others see both", {s0, t1} <= set(seen("/api/posts", uma)), "")
status_is("tor unblocks sam: 204", 204, "DELETE", "/api/users/sam/block", token=tor)
check("then the list is empty", call("GET", "/api/me/blocks", token=tor)[1] == {"users": []}, "")
status_is("then sam may follow tor again", 204, "PUT", "/api/users/tor/follow", token=sam)
check("and they see each other's posts", t1 in seen("/api/posts", sam) and s0 in seen("/api/posts", tor), "")

# People to follow (beyond the spec's list): vik follows wes and xan; both follow yul, wes follows zed.
req("accounts/names")
for n in ["vik", "wes", "xan", "yul", "zed"]:
    status_is("sign up " + n, 201, "POST", "/api/users", body={"invite": invite(), "name": n, "password": "password-" + n})
vik, wes, xan = (token(n, "password-" + n) for n in ["vik", "wes", "xan"])
req("follows")
for tok, other in [(vik, "wes"), (vik, "xan"), (wes, "yul"), (xan, "yul"), (wes, "zed")]:
    status_is("a follow for the suggestions", 204, "PUT", "/api/users/%s/follow" % other, token=tok)
req("suggestions")
status_is("suggestions need a user", 401, "GET", "/api/me/suggestions")
got = call("GET", "/api/me/suggestions", token=vik)[1]["users"]
check("those followed by more of the people one follows come first", got[:2] == ["yul", "zed"], got)
check("never oneself nor one already followed, at most 5", len(got) <= 5 and not {"vik", "wes", "xan"} & set(got), got)
status_is("vik mutes zed", 204, "PUT", "/api/users/zed/mute", token=vik)
got = call("GET", "/api/me/suggestions", token=vik)[1]["users"]
check("nor one muted", got[0] == "yul" and "zed" not in got, got)

req("timelines/live")


def next_post(resp):
    """The stream's next post event, parsed; {} when none comes in time."""
    return json.loads(next_named(resp, "post") or "{}")


yul, zed = token("yul", "password-yul"), token("zed", "password-zed")
stream = http.client.HTTPConnection(urllib.parse.urlsplit(URL).netloc, timeout=10)
stream.request("GET", "/api/notifications/live", headers={"Authorization": "Bearer " + vik})
resp = stream.getresponse()
next_event(resp)
w1 = post(wes, "the swifts are back")
got = next_post(resp)
check("a post by one followed comes in Following and Everyone", got == {"following": True, "everyone": True}, got)
post(vik, "my own kvitter")
status_is("a stranger reposts", 204, "PUT", "/api/posts/%d/repost" % w1, token=yul)
post(zed, "words of one muted")
y1 = post(yul, "a stranger writes")
got = next_post(resp)
check("then a stranger's post, in Everyone only: one's own, a muted user's and a stranger's repost come nowhere",
      got == {"following": False, "everyone": True}, got)
status_is("one followed reposts", 204, "PUT", "/api/posts/%d/repost" % y1, token=xan)
got = next_post(resp)
check("a repost by one followed comes in Following only", got == {"following": True, "everyone": False}, got)
req("stacks")
y2 = post(yul, "a stranger begins a stack")
got = next_post(resp)
check("the first of a stack comes as any post", got == {"following": False, "everyone": True}, got)
status_is("the stranger adds to it", 201, "POST", "/api/posts", body={"text": "and goes on", "stack": y2}, token=yul)
post(wes, "one followed writes")
got = next_post(resp)
check("a post that joins a stack comes nowhere", got == {"following": True, "everyone": True}, got)
stream.close()

# Profiles: display name, bio, and the lists of followers and following (the follows of above:
# vik follows wes, then xan; wes follows yul, then xan does, then wes follows zed).
req("profiles/show")
got = call("GET", "/api/users/vik")[1]
check("a new profile has no display name nor bio", (got["display_name"], got["bio"]) == ("", ""), got)
req("profiles/edit")
status_is("editing a profile needs a user", 401, "PUT", "/api/me/profile", body={"display_name": "x", "bio": ""})
status_is("vik edits the profile", 204, "PUT", "/api/me/profile", body={"display_name": "  Vik Viking ", "bio": "Sails\nfar. "}, token=vik)
got = call("GET", "/api/users/vik")[1]
check("the profile shows them, trimmed, the line break kept", (got["display_name"], got["bio"]) == ("Vik Viking", "Sails\nfar."), got)
status_is("a display name of 51 characters is 422", 422, "PUT", "/api/me/profile", body={"display_name": "v" * 51, "bio": ""}, token=vik)
status_is("a display name on two lines is 422", 422, "PUT", "/api/me/profile", body={"display_name": "Vik\nViking", "bio": ""}, token=vik)
status_is("a bio of 161 characters is 422", 422, "PUT", "/api/me/profile", body={"display_name": "", "bio": "b" * 161}, token=vik)
status_is("a tab in a bio is 422", 422, "PUT", "/api/me/profile", body={"display_name": "", "bio": "a\tb"}, token=vik)
check("a refused edit changes nothing", call("GET", "/api/users/vik")[1]["display_name"] == "Vik Viking", call("GET", "/api/users/vik")[1])
req("posts/shape")
v1 = post(vik, "longships at dawn")
got = call("GET", "/api/posts/%d" % v1)[1]
check("a post carries its author's display name", (got["author"], got["author_display"]) == ("vik", "Vik Viking"), got)
check("and \"\" for one without", call("GET", "/api/posts/%d" % w1)[1]["author_display"] == "", call("GET", "/api/posts/%d" % w1)[1])
req("profiles/people")
got = call("GET", "/api/users/yul/followers", token=vik)[1]
check("followers come newest follow first, each as a person",
      got["users"] == [{"name": "xan", "display_name": "", "bio": "", "followed_by_me": True},
                       {"name": "wes", "display_name": "", "bio": "", "followed_by_me": True}] and got["next"] is None, got)
got = call("GET", "/api/users/wes/following")[1]
check("following too; followed_by_me is false for nobody", [(u["name"], u["followed_by_me"]) for u in got["users"]] == [("zed", False), ("yul", False)], got)
got = call("GET", "/api/users/wes/followers")[1]
check("a person shows the display name and bio", got["users"] == [{"name": "vik", "display_name": "Vik Viking", "bio": "Sails\nfar.", "followed_by_me": False}], got)
first = call("GET", "/api/users/vik/following?limit=1")[1]
rest = call("GET", "/api/users/vik/following?limit=1&before=%d" % first["next"])[1] if first["next"] else {"users": [], "next": None}
check("the lists are pages", [u["name"] for u in first["users"] + rest["users"]] == ["xan", "wes"] and rest["next"] is None, (first, rest))
status_is("the followers of nobody is 404", 404, "GET", "/api/users/nobody/followers")
status_is("a limit of 0 is 422", 422, "GET", "/api/users/vik/following?limit=0")

# Threads: the posts above a post.
req("threads")


def reply(tok, text, to):
    status, body, _ = call("POST", "/api/posts", {"text": text, "reply_to": to}, token=tok)
    assert status == 201, (status, body)
    return body["id"]


def above(post_id, tok=None):
    return [p["id"] for p in call("GET", "/api/posts/%d/ancestors" % post_id, token=tok)[1]["posts"]]


t1 = post(ada, "where do the swifts winter?")
t2 = reply(bob, "Africa, south of the Sahara", t1)
t3 = reply(cyd, "and they sleep in the air", t2)
t4 = reply(ada, "no way", t3)
check("a reply's thread runs from its first post to the one it answers", above(t4) == [t1, t2, t3], above(t4))
check("the first post of a thread has nothing above it", above(t1) == [], above(t1))
status_is("the thread of an unknown post is 404", 404, "GET", "/api/posts/999999/ancestors")
z1 = post(wes, "a thread with someone muted in it")
z2 = reply(zed, "muted words", z1)
z3 = reply(xan, "an answer to them", z2)
check("a muted author's post is left out for the muter", above(z3, vik) == [z1], above(z3, vik))
check("and kept for others", above(z3) == [z1, z2], above(z3))
long = [post(bob, "the start of a long thread")]
for i in range(21):
    long.append(reply(bob if i % 2 else cyd, "reply %d" % i, long[-1]))
got = call("GET", "/api/posts/%d/ancestors" % long[-1])[1]["posts"]
check("a long thread shows the nearest 20, the first naming the one before",
      [p["id"] for p in got] == long[1:-1] and got[0]["reply_to"] == long[0], [p["id"] for p in got])
status_is("bob deletes his post in the middle", 204, "DELETE", "/api/posts/%d" % t2, token=bob)
check("the thread then starts after it", above(t4) == [t3], above(t4))

# Quote posts.
req("quotes")
q0 = post(ada, "the swifts are here")
status, qp, _ = call("POST", "/api/posts", {"text": "finally!", "quote_of": q0}, token=bob)
check("quoting gives 201 with the quoted post inside",
      status == 201 and (qp["quote"]["id"], qp["quote"]["author"], qp["quote"]["text"]) == (q0, "ada", "the swifts are here"), qp)
check("a quote has exactly its fields", set(qp["quote"]) == {"id", "author", "author_display", "text", "created_ms", "image", "image_description"}, qp["quote"])
check("a post that quotes none has a null quote", call("GET", "/api/posts/%d" % q0)[1]["quote"] is None, call("GET", "/api/posts/%d" % q0)[1])
status_is("quoting an unknown post is 422", 422, "POST", "/api/posts", body={"text": "hm", "quote_of": 999999}, token=bob)
req("notifications/kinds")
got = notes(ada)[0]
check("the quoted post's author is told", (got["kind"], got["actor"], got["post_id"]) == ("quote", "bob", qp["id"]), got)
before = len(notes(ada))
call("POST", "/api/posts", {"text": "quoting myself", "quote_of": q0}, token=ada)
check("never of their own doing", len(notes(ada)) == before, notes(ada)[:2])
req("quotes")
status_is("xan blocks yul", 204, "PUT", "/api/users/yul/block", token=xan)
x1 = post(xan, "something to quote")
status_is("quoting across a block is 403", 403, "POST", "/api/posts", body={"text": "ha", "quote_of": x1}, token=yul)
z9 = post(zed, "a muted user writes")
status, wq, _ = call("POST", "/api/posts", {"text": "look at this", "quote_of": z9}, token=wes)
check("a quote of a muted user's post is null for the muter", call("GET", "/api/posts/%d" % wq["id"], token=vik)[1]["quote"] is None,
      call("GET", "/api/posts/%d" % wq["id"], token=vik)[1])
check("and there for others", call("GET", "/api/posts/%d" % wq["id"])[1]["quote"]["id"] == z9, call("GET", "/api/posts/%d" % wq["id"])[1])
status_is("ada deletes the quoted post", 204, "DELETE", "/api/posts/%d" % q0, token=ada)
got = call("GET", "/api/posts/%d" % qp["id"])
check("the quote stays and quotes none", got[0] == 200 and got[1]["quote"] is None, got[:2])

# Stacks: posts written in a row, shown as one.
req("stacks")
for n in ["stu", "sia"]:
    status_is("sign up " + n, 201, "POST", "/api/users", body={"invite": invite(), "name": n, "password": "password-" + n})
stu, sia = token("stu", "password-stu"), token("sia", "password-sia")
s1 = post(stu, "one: the heron")
status, got, _ = call("POST", "/api/posts", {"text": "two: the reeds", "stack": s1}, token=stu)
s2 = got.get("id")
check("a post joins a stack: 201, and it shows the stack's posts", status == 201 and got["stack"] == [s1, s2], (status, got))
s3 = call("POST", "/api/posts", {"text": "three: the lake", "stack": s2}, token=stu)[1]["id"]
got = [call("GET", "/api/posts/%d" % i)[1]["stack"] for i in (s1, s2, s3)]
check("each post of it shows them all, in the order written", got == [[s1, s2, s3]] * 3, got)
n1 = post(sia, "alone")
check("a post in none has a null stack", call("GET", "/api/posts/%d" % n1)[1]["stack"] is None, call("GET", "/api/posts/%d" % n1)[1])
status_is("joining another's stack is 422", 422, "POST", "/api/posts", body={"text": "me too", "stack": s1}, token=sia)
status_is("joining no post is 422", 422, "POST", "/api/posts", body={"text": "me too", "stack": 999999}, token=sia)
status_is("a reply joins none: 422", 422, "POST", "/api/posts", body={"text": "hm", "reply_to": s1, "stack": n1}, token=sia)
r1 = reply(sia, "a reply", s1)
status_is("nor does a post join a reply's: 422", 422, "POST", "/api/posts", body={"text": "hm", "stack": r1}, token=sia)
status_is("sia follows stu", 204, "PUT", "/api/users/stu/follow", token=sia)
for path, tok in [("/api/posts?limit=100", None), ("/api/timeline?limit=100", sia), ("/api/users/stu/posts", None)]:
    ids = [p["id"] for p in call("GET", path, token=tok)[1]["posts"]]
    check(path + " lists a stack once, at its first post", s1 in ids and s2 not in ids and s3 not in ids, ids)
for q, first in [("the heron", s1), ("the", s1), ("reeds or lake", s2)]:
    ids = [p["id"] for p in call("GET", "/api/search?q=" + urllib.parse.quote(q) + "&limit=100")[1]["posts"]]
    check("a search for %r lists the stack once, at its first post that matches" % q, [i for i in ids if i in (s1, s2, s3)] == [first], ids)
t1 = post(sia, "#vadare at the shore")
t2 = call("POST", "/api/posts", {"text": "and more #vadare", "stack": t1}, token=sia)[1]["id"]
got = [p["id"] for p in call("GET", "/api/tags/vadare")[1]["posts"]]
check("a tag lists a stack once, at its first post that has it", got == [t1], got)
for i in range(7):
    post_id = call("POST", "/api/posts", {"text": "more %d" % i, "stack": s1}, token=stu)[1]["id"]
check("a stack has up to 10 posts", len(call("GET", "/api/posts/%d" % post_id)[1]["stack"]) == 10, call("GET", "/api/posts/%d" % post_id)[1])
status_is("an 11th is 422", 422, "POST", "/api/posts", body={"text": "one too many", "stack": s3}, token=stu)
as_postgres("update posts set created_at = now() - interval '2 hours' where id = %d" % n1)
status_is("a stack begun over an hour ago is 422", 422, "POST", "/api/posts", body={"text": "late", "stack": n1}, token=sia)
check("and a refused join leaves the post in none", call("GET", "/api/posts/%d" % n1)[1]["stack"] is None, call("GET", "/api/posts/%d" % n1)[1])
status_is("stu deletes the first", 204, "DELETE", "/api/posts/%d" % s1, token=stu)
got = call("GET", "/api/posts/%d" % s3)[1]["stack"]
check("the others stay in the stack", got[:2] == [s2, s3] and len(got) == 9, got)
ids = [p["id"] for p in call("GET", "/api/users/stu/posts")[1]["posts"]]
check("which lists at its new first", ids == [s2], ids)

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

# Account settings: sessions, a new password, signing out everywhere else, deleting an account.
def browser_session(name, password):
    status, _, headers = call("POST", "/sign-in", form={"name": name, "password": password, "next": "/"}, headers=origin)
    assert status == 303, status
    return headers.get("Set-Cookie", "").split(";")[0]


def as_browser(cookie):
    return dict(origin, Cookie=cookie)


def me_status(**kw):
    return call("GET", "/api/me", **kw)[0]


req("accounts/names")
status_is("sign up lou", 201, "POST", "/api/users", body={"invite": invite(), "name": "lou", "password": "password-lou"})
lou_before = token("lou", "password-lou")
c1, c2 = browser_session("lou", "password-lou"), browser_session("lou", "password-lou")
req("accounts/sessions")
got = call("GET", "/api/me/sessions", headers=as_browser(c2))[1]["sessions"]
check("a user's sessions are listed newest first, this one marked",
      [s["current"] for s in got] == [True, False] and got[0]["id"] > got[1]["id"], got)
check("a session says when it began and ends", all(s["expires_ms"] > s["created_ms"] > 0 for s in got), got)
got = call("GET", "/api/me/sessions", token=lou_before)[1]["sessions"]
check("with a token, none is this one", len(got) == 2 and not any(s["current"] for s in got), got)
status_is("sessions need a user", 401, "GET", "/api/me/sessions")
req("accounts/password")
status_is("a wrong current password is 403", 403, "PUT", "/api/me/password",
          body={"current": "not-the-one", "password": "password-lou-2"}, headers=as_browser(c1))
status_is("a new password under 8 characters is 422", 422, "PUT", "/api/me/password",
          body={"current": "password-lou", "password": "short"}, headers=as_browser(c1))
time.sleep(1.1)  # tokens count from whole seconds
status_is("lou sets a new password", 204, "PUT", "/api/me/password",
          body={"current": "password-lou", "password": "password-lou-2"}, headers=as_browser(c1))
check("the session that set it goes on, the other ends", (me_status(headers={"Cookie": c1}), me_status(headers={"Cookie": c2})) == (200, 401),
      (me_status(headers={"Cookie": c1}), me_status(headers={"Cookie": c2})))
check("a token from before stops counting", me_status(token=lou_before) == 401, me_status(token=lou_before))
check("the old password no longer signs in", call("POST", "/api/token", {"name": "lou", "password": "password-lou"})[0] == 401, "")
lou_after = token("lou", "password-lou-2")
check("the new one does, at once", me_status(token=lou_after) == 200, me_status(token=lou_after))
req("accounts/sessions")
c3 = browser_session("lou", "password-lou-2")
time.sleep(1.1)
status_is("lou signs out everywhere else", 204, "DELETE", "/api/me/sessions", headers=as_browser(c1))
check("the other sessions end, this one goes on", (me_status(headers={"Cookie": c3}), me_status(headers={"Cookie": c1})) == (401, 200),
      (me_status(headers={"Cookie": c3}), me_status(headers={"Cookie": c1})))
check("and the tokens from before", me_status(token=lou_after) == 401, me_status(token=lou_after))
req("accounts/tokens")
check("a token after that counts", me_status(token=token("lou", "password-lou-2")) == 200, "")

req("accounts/names")
for n in ["ivo", "jan"]:
    status_is("sign up " + n, 201, "POST", "/api/users", body={"invite": invite(), "name": n, "password": "password-" + n})
ivo, jan = token("ivo", "password-ivo"), token("jan", "password-jan")
ivo_cookie = browser_session("ivo", "password-ivo")
for tok, other in [(jan, "ivo"), (ivo, "jan")]:
    call("PUT", "/api/users/%s/follow" % other, token=tok)
i1, j1 = post(ivo, "ivo was here"), post(jan, "jan writes")
jr = reply(jan, "an answer to ivo", i1)
jq = call("POST", "/api/posts", {"text": "quoting ivo", "quote_of": i1}, token=jan)[1]["id"]
call("PUT", "/api/posts/%d/like" % i1, token=jan)
call("PUT", "/api/posts/%d/like" % j1, token=ivo)
call("PUT", "/api/posts/%d/repost" % j1, token=ivo)
call("POST", "/api/conversations/jan", {"text": "hej jan"}, token=ivo)
call("POST", "/api/conversations/ivo", {"text": "hej ivo"}, token=jan)
call("PUT", "/api/users/tor/block", token=ivo)
call("PUT", "/api/users/uma/mute", token=ivo)
upload(ivo, png(2, 2))
call("PUT", "/api/posts/%d/bookmark" % j1, token=ivo)
req("accounts/export")
status_is("an export needs a user", 401, "GET", "/api/me/export")
status, got, h = call("GET", "/api/me/export", token=ivo)
check("ivo gets a copy as a file", status == 200 and h["Content-Type"] == "application/json"
      and h["Content-Disposition"] == 'attachment; filename="kvitter-ivo.json"', (status, dict(h)))
check("with ivo's posts, likes, reposts and bookmarks",
      ([p["text"] for p in got["posts"]], got["likes"], [r["post"] for r in got["reposts"]], got["bookmarks"])
      == (["ivo was here"], [j1], [j1], [j1]), got)
check("whom ivo follows, blocks and mutes, and who follows ivo",
      (got["following"], got["followers"], got["blocks"], got["mutes"]) == (["jan"], ["jan"], ["tor"], ["uma"]), got)
check("the messages both ways", [(m["from"], m["to"], m["text"]) for m in got["messages"]]
      == [("ivo", "jan", "hej jan"), ("jan", "ivo", "hej ivo")], got["messages"])
check("and the session", len(got["sessions"]) == 1, got["sessions"])
raw = json.dumps(got)
check("but never the password's hash", as_postgres("select password_hash from users where name = 'ivo'") not in raw
      and "password" not in raw, raw)
req("accounts/delete")
status_is("deleting an account needs its password", 403, "DELETE", "/api/me/account", body={"password": "not-the-one"}, token=ivo)
status_is("deleting needs a user", 401, "DELETE", "/api/me/account", body={"password": "password-ivo"})
status_is("ivo deletes the account", 204, "DELETE", "/api/me/account", body={"password": "password-ivo"}, token=ivo)
status_is("the profile is gone", 404, "GET", "/api/users/ivo")
status_is("and the posts", 404, "GET", "/api/posts/%d" % i1)
check("the token and the session stop counting", (me_status(token=ivo), me_status(headers={"Cookie": ivo_cookie})) == (401, 401), "")
got = call("GET", "/api/posts/%d" % jr)[1]
check("a reply to it stays, naming none", got["reply_to"] is None and got["text"] == "an answer to ivo", got)
check("a quote of it stays, quoting none", call("GET", "/api/posts/%d" % jq)[1]["quote"] is None, call("GET", "/api/posts/%d" % jq)[1])
got = call("GET", "/api/posts/%d" % j1)[1]
check("its likes and reposts go", (got["likes"], got["reposts"]) == (0, 0), got)
got = call("GET", "/api/users/jan")[1]
check("and its follows both ways", (got["followers"], got["following"]) == (0, 0), got)
check("and the notifications of its doings", not [n for n in notes(jan) if n["actor"] == "ivo"], notes(jan))
check("and the messages both ways", not [c for c in call("GET", "/api/conversations", token=jan)[1]["conversations"] if c["with"] == "ivo"], "")
time.sleep(1.1)
status_is("the name is free again", 201, "POST", "/api/users", body={"invite": invite(), "name": "ivo", "password": "password-ivo-2"})
check("and the old token does not sign in the new account", me_status(token=ivo) == 401, me_status(token=ivo))

# Moderation: mia moderates; sue reports rob's spam; tim writes too fast.
def make(*args):
    done = subprocess.run(["make", "-s"] + list(args), capture_output=True, text=True)
    return done.returncode, (done.stdout + done.stderr).strip()


def open_reports(tok, user):
    return [r for r in call("GET", "/api/moderation/reports?limit=100", token=tok)[1]["reports"] if r["user"] == user]


req("accounts/names")
for n in ["mia", "rob", "sue", "tim"]:
    status_is("sign up " + n, 201, "POST", "/api/users", body={"invite": invite(), "name": n, "password": "password-" + n})
mia, rob, sue, tim = (token(n, "password-" + n) for n in ["mia", "rob", "sue", "tim"])
req("moderation/review")
got = make("moderator", "NAME=mia")
check("make moderator makes an account a moderator", got == (0, "mia: moderator"), got)
check("and says so of an unknown name", make("moderator", "NAME=nobody")[0] != 0, make("moderator", "NAME=nobody"))
req("moderation/two-factor")
check("/api/me says mia moderates once her token passed a code, even with a token from before",
      (call("GET", "/api/me", token=mia)[1], call("GET", "/api/me", token=rob)[1])
      == ({"name": "mia", "moderator": False, "second_factor": True, "two_factor": False},
          {"name": "rob", "moderator": False, "second_factor": False, "two_factor": False}),
      call("GET", "/api/me", token=mia)[1])
status_is("until then the moderation routes are 403 to her", 403, "GET", "/api/moderation/reports", token=mia)
got = call("POST", "/api/me/second-factor", {"code": "123456"}, token=mia)
check("a code is no use before two-factor login is on", got[0] == 409 and got[1].get("code") == "two_factor_off", got[:2])
got = call("POST", "/api/me/two-factor", {"password": "password-rob"}, token=rob)
check("two-factor login is for moderators", got[0] == 403 and got[1].get("code") == "not_moderator", got[:2])
status_is("it takes mia's password", 403, "POST", "/api/me/two-factor", body={"password": "password-rob"}, token=mia)
got = call("POST", "/api/me/two-factor", {"password": "password-mia"}, token=mia)
mia_secret = got[1].get("secret", "") if got[0] == 201 else ""
check("mia gets a secret for her app, and its otpauth address",
      re.fullmatch(r"[A-Z2-7]{32}", mia_secret) and got[1]["uri"] == "otpauth://totp/kvitter:mia?secret=%s&issuer=kvitter" % mia_secret, got[:2])
got = call("PUT", "/api/me/two-factor", {"code": "%06d" % ((int(totp(mia_secret)) + 1) % 1000000)}, token=mia)
check("a wrong code is 403, and counts as a wrong password", got[0] == 403 and got[1].get("code") == "wrong_code"
      and as_postgres("select count(*) from sign_in_failures where name = 'mia'") == "1", got[:2])
mia_at = time.time() - 30  # a step back: the three steps used from here on are all current
status_is("the right one turns it on", 204, "PUT", "/api/me/two-factor", body={"code": totp(mia_secret, mia_at)}, token=mia)
check("and makes the token it came with a moderator's", call("GET", "/api/me", token=mia)[1]
      == {"name": "mia", "moderator": True, "second_factor": False, "two_factor": True}, call("GET", "/api/me", token=mia)[1])
status_is("so that the moderation routes are open to it", 200, "GET", "/api/moderation/reports", token=mia)
mia_too = token("mia", "password-mia")
status_is("but not to another token of hers", 403, "GET", "/api/moderation/reports", token=mia_too)
got = call("POST", "/api/me/second-factor", {"code": totp(mia_secret, mia_at)}, token=mia_too)
check("for which the same code does not count twice", got[0] == 403 and got[1].get("code") == "wrong_code", got[:2])
status_is("the next one does", 204, "POST", "/api/me/second-factor", body={"code": totp(mia_secret, mia_at + 30)}, token=mia_too)
status_is("and opens them to it", 200, "GET", "/api/moderation/reports", token=mia_too)
got = call("POST", "/api/me/two-factor", {"password": "password-mia"}, token=mia)
check("a second secret while one is on is 409", got[0] == 409 and got[1].get("code") == "two_factor_on", got[:2])
status_is("turning it off takes the password", 403, "DELETE", "/api/me/two-factor", body={"password": "password-rob"}, token=mia)
got = call("DELETE", "/api/me/two-factor", {"password": "password-mia"}, token=mia)
check("and a code: the password alone (a reset by mail gives it) does not", got[0] == 403 and got[1].get("code") == "wrong_code", got[:2])
status_is("mia turns it off", 204, "DELETE", "/api/me/two-factor",
          body={"password": "password-mia", "code": totp(mia_secret, mia_at + 60)}, token=mia)
check("and no token of hers moderates", (call("GET", "/api/moderation/reports", token=mia)[0],
                                         call("GET", "/api/moderation/reports", token=mia_too)[0]) == (403, 403), "")
mia_secret = call("POST", "/api/me/two-factor", {"password": "password-mia"}, token=mia)[1]["secret"]
status_is("she turns it on again, with a new secret", 204, "PUT", "/api/me/two-factor", body={"code": totp(mia_secret)}, token=mia)
as_postgres("delete from sign_in_failures where name = 'mia'")
req("accounts/me")
check("/api/me names the caller", call("GET", "/api/me", token=mia)[1]["name"] == "mia", call("GET", "/api/me", token=mia)[1])
req("moderation/invites")


def chain(name, tok=None):
    return call("GET", "/api/moderation/users/%s/invites" % name, token=tok or mia)[1]


check("a moderator sees who let pip in, nearest first, back to the first", chain("pip") == {"invited_by": ["ola", "ada"], "invited": []}, chain("pip"))
check("and whom ada let in, and that the operator let ada in",
      chain("ada")["invited_by"] == [] and chain("ada")["invited"] == ["ola"], chain("ada"))
status_is("others may not", 403, "GET", "/api/moderation/users/pip/invites", token=rob)
status_is("an unknown user is 404", 404, "GET", "/api/moderation/users/nobody/invites", token=mia)
status_is("ola deletes the account", 204, "DELETE", "/api/me/account", body={"password": "password-ola"}, token=ola)
check("pip's chain stays whole: let in by ada now", chain("pip") == {"invited_by": ["ada"], "invited": []}, chain("pip"))
check("and ada has let in pip", chain("ada")["invited"] == ["pip"], chain("ada"))
code, link = make("invite")
check("make invite prints a link of the operator's", code == 0 and re.fullmatch(r"http://localhost:8080/sign-up#[0-9a-f]{64}", link), (code, link))
status_is("which lets one in", 201, "POST", "/api/users", body={"name": "opi", "password": "password-opi", "invite": link.split("#")[-1]})
check("the first of a chain", chain("opi") == {"invited_by": [], "invited": []}, chain("opi"))
req("moderation/reports")
s1 = post(sue, "sue's own kvitter")
call("PUT", "/api/posts/%d/like" % s1, token=rob)
r1 = post(rob, "buy cheap watches")
status_is("sue reports a post", 204, "POST", "/api/reports", body={"post_id": r1, "reason": "spam", "note": " obvious spam "}, token=sue)
status_is("again, while it is open", 204, "POST", "/api/reports", body={"post_id": r1, "reason": "spam"}, token=sue)
status_is("and the account", 204, "POST", "/api/reports", body={"user": "rob", "reason": "abuse"}, token=sue)
status_is("reporting oneself is 422", 422, "POST", "/api/reports", body={"user": "sue", "reason": "spam"}, token=sue)
status_is("a reason that is none of spam, abuse and other is 422", 422, "POST", "/api/reports", body={"user": "rob", "reason": "rude"}, token=sue)
status_is("a report of nothing is 422", 422, "POST", "/api/reports", body={"reason": "spam"}, token=sue)
status_is("a report of an unknown post is 404", 404, "POST", "/api/reports", body={"post_id": 999999, "reason": "spam"}, token=sue)
status_is("of an unknown account too", 404, "POST", "/api/reports", body={"user": "nobody", "reason": "spam"}, token=sue)
status_is("reporting needs a user", 401, "POST", "/api/reports", body={"user": "rob", "reason": "spam"})
req("moderation/review")
status_is("the reports are for moderators only", 403, "GET", "/api/moderation/reports", token=rob)
got = open_reports(mia, "rob")
check("a moderator sees each open report once, newest first, a post's with the text it had",
      [(r["reporter"], r["post_id"], r["post_text"], r["reason"], r["note"]) for r in got]
      == [("sue", None, None, "abuse", ""), ("sue", r1, "buy cheap watches", "spam", "obvious spam")], got)
check("a report has exactly its fields", set(got[0]) == {"id", "reporter", "user", "post_id", "post_text", "post_gone", "message_id", "message_text", "flags", "reason", "note", "created_ms", "suspended"}, sorted(got[0]))
account_report, post_report = got[0]["id"], got[1]["id"]
status_is("an action that is none of dismiss, remove and suspend is 422", 422, "PUT", "/api/moderation/reports/%d" % post_report, body={"action": "ban"}, token=mia)
status_is("removing from an account's report is 422", 422, "PUT", "/api/moderation/reports/%d" % account_report, body={"action": "remove"}, token=mia)
status_is("mia dismisses the account's report", 204, "PUT", "/api/moderation/reports/%d" % account_report, body={"action": "dismiss"}, token=mia)
status_is("a closed report is 409", 409, "PUT", "/api/moderation/reports/%d" % account_report, body={"action": "dismiss"}, token=mia)
status_is("an unknown one 404", 404, "PUT", "/api/moderation/reports/999999", body={"action": "dismiss"}, token=mia)
status_is("mia removes the reported post", 204, "PUT", "/api/moderation/reports/%d" % post_report, body={"action": "remove"}, token=mia)
status_is("it is gone", 404, "GET", "/api/posts/%d" % r1)
check("and no report of rob is open", open_reports(mia, "rob") == [], open_reports(mia, "rob"))
r2 = post(rob, "more spam, of watches")
call("POST", "/api/reports", {"post_id": r2, "reason": "spam"}, token=sue)
rob_cookie = browser_session("rob", "password-rob")
status_is("mia suspends rob over a report", 204, "PUT", "/api/moderation/reports/%d" % open_reports(mia, "rob")[0]["id"], body={"action": "suspend"}, token=mia)
req("moderation/suspension")
check("a suspended account's token, session and password no longer sign in",
      (me_status(token=rob), me_status(headers={"Cookie": rob_cookie}), call("POST", "/api/token", {"name": "rob", "password": "password-rob"})[0]) == (401, 401, 401), "")
status_is("its posts are hidden", 404, "GET", "/api/posts/%d" % r2)
check("from its profile too, which says it is suspended",
      call("GET", "/api/users/rob/posts")[1]["posts"] == [] and call("GET", "/api/users/rob")[1]["suspended"] is True, call("GET", "/api/users/rob")[1])
check("and from search", not [p for p in call("GET", "/api/search?q=watches")[1]["posts"] if p["author"] == "rob"], "")
check("it is left out of finding people", "rob" not in call("GET", "/api/search/users?q=rob")[1]["users"], "")
check("and of people to follow", "rob" not in call("GET", "/api/me/suggestions", token=sue)[1]["users"], "")
check("the notifications of its doings are hidden", not [n for n in notes(sue) if n["actor"] == "rob"], notes(sue))
req("heads")
check("its profile's and posts' pages are 404", (call("GET", "/u/rob")[0], call("GET", "/p/%d" % r2)[0]) == (404, 404), "")
req("sitemap")
check("and it is not in the sitemap", "/u/rob<" not in call("GET", "/sitemap.xml")[1], "")
req("moderation/suspension")
status_is("a moderator cannot be suspended", 422, "PUT", "/api/moderation/users/mia/suspension", token=mia)
status_is("suspending needs a moderator", 403, "PUT", "/api/moderation/users/tim/suspension", token=sue)
status_is("mia lifts rob's suspension", 204, "DELETE", "/api/moderation/users/rob/suspension", token=mia)
check("then rob signs in and the posts are back",
      call("POST", "/api/token", {"name": "rob", "password": "password-rob"})[0] == 200 and call("GET", "/api/posts/%d" % r2)[0] == 200, "")
req("moderation/flags")
for tok in (sue, tim, mia):
    call("PUT", "/api/users/rob/follow", token=tok)
status, fm, _ = call("POST", "/api/conversations/sue", {"text": "claim your prize https://bit.ly/x"}, token=rob)
check("a message that looks like a scam is sent, and its sender sees no flags", status == 201 and fm["flags"] == [], (status, fm))
theirs = [m["flags"] for m in call("GET", "/api/conversations/rob", token=sue)[1]["messages"] if m["id"] == fm["id"]]
check("its recipient sees its flags", theirs == [["shortened_link", "words"]], theirs)


def message_reports():
    return [r for r in open_reports(mia, "rob") if r["message_id"] is not None]


got = message_reports()
check("it is an open report for the moderators, by no one, with its text and flags",
      [(r["reporter"], r["message_id"], r["message_text"], r["flags"], r["post_id"]) for r in got]
      == [(None, fm["id"], fm["text"], ["shortened_link", "words"], None)], got)
same = [call("POST", "/api/conversations/%s" % n, {"text": "the same words to all"}, token=rob)[1] for n in ("sue", "tim", "mia")]
seen = [[m["flags"] for m in call("GET", "/api/conversations/rob", token=tok)[1]["messages"] if m["id"] == sent["id"]]
        for sent, tok in zip(same, (sue, tim, mia))]
check("the same text to a third person within the hour is flagged repeated", seen == [[[]], [[]], [["repeated"]]], seen)
status_is("a moderator dismisses the first", 204, "PUT", "/api/moderation/reports/%d" % got[0]["id"], body={"action": "dismiss"}, token=mia)
check("which closes its own report only", [r["flags"] for r in message_reports()] == [["repeated"]], message_reports())
status_is("suspending rob over the other", 204, "PUT", "/api/moderation/reports/%d" % message_reports()[0]["id"], body={"action": "suspend"}, token=mia)
check("closes it", message_reports() == [], message_reports())
call("DELETE", "/api/moderation/users/rob/suspension", token=mia)
req("moderation/pace")
paced = [call("POST", "/api/posts", {"text": "post %d" % i}, token=tim)[0] for i in range(31)]
check("30 kvitter in 10 minutes, the next is 429", paced[:30] == [201] * 30 and paced[30] == 429, paced)
call("PUT", "/api/users/tim/follow", token=sue)
paced = [call("POST", "/api/conversations/sue", {"text": "hej %d" % i}, token=tim)[0] for i in range(31)]
check("30 messages too", paced[:30] == [201] * 30 and paced[30] == 429, paced)
req("moderation/stats")
status_is("statistics need a moderator", 403, "GET", "/api/moderation/stats", token=tim)
stats = {s["what"]: s for s in call("GET", "/api/moderation/stats", token=mia)[1]["stats"]}
check("they count accounts, kvitter, authors, messages, invites used, hidden questions and reports",
      sorted(stats) == ["accounts", "authors", "invites used", "kvitter", "messages", "question hidden", "reports"], stats)
req("questions")
status_is("no question waits: 204", 204, "GET", "/api/question", token=tim)
status_is("the day's question needs a sign-in", 401, "GET", "/api/question")
status_is("questions are queued by moderators", 403, "POST", "/api/moderation/questions", body={"text": "Fika?"}, token=tim)
status_is("a question of 281 characters is 422", 422, "POST", "/api/moderation/questions", body={"text": "x" * 281}, token=mia)
status_is("answering with no question is 404", 404, "POST", "/api/question/answers", body={"text": "hm"}, token=sue)
status_is("so is one in Swedish", 422, "POST", "/api/moderation/questions", body={"text": "Fika?", "text_sv": "x" * 281}, token=mia)
q1 = call("POST", "/api/moderation/questions", {"text": " What did you have for fika? ", "text_sv": " Vad åt du till fikat? "}, token=mia)
q2 = call("POST", "/api/moderation/questions", {"text": "What do you see from your window?"}, token=mia)
q3 = call("POST", "/api/moderation/questions", {"text": "A question to take back"}, token=mia)
status_is("a question needs a text in one language at least", 422, "POST", "/api/moderation/questions", body={"text": " ", "text_sv": ""}, token=mia)
q4 = call("POST", "/api/moderation/questions", {"text_sv": " Vilken fågel såg du senast? "}, token=mia)
check("one in Swedish alone will do", q4[0] == 201 and (q4[1]["text"], q4[1]["text_sv"]) == ("", "Vilken fågel såg du senast?"), q4[:2])
check("mia queues three, the first in Swedish too", [q[0] for q in (q1, q2, q3)] == [201] * 3
      and (q1[1]["text"], q1[1]["text_sv"], q2[1]["text_sv"]) == ("What did you have for fika?", "Vad åt du till fikat?", ""), (q1[:2], q2[:2], q3[:2]))
status_is("and takes the last back", 204, "DELETE", "/api/moderation/questions/%d" % q3[1]["id"], token=mia)
# (tim has written his 30 kvitter for these 10 minutes: the answers are sue's, rob's and mia's)
got = call("GET", "/api/question", token=sue)[1]
check("the first waiting is the day's, unanswered", got == {"id": q1[1]["id"], "text": "What did you have for fika?", "answered": False, "count": 0}, got)
got = call("GET", "/api/question?language=sv", token=sue)[1]
check("a page in Swedish gets it in Swedish", got["text"] == "Vad åt du till fikat?", got)
req("questions/hidden")
status_is("whether it shows needs a sign-in", 401, "GET", "/api/me/question")
got = call("GET", "/api/me/question", token=rob)[1]
check("it shows until one hides it", got == {"shown": True}, got)
hidden_before = call("GET", "/api/moderation/stats", token=mia)[1]["stats"]
status_is("rob hides it", 204, "PUT", "/api/me/question", body={"shown": False}, token=rob)
status_is("twice is the same", 204, "PUT", "/api/me/question", body={"shown": False}, token=rob)
got = call("GET", "/api/me/question", token=rob)[1]
check("so it no longer shows for him", got == {"shown": False}, got)
status_is("and the day's question is 204 for him", 204, "GET", "/api/question", token=rob)
status_is("but not for sue", 200, "GET", "/api/question", token=sue)
hidden_after = call("GET", "/api/moderation/stats", token=mia)[1]["stats"]
counts = lambda stats: [(s["total"], s["week"]) for s in stats if s["what"] == "question hidden"][0]
check("the statistics count him, once", [a - b for a, b in zip(counts(hidden_after), counts(hidden_before))] == [1, 1], (hidden_before, hidden_after))
status_is("he shows it again", 204, "PUT", "/api/me/question", body={"shown": True}, token=rob)
status_is("and gets the day's question", 200, "GET", "/api/question", token=rob)
got = call("GET", "/api/moderation/stats", token=mia)[1]["stats"]
check("which the statistics no longer count", counts(got) == counts(hidden_before), got)
req("questions")
check("and leaves the queue", [q["id"] for q in call("GET", "/api/moderation/questions", token=mia)[1]["questions"]] == [q2[1]["id"], q4[1]["id"]],
      call("GET", "/api/moderation/questions", token=mia)[1])
status_is("an asked question cannot be taken back", 404, "DELETE", "/api/moderation/questions/%d" % q1[1]["id"], token=mia)
status_is("the answers are for those who have answered", 403, "GET", "/api/question/answers", token=sue)
status_is("an empty answer is 422", 422, "POST", "/api/question/answers", body={"text": " "}, token=sue)
status_is("so is one with no room for the tag", 422, "POST", "/api/question/answers", body={"text": "x" * 268}, token=sue)
got = call("POST", "/api/question/answers", {"text": " kanelbulle "}, token=sue)
sue_answer = got[1]
check("sue answers with a kvitter, tagged, that names the question", got[0] == 201 and sue_answer["text"] == "kanelbulle #dagensfråga #questionoftheday"
      and sue_answer["question"] == {"id": q1[1]["id"], "text": "What did you have for fika?", "text_sv": "Vad åt du till fikat?"}, got[:2])
status_is("once", 409, "POST", "/api/question/answers", body={"text": "and coffee"}, token=sue)
got = call("GET", "/api/question", token=rob)[1]
check("rob sees that 1 has answered", (got["answered"], got["count"]) == (False, 1), got)
rob_answer = call("POST", "/api/question/answers", {"text": "nothing, #dagensfråga I am busy"}, token=rob)[1]
check("a text with a tag keeps it where it is, and gets the other", rob_answer["text"] == "nothing, #dagensfråga I am busy #questionoftheday", rob_answer)
call("POST", "/api/question/answers", {"text": "chokladboll"}, token=mia)


def answers(tok):
    return [p["author"] for p in call("GET", "/api/question/answers", token=tok)[1]["posts"]]


check("the answers, newest first", answers(sue) == ["mia", "rob", "sue"], answers(sue))
for tag in ("dagensfr%C3%A5ga", "questionoftheday"):
    check("all of them under #" + tag, [p["author"] for p in call("GET", "/api/tags/" + tag)[1]["posts"]] == ["mia", "rob", "sue"],
          call("GET", "/api/tags/" + tag)[1])
check("an answer is a kvitter like any: it can be replied to", call("POST", "/api/posts", {"text": "mmm", "reply_to": sue_answer["id"]}, token=rob)[0] == 201, "")
call("PUT", "/api/users/rob/block", token=sue)
check("not those of someone blocked", answers(sue) == ["mia", "sue"], answers(sue))
call("DELETE", "/api/users/rob/block", token=sue)
call("PUT", "/api/moderation/users/rob/suspension", token=mia)
check("nor of a suspended account, nor counted", (answers(sue), call("GET", "/api/question", token=sue)[1]["count"]) == (["mia", "sue"], 2), "")
call("DELETE", "/api/moderation/users/rob/suspension", token=mia)
status_is("sue deletes her answer as any kvitter", 204, "DELETE", "/api/posts/%d" % sue_answer["id"], token=sue)
check("so she may answer again", call("GET", "/api/question", token=sue)[1]["answered"] is False, call("GET", "/api/question", token=sue)[1])
call("POST", "/api/users", {"invite": invite(), "name": "qia", "password": "password-qia"})
qia = token("qia", "password-qia")
call("POST", "/api/question/answers", {"text": "fika is life"}, token=qia)
call("DELETE", "/api/me/account", {"password": "password-qia"}, token=qia)
check("an account's answers go with it", answers(mia) == ["mia", "rob"], answers(mia))
as_postgres("update questions set day = day - 1 where day is not null")
got = call("GET", "/api/question", token=sue)[1]
check("the next day has the next question, unanswered", (got["text"], got["answered"], got["count"]) == ("What do you see from your window?", False, 0), got)
got = call("GET", "/api/question?language=sv", token=sue)[1]
check("in English for a page in Swedish when it has no Swedish", got["text"] == "What do you see from your window?", got)
as_postgres("update questions set day = day - 1 where day is not null")
got = call("GET", "/api/question?language=en", token=sue)[1]
check("and in Swedish for a page in English when it has no English", got["text"] == "Vilken fågel såg du senast?", got)
check("tim's 30 kvitter count this week",stats["kvitter"]["week"] >= 30 and stats["kvitter"]["total"] >= stats["kvitter"]["month"] >= stats["kvitter"]["week"], stats["kvitter"])

# Bookmarks, trending hashtags and link previews.
req("bookmarks")
k1, k2 = post(sue, "worth keeping"), post(mia, "worth keeping too")
status_is("mia bookmarks a post", 204, "PUT", "/api/posts/%d/bookmark" % k1, token=mia)
status_is("again", 204, "PUT", "/api/posts/%d/bookmark" % k1, token=mia)
status_is("and another", 204, "PUT", "/api/posts/%d/bookmark" % k2, token=mia)
check("bookmarked_by_me says so to its keeper only",
      (call("GET", "/api/posts/%d" % k1, token=mia)[1]["bookmarked_by_me"], call("GET", "/api/posts/%d" % k1, token=sue)[1]["bookmarked_by_me"]) == (True, False), "")
got = call("GET", "/api/me/bookmarks", token=mia)[1]
check("the bookmarks come newest kept first", [p["id"] for p in got["posts"]] == [k2, k1] and got["next"] is None, got)
first = call("GET", "/api/me/bookmarks?limit=1", token=mia)[1]
rest = call("GET", "/api/me/bookmarks?limit=1&before=%d" % first["next"], token=mia)[1]
check("as pages", [p["id"] for p in first["posts"] + rest["posts"]] == [k2, k1], (first, rest))
status_is("mia takes one back", 204, "DELETE", "/api/posts/%d/bookmark" % k2, token=mia)
status_is("bookmarking no post is 404", 404, "PUT", "/api/posts/999999/bookmark", token=mia)
status_is("the bookmarks need a user", 401, "GET", "/api/me/bookmarks")
status_is("sue deletes the kept post", 204, "DELETE", "/api/posts/%d" % k1, token=sue)
check("and it leaves the bookmarks", call("GET", "/api/me/bookmarks", token=mia)[1]["posts"] == [], call("GET", "/api/me/bookmarks", token=mia)[1])

# Profile pictures and pinned posts.
def put_avatar(tok, data):
    r = urllib.request.Request(URL + "/api/me/avatar", data=data, method="PUT",
                               headers={"Authorization": "Bearer " + tok} if tok else {})
    try:
        return opener.open(r).status
    except urllib.error.HTTPError as e:
        return e.code


def avatar_of(name):
    """(status, Content-Type, Cache-Control, bytes) of GET /api/users/NAME/avatar."""
    try:
        resp = opener.open(URL + "/api/users/%s/avatar" % name)
    except urllib.error.HTTPError as e:
        resp = e
    return resp.status, resp.headers.get("Content-Type"), resp.headers.get("Cache-Control"), resp.read()


def png_width(data):
    return int.from_bytes(data[16:20], "big")


req("profiles/avatar")
got = avatar_of("sue")
check("without a picture, its address is 204, kept a while", got[0] == 204 and "max-age" in (got[2] or ""), got[:3])
check("and the profile says so", call("GET", "/api/users/sue")[1]["avatar"] is False, "")
status = put_avatar(sue, png(1000, 600))
check("sue sets a picture", status == 204, status)
got = avatar_of("sue")
check("it is served by name, made anew within 400 pixels", got[0] == 200 and got[1] == "image/png" and png_width(got[3]) == 400
      and "max-age" in (got[2] or ""), got[:3])
check("the profile says there is one", call("GET", "/api/users/sue")[1]["avatar"] is True, "")
check("a new picture takes its place", put_avatar(sue, png(300, 300)) == 204 and png_width(avatar_of("sue")[3]) == 300, "")
check("not a picture is 415", put_avatar(sue, b"not a picture at all") == 415, "")
check("a picture needs a user", put_avatar("", png(10, 10)) == 401, "")
subprocess.run(["docker", "compose", "exec", "-T", "db", "psql", "-U", "postgres", "-d", "kvitter", "-c",
                "update images set created_at = now() - interval '2 days' where id = (select avatar_id from users where name = 'sue')"],
               capture_output=True)
upload(sue, png(5, 5))
check("a picture outlives the cleaning of old unused uploads", avatar_of("sue")[0] == 200, avatar_of("sue")[:3])
status_is("sue takes it away", 204, "DELETE", "/api/me/avatar", token=sue)
check("then it is 204 again", avatar_of("sue")[0] == 204, avatar_of("sue")[:3])

req("profiles/pinned")
n1, n2 = post(sue, "pin me"), post(sue, "no, pin me")
m1 = post(mia, "mia's own")
check("nothing is pinned at first", call("GET", "/api/users/sue")[1]["pinned"] is None, "")
status_is("sue pins a post", 204, "PUT", "/api/posts/%d/pin" % n1, token=sue)
check("the profile names it", call("GET", "/api/users/sue")[1]["pinned"] == n1, call("GET", "/api/users/sue")[1])
status_is("pinning another's post is 403", 403, "PUT", "/api/posts/%d/pin" % m1, token=sue)
status_is("pinning no post is 404", 404, "PUT", "/api/posts/999999/pin", token=sue)
status_is("sue pins another", 204, "PUT", "/api/posts/%d/pin" % n2, token=sue)
check("in place of the first", call("GET", "/api/users/sue")[1]["pinned"] == n2, "")
status_is("unpinning one that is not pinned changes nothing", 204, "DELETE", "/api/posts/%d/pin" % n1, token=sue)
check("so the pin stays", call("GET", "/api/users/sue")[1]["pinned"] == n2, "")
status_is("sue deletes the pinned post", 204, "DELETE", "/api/posts/%d" % n2, token=sue)
check("then nothing is pinned", call("GET", "/api/users/sue")[1]["pinned"] is None, "")
status_is("pinning needs a user", 401, "PUT", "/api/posts/%d/pin" % n1)

req("hashtags/trending")
for tok in [mia, sue, rob]:
    post(tok, "a cold morning dip #vinterbad")
for i in range(4):
    post(rob, "all alone again #ensam %d" % i)
got = call("GET", "/api/tags")[1]["tags"]
named = {t["tag"]: t for t in got}
check("a tag counts its posts and the people who used it", named.get("vinterbad") == {"tag": "vinterbad", "posts": 3, "people": 3}, got)
check("the most people first, so one person's tag ranks below",
      "ensam" not in named or got.index(named["vinterbad"]) < got.index(named["ensam"]), got)
check("at most 10, ordered by people", len(got) <= 10 and [t["people"] for t in got] == sorted([t["people"] for t in got], reverse=True), got)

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

# Account recovery: email addresses confirmed by a mailed link, and new passwords by one. Letters
# go to Mailpit, whose API (on 8025) shows them.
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


def link_in(text):
    """The page and token of the link in a letter's text, or None."""
    m = re.search(r"http://localhost:8080/(verify-email|reset-password)#([0-9a-f]{64})", text)
    return m.groups() if m else None


req("accounts/email")
status_is("liv signs up with an email address, in Swedish", 201, "POST", "/api/users",
          body={"invite": invite(), "name": "liv", "password": "password-liv", "email": " liv@example.com ", "language": "sv"})
liv = token("liv", "password-liv")
got = letters_to("liv@example.com")
check("a letter goes to the address, in Swedish, with a link to confirm it",
      len(got) == 1 and got[0][0] == "Bekräfta din e-postadress på kvitter" and link_in(got[0][1]) and link_in(got[0][1])[0] == "verify-email", got)
liv_link = link_in(got[0][1])[1] if got and link_in(got[0][1]) else ""
check("the address waits for its link", call("GET", "/api/me/email", token=liv)[1] == {"email": None, "pending": "liv@example.com"},
      call("GET", "/api/me/email", token=liv)[1])
status_is("a sign-up with a wrong address is 422", 422, "POST", "/api/users", body={"invite": invite(), "name": "vex", "password": "password-vex", "email": "vex"})
status_is("and makes no account", 201, "POST", "/api/users", body={"invite": invite(), "name": "vex", "password": "password-vex"})
status_is("a made-up link is 410", 410, "POST", "/api/email/verify", body={"token": "0" * 64})
status_is("liv's link confirms the address, signed in or not", 204, "POST", "/api/email/verify", body={"token": liv_link})
check("it is the account's now", call("GET", "/api/me/email", token=liv)[1] == {"email": "liv@example.com", "pending": None},
      call("GET", "/api/me/email", token=liv)[1])
status_is("the link works once", 410, "POST", "/api/email/verify", body={"token": liv_link})
vex = token("vex", "password-vex")
status_is("a new address needs the password", 403, "PUT", "/api/me/email", body={"email": "vex@example.com", "password": "nope-nope"}, token=vex)
status_is("and a plain address", 422, "PUT", "/api/me/email", body={"email": "vex@example.com\r\nRCPT TO:<x@example.com>", "password": "password-vex"}, token=vex)
status_is("another account's address is 409, in any case", 409, "PUT", "/api/me/email", body={"email": "LIV@example.com", "password": "password-vex"}, token=vex)
status_is("vex gives an address", 204, "PUT", "/api/me/email", body={"email": "vex@example.com", "password": "password-vex"}, token=vex)
got = letters_to("vex@example.com")
check("the letter is in English when the page asks for nothing else", [s for s, _ in got] == ["Confirm your email address for kvitter"], got)
status_is("taking the address away needs the password", 403, "DELETE", "/api/me/email", body={"password": "nope-nope"}, token=vex)
status_is("vex takes it away", 204, "DELETE", "/api/me/email", body={"password": "password-vex"}, token=vex)
check("and its link with it", call("GET", "/api/me/email", token=vex)[1] == {"email": None, "pending": None}, call("GET", "/api/me/email", token=vex)[1])
status_is("the link no longer works", 410, "POST", "/api/email/verify", body={"token": link_in(got[0][1])[1] if got else ""})
status_is("the address needs a user", 401, "GET", "/api/me/email")

req("accounts/recovery")
liv_cookie = browser_session("liv", "password-liv")
status_is("asking for a link for nobody is 204 too", 204, "POST", "/api/password-reset", body={"account": "nobody_here"})
status_is("and for an account without an address", 204, "POST", "/api/password-reset", body={"account": "vex"})
check("neither sends a letter", letters_to("vex@example.com") == got, letters_to("vex@example.com"))
status_is("liv asks by address, in any case", 204, "POST", "/api/password-reset", body={"account": "LIV@EXAMPLE.COM", "language": "sv"})
status_is("and again by name", 204, "POST", "/api/password-reset", body={"account": "liv"})
got = [l for l in letters_to("liv@example.com") if link_in(l[1]) and link_in(l[1])[0] == "reset-password"]
check("one letter with a link to choose a new password: none again within 5 minutes",
      [s for s, _ in got] == ["Välj ett nytt lösenord på kvitter"], got)
reset_link = link_in(got[0][1])[1] if got else ""
status_is("a made-up link is 410", 410, "PUT", "/api/password-reset", body={"token": "0" * 64, "password": "a-new-password"})
status_is("a new password under 8 characters is 422", 422, "PUT", "/api/password-reset", body={"token": reset_link, "password": "short"})
as_postgres("insert into sign_in_failures (name) select 'liv' from generate_series(1, 10)")
status_is("the link sets a new password", 204, "PUT", "/api/password-reset", body={"token": reset_link, "password": "a-new-password"})
req("accounts/guessing")
got = as_postgres("select count(*) from sign_in_failures where name = 'liv'")
check("and forgets the wrong passwords before it, so that liv can sign in", got == "0", got)
req("accounts/recovery")
check("every session and token of the account ends", (me_status(token=liv), me_status(headers={"Cookie": liv_cookie})) == (401, 401), "")
check("the new password signs in, the old does not",
      (call("POST", "/api/token", {"name": "liv", "password": "a-new-password"})[0],
       call("POST", "/api/token", {"name": "liv", "password": "password-liv"})[0]) == (200, 401), "")
status_is("the link works once", 410, "PUT", "/api/password-reset", body={"token": reset_link, "password": "another-one"})
req("accounts/notices")
got = letters_to("liv@example.com")
check("liv's address hears of the new password, with where to choose another",
      got and got[0][0] == "Your kvitter password was changed" and "http://localhost:8080/reset-password\n" in got[0][1], got[:1])
liv = token("liv", "a-new-password")
status_is("liv changes it again, in Swedish", 204, "PUT", "/api/me/password",
          body={"current": "a-new-password", "password": "a-newer-password", "language": "sv"}, token=liv)
got = letters_to("liv@example.com")
check("and hears of that too, in Swedish", got and got[0][0] == "Ditt lösenord på kvitter har ändrats", got[:1])
liv = token("liv", "a-newer-password")
call("PUT", "/api/me/password", {"current": "a-newer-password", "password": "a-new-password"}, token=liv)
req("accounts/recovery")
status_is("sue gives an address", 204, "PUT", "/api/me/email", body={"email": "sue@example.com", "password": "password-sue"}, token=sue)
call("POST", "/api/email/verify", {"token": link_in(letters_to("sue@example.com")[0][1])[1]})
status_is("sue asks for a new password", 204, "POST", "/api/password-reset", body={"account": "sue"})
sue_link = link_in(letters_to("sue@example.com")[0][1])[1]
status_is("then gives another address", 204, "PUT", "/api/me/email", body={"email": "sue@example.org", "password": "password-sue"}, token=sue)
call("POST", "/api/email/verify", {"token": link_in(letters_to("sue@example.org")[0][1])[1]})
status_is("a link to the address before no longer works", 410, "PUT", "/api/password-reset", body={"token": sue_link, "password": "a-new-password"})
req("accounts/notices")
got = [s for s, _ in letters_to("sue@example.com")]
check("sue's first address was told nothing when it was confirmed, only once it was replaced",
      got.count("Your kvitter email address was changed") == 1 and got[0] == "Your kvitter email address was changed", got)
check("and the notice names it", "no longer has the email address sue@example.com" in letters_to("sue@example.com")[0][1], letters_to("sue@example.com")[:1])
status_is("sue removes her address", 204, "DELETE", "/api/me/email", body={"password": "password-sue", "language": "sv"}, token=sue)
got = letters_to("sue@example.org")
check("which hears of it, in Swedish", got and got[0][0] == "Din e-postadress på kvitter har ändrats", got[:1])
req("accounts/recovery")
status_is("mia suspends liv", 204, "PUT", "/api/moderation/users/liv/suspension", token=mia)
before = len(letters_to("liv@example.com"))
call("POST", "/api/password-reset", {"account": "liv"})
check("a suspended account gets no link", len(letters_to("liv@example.com")) == before, letters_to("liv@example.com"))
call("DELETE", "/api/moderation/users/liv/suspension", token=mia)

# Asking for an invite: anyone leaves an address and a few words; a moderator sends an invite or
# declines. nginx lets 6 through at once from one client, so they are all here, one after another.
req("accounts/asking")
status_is("a wrong address is 422", 422, "POST", "/api/invite-requests", body={"email": "zoe"})
got = call("POST", "/api/invite-requests", {"email": "zoe@example.com", "note": "x" * 281})
check("281 characters about oneself are 422", got[0] == 422 and got[1].get("code") == "request_note", got[:2])
status_is("zoe asks, in Swedish", 204, "POST", "/api/invite-requests", body={"email": " zoe@example.com ", "note": "Birder from Uppsala", "language": "sv"})
status_is("asking again is 204 too", 204, "POST", "/api/invite-requests", body={"email": "ZOE@example.com"})
status_is("yan asks", 204, "POST", "/api/invite-requests", body={"email": "yan@example.com"})
status_is("xia asks", 204, "POST", "/api/invite-requests", body={"email": "xia@example.com"})
status_is("a seventh at once from one client is 429", 429, "POST", "/api/invite-requests", body={"email": "wim@example.com"})


def asking():
    return call("GET", "/api/moderation/invite-requests", token=mia)[1]["requests"]


status_is("the requests need a sign-in", 401, "GET", "/api/moderation/invite-requests")
status_is("and a moderator", 403, "GET", "/api/moderation/invite-requests", token=sue)
got = asking()
check("a moderator sees them oldest first, each address once",
      [(r["email"], r["note"]) for r in got] == [("zoe@example.com", "Birder from Uppsala"), ("yan@example.com", ""), ("xia@example.com", "")], got)
check("a request has exactly its fields", set(got[0]) == {"id", "email", "note", "created_ms"}, got[0])
ids = {r["email"]: r["id"] for r in got}
as_postgres("update invite_requests set created_at = now() - interval '31 days' where email = 'yan@example.com'")
check("one unanswered for 30 days is gone", [r["email"] for r in asking()] == ["zoe@example.com", "xia@example.com"], asking())
status_is("declining it is 404", 404, "DELETE", "/api/moderation/invite-requests/%d" % ids["yan@example.com"], token=mia)
status_is("sending needs a moderator", 403, "POST", "/api/moderation/invite-requests/%d/invite" % ids["zoe@example.com"], token=sue)
status_is("mia sends zoe an invite", 204, "POST", "/api/moderation/invite-requests/%d/invite" % ids["zoe@example.com"], token=mia)
got = letters_to("zoe@example.com")
link = re.search(r"http://localhost:8080/sign-up#([0-9a-f]{64})", got[0][1]) if got else None
check("a letter in Swedish with an invite link", len(got) == 1 and got[0][0] == "Din inbjudan till kvitter" and link, got)
check("the request is answered", [r["email"] for r in asking()] == ["xia@example.com"], asking())
status_is("sending again is 404", 404, "POST", "/api/moderation/invite-requests/%d/invite" % ids["zoe@example.com"], token=mia)
status_is("the link makes zoe's account", 201, "POST", "/api/users", body={"invite": link.group(1) if link else "", "name": "zoe", "password": "password-zoe"})
check("an invite of the operator's: no one invited zoe", call("GET", "/api/moderation/users/zoe/invites", token=mia)[1].get("invited_by") == [],
      call("GET", "/api/moderation/users/zoe/invites", token=mia)[1])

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
req("accounts/asking")
status_is("mia declines it", 204, "DELETE", "/api/moderation/invite-requests/%d" % ids["xia@example.com"], token=mia)
check("then it is gone, and nothing was sent", asking() == [] and letters_to("xia@example.com") == [], (asking(), letters_to("xia@example.com")))

req("moderation/log")
status_is("the moderators' log is for moderators", 403, "GET", "/api/moderation/log", token=sue)
log = call("GET", "/api/moderation/log?limit=100", token=mia)[1]["actions"]
check("it is newest first, each with its fields", [a["id"] for a in log] == sorted((a["id"] for a in log), reverse=True)
      and log and set(log[0]) == {"id", "moderator", "action", "user", "note", "at_ms"}, log[:2])
kinds = {(a["moderator"], a["action"], a["user"]) for a in log}
check("it has what mia did: reports dismissed, removed and suspended over, suspensions and lifts",
      {("mia", "dismissed", "rob"), ("mia", "removed", "rob"), ("mia", "suspended", "rob"), ("mia", "lifted", "rob"),
       ("mia", "suspended", "liv")} <= kinds, sorted(kinds, key=str))
check("invite requests answered, without their addresses", ("mia", "invited", None) in kinds and ("mia", "declined", None) in kinds
      and not [a for a in log if "@" in a["note"]], [a for a in log if a["action"] in ("invited", "declined")])
asked = {(a["action"], a["note"]) for a in log}
check("and questions queued and deleted, with their texts", ("queued", "Vad åt du till fikat? / What did you have for fika?") in asked
      and ("dropped", "A question to take back") in asked, sorted(n for n in asked if n[0] in ("queued", "dropped")))
status_is("kix signs up", 201, "POST", "/api/users", body={"invite": invite(), "name": "kix", "password": "password-kix"})
call("PUT", "/api/moderation/users/kix/suspension", token=mia)
call("DELETE", "/api/moderation/users/kix/suspension", token=mia)
call("DELETE", "/api/me/account", {"password": "password-kix"}, token=token("kix", "password-kix"))
log = call("GET", "/api/moderation/log?limit=2", token=mia)[1]
check("a deleted account's name goes from it, what was done stays", [(a["action"], a["user"]) for a in log["actions"]] == [("lifted", None), ("suspended", None)]
      and log["next"] is not None, log)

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
out = subprocess.run([os.environ.get("VO", "vo"), "spec", "status", "--json", "src/main.vo"], capture_output=True, text=True)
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
