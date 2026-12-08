-- When a user hid the day's question from their home page; null while it shows. Counted in the
-- moderators' statistics.
alter table users add column question_hidden_at timestamptz;
grant update (question_hidden_at) on users to kvitter;
