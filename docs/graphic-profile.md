# kvitter: graphic profile

The rules for how kvitter looks. Everything new follows them, and a change to the look is made here
first. They are carried out in `web/style.css`, `web/logo.svg`, `web/icons.svg` and `bird` in
`web/app.js`; where those differ from this page, they are to be brought in line with it.

## The idea

A Nordic spring: spruce, lingonberry, birch and fog. Small birds, a branch, and the feel of a bird
log, where someone has noted when, who and how many. Calm surfaces, thin rules, cut corners, one
green.

## The symbol and the name

- **Symbol** (`web/logo.svg`): a bird on a branch, each one smooth outline, the bird's eye cut out.
  One colour: spruce `#0b6e4f` on light, the lighter green `#62c99f` on dark (the file switches by
  itself with `prefers-color-scheme`). It is also the pages' icon.
- **Name**: `kvitter`, always lower case, set in Instrument Serif italic, in the accent colour. Not
  translated (`translate="no"`).
- **Together**: the symbol before the name (2.75rem beside a 2.1rem name, 0.4rem between); in the
  narrow rail (700–1099px) the symbol stands above the name.
- A post is "a kvitter"; the plural is also "kvitter".

Don't recolour the symbol outside the two greens, give it an outline or a background shape, or set
the name in capitals or in another face.

## Colour

Use only these colours, by their variable, never a value of your own. Each is a variable on `:root`
with a light and a dark value (`light-dark()`). The pages follow the system's setting and have no
switch of their own.

| Variable | Light | Dark | Used for |
|---|---|---|---|
| `--ink` | `#17201c` | `#e4ebe7` | text |
| `--muted` | `#59645e` | `#9aa79f` | times, handles, counts, secondary text |
| `--line` | `#dfe4e0` | `#29332f` | rules and borders, 1px |
| `--bg` | `#f2f4f1` | `#0e1412` | the page (fog) |
| `--card` | `#ffffff` | `#151d1a` | cards, lists, bars, fields (birch) |
| `--soft` | `#e6f2ec` | `#1b2c25` | hover, my own messages, calm notices |
| `--accent` | `#0b6e4f` | `#62c99f` | links, the name, primary buttons, the current page, unread (spruce) |
| `--on-accent` | `#ffffff` | `#05231a` | text and icons on the accent |
| `--like` | `#b8203d` | `#ff7a92` | a like (lingonberry) |
| `--like-soft` | `#fbe9ed` | `#35161d` | hover behind a like |
| `--danger` | `#a4262c` | `#ff8a80` | failures, deleting, suspension |
| `--danger-soft` | `#fdecea` | `#3a1719` | behind a failure or a warning |
| `--warn` | `#a35f00` | `#f0b34a` | nearly out of characters, a flagged message's edge |
| `--focus` | `#f0a500` | `#f0a500` | the focus ring, the same in both |

Rules of use:

- One accent. Green means "kvitter", "go" and "this one"; nothing else is green.
- Red comes in two: lingonberry only for likes, `--danger` only for what fails or destroys.
- Shadows only under what floats over the page (the new-kvitter pill, menus, notices):
  `0 8px 24px rgb(0 0 0 / 0.18)`. Cards lie flat, with a rule around them.
- The backdrop of a dialog is `rgb(0 0 0 / 0.45)`.

Text must reach WCAG AA, a ratio of 4.5, against its ground in both light and dark. Check a new
pair, or a changed colour, before using it. The pairs in use:

| Pair | Light | Dark |
|---|---|---|
| ink on card | 16.7 | 14.2 |
| ink on bg | 15.1 | 15.4 |
| muted on card | 6.2 | 6.9 |
| muted on bg | 5.6 | 7.5 |
| accent on card | 6.3 | 8.5 |
| accent on bg | 5.7 | 9.2 |
| on-accent on accent | 6.3 | 8.2 |
| like on card | 6.3 | 6.9 |
| danger on danger-soft | 6.3 | 7.0 |
| warn on card | 5.0 | 9.2 |

