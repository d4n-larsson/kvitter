-- Notifications: one row per event a user is told of. A user is never told of their own doing, and
-- of each event once (liking, unliking and liking again tells once). A post's notifications go
-- with it. A user has read every notification up to notifications_seen (an id).
create table notifications (
    id bigserial primary key,
    user_id bigint not null references users (id),
    actor_id bigint not null references users (id),
    kind text not null check (kind in ('reply', 'mention', 'like', 'follow')),
    post_id bigint references posts (id) on delete cascade,
    created_at timestamptz not null default now(),
    check (user_id <> actor_id),
    check ((kind = 'follow') = (post_id is null)),
    unique nulls not distinct (user_id, actor_id, kind, post_id)
);

create index notifications_by_user on notifications (user_id, id desc);

alter table users add column notifications_seen bigint not null default 0;

grant select, insert on notifications to kvitter;
grant usage on sequence notifications_id_seq to kvitter;
grant update (notifications_seen) on users to kvitter;
