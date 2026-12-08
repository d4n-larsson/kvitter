-- Moderation. Moderators (made with `make moderator NAME=...`) see the open reports and act on
-- them. A suspended account cannot sign in, and its posts, reposts and doings are hidden from
-- everyone. A report is of an account, or of one of its posts: post_id and the text it had then
-- (kept when the post is deleted, so that a moderator sees what was reported); a reporter has one
-- open report of a target at a time.
alter table users
    add column moderator boolean not null default false,
    add column suspended boolean not null default false;

create table reports (
    id bigserial primary key,
    reporter_id bigint not null references users (id) on delete cascade,
    user_id bigint not null references users (id) on delete cascade,
    post_id bigint,
    post_text text,
    reason text not null check (reason in ('spam', 'abuse', 'other')),
    note text not null default '' check (char_length(note) <= 500),
    created_at timestamptz not null default now(),
    resolution text check (resolution in ('dismissed', 'removed', 'suspended')),
    resolved_by bigint references users (id) on delete set null,
    resolved_at timestamptz,
    check (reporter_id <> user_id),
    check ((resolution is null) = (resolved_at is null)),
    check ((post_id is null) = (post_text is null))
);

create unique index reports_open_once on reports (reporter_id, user_id, coalesce(post_id, 0))
    where resolved_at is null;
create index reports_open on reports (id desc) where resolved_at is null;
create index reports_of_user on reports (user_id) where resolved_at is null;

grant select, insert on reports to kvitter;
grant update (resolution, resolved_by, resolved_at) on reports to kvitter;
grant usage on sequence reports_id_seq to kvitter;
grant update (suspended) on users to kvitter;
