-- What a picture shows, in its poster's words, for those who cannot see it (its alt text); '' for
-- none. Set when the picture is put on its post (images.attach).
alter table images add column description text not null default ''
    check (char_length(description) <= 1000);
grant update (description) on images to kvitter;
