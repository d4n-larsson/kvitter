-- The daily question: moderators keep a queue of questions, and each day (in Swedish time) the
-- oldest waiting one becomes the day's, the first time anyone asks for it (its day set then). An
-- account answers a day's question once; the answers are seen only by those who have answered.
create table questions (
    id bigserial primary key,
    text text not null check (char_length(text) between 1 and 280),
    day date unique,
    created_at timestamptz not null default now()
);

create table answers (
    id bigserial primary key,
    question_id bigint not null references questions (id),
    user_id bigint not null references users (id) on delete cascade,
    text text not null check (char_length(text) between 1 and 280),
    created_at timestamptz not null default now(),
    unique (question_id, user_id)
);

grant select, insert, delete on questions, answers to kvitter;
grant update (day) on questions to kvitter;
grant usage on sequence questions_id_seq, answers_id_seq to kvitter;
