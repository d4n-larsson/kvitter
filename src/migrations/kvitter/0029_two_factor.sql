-- Two-factor login for moderators (src/twofactor.vo): an account's authenticator secret (base32),
-- the one waiting for its first code, and the step of the last code taken (each counts once).
alter table users
    add column totp_secret text,
    add column totp_pending text,
    add column totp_step bigint not null default 0;
grant update (totp_secret, totp_pending, totp_step) on users to kvitter;

-- The credentials (a token's or a session cookie's SHA-256) a code made a moderator's, until when.
create table second_factors (
    credential text primary key,
    name text not null references users (name) on delete cascade,
    until timestamptz not null
);
grant select, insert, update, delete on second_factors to kvitter;
