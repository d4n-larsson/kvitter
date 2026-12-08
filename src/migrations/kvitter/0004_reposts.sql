-- Reposts: a user passes a post on to their followers, once. A repost takes its id from the posts'
-- sequence, so posts and reposts share one order and a timeline pages through both by `before`.
-- A post's reposts go with it.
create table reposts (
    id bigint primary key default nextval('posts_id_seq'),
    user_id bigint not null references users (id),
    post_id bigint not null references posts (id) on delete cascade,
    created_at timestamptz not null default now(),
    unique (user_id, post_id)
);

create index reposts_by_user on reposts (user_id, id desc);

create index reposts_by_post on reposts (post_id);

alter table notifications drop constraint notifications_kind_check;

alter table notifications add constraint notifications_kind_check
    check (kind in ('reply', 'mention', 'like', 'follow', 'repost'));

grant select, insert, delete on reposts to kvitter;
