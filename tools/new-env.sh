#!/bin/sh
# Writes .env when there is none: fresh secrets, readable only by you, and development's settings
# (production edits them after, as .env.example shows). KVITTER_DB_ADMIN_PASSWORD is postgres's
# superuser, which only the db and migrate containers know; the api signs in as kvitter, which may
# only read and write the tables. Run from the repository (voke build up runs it).
set -e
test -f .env && exit 0
umask 077
printf 'KVITTER_DB_ADMIN_PASSWORD=%s\nKVITTER_DB_PASSWORD=%s\nKVITTER_TOKEN_KEY=%s\n' \
    "$(openssl rand -hex 32)" "$(openssl rand -hex 32)" "$(openssl rand -hex 32)" > .env
printf 'KVITTER_HOST=localhost\nKVITTER_URL=http://localhost:8080\nKVITTER_MAIL_FROM=kvitter@localhost\nKVITTER_SMTP_URL=smtp://mailpit:1025\n' >> .env
