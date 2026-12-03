-- A daily question in English, Swedish or both: either text may be '', not both.
alter table questions
    drop constraint questions_text_check,
    add constraint questions_text_check check (char_length(text) <= 280 and (text <> '' or text_sv <> ''));
