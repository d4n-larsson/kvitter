-- Direct messages between two users. read is whether the recipient has read it (the sender sees it).
create table messages (
    id bigserial primary key,
    sender_id bigint not null references users (id),
    recipient_id bigint not null references users (id),
    text text not null check (char_length(text) between 1 and 280),
    created_at timestamptz not null default now(),
    read boolean not null default false,
    check (sender_id <> recipient_id)
);

create index messages_sent on messages (sender_id, recipient_id, id);
create index messages_received on messages (recipient_id, sender_id, id);

grant select, insert on messages to kvitter;
grant update (read) on messages to kvitter;
grant usage on sequence messages_id_seq to kvitter;
