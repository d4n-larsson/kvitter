-- Bookmarks: the posts a user keeps for later, seen only by them, newest kept first (id). And an
-- index on when posts were made, for the hashtags trending in the last day.
create table bookmarks (
    id bigserial primary key,
    user_id bigint not null references users (id) on delete cascade,
    post_id bigint not null references posts (id) on delete cascade,
    unique (user_id, post_id)
);

create index bookmarks_by_user on bookmarks (user_id, id desc);
create index posts_recent on posts (created_at);

grant select, insert, delete on bookmarks to kvitter;
grant usage on sequence bookmarks_id_seq to kvitter;
