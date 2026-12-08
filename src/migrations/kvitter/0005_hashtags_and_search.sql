-- Hashtags and search. A post's tags (words.hashtags, in lower case) are kept with it when it is
-- written; the posts from before are tagged here with the same pattern. Search reads the words of
-- the text in the 'simple' configuration: any language, no stemming.
alter table posts add column tags text[] not null default '{}';

update posts set tags = array(
    select distinct lower(m[2])
    from regexp_matches(
        text,
        '(^|[^A-Za-z0-9_&À-ÖØ-öø-ÿ])#([0-9_]*[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-z0-9_À-ÖØ-öø-ÿ]*)',
        'g'
    ) as m
    where char_length(m[2]) <= 50
);

create index posts_by_tag on posts using gin (tags);

create index posts_by_words on posts using gin (to_tsvector('simple', text));
