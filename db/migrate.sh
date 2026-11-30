#!/bin/sh
# Brings the database up to date, as postgres's superuser (PGHOST, PGUSER, PGPASSWORD, PGDATABASE):
# the api's role kvitter with the password of .env, then every migrations/*.sql not yet in
# schema_migrations, in name order, each in one transaction with its row there.
# A migration is never edited once applied: a change is a new file.
set -eu

psql -q -v ON_ERROR_STOP=1 -v pw="$KVITTER_DB_PASSWORD" <<'SQL'
create table if not exists schema_migrations (
    name text primary key,
    applied_at timestamptz not null default now()
);
revoke all on schema_migrations from public;
select 'create role kvitter' where not exists (select from pg_roles where rolname = 'kvitter') \gexec
alter role kvitter login nosuperuser password :'pw';
SQL

for f in /migrations/*.sql; do
    name=$(basename "$f")
    applied=$(echo "select count(*) from schema_migrations where name = :'name'" | psql -tA -v ON_ERROR_STOP=1 -v name="$name")
    if [ "$applied" = "0" ]; then
        echo "applying $name"
        echo "insert into schema_migrations (name) values (:'name')" |
            psql -q -1 -v ON_ERROR_STOP=1 -v name="$name" -f "$f" -f -
    fi
done
echo "database up to date"
