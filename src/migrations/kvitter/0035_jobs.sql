-- Work for the background function that must not be lost (jobs.vo): a letter to send (kind mail,
-- the letter as JSON) or a link's page to read (preview, the link). A request adds its job in its
-- own transaction; the jobs worker takes it, notes the try first, and deletes it once done. A
-- letter's text holds its link's token until it is sent, so the backups leave this table's rows out.
create table jobs (
    id bigserial primary key,
    kind text not null check (kind in ('mail', 'preview')),
    payload text not null,
    tries int not null default 0,
    due_at timestamptz not null default now(),
    created_at timestamptz not null default now()
);
create index jobs_due on jobs (due_at);
grant select, insert, update, delete on jobs to kvitter;
grant usage on sequence jobs_id_seq to kvitter;

-- A new job wakes the jobs worker, which listens on the channel jobs.
create function tell_jobs() returns trigger language plpgsql as $$
begin
    perform pg_notify('jobs', '');
    return null;
end
$$;

create trigger jobs_new after insert on jobs
    for each statement execute function tell_jobs();
