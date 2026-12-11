# kvitter: a small microblogging service, written in vo

> This is the brief kvitter's first version was built from, kept for its history and for the tools
> below. What kvitter does now is `src/vo.spec`, one requirement per line, and how to change it is
> `CONTRIBUTING.md`; where this file and those differ, they are right.

You are building `kvitter`: people sign up, post short texts (a post is "a kvitter"), follow each
other, like posts and read a timeline. The service is written in the vo programming language, keeps
its data in PostgreSQL, and the whole thing starts with Docker Compose.

Everything you need is in this file and in the toolchain's own documentation. Work in this folder.

## The tools

- **vo** is `/home/dan/dev/priv/volang/build/vo` (version 0.22.0, pinned by the `vo` line of `src/vo.packages`). Put it on your `PATH` as `vo`.
  Read `vo reference` first (the whole language, about 10,000 tokens). Then read library
  documentation as you need it: `vo doc std.web`, `vo doc std.security`, `vo doc std.crypto`,
  `vo explain E0501` for any error code. Do not guess an API from memory of other languages.
- **The PostgreSQL client** is the `postgres` package. Add it once, then read `vo doc postgres.client`
  (run in `src/`: `vo doc` finds `vo.packages` from the current directory):

  ```text
  vo package src/main.vo postgres https://github.com/d4n-larsson/vo-postgres#src
  ```

  It has the names of `std.sqlite` (`sql`, `exec`, `query`, `transaction`, the column readers); the
  SQL is PostgreSQL's, parameters are `?`.
- **Models to read before writing code**, in `/home/dan/dev/priv/volang/examples/`: `secure-notes`
  (`std.web` with `std.security`: one table of access rules, tokens for programs, a session cookie
  for browsers, tests that call routes as each kind of user) and `notes-api` (routing, operation,
  health; it keeps its data with `std.sqlite`, whose names the `postgres` package shares).
- Docker with Compose, and Python 3 (standard library only) for the acceptance script.

## The parts

Three Compose services. Only `web` publishes a port, on `127.0.0.1:8080`.

| Service | Image | What it does |
|---|---|---|
| `db` | `postgres:17` | The data, on a named volume. The schema is `db/schema.sql`, mounted into `/docker-entrypoint-initdb.d/`, so the server creates it on first start. A `pg_isready` healthcheck; `api` waits for it (`depends_on: condition: service_healthy`). |
| `api` | `FROM scratch` plus one file | The vo service: a JSON API on `0.0.0.0:8080` inside the Compose network. |
| `web` | `nginx:alpine` | Serves the pages in `web/` and passes API requests on to `api`, paths unchanged. |

vo services answer JSON and leave pages to a frontend; that is why `web` exists. The api serves
HTML only for `GET /p/ID` and `GET /u/NAME`: `web/post.html` and `web/profile.html` (copied into its
image) with the head filled in for search engines and link previews (`src/pages.vo`), which also
answers `/sitemap.xml` and `/robots.txt`.

### Building the api image

`vo build src/main.vo -o build/kvitter` makes one static executable that needs no other file. The
image is:

```dockerfile
FROM scratch
COPY build/kvitter /kvitter
ENTRYPOINT ["/kvitter"]
```

The executable is built on the host, not in the image. A `Makefile` ties it together:

| Target | Does |
|---|---|
| `make up` | creates `.env` when there is none (see below), `vo build`, `docker compose up -d --build`, waits until `http://localhost:8080/health/ready` answers 200 |
| `make down` | `docker compose down` (keeps the data) |
| `make reset` | `docker compose down -v` (drops the data; needed after changing `db/schema.sql`) |
| `make test` | `vo fmt --check`, `vo check`, `vo test src/main.vo` (against development's Postgres, which it starts, on databases of the tests' own) |
| `make accept` | `make reset`, `make up`, `python3 tests/accept.py` |

### Settings and secrets

Two secrets, read from the environment, passed by Compose from `.env` (in `.gitignore`; commit a
`.env.example`): `KVITTER_DB_PASSWORD` and `KVITTER_TOKEN_KEY` (64 hexadecimal digits, the key that
signs tokens). `make up` generates both with `openssl rand -hex 32` when `.env` is missing. No secret
appears in the source, the image or the Compose file.

Everything else is a constant in the source: the database is host `db`, port `5432`, database
`kvitter`, user `kvitter`, `plain_text: true` (the connection never leaves the Compose network; the
`db` port is not published).

### The grant

`main` may use: `console` and `log`; `serve` scoped to `"0.0.0.0:8080"`; `net` scoped to `"db:5432"`;
`env` scoped to the two variable names; `entropy`, `random` and `clock` as needed. No `file` effect,
no `process`, no unscoped `net`, `serve` or `env`. `vo.effects` is committed and up to date
(`vo effects --update src/main.vo`); `./build/kvitter --vo-effects` must show exactly this grant.

