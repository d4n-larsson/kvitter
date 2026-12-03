-- Each wrong password given for an account, kept 15 minutes: 10 of them and the account takes no
-- sign-in until they are older (store.find_account).
create table sign_in_failures (
    name text not null references users (name) on delete cascade,
    at timestamptz not null default now()
);
create index sign_in_failures_name_at on sign_in_failures (name, at);
grant select, insert, delete on sign_in_failures to kvitter;