### The birds' colours

A user's bird takes its hue from their name: one of twelve, 30° apart. From the hue:

| | Light | Dark |
|---|---|---|
| the stamp's ground | `hsl(H 45% 88%)` | `hsl(H 28% 24%)` |
| the bird | `hsl(H 50% 32%)` | `hsl(H 55% 72%)` |

These are the only colours outside the palette, and they belong to the birds alone.

## Type

Three faces, each with one job: **the grotesk reads, the serif names, the mono logs.** No fourth
face, and none of the three does another's job. All three are served from `web/fonts/` under the
SIL Open Font License.

| Face | Job | Where |
|---|---|---|
| Familjen Grotesk (400–700, italic) | reading | body text, buttons, labels, navigation |
| Instrument Serif (400, italic) | naming | `h1`, `h2`, the name kvitter |
| IBM Plex Mono (400, 500) | logging | times, @handles, counts, badges, stats, characters left, a link card's site |

Fallbacks: `system-ui, sans-serif`; `Georgia, serif`; `ui-monospace, monospace`.

Every size is one of five steps, each about 1.28 times the one before, given as variables on
`:root`; never a size of your own.

| Step | Size | Used for |
|---|---|---|
| `--title` | 2.1rem | the name, `h1`, the visitor's introduction |
| `--heading` | 1.6rem | `h2` |
| `--large` | 1.25rem | the kvitter a page is about, the box to write in, the navigation's labels, `h2` in the side column and empty lists, emoji to choose |
| `--body` | 1rem | body text |
| `--small` | 0.85rem | context lines, warnings, the footer, small notes, the log |

| What | Face | Step | Other |
|---|---|---|---|
| The name | serif italic | title | line-height 1, accent |
| `h1` | serif | title | weight 400, line-height 1.1, letter-spacing 0.005em |
| `h2` | serif | heading | the same; large in the side column and empty lists |
| Body | grotesk | body | line-height 1.45 |
| Context lines, warnings | grotesk | small | muted |
| Log (times, handles, counts) | mono | small | letter-spacing -0.01em, tabular numbers |

Weights: 400 for text, 500 for anything to press or that names someone (buttons, labels, authors,
badges), 600 only for terms in the legal pages. The serif is never bold.

Links read as links by colour in the chrome, and by an underline (offset 0.15em) inside running
text and on hover.

## Shape

- **Corners are cut, not rounded**: `--radius: 2px` on everything. The only circle is the ring that
  counts characters.
- **Rules**: 1px `--line`. A list is one card with a rule between its items, not a pile of cards.
- **The mark of "this one"**: a 3px bar of accent on an edge. Above the current page's link in the
  bottom bar, left of it in the rail, left of an unread item; 2px under the current tab. A flagged
  message has the same bar in `--warn`.
- **Focus**: 3px `--focus`, 2px off the element, on everything that takes focus.
- **Motion**: the browser's view transition between pages, and controls that answer the pointer.
  Colours change in 150ms. A button steps on hover (a plain one to soft ground with a muted rule, a
  primary or danger one 10% brighter) and presses 1px down on a click; an action or an icon button
  presses to 92%. Nothing else moves: no fades on scroll, no parallax. Under
  `prefers-reduced-motion` nothing moves at all (colours still change).

## Icons

`web/icons.svg`, after Feather (MIT): a 24 grid, drawn in line, never filled, in the colour of the
text around them (`currentColor`), stroke 1.8 with round caps and joins. 1.25rem by default, 1.6rem
in the navigation, 1rem in a context line.

The set: reply, repost, like, more, image, smile, close, home, search, bell, mail, user, write, up,
shield, bookmark, pin. Use one of these before drawing another; a new one is drawn the same way and
added to the file.

An icon fills only to say "on": a like that is given, a bookmark that is kept.

## The birds (avatars)

