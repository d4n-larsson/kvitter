-- Images: a picture is uploaded first (post_id null), then put on one post of its uploader's. It goes
-- with its post; one never put on a post is deleted a day later (images.upload).
create table images (
    id bigserial primary key,
    owner_id bigint not null references users (id) on delete cascade,
    post_id bigint unique references posts (id) on delete cascade,
    type text not null check (type in ('image/jpeg', 'image/png')),
    data bytea not null,
    created_at timestamptz not null default now()
);

create index images_unused on images (created_at) where post_id is null;

grant select, insert, delete on images to kvitter;
grant update (post_id) on images to kvitter;
grant usage on sequence images_id_seq to kvitter;
