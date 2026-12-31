<img src="web/logo.svg" alt="kvitter's symbol: a bird on a branch" width="120">

# kvitter

A small microblogging service: people join by invitation, post short texts ("kvitter", up to 280 characters), reply
to each other's, mention each other (`@name`), tag posts (`#tag`), put a picture on a post, follow each other, like and repost posts, read a
timeline, search posts and people, send each other direct messages, mute and block each other, and are notified of replies, mentions, likes, reposts and follows. The API is written in [vo](../volang) on `std.web` and
`std.security`, the data is in PostgreSQL, and Docker Compose starts it all.

## Start it

Needs Docker with Compose, [voke](https://github.com/d4n-larsson/voke) (the build tool, built with
vo), `openssl` and `curl`; for `voke build test` and `voke build accept` `vo` on `PATH` (the version
`src/vo.packages` names, or `VO=/path/to/vo`), and for `voke build accept` (its browser tests)
Node.js 22 or later. The api's image builds itself with that vo, fetched from its release and
checked against its `SHA256SUMS`, so `voke build up` needs no vo. The tasks are in the `Vokefile`.

```sh
voke build up       # creates .env with fresh secrets, builds the api, starts the stack, waits until
                    # ready; then open http://localhost:8080
voke build          # build/kvitter, the api's executable, again only when a source changed
voke build test     # vo fmt --check, vo check, and the vo tests, each file's a step of its own, 8 at
                    # a time (starts development's database for them; among the tests, that every
                    # text of the pages has its translations); up to date at once when nothing changed
voke build spec     # which requirements of src/vo.spec the vo tests prove, from their results
voke build accept   # test, then reset, up and browser
voke build browser  # Playwright Test: the pages in headless Chromium against the running stack
                    # (accept/browser.spec.js), then what only the whole stack shows (nginx,
                    # Mailpit, restarts; accept/stack.spec.js), and that every requirement of
                    # src/vo.spec is proven by a vo test or a test of its own; the first run installs
                    # Playwright (npm ci) and downloads its Chromium (about 150 MB). ARGS=--ui to watch
voke build invite   # prints a link that makes one account: kvitter is invite-only, and each account
                    # may then invite 5 more (Settings); open it to sign up the first. Anyone may also
                    # ask for one on the sign-up page; moderators answer in Moderation, which mails it
voke build moderator NAME=ada   # makes an account a moderator (unmoderator takes it away)
voke build down     # stop (keeps the data); voke build reset also drops it (not backups/)
```

Letters (confirming an email address, choosing a new password) go to Mailpit, which keeps them in
an inbox at http://localhost:8025 instead of sending them.

## Development and production

`.env` holds each machine's secrets and settings; `sh tools/new-env.sh` writes fresh secrets and
development's settings when there is none (`voke build up` runs it). `compose.yaml` is the stack both run; `compose.override.yaml` adds Mailpit, and Docker
Compose reads it on its own. In production, set `KVITTER_HOST`, `KVITTER_URL`, `KVITTER_MAIL_FROM`,
`KVITTER_SMTP_URL`, `COMPOSE_FILE=compose.yaml` and `COMPOSE_PROFILES=https` in `.env` as
`.env.example` shows, point `KVITTER_HOST`'s DNS and `www.KVITTER_HOST`'s at the host, open ports
80 and 443, and run `docker compose up -d --build`. The `https` service (Caddy, `Caddyfile`) gets
the certificates from Let's Encrypt, keeps them renewed, sends http on to https and www on to the
bare name, and tells browsers to use only https (HSTS).

Every push and pull request runs `voke build test` and `voke build accept` on GitHub Actions
(`.github/workflows/ci.yml`); a tag `vX.Y.Z` that passes is released to production (step 5 below).

The containers log to the host's journal. The privacy policy promises the log is kept at most 30
days, so on the production host put this in `/etc/systemd/journald.conf.d/kvitter.conf` and run
`systemctl restart systemd-journald` (the setting is for the whole journal; a file is deleted when its
last entry is past 30 days, and a file a day keeps that close):

```ini
[Journal]
MaxRetentionSec=30day
MaxFileSec=1day
```

### Where the time goes

