# Contributing

Thank you for wanting to help. kvitter is small and run by one person, so a short note before a big
change (an issue saying what and why) saves us both work. Small fixes can go straight to a pull
request.

A security problem is not an issue or a pull request: see [SECURITY.md](SECURITY.md).

## Getting set up

You need Docker with Compose, [voke](https://github.com/d4n-larsson/voke) (the build tool, 0.1.0 or later: on x86-64 its [release](https://github.com/d4n-larsson/voke/releases/latest)'s `voke-linux-x86_64`, else `vo build src/main.vo -o voke` in its repository; on your `PATH` as `voke`), `openssl`, `curl`, Node.js 22 or later (for the browser tests), and `vo`, the language kvitter is written
in, at the version the `vo` line of `src/vo.packages` names. Take `vo-linux-x86_64` or
`vo-linux-aarch64` from that [release](https://github.com/d4n-larsson/volang/releases), check it
against the release's `SHA256SUMS`, and put it on your `PATH` as `vo`. Then:

```sh
voke build up      # the whole stack on http://localhost:8080, with Mailpit's inbox on :8025
voke build invite  # a link that makes the first account
```

The README says what each part is and where it lives. `vo reference` is the whole language;
`vo doc std.web` (and any other package) and `vo explain CODE` for an error are the rest. Read them
rather than guessing from other languages: vo is not Go or Rust.

## Making a change

1. **Start in `src/vo.spec`.** New behaviour is a new or changed requirement there first, one line
   each. The tests and functions that prove or implement it name it with `@spec("...")`, and
   `voke build accept` fails on a requirement nothing tests.
2. **Write the code.**
   - Server: `src/*.vo`.
   - Schema: a new file in `src/migrations/kvitter/`, numbered after the last, never an edit of one that has run.
   - Pages: `web/`.
3. **Test it** (see Tests, below).
   - `voke build test` runs the formatter check, the type and effect check and the vo tests. The vo
     tests need Docker: it starts development's database for them.
   - `voke build accept` resets the local stack, then runs the acceptance tests.
   - CI runs both on every pull request, on x86 and ARM.
4. **Open a pull request** that says what changes for the people using kvitter, and why.

## Tests

Two kinds, in two places:

| | `src/tests/` (and a module's own tests, beside its code) | `accept/` |
|---|---|---|
| What | vo tests: the api's real server over HTTP, each test on a database of its own (`src/tests/test_server.vo`) | Playwright Test: the pages in Chromium (`browser.spec.js`), then what only the whole running stack shows: nginx, Mailpit, restarts (`stack.spec.js`) |
| Run by | `voke build test`: no stack, seconds a test | `voke build accept` (`voke build browser` against a stack already up): minutes |
| Language | vo | JavaScript |

A test of what the api does belongs in `src/tests/`, where vo loads it (the folder beside
`src/main.vo`; its name is vo's). `accept/` is for what needs a browser or the whole stack. What the
vo tests share is a module there too, imported as `import tests.test_server;` (the program's own
code cannot import one); a function in `src/tests/` may check its steps with `expect`, so a setup
fails at the step that broke.
`tools/` holds no tests: `tools/timings.vo` reads production's request log (README, "Where the time
goes").

`voke build test` runs each file's vo tests as a step of its own, 8 at a time (`-j`), beside the
formatter and `vo check`; a test therefore names a database no other test uses
(`with_database("NAME", ...)`). What did not change (the sources, `web/`, and vo itself, through `build/kvitter`) is not run again: with no change, it is up to date
at once; after a failure, only what failed and what waited on it runs. `rm -rf .voke` runs everything.

## How the code is written

- **Effects are the grant.** When a function's effects change, `vo check` says so. Run
  `vo effects --update src/main.vo` and read the diff of `src/vo.effects` in your pull request: a
  function that suddenly gains `net` or `file` is something to explain.
- **SQL** goes in multi-line backtick strings, a clause a line. Every value is a `?` parameter, and
  nothing a user sends is ever joined into SQL text.
- **Every route** has its rule in `rules()` in `src/api.vo`, and its handler checks who is asking
  (`security.require_user`). Ownership belongs in the `where` clause, not only in the handler.
- **The pages** are plain JavaScript in classic scripts: no build step, no framework, no new
  dependency. Also:
  - Build the DOM with `el()` and `textContent`; never `innerHTML`, `eval`, inline scripts or
    inline handlers.
  - Encode every path segment with `encodeURIComponent`.
  - User text becomes a link only for http and https, with `rel="noopener noreferrer nofollow ugc"`.
  - The CSP in `nginx.conf` stays strict: a change that needs it loosened is the wrong change.
  - Vendored code is pinned with its hash.
- **Every text on a page** is in Swedish and English in `web/languages.js`; a vo test
  (`src/tests/languages.vo`) fails on one that is missing.
- **Comments** say what the code is for, in plain sentences. A deliberate shortcut with a known
  limit gets a `ponytail:` comment naming the limit and what to do when it is reached.
- **Files** stay at 400 code lines or fewer (`vo check` warns above that); split one concept per module.
- `vo fmt src/*.vo` formats; `voke build test` fails on anything unformatted.

## Commits

The first line says what kvitter does now, as a sentence about its behaviour. For example: "An
answer to the daily question is tagged #questionoftheday beside #dagensfråga". The body says why,
when that is not obvious. One change per commit.

Changes come in through pull requests, which the maintainer merges. kvitter.online gets them when
the maintainer tags a release, `vX.Y.Z`.

## Licence

kvitter is under the MIT licence ([LICENSE](LICENSE)). By contributing you agree that your work is
under it too.
