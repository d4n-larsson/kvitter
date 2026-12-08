-- A new post or repost is told on the channel posts as AUTHOR_ID:post or USER_ID:repost: the live
-- stream (GET /api/notifications/live) tells each listener whose timelines it comes in.
create function tell_posts() returns trigger language plpgsql as $$
begin
    if tg_table_name = 'posts' then
        perform pg_notify('posts', new.author_id::text || ':post');
    else
        perform pg_notify('posts', new.user_id::text || ':repost');
    end if;
    return null;
end
$$;

create trigger posts_new after insert on posts
    for each row execute function tell_posts();
create trigger reposts_new after insert on reposts
    for each row execute function tell_posts();