Every request's record in the journal says its route and its milliseconds. `tools/timings.vo` makes
a table of them, per route and for requests that came together (a page's requests at once) against
the rest:

```sh
ssh HOST 'sudo journalctl CONTAINER_NAME=kvitter-api-1 -o cat --since -7d' | vo run tools/timings.vo
```

The database keeps the time each statement takes (`pg_stat_statements`); a route's time less its
statements' is the api's own. The 20 that took longest, and how to start counting again:

```sh
docker compose exec -T db psql -U postgres -d kvitter -c "select calls,
  round(total_exec_time) as total_ms, round(mean_exec_time::numeric, 2) as mean_ms,
  left(regexp_replace(query, '\s+', ' ', 'g'), 120) as query
  from pg_stat_statements order by total_exec_time desc limit 20"
docker compose exec -T db psql -U postgres -d kvitter -c "select pg_stat_statements_reset()"
```

The `backup` service writes a copy of the database to `backups/` when it starts and every 24 hours
after, and deletes copies older than 30 days (which the privacy policy also promises). They are on the
same disk as the database, so in production the `offsite` service sends the newest one to Backblaze
B2 each day, encrypted with restic, and keeps them 30 days there too. `sh tools/restore.sh
backups/kvitter-...dump` puts one back in place of the database, all or nothing (`voke build restore
FILE=...` in development); on a new host, `docker compose up -d --build` first.

#### Copies off the server

Once: in Backblaze, a private bucket in EU Central and an application key that may read and write
only that bucket; in `.env`, `RESTIC_REPOSITORY` (the bucket's S3 endpoint), `B2_KEY_ID`, `B2_KEY`,
a `RESTIC_PASSWORD` and `offsite` in `COMPOSE_PROFILES` (`.env.example`). Keep the password and a
copy of `.env` off the server too: without the password the copies can't be read. Then
`docker compose up -d`, and `docker compose logs offsite` after ten minutes shows the first one.

On a new host with that `.env`, the copies come back into `backups/` with
`docker compose run --rm --entrypoint restic offsite restore latest --target /`, then
`sh tools/restore.sh backups/kvitter-...dump`. `... offsite snapshots` lists them.

### Letters that could not be sent

A letter is tried 10 times in some 17 minutes, then kept as failed for a week; the api's log says `a job
was given up`, and why. The failed ones, and how to send them again once the mail server is mended (a link
to a new password works for an hour, one to confirm an address for a day):

```sh
docker compose exec -T db psql -U postgres -d kvitter -c "select id, kind, attempts, error,
  to_timestamp(failed_ms / 1000) as failed from jobs where failed_ms is not null order by id"
docker compose exec -T db psql -U postgres -d kvitter -c "update jobs
  set failed_ms = null, attempts = 0, due_ms = 0 where failed_ms is not null"
```

### A server, step by step

Any Linux host with Docker does; kvitter runs on a small VPS (2 cores, 4 GB) with Ubuntu 26.04. CI
runs every push on ARM as well as x86, so either does.

1. **The host.** If its provider has a firewall, open TCP 80, TCP 443 and UDP 443 (HTTP/3) in it.
   Point A records of `KVITTER_HOST` and of `www.KVITTER_HOST` at its public IP.

2. **Preparing it.** `sudo sh server-init.sh` (or its contents as the host's initialization script
   at the first boot) lets http and https through iptables when the image rejects them, installs
   Docker (from Ubuntu) and the updates, turns off ssh passwords once the user has a key, sets the
   journal's 30 days (above), adds swap on a host under 2 GB, and clones kvitter into `~/kvitter`.

3. **kvitter.**

   ```sh
   cd kvitter
   sh tools/new-env.sh   # fresh secrets; then edit .env: KVITTER_HOST, KVITTER_URL, KVITTER_MAIL_FROM,
                         # KVITTER_SMTP_URL, and add COMPOSE_FILE and COMPOSE_PROFILES, as .env.example shows
   docker compose up -d --build
   curl -fsS https://KVITTER_HOST/health/ready     # from anywhere, once Caddy has its certificate
   ```

   Then `docker compose run --rm migrate invite` prints the link to make the first account (yours),
   and `docker compose run --rm migrate moderator yourname` lets it see reports and the invite chains, once you have turned on two-factor
   login in Settings (an authenticator app's code, every 12 hours). Everyone after comes by an invite from
   someone already on kvitter (Settings, 5 each), or by another `docker compose run --rm migrate invite`.
   These are the api's own commands (`src/operator.vo`), run as postgres's superuser in the `migrate`
   service: the host needs no build tool.

   Keep a copy of `.env` somewhere safe: without `KVITTER_DB_ADMIN_PASSWORD` the stack cannot sign
   in to the database volume (the api's own password is set again at every start), and a new
   `KVITTER_TOKEN_KEY` signs everyone out, and neither the letters waiting nor the moderators' two-factor
   secrets, encrypted with a key made from it, can be read. Moderators then turn two-factor login on anew,
   as one who lost their phone does, once it is off:

   ```sh
   docker compose exec -T db psql -U postgres -d kvitter -c "update users
     set totp_secret = null, totp_pending = null, totp_step = 0 where name = 'NAME'" \
     -c "delete from second_factors where name = 'NAME'"
   ```

   Mail goes through any SMTP service on port 587 or 465.

4. **Updates.** `git pull && docker compose up -d --build` builds and starts what changed (live
   streams reconnect on their own); after a change to `nginx.conf` also `docker compose restart web`,
   which reads it only when it starts. Ubuntu installs its security updates by itself
   (unattended-upgrades); `sudo reboot` now and then for a new kernel: the stack starts again with
   Docker.

5. **Releasing from GitHub.** A push to main is only tested. A release is an annotated tag, `vX.Y.Z`,
   whose message is the release's notes, a title line, a blank line and what changed
   (`git tag -a v1.2.3 -m "kvitter 1.2.3" -m "- What changed" && git push origin v1.2.3`): when its tests pass, the `deploy` job of
   `.github/workflows/ci.yml` logs in with a key of its own, which the server lets do one thing,
   run `release.sh` with the tag: fetch it, check it out and run `deploy.sh` (build and start what
   changed, restart `web` or `https` when `nginx.conf` or the `Caddyfile` changed, and fail unless
   the site is ready), then makes a GitHub release of the tag. `release.sh` refuses anything but `vX.Y.Z`. To set it up, make a key without
   a passphrase (`ssh-keygen -t ed25519 -N '' -C kvitter-deploy -f deploy`), add this line to the
   server's `~/.ssh/authorized_keys`, with the contents of `deploy.pub` at the end:

   ```
   command="cd kvitter && exec sh release.sh \"$SSH_ORIGINAL_COMMAND\"",restrict ssh-ed25519 AAAA... kvitter-deploy
   ```

   and give the repository three secrets (Settings, Secrets and variables, Actions), then delete the
   key's files. The job connects to the host's own address (behind Cloudflare, KVITTER_HOST passes
   on only http and https) and checks its key as KVITTER_HOST's:

   ```sh
   gh secret set DEPLOY_SSH_KEY < deploy
   gh secret set DEPLOY_HOST --body HOST_ADDRESS
   echo "KVITTER_HOST $(ssh HOST_ADDRESS cat /etc/ssh/ssh_host_ed25519_key.pub | cut -d' ' -f1-2)" | gh secret set DEPLOY_KNOWN_HOSTS
   ```

   The job runs as `administrator@kvitter.online` (one.com's user); change it there for another
   host.
6. **Updates.** Dependabot (`.github/dependabot.yml`) opens a pull request every Monday for each
   new version of the images in `compose.yaml` and the `Dockerfile` and of the workflow's actions;
   CI tests it, and the next tag releases it. It leaves out a new major PostgreSQL, whose data has to be
   moved by hand. The host's own packages update themselves (Ubuntu's unattended-upgrades).
7. **Cloudflare (optional).** In front of the host it takes floods that no setting on the host
   could. Add the domain to Cloudflare's free plan; of the DNS records it copies, proxy (orange) only
   `@` and `www`, and keep the mail records (MX, SPF, DKIM, Resend's `send` and `rsend`) DNS only.
   SSL/TLS "Full (strict)", "Always Use HTTPS" off (Caddy redirects, and renews its certificate over
   http); then point the domain's name servers at Cloudflare's. The `Caddyfile` takes the visitor's
   address from `CF-Connecting-IP` when a request comes from Cloudflare's ranges, so nginx's limits
   stay per visitor; the event streams send a comment every 25 seconds, within Cloudflare's 100.

## Where things are

| Path | What |
|---|---|
| `src/main.vo` | `main`: reads the two secrets, serves on `0.0.0.0:8080`; its `uses` clause is the whole grant |
| `src/api.vo` | the access rules (one table), the policy (tokens and session cookies), the route table, the access tests |
| `src/signup.vo` | signing up (`POST /api/users`): a new account, made together with taking its invite |
| `src/invites.vo` | invite-only: each user's 5 invites (`/api/me/invites`: made, listed, withdrawn; only each token's SHA-256 is kept), taking one at sign-up, and for moderators the chain of who let an account in and whom it let in (`/api/moderation/users/NAME/invites`); `users.invited_by` keeps the chain whole when an account is deleted (migration 0021) |
| `src/twofactor.vo`, `src/totp.vo` | two-factor login for moderators: the moderator role only for a token or session that gave a code of their authenticator app in the last 12 hours (`/api/me/two-factor`, `/api/me/second-factor`; TOTP, in `totp.vo`; the secrets are kept encrypted), and who is signed in (`GET /api/me`) |
| `src/accounts.vo` | account settings: a new password (`PUT /api/me/password`), the sessions one is signed in with and signing out everywhere else (`/api/me/sessions`), deleting an account with everything of it (`DELETE /api/me/account`), a copy of its data to download (`GET /api/me/export`), and when a token still counts |
| `src/recovery.vo` | account recovery: an email address confirmed by a mailed link (`/api/me/email`, `POST /api/email/verify`), and a new password by a link mailed to it (`/api/password-reset`); only each link's SHA-256 is kept, and a link works once |
| `src/packages/mail` | letters over SMTP (with STARTTLS or TLS) to the server `KVITTER_SMTP_URL` names: the package [vo-mail](https://github.com/d4n-larsson/vo-mail) |
| `src/people.vo` | profiles (display name and bio, `PUT /api/me/profile`; the pinned post, `/api/posts/ID/pin`), following, the followers and following lists, people to follow (`GET /api/me/suggestions`), finding people by name |
| `src/moderation.vo` | reports of posts and accounts (`POST /api/reports`), and what moderators do with them (`/api/moderation`): dismiss, remove the post, suspend the account and lift it; moderators are made with `kvitter moderator NAME` (`voke build moderator NAME=...`) |
| `src/overview.vo` | what moderators see of kvitter as a whole: the statistics (`/api/moderation/stats`) and the log of what moderators did in the last year (`/api/moderation/log`, written by `store.note_action`; migration 0030) |
| `src/avatars.vo` | profile pictures: set (`PUT /api/me/avatar`, made anew within 400 px), taken away, and served by name (`GET /api/users/NAME/avatar`); the bird stands in when there is none |
| `src/bookmarks.vo` | bookmarks: posts a user keeps for later (`/api/posts/ID/bookmark`, `GET /api/me/bookmarks`), seen only by them |
| `src/previews.vo` | link previews: what a post's first https link says of itself, read once per address; it fetches only https on port 443 from a public address (`http.fetch`, which checks it where it connects), at most 256 KB in 3 s, redirects checked the same way (the api's only use of the network beside the database) |
| `src/posts.vo` | posts, replies and threads (the posts above a post, `GET /api/posts/ID/ancestors`), quote posts (`quote_of`, the quoted post shown inside), likes, reposts, and what every post query reads |
| `src/stacks.vo` | stacks: posts written in a row (`stack` on `POST /api/posts`, migration 0034) that the lists show once, at the first, and the pages as one card swiped through (`stackView` in `app.js`) |
| `src/edits.vo` | editing a kvitter (`PUT /api/posts/ID`): by its author, within an hour of posting, at most 5 times; hashtags, search, the link and its preview follow the new text, and newly mentioned users are told; every earlier text stays to be seen (`GET /api/posts/ID/edits`) |
| `src/timelines.vo` | the lists of posts as pages: a user's posts and reposts, everyone's, the caller's timeline (posts and reposts in one order), a tag's posts and search; the hashtags trending in the last day (`GET /api/tags`) |
| `src/images.vo` | pictures: an upload is made anew by `std.image.fit` (JPEG or PNG, at most 1600 a side, no EXIF or other metadata), kept in the database, put on one post and served with it; its tests |
| `src/questions.vo` | the daily question: moderators queue questions (`/api/moderation/questions`), each day (Swedish time) the oldest waiting one is asked on the home page, and a user answers with a kvitter tagged #dagensfråga and #questionoftheday that names the question (`posts.question_id`), and sees the others' answers on the card once they have answered (`/api/question`; migrations 0023 to 0026); a user can hide the card, and show it again in Settings (`/api/me/question`, `users.question_hidden_at`, counted in the statistics) |
| `src/messages.vo` | direct messages: to someone who follows you or has messaged you, seen only by the two, with read receipts; each is checked as it is sent, and a flagged one is delivered with a warning to its recipient and reported to the moderators |
| `src/flags.vo` | the signs that a direct message is spam or a scam, from its text: shortened, bare-address, lookalike and disguised links, many links, and a list of words scams use (English and Swedish) to keep up to date; the same text to many people is found by `messages.vo` |
| `src/blocks.vo` | blocking (both ways: ends follows, refuses follows, messages, likes, reposts and replies) and muting, and the caller's lists of both (`/blocked`); the `hides` view filters every list |
| `src/notifications.vo` | what posting, liking and following tell others (in the same transaction), and reading notifications |
| `src/live.vo` | the live stream: unread counts and new posts for the caller's timelines (server-sent events the server holds, `std.sse.subscribe`: a stream takes no worker, up to 1,000 at once, beyond that the page polls); `relay`, the api's background function, hears the triggers of migrations 0009 and 0010 and the other channels through LISTEN on one connection, publishes to the streams, and drives the job queue |
| `src/letters.vo` | letters: a request's letter is a job (`mail`), encrypted while it waits (with a key made from `KVITTER_TOKEN_KEY`), which `send` delivers |
| `src/packages/jobs` | work in the background that must not be lost (a letter, a link's page to read): a row of `jobs` added in the request's transaction and done after it by two workers of the background function, tried 10 times in some 17 minutes, then kept as failed for a week: the package [vo-jobs](https://github.com/d4n-larsson/vo-jobs). The backups leave out its rows |
| `src/store.vo` | each worker's database connection (a new one when the database restarted, see `reconnect` in `api.vo`) and the lookups shared with `std.security` (accounts, sessions) |
| `src/vo.spec` | what kvitter must do, one requirement per line: new functionality starts here, and every test and function names the requirements it proves or implements (`@spec`) |
| `src/kvitter.vo` | the pure core: JSON shapes, reading them from rows, paging; its tests |
| `src/words.vo` | what people write: names, passwords, texts, mentions, hashtags, searches; its tests |
| `src/vo.effects`, `src/vo.packages`, `src/packages/postgres` | the effects record, the pinned PostgreSQL client |
| `src/migrations/kvitter/` | the schema as numbered migrations, carried in the api's executable and applied by the one-shot `migrate` service (the api's image as `kvitter migrate`, `migrate` in `store.vo`) as postgres's superuser on every `docker compose up` before the api starts, each noted in `vo_migrations`; a change is a new file, never an edit of an applied one |
| `web/` | the pages (plain HTML, CSS, JS), served by nginx; light and dark by the system setting; navigation as a bar at the bottom of a phone, a rail beside the page from 700px, and a column with search and people to follow from 1100px; each user's bird is drawn from their name (`bird` in `app.js`); icons in `icons.svg` (after Feather, MIT); the symbol, a bird on a branch, in `logo.svg`, also the pages' icon; the fonts in `fonts/` (SIL OFL, each with its `OFL-*.txt`): Familjen Grotesk for text, Instrument Serif for names and headings, IBM Plex Mono for times, names and counts; each user's bird is a postage stamp; in Swedish or English (the language chosen in Settings or the footer, kept in the browser, else the browser's own when it is Swedish, else English): `languages.js` holds each language's text by its English, and `t` in `app.js` puts a text and the page's own text in the page's language; the api's own problems carry a code (`err("unprocessable[text_length]: …")`), and `problems` in `app.js` gives the page's text for each |
| `nginx.conf` | pages from `web/` (with CSP and framing headers, and `Cache-Control: no-cache` so a browser checks each file again and never mixes versions; `img-src` also allows `blob:` for the preview of a picture before it is posted); `/api/`, `/health/`, `POST /sign-in`, `POST /sign-out` to the api, whose address nginx asks Docker's DNS for every 2 s (so every container of `docker compose up --scale api=N` gets requests, and a recreated one is found); a rate limit on the routes that check a password (`/api/token`, `/sign-in`, `/api/me/password`, `/api/me/account`; the api itself lets an account write at most 30 posts and 30 messages in 10 minutes); uploads up to 5 MB on `/api/images` |
| `compose.yaml`, `Dockerfile` | `db`, `api` (built in the image by the vo `src/vo.packages` names; `FROM scratch` plus the executable and the authorities https certificates are checked against, from Alpine), `web` (the pages on 127.0.0.1:8080; `nginx.conf` is a template for `KVITTER_HOST`), `https` (production only, `COMPOSE_PROFILES=https`: Caddy on 80 and 443, see `Caddyfile`), `backup` (a daily copy of the database in `backups/`, kept 30 days), `offsite` (production only, `COMPOSE_PROFILES=...,offsite`: that copy to Backblaze B2 with restic) |
| `.github/workflows/ci.yml` | `voke build test` and `voke build accept` on every push and pull request, on x86 and ARM (voke 0.5.3, downloaded from its release) |
| `server-init.sh` | a production host on Ubuntu 24.04 or later: the firewall, Docker, the journal's 30 days, swap when memory is small, kvitter cloned (an instance's initialization script, or run with sudo) |
| `release.sh` | production's release of a tag `vX.Y.Z`, the deploy key's only command: the tag fetched and checked out, then `deploy.sh` |
| `deploy.sh` | production's deploy of what is checked out: build and start what changed, restart web or https for a changed config, wait until ready (`release.sh` runs it) |
| `compose.override.yaml` | development only: `mailpit` (the mail server, its inbox on 127.0.0.1:8025) |
| `CONTRIBUTING.md` | how to set up, make a change (the requirement in `src/vo.spec` first), and how the code is written |
| `SECURITY.md` | how to report a security problem (privately, to kontakt@kvitter.online), and what is in scope |
| `src/tests/` (with `test_server.vo` and `test_mail.vo`, the helpers they share) | the vo tests of the api over HTTP, each on a database of its own, run by `voke build test` (CONTRIBUTING, "Tests") |
| `accept/browser.spec.js`, `accept/stack.spec.js` | the acceptance tests, run by `voke build accept`: Playwright Test (`playwright.config.js`, `package.json`): the pages in a real browser, as two people: signing up, posting (text stays text, pictures, the 280 limit, the emoji picker), following, liking, reposting, quoting, stacks, bookmarking, pinning, muting, replying (and replies to replies, with the thread above), notifications, tags, search (words, -word, phrases, people, #tags, trending), profiles (display name, bio, picture, counts, followers and following, signing out), editing (5 times at most, within the hour), deleting, messages, reporting, blocking, moderation (removing, dismissing, suspending and lifting), a wrong password, the language, the settings (password, sessions, email address confirmed through Mailpit, deleting the account), and the live bell, inbox and timeline; fails on any script error. Then (`stack.spec.js`) the stack over HTTP: the real pages and nginx's headers and limits, the operator's commands (`kvitter moderator`, `kvitter invite`), link previews, Mailpit, restarts; last, that every requirement is proven somewhere |
| `Vokefile` | the build and the tasks, for [voke](https://github.com/d4n-larsson/voke): `build/kvitter` when a source changed, and up, down, reset, test, spec, accept, browser, invite, moderator, restore |
| `src/operator.vo` | what the operator does as postgres's superuser, `kvitter migrate`, `invite`, `moderator NAME`, `unmoderator NAME`, run in the `migrate` service (`docker compose run --rm migrate invite`) |
| `tools/new-env.sh`, `tools/restore.sh` | a fresh `.env` when there is none; a copy from `backups/` back in place of the database |
| `tools/timings.vo` | where the api's time goes: its request records from the journal as a table per route (README, "Where the time goes") |

Programs sign in with `POST /api/token` and send `Authorization: Bearer TOKEN`; the pages sign in
with the `POST /sign-in` form and a session cookie. The secrets live only in `.env` (mode 600, see `.env.example`):
`KVITTER_DB_PASSWORD` and `KVITTER_TOKEN_KEY` for the api and `migrate`, and `KVITTER_DB_ADMIN_PASSWORD` for
postgres's superuser, which only the `db`, `migrate` and `backup` containers see. The api signs in as `kvitter`, which may
only read and write rows (`kvitter migrate` makes it; each migration grants on its tables). `voke build reset` drops the secrets with the data.

## Licence

kvitter is under the MIT licence (`LICENSE`). Inside it, what others made keeps its own: the fonts
in `web/fonts/` are under the SIL Open Font License (each with its `OFL-*.txt`), the icons in
`web/icons.svg` are drawn after Feather (MIT), and `src/packages/` holds vo-postgres, vo-mail and vo-jobs
(MIT).
