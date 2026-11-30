# Problems

Where vo 0.7.0 or the `postgres` package (0.2.0) behaved unlike its documentation, and the
workaround used. Last, two places where SPEC.md contradicts itself or the library.

## 1. The package says to import items one by one; vo refuses that

**Expected.** `packages/postgres/client.vo` begins: "Import items one by one:
`import postgres.client.NAME;`", and the package's own `tests/notes-api` does so.

**Happened.** `error[E0215]: Imports name a module, not an item: import postgres.client;, then
client.Database.`

```vo
import postgres.client.Value;

fn main() {
    let _ = Value.null;
}
```

**Workaround.** `import postgres.client;` and `client.NAME` everywhere.

## 2. `vo doc postgres.client` finds nothing, with a message that points away from the cause

**Expected.** SPEC.md: add the package, "then read `vo doc postgres.client`". The reference says
`vo.packages` is found "like `vo.effects`" (next to the entry file or above it).

**Happened.** From the project folder, both of these fail, although `src/vo.packages` names the
package:

```text
$ vo doc postgres.client
error[T0010]: Nothing is documented as `postgres.client`; `vo doc` lists the builtins and modules.
$ vo doc src/main.vo postgres.client
error[T0010]: Nothing is documented as `postgres.client` in src/main.vo.
```

**Workaround.** `cd src && vo doc postgres.client` works: `vo doc` looks for `vo.packages` from the
current directory only, even when given an entry file.

## 3. A generic call without an expected type silently drops its effect parameter

**Expected.** The reference (Generics): type and effect arguments come from the arguments, then the
expected type; "when they cannot be inferred, annotate the variable (E0310)".

**Happened.** No E0310 at the `let`; the effect parameter is quietly taken as none, and the error
appears later, at a use, naming a type nobody wrote (`Holder[Box, uses clock]`):

```vo
record Box[D: effects] {
    f: fn() uses D;
}

record Holder[C, E: effects] {
    c: list[C];
    run: fn() uses E;
}

fn make[D: effects]() -> Holder[Box[uses D], uses clock, D] {
    return new Holder { c: new list[Box[uses D]], run: fn() {
        let _ = now_ms();
    } };
}

fn use_it[D: effects]() -> Holder[Box[uses D], uses clock, D] {
    let h = make();
    return h;
}

fn main() {
}
```

```text
main.vo:18:12: error[E0301]: Expected `Holder[Box[uses D], uses clock, D]`, found `Holder[Box, uses clock]`.
```

**Workaround.** Annotate: `let h: Holder[Box[uses D], uses clock, D] = make();` (in `api.vo`,
the policy and the browser settings, and the app in `main.vo`).

## Not the toolchain: SPEC.md

- **`bo` and `cy` are not valid names.** A name is 3 to 15 characters and `ab` must be refused, yet
  the acceptance list signs up `bo` and `cy`. The rule is kept (the database enforces it too);
  `tests/accept.py` signs up `bob` and `cyd` instead.
- **`review` cannot report nothing.** `std.security.review` always lists a browser way of signing in
  ("browsers sign in: browser (sign-in /sign-in, ...)") so that a reviewer sees its settings; the
  spec requires that way. The test pins that one line and expects nothing else.
