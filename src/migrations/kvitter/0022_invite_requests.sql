-- Asking for an invite: someone not on kvitter leaves an email address and a few words, and a
-- moderator sends them an invite (the operator's: no inviter), mailed in the language they asked in,
-- or declines. A request is deleted when it is answered, and after 30 days unanswered (the privacy
-- policy's promise; the api deletes those whenever a request comes or is listed). One request per
-- address.
create table invite_requests (
    id bigserial primary key,
    email text not null,
    note text not null default '' check (char_length(note) <= 280),
    language text not null default 'en' check (language in ('en', 'sv')),
    created_at timestamptz not null default now()
);

create unique index invite_requests_email on invite_requests (lower(email));

grant select, insert, delete on invite_requests to kvitter;
grant usage on sequence invite_requests_id_seq to kvitter;
