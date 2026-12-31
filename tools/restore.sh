#!/bin/sh
# Puts a copy from backups/ back in place of the database (sh tools/restore.sh backups/kvitter-...dump),
# all or nothing, with the api stopped meanwhile, then brings an older copy up to date (kvitter migrate). The backup service reads it: the copies are root's.
test -f "$1" || { echo "usage: sh tools/restore.sh backups/kvitter-...dump"; exit 2; }
docker compose stop api
docker compose exec -T backup pg_restore -d kvitter --clean --if-exists --single-transaction "/backups/$(basename "$1")"
s=$?
if [ $s = 0 ]; then docker compose run --rm -T migrate; s=$?; fi
docker compose start api
exit $s
