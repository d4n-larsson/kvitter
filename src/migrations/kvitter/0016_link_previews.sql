-- Link previews: a post's first https link (posts.link), and what that page says of itself, read
-- once per address (link_previews; ok false when it could not be read, which is tried again after a
-- day).
alter table posts add column link text;

create table link_previews (
    url text primary key,
    ok boolean not null,
    title text not null default '',
    description text not null default '',
    site text not null default '',
    fetched_at timestamptz not null default now()
);

grant select, insert, update on link_previews to kvitter;