Each user has a bird drawn from their name (`bird` in `app.js`), the same everywhere. The name
decides the hue, which way it faces, the size of its head, how round it is, whether its tail points
up or down, and whether it has a crest. It stands on a perch.

Every bird, and every picture a user puts in its place, is cut as **a postage stamp**: a square
with a perforated edge (holes of 1.6px, every 4.8px; 2.4px on the large one).

| Size | Side | Where |
|---|---|---|
| small | 1.75rem | lists of people, the navigation (1.8rem) |
| default | 2.75rem | beside a kvitter |
| large | 4.5rem | a profile |

## Layout

One column to read, 40rem at most, in the middle. Every block in it starts at its left edge, the
footer and an empty list's line too, whatever its width; only the text inside a part (a tab, a
badge) is centred.

| Width | Navigation |
|---|---|
| under 700px | the name in a bar at the top, the links in a bar at the bottom, the write button a 3.5rem square above it at the right (not on a conversation, which has its own box; the footer keeps clear of it) |
| from 700px | a rail of icons, 4.5rem, beside the column |
| from 1100px | the rail 14rem with labels, and a column of 19rem on the other side with search, trends and people to follow |

Space comes in steps of a quarter rem; the usual ones are 0.5, 0.75 (between cards, beside a bird)
and 1rem (the edge of the page, inside a card: `0.75rem 1rem`).

A form of a few fields (signing in and up, a new password) is 26rem at most, as wide as its
fields need.

Anything to touch is at least 2.25rem, 2.5rem for a button that is only an icon, 3rem in the
navigation, and 44px on a touch screen.

## Parts

- **Button**: card ground, a rule, ink text, weight 500, `0.35rem 0.85rem`. `primary`: accent
  ground, on-accent text. `danger`: danger ground. Disabled: 45% opacity. One primary in a place:
  the action that moves on (Post, Sign in, Follow); what undoes or holds back is plain (Unfollow).
- **Field**: card ground, a rule, 0.5rem inside, the page's own type.
- **Card**: card ground, a rule, `0.75rem 1rem` inside, 0.75rem under.
- **A kvitter**: the bird at the left, then in a column the author (500, ink) with handle and time
  (mono, muted), the text, and the actions: reply, repost, like, and bookmark apart at the end.
  Actions are muted until hovered (accent on soft; a like lingonberry on its soft) or on.
- **Thread**: its posts in one card, a 2px line from each bird down to the next.
- **Quote and link card**: framed by a rule inside the post, soft on hover.
- **Composer**: a card whose rule turns accent while it is written in; a ring fills with the
  characters used, accent, then `--warn` near the end, then all `--danger` when over.
- **Badge**: mono, 500, on-accent on accent.
- **Menu and dialog**: card ground, a rule, a shadow for the menu and a backdrop for the dialog.
  What destroys is in danger red.
- **Notice**: at the bottom of the window, in the middle. A failure in danger on danger-soft; a
  thing done, calm, in ink on soft with an accent rule.
- **Profile**: the bird, the name, and beside them Message, Follow (primary until followed, then a
  plain Unfollow) and ⋯ with Mute, Report and Block (and Suspend for a moderator), as on a kvitter.
- **The visitor's introduction**: signed out, the home page starts with a card that says what
  kvitter is in a title (`h2`), one sentence of fact and that accounts come by invitation, and Sign
  in (primary).
- **Empty list**: muted, saying what would be there and how to get it.
- **Danger zone**: a card with a danger rule and a danger heading.

## Words

Write short and plain, in sentence case, with no exclamation marks. What can be pressed says what
it does ("Post", "Sign in", "Make an invite link"). A count agrees with its number ("1 follower", "2
followers"). Every text is given in English and Swedish.

## Others' marks

The footer carries the Swedish flag (`#006aa7` with a `#fecc02` cross, drawn, not an emoji) and
vo's mark (`#5e81ac`), at the size of the text. They keep their own colours.
