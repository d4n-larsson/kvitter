-- The table jobs as the package vo-jobs has it (src/packages/jobs, its jobs.sql), in place, so that
-- the jobs waiting keep their place: when a job is due in ms, and why and when it was given up.
-- The package itself wakes the worker (its channel is vo_jobs). due_ms has a default for the api
-- still running during the upgrade, which does not name it.
drop trigger jobs_new on jobs;
drop function tell_jobs();
drop index jobs_due;
alter table jobs rename column tries to attempts;
alter table jobs
    add column due_ms bigint not null default (extract(epoch from clock_timestamp()) * 1000)::bigint,
    add column failed_ms bigint,
    add column error text not null default '',
    drop column due_at,
    drop column created_at;
create index jobs_due on jobs (due_ms, id) where failed_ms is null;
