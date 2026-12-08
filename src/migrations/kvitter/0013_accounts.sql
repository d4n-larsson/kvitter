-- Account settings. A token counts only when it was issued at or after its account's
-- tokens_after_ms: set at sign-up, on a new password and on signing out everywhere else, in whole
-- seconds as a token's iat (accounts already here keep 0: their tokens go on). Sessions get an id and
-- the time they began, to be listed. Deleting an account deletes its notifications and messages too.
alter table users add column tokens_after_ms bigint not null default 0;
alter table users alter column tokens_after_ms set default cast(floor(extract(epoch from now())) * 1000 as bigint);

alter table sessions
    add column id bigserial,
    add column created_ms bigint not null default cast(extract(epoch from now()) * 1000 as bigint);

grant update (password_hash, tokens_after_ms) on users to kvitter;
grant delete on notifications, messages to kvitter;
grant usage on sequence sessions_id_seq to kvitter;
