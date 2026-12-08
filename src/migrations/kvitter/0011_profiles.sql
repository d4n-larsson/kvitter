-- Profiles: a display name and a bio a user writes themselves ("" when none: pages show the name),
-- and an id on follows, so that followers and following are paged newest first like every list.
alter table users
    add column display_name text not null default '' check (char_length(display_name) <= 50),
    add column bio text not null default '' check (char_length(bio) <= 160);

alter table follows add column id bigserial;
create index follows_followers on follows (followee_id, id desc);
create index follows_following on follows (follower_id, id desc);

grant update (display_name, bio) on users to kvitter;
grant usage on sequence follows_id_seq to kvitter;