## Build it in this order

1. **A walking skeleton first.** `main.vo` with one route, `GET /health/ready`, that runs `select 1`
   on the database; the three services; `make up` green. This proves the parts nobody has tried
   together yet: the executable in a `scratch` image, the name `db` resolving in it, signing in to
   `postgres:17`, nginx passing requests on. Do not write features before this works.
2. Accounts and signing in. 3. Posts. 4. Follows and the timelines. 5. Likes. 6. The pages.
   After each step: `make test`, and the acceptance script extended and passing for that step.

## Data

`db/schema.sql` is yours to write. The database, not only the code, must enforce: unique user names;
a post's text of 1 to 280 characters; one follow per pair and nobody following themselves; one like
per user and post; deleting a post deletes its likes. Counts (followers, likes) are computed with
SQL when asked for, not kept in counter columns. Passwords are stored only as
`std.crypto.hash_password` gives them. Every value reaches SQL as a `?` parameter. An operation that
writes more than one row uses `transaction`.

Times are `timestamptz` set by the database (`now()`), and JSON shows them as `created_ms`,
milliseconds since 1970 UTC.

## The API

JSON in, JSON out. Errors are `std.web`'s problem format (RFC 9457) with the status given here; use
`error_status` for kinds beside the defaults. The access rules are one `std.security` table, as in
`secure-notes`; a route no rule mentions is refused.

**Signing in.** Two ways, both from `std.security`:

- Programs: `POST /api/token` with `{"name", "password"}` answers `{"token", "expires"}`
  (`sign_in_route`, lifetime 24 hours); requests then carry `Authorization: Bearer TOKEN`.
- Browsers: `POST /sign-in` and `POST /sign-out` (`browser_routes`), a session cookie, sessions kept
  in a database table, lifetime 30 days. The pages use only this way; no token is ever kept in
  JavaScript.

A wrong name and a wrong password answer the same 401.

**Shapes.**

```json
Post:    {"id": 17, "author": "ada", "text": "hej", "created_ms": 1795262400000, "likes": 2, "liked_by_me": false}
Page:    {"posts": [Post, ...], "next": 12}
Profile: {"name": "ada", "joined_ms": 1795262400000, "posts": 3, "followers": 1, "following": 2, "followed_by_me": true}
```

`liked_by_me` and `followed_by_me` are `false` for a caller who is not signed in. A page lists posts
newest first (highest id first). `?limit=N` (default 20, 1 to 100) and `?before=ID` (only posts with a
lower id). `next` is the id to pass as `before` for the following page, or `null` when there are no
more posts.

**Routes.** "anyone" needs no sign-in; "user" answers 401 without one.

| Route | Who | Answers |
|---|---|---|
| `GET /health/live`, `GET /health/ready` | anyone | `std.web.health_routes`; ready checks the database |
| `POST /api/users` `{"name", "password"}` | anyone | 201 `{"name"}`. The name is 3 to 15 of `a-z`, `0-9`, `_` (anything else, upper case too, is 422); the password at least 8 characters (else 422); a taken name is 409 |
| `GET /api/me` | user | `{"name"}` |
| `GET /api/users/{name}` | anyone | the Profile; 404 for an unknown name |
| `GET /api/users/{name}/posts` | anyone | a Page of that user's posts; 404 for an unknown name |
| `PUT /api/users/{name}/follow` | user | 204, also when already following; 404 unknown name; 422 for yourself |
| `DELETE /api/users/{name}/follow` | user | 204, also when not following; 404 unknown name |
| `POST /api/posts` `{"text"}` | user | 201 the Post, with `Location: /api/posts/ID`. The text is trimmed of surrounding whitespace, then must be 1 to 280 characters (code points, not bytes), else 422 |
| `GET /api/posts` | anyone | a Page of everyone's posts |
| `GET /api/posts/{id}` | anyone | the Post; 404 |
| `DELETE /api/posts/{id}` | user | 204; 404 when there is none; 403 when it is someone else's |
| `PUT /api/posts/{id}/like` | user | 204, also when already liked; 404 |
| `DELETE /api/posts/{id}/like` | user | 204, also when not liked; 404 |
| `GET /api/timeline` | user | a Page of the posts by the caller and by everyone the caller follows |

Where this table says 422 and `std.web` itself refuses the input with 400, 400 is right too.

Every response carries `std.security.safe_headers` and an `X-Request-Id`; every request is one
`std.log` line.

## The pages

Plain HTML, CSS and JavaScript files in `web/`: no framework, no build step, nothing loaded from
another host. They are opened at `http://localhost:8080`.

