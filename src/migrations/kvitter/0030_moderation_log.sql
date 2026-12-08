-- What moderators do, kept a year (store.note_action): who, what, the account it was about, a note
-- (a question's text), and when. An account deleted leaves its rows, without its name.
create table moderation_log (
    id bigserial primary key,
    moderator_id bigint references users (id) on delete set null,
    action text not null,
    user_id bigint references users (id) on delete set null,
    note text not null default '',
    at timestamptz not null default now()
);
grant select, insert, delete on moderation_log to kvitter;
grant usage on sequence moderation_log_id_seq to kvitter;
