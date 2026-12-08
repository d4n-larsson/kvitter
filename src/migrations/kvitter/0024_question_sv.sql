-- A daily question in Swedish too: shown to pages in Swedish, '' for none (they show text then).
alter table questions
    add column text_sv text not null default '' check (char_length(text_sv) <= 280);
