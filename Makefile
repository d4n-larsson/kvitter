VO ?= vo
URL = http://localhost:8080
# A make within a make (make accept runs make browser, whose tests run make invite) prints only what
# its recipe prints: the link of make invite is read by the tests.
MAKEFLAGS += --no-print-directory

.PHONY: up down reset restore test spec accept browser moderator unmoderator invite

# Fresh secrets, readable only by you, and development's settings (production's: .env.example).
# KVITTER_DB_ADMIN_PASSWORD is postgres's superuser, which only the db container knows; the api signs
# in as kvitter, which may only read and write the tables.
.env:
	umask 077; printf 'KVITTER_DB_ADMIN_PASSWORD=%s\nKVITTER_DB_PASSWORD=%s\nKVITTER_TOKEN_KEY=%s\n' \
		"$$(openssl rand -hex 32)" "$$(openssl rand -hex 32)" "$$(openssl rand -hex 32)" > .env
	printf 'KVITTER_HOST=localhost\nKVITTER_URL=http://localhost:8080\nKVITTER_MAIL_FROM=kvitter@localhost\nKVITTER_SMTP_URL=smtp://mailpit:1025\n' >> .env

# The image builds the api itself, with the vo src/vo.packages names (see the Dockerfile).
up: .env
	docker compose up -d --build
	curl -fs -o /dev/null --retry 90 --retry-delay 1 --retry-all-errors $(URL)/health/ready || { echo "not ready"; exit 1; }

down: .env
	docker compose down

# Dropping the data also drops the secrets: tokens signed before the reset stop working, so a token
# of an old account never signs in as a new account of the same name.
reset: .env
	docker compose down -v
	rm -f .env

# Puts a copy from backups/ back in place of the database (make restore FILE=backups/kvitter-...dump),
# all or nothing, with the api stopped meanwhile. The backup service reads it: the copies are root's.
restore:
	@test -f "$(FILE)" || { echo "usage: make restore FILE=backups/kvitter-...dump"; exit 2; }
	docker compose stop api
	docker compose exec -T backup pg_restore -d kvitter --clean --if-exists --single-transaction \
		"/backups/$(notdir $(FILE))"; s=$$?; docker compose start api; exit $$s

# The vo tests serve the api on databases of their own in development's Postgres (src/tests/test_server.vo),
# which this starts if it is not running; one hashing passwords may take more than vo's 10 s on a slow machine.
test: .env
	$(VO) fmt --check src/*.vo src/tests/*.vo tools/*.vo
	$(VO) check src/main.vo
	$(VO) test tools/timings.vo
	docker compose up -d --wait db
	mkdir -p build
	set -a; . ./.env; set +a; $(VO) test --timeout 60 --results build/vo-tests.jsonl src/main.vo

# What the vo tests prove of src/vo.spec, on development's database. A report: make accept fails on
# any requirement tested nowhere (by the vo tests or by a test of accept/stack.spec.js).
spec: .env
	docker compose up -d --wait db
	set -a; . ./.env; set +a; $(VO) spec status --timeout 60 src/main.vo || true

accept:
	$(MAKE) reset
	$(MAKE) up
	$(MAKE) browser

# The pages in a real browser against the running stack (make up), then what only the whole stack
# shows (it restarts the api, the database, nginx and Mailpit); it signs up users of its own. Its
# last test runs the vo tests (vo spec status), on development's database. Playwright's options:
# make browser ARGS="--headed" (or --ui, --debug).
browser: node_modules
	set -a; . ./.env; set +a; VO=$(VO) npx playwright test $(ARGS)

# Playwright (package.json, its versions pinned by package-lock.json) and its Chromium, for make
# browser only.
node_modules: package.json package-lock.json
	npm ci --no-audit --no-fund
	npx playwright install chromium
	touch node_modules

# Makes the account NAME a moderator (make moderator NAME=ada), or no longer (make unmoderator):
# moderators see the reports and act on them. Done as postgres, which the api cannot.
moderator unmoderator:
	@test -n "$(NAME)" || { echo "usage: make $@ NAME=account"; exit 2; }
	@echo "update users set moderator = $(if $(filter moderator,$@),true,false) where name = :'name' returning name" | \
		docker compose exec -T db psql -U postgres -d kvitter -v ON_ERROR_STOP=1 -v name="$(NAME)" -tA | \
		grep -qx "$(NAME)" && echo "$(NAME): $@" || { echo "no account $(NAME)"; exit 1; }

# An invite of the operator's: prints a link that makes one account, once, within 14 days (kvitter is
# invite-only; those it lets in begin their chains, and each may invite 5). Done as postgres.
invite:
	@t=$$(openssl rand -hex 32); \
	echo "insert into invites (hash, expires_at) values (encode(sha256(convert_to(:'t', 'UTF8')), 'hex'), now() + interval '14 days')" | \
		docker compose exec -T db psql -U postgres -d kvitter -v ON_ERROR_STOP=1 -q -v t="$$t" && \
	echo "$$(sed -n 's/^KVITTER_URL=//p' .env)/sign-up#$$t"
