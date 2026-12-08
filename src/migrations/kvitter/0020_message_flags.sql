-- Flags: a direct message is checked as it is sent (src/flags.vo, messages.send). flags are its
-- signs of spam or a scam, as codes separated by spaces ('' for none); its recipient sees them. A
-- flagged message is an open report for the moderators, by no one (reporter_id null: kvitter's own
-- check), of the message (message_id), one open report per message.
alter table messages
    add column flags text not null default '';

alter table reports
    alter column reporter_id drop not null,
    add column message_id bigint references messages (id) on delete cascade,
    add check (post_id is null or message_id is null);

create unique index reports_open_message on reports (message_id)
    where resolved_at is null and message_id is not null;
