#!/usr/bin/env python3
"""Where the api's time goes, from its request records (web.request_logs) on stdin, such as
production's last 7 days:

    ssh HOST 'sudo journalctl CONTAINER_NAME=kvitter-api-1 -o cat --since -7d' | python3 tests/timings.py

Per route: requests, milliseconds at the 50th, 95th and 99th percentile, the most, and the total,
most total first. A held stream (GET /api/notifications/live) counts until it is held, not while.
Then the same for requests within a second of the one before (a page's requests at once) and the
rest, to show requests slowing each other."""
import json
import sys
from datetime import datetime


def table(title, by):
    print(f"\n{title}\n{'route':52} {'n':>6} {'p50':>5} {'p95':>5} {'p99':>5} {'max':>6} {'total s':>8}")
    for route, ms in sorted(by.items(), key=lambda kv: -sum(kv[1])):
        ms = sorted(ms)
        at = lambda q: ms[min(len(ms) - 1, int(q * len(ms)))]
        print(f"{route[:52]:52} {len(ms):6} {at(.5):5} {at(.95):5} {at(.99):5} {ms[-1]:6} {sum(ms) / 1000:8.1f}")


by, together, alone, last = {}, [], [], None
for line in sys.stdin:
    try:
        r = json.loads(line)
    except ValueError:
        continue
    if r.get("message") != "request":
        continue
    at = datetime.fromisoformat(r["time"].replace("Z", "+00:00")).timestamp()
    (together if last is not None and at - last < 1 else alone).append(r["ms"])
    last = at
    by.setdefault(r["method"] + " " + r["route"], []).append(r["ms"])
table("by route", by)
table("all requests", {"within a second of the one before": together, "the rest": alone} if together and alone else {})
