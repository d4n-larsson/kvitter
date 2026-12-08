-- Whenever a user's unread counts may change, the channel unread hears the user's id: the live
-- stream (GET /api/notifications/live) listens and counts again. A notification comes or goes, a
-- user reads notifications, a message comes or is read, a mute or a block changes what hides.
create function tell_unread() returns trigger language plpgsql as $$
declare
    r record;
begin
    if tg_op = 'DELETE' then
        r := old;
    else
        r := new;
    end if;
    if tg_table_name = 'notifications' then
        perform pg_notify('unread', r.user_id::text);
    elsif tg_table_name = 'users' then
        perform pg_notify('unread', r.id::text);
    elsif tg_table_name = 'messages' then
        perform pg_notify('unread', r.recipient_id::text);
    elsif tg_table_name = 'mutes' then
        perform pg_notify('unread', r.muter_id::text);
    else
        perform pg_notify('unread', r.blocker_id::text);
        perform pg_notify('unread', r.blocked_id::text);
    end if;
    return null;
end
$$;

create trigger notifications_unread after insert or delete on notifications
    for each row execute function tell_unread();
create trigger users_unread after update of notifications_seen on users
    for each row execute function tell_unread();
create trigger messages_unread after insert or update of read on messages
    for each row execute function tell_unread();
create trigger mutes_unread after insert or delete on mutes
    for each row execute function tell_unread();
create trigger blocks_unread after insert or delete on blocks
    for each row execute function tell_unread();
