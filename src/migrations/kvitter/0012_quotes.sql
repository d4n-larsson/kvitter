-- Quote posts: a post may quote another (quote_of), shown inside it; when the quoted post is deleted
-- the quote stays and quotes none. Its author is told (kind quote).
alter table posts add column quote_of bigint references posts (id) on delete set null;
create index posts_quotes on posts (quote_of);

alter table notifications drop constraint notifications_kind_check;
alter table notifications add constraint notifications_kind_check
    check (kind in ('reply', 'mention', 'like', 'follow', 'repost', 'quote'));
