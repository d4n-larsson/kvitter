-- kvitter's tables and what the api's role may do with them.
-- "if not exists": databases made before migrations already have these tables, and take this
-- migration as applied without change.

create table if not exists users (
    id bigserial primary key,
    name text not null unique check (name ~ '^[a-z0-9_]{3,15}$'),
    password_hash text not null,
    created_at timestamptz not null default now()
);

create table if not exists posts (
    id bigserial primary key,
    author_id bigint not null references users (id),
    text text not null check (char_length(text) between 1 and 280),
    created_at timestamptz not null default now()
);

create index if not exists posts_by_author on posts (author_id, id desc);

create table if not exists follows (
    follower_id bigint not null references users (id),
    followee_id bigint not null references users (id),
    primary key (follower_id, followee_id),
    check (follower_id <> followee_id)
);

create index if not exists follows_by_followee on follows (followee_id);

create table if not exists likes (
    user_id bigint not null references users (id),
    post_id bigint not null references posts (id) on delete cascade,
    primary key (user_id, post_id)
);

create index if not exists likes_by_post on likes (post_id);

-- Browser sessions (std.security.Session): key is the hash of the cookie's value.
create table if not exists sessions (
    key text primary key,
    name text not null references users (name),
    expires_ms bigint not null
);

grant select, insert, delete on users, posts, follows, likes, sessions to kvitter;
grant usage on all sequences in schema public to kvitter;
