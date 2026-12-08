#!/bin/sh
# Production's deploy of what is checked out, run on the server by release.sh once it has checked out
# a tag (the deploy job of .github/workflows/ci.yml runs that over ssh, with a key that may do
# nothing else: README, "Releasing from GitHub"). It
# builds and starts what changed, restarts web or https when nginx.conf or the Caddyfile changed
# (they read those only when they start), and fails unless the site is ready within two minutes.
# BEFORE is the commit the pull started from (default: the one before HEAD).
set -eu
cd "$(dirname "$0")"
before=${BEFORE:-HEAD~1}
docker compose up -d --build --remove-orphans
changed() { ! git diff --quiet "$before" HEAD -- "$1"; }
if changed nginx.conf; then docker compose restart web; fi
if changed Caddyfile; then docker compose restart https; fi
for _ in $(seq 60); do
    if curl -fsS -o /dev/null http://127.0.0.1:8080/health/ready; then
        git log --oneline -1
        exit 0
    fi
    sleep 2
done
echo "not ready after two minutes" >&2
docker compose ps >&2
exit 1
