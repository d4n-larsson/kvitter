-- Replies: a kvitter may answer another. Deleting a post keeps its replies; they no longer name it.
alter table posts add column reply_to bigint references posts (id) on delete set null;

create index posts_by_reply_to on posts (reply_to, id desc);
