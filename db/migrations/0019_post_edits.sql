-- Editing a kvitter: its author may change the text within an hour of posting, at most 5 times.
-- edited_at is when the text last changed (null: never); post_edits keeps each text the post had
-- before, with when that text was written, and goes with its post.
alter table posts add column edited_at timestamptz;

create table post_edits (
    id bigserial primary key,
    post_id bigint not null references posts (id) on delete cascade,
    text text not null,
    created_at timestamptz not null
);

create index post_edits_by_post on post_edits (post_id, id);

grant update (text, tags, link, edited_at) on posts to kvitter;
grant select, insert on post_edits to kvitter;
grant usage on sequence post_edits_id_seq to kvitter;