| Page | Shows |
|---|---|
| `/` | signed in: a box to write a kvitter (with a count of characters left) and the timeline; otherwise everyone's posts and links to sign in and sign up |
| `/sign-in`, `/sign-up` | the forms; `/sign-in` posts to `POST /sign-in` as `browser_routes` expects and shows a message for `?failed=1`; signing up signs the new user in |
| `/u/NAME` | the profile, a follow or unfollow button, that user's posts |

Each post shows its author (a link to the profile), its text, when it was posted, a like button with
the count, and a delete button on your own. Lists have a "more" button that asks for the next page.
A header shows who is signed in and a sign-out button.

- Text from the API reaches the page only through `textContent` (never `innerHTML`): a kvitter of
  `<script>alert(1)</script>` shows as that text.
- A failed request shows the problem's `detail` to the user; it is never swallowed.
- Usable at a phone's width and with a keyboard alone; form fields have labels.

nginx: `GET` of the pages from `web/`; `/api/`, `/health/`, `POST /sign-in`, `POST /sign-out`,
`GET /p/ID`, `GET /u/NAME`, `GET /sitemap.xml` and `GET /robots.txt` to `api:8080` with the path, `Host`, `Origin` and cookies unchanged.

## Tests

- **`vo test src/main.vo`**: validation of names and texts as pure functions;
  the paging arithmetic; a test that compares `std.security.describe` of the application with the
  expected text (one line per route, as the table above), and one that expects `review` to report
  only the line describing the browser way of signing in. Keep database code behind functions thin enough that this covers the logic.
  End to end (the package e2e; `src/served.vo`, and the tests in `src/tests/`, which `vo test` loads
  with the program): the api's real server on a free port answers real HTTP. With a worker whose
  database connection is closed, for what comes before the database: the health checks (ready says the
  database is down), the 401s of the access rules, problems and their codes, the safe headers and
  request ids, and robots.txt. With a database of the test's own (`kvitter_test_NAME` in development's
  Postgres, published on 127.0.0.1:15432 by `compose.override.yaml`, made and migrated afresh and
  dropped after) and the server's background (`live.relay`), for what needs one: the checks moved there
  from `tests/accept.py`, a file for each area (`accounts`, `posts`, `people`, `notifications`, `live`, `search`, `images`, `pages`, `messages`, `mutes`, `profiles`, `threads`, `stacks`, `settings`, `moderation`, `suspension`, `questions`, `recovery`, `asking`, `edits` so far).
- **`tests/accept.py`**, against the running stack at `http://localhost:8080`, with `urllib` and
  tokens, one check per line printed as `ok NAME` or `FAIL NAME: got ...`, exit status 1 on any
  failure. It covers at least:
  1. sign up `ada`, `bob`, `cyd`; a taken name is 409; `Ada`, `ab` and a 7-character password are refused
  2. a wrong password and an unknown name are both 401; `/api/me` without a token is 401
  3. a text of 280 `å` is accepted, 281 refused, `"   "` refused; a posted text comes back trimmed
  4. `bob` deleting `ada`'s post is 403 and the post is still there; `ada` deleting it is 204, then 404
  5. `ada` follows `bob` twice (204, 204) and `bob`'s followers is 1; following yourself is 422;
     `ada`'s timeline has `ada`'s and `bob`'s posts and none of `cyd`'s, newest first; after
     unfollowing, none of `bob`'s
  6. 45 posts read with `limit=20` come as pages of 20, 20 and 5 with no post twice or missing, and
     the last `next` is `null`; `limit=0` and `limit=101` are refused
  7. liking twice counts once; `liked_by_me` is true for the liker and false for others; deleting a
     liked post is 204
  8. `GET /` and `GET /u/ada` answer HTML through nginx; a response has `X-Content-Type-Options`
  9. `docker compose restart api` and the posts are still there

## Not in the first version

Replies, reposts, hashtags, mentions, search, images, direct messages, notifications, editing a
post, changing a password, deleting an account, e-mail, rate limiting, HTTPS (a proxy in front
would terminate it), database migrations. The first version left them out; all of them have been
built since (`src/vo.spec`).

## When something does not work as documented

vo and the `postgres` package are young. When the toolchain, a library or the package behaves
unlike its documentation says, or an error message sent you the wrong way, do not silently work
around it: add an entry to `PROBLEMS.md` (create it when there is none) with what you expected, what happened, and the smallest
program that shows it. Then work around it and go on. Do not edit the files under the package's
folder or anything in `/home/dan/dev/priv/volang`.

## Done when

- `make test` and `make accept` pass from a fresh clone with only `vo`, Docker, `make`, `openssl`
  and Python 3 installed.
- `vo check --json src/main.vo` reports nothing; `vo fmt --check` changes nothing; `vo.effects` and
  `vo.packages` are committed; the grant is the one above.
- `README.md` says in under a page what kvitter is, how to start it, and where each part lives.
