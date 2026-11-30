-- A user's picture (avatar_id: an image of theirs on no post; the bird when none) and the post they
-- pin to the top of their profile (pinned_id: one of their own; none again when it is deleted).
alter table users
    add column avatar_id bigint references images (id) on delete set null,
    add column pinned_id bigint references posts (id) on delete set null;

grant update (avatar_id, pinned_id) on users to kvitter;
