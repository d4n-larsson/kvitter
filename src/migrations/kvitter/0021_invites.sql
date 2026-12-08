-- Invite-only sign-up. An account is made with an invite: a link one user hands to one person, or
-- the operator's (make invite: no inviter). Only each token's SHA-256 is kept; an invite works once,
-- for 14 days. users.invited_by is the chain of who let each account in (null: the operator, or an
-- account from before invites). When an account is deleted, those it invited go on to its own
-- inviter, so the chain stays whole without the person.
alter table users add column invited_by bigint references users (id) on delete set null;
create index users_invited_by on users (invited_by);

create table invites (
    id bigserial primary key,
    inviter_id bigint references users (id) on delete cascade,
    hash text not null unique,
    created_at timestamptz not null default now(),
    expires_at timestamptz not null,
    used_at timestamptz,
    used_by bigint references users (id) on delete set null
);

create index invites_by_inviter on invites (inviter_id);

-- As its owner (postgres): the api may not change invited_by itself.
create function keep_invite_chain() returns trigger language plpgsql security definer
    set search_path = public as $$
begin
    update users set invited_by = old.invited_by where invited_by = old.id;
    return old;
end
$$;

create trigger users_keep_invite_chain before delete on users
    for each row execute function keep_invite_chain();

grant select, insert, delete on invites to kvitter;
grant update (used_at, used_by) on invites to kvitter;
grant usage on sequence invites_id_seq to kvitter;
