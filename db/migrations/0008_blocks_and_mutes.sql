-- Blocking and muting. hides says whose posts and doings a viewer does not see: those they muted,
-- those they blocked and those who blocked them.
create table blocks (
    blocker_id bigint not null references users (id),
    blocked_id bigint not null references users (id),
    primary key (blocker_id, blocked_id),
    check (blocker_id <> blocked_id)
);

create table mutes (
    muter_id bigint not null references users (id),
    muted_id bigint not null references users (id),
    primary key (muter_id, muted_id),
    check (muter_id <> muted_id)
);

create index blocks_blocked on blocks (blocked_id);

create view hides (viewer_id, author_id) as
    select muter_id, muted_id from mutes
    union all select blocker_id, blocked_id from blocks
    union all select blocked_id, blocker_id from blocks;

grant select, insert, delete on blocks, mutes to kvitter;
grant select on hides to kvitter;
