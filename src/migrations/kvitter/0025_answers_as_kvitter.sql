-- Answers to the daily question are kvitter: a post's question_id is the question it answers (one
-- answer an account), and its text ends with #dagensfråga. The answers of 0023 move into posts
-- (cut to fit the tag in 280 characters), and their table goes.
alter table posts add column question_id bigint references questions (id);

create unique index posts_answer_once on posts (question_id, author_id) where question_id is not null;

insert into posts (author_id, text, question_id, tags, created_at)
select user_id, left(text, 267) || ' #dagensfråga', question_id, array['dagensfråga'], created_at
from answers
order by id;

drop table answers;
