-- Account recovery: a user's confirmed email address (one account per address, in any case), and
-- the links mailed to confirm an address (verify) or to choose a new password (reset): only each
-- token's SHA-256 is kept, and a link goes with its account.
alter table users add column email text;
create unique index users_email on users (lower(email));

create table account_links (
    id bigserial primary key,
    user_id bigint not null references users (id) on delete cascade,
    purpose text not null check (purpose in ('verify', 'reset')),
    email text not null,
    hash text not null unique,
    created_at timestamptz not null default now(),
    expires_at timestamptz not null
);

create index account_links_by_user on account_links (user_id, purpose);

grant update (email) on users to kvitter;
grant select, insert, delete on account_links to kvitter;
grant usage on sequence account_links_id_seq to kvitter;
