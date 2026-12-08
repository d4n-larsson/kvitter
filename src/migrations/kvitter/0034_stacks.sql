-- A stack: posts written in a row and shown as one, swiped through (posts.vo, join_stack). stack_id
-- is the id of the stack's first post and only groups them: it stays when that post is deleted.
-- Null for a post in none.
alter table posts add column stack_id bigint;
create index posts_by_stack on posts (stack_id, id) where stack_id is not null;
grant update (stack_id) on posts to kvitter;

-- A post that joins a stack comes in no timeline of its own (the stack is listed at its first post),
-- so the live stream tells of none.
create or replace function tell_posts() returns trigger language plpgsql as $$
begin
    if tg_table_name = 'posts' then
        if new.stack_id is null then
            perform pg_notify('posts', new.author_id::text || ':post');
        end if;
    else
        perform pg_notify('posts', new.user_id::text || ':repost');
    end if;
    return null;
end
$$;
