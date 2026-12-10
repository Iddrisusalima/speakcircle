# Learning log

How SpeakCircle was built, one lesson at a time, with what each step taught and
what went wrong. Written while building, not afterwards.

---

## 1. Skeleton and database

- Settings come from environment variables, and every one is optional. A fresh
  clone runs with no keys: SQLite instead of PostgreSQL, the library instead of
  Gemini, password sign-in instead of Google.
- Decide what the app must remember before writing features. Four tables were enough.
- A room's `status` moves one way only: waiting, live, ended. A one-way state
  machine makes rules like "you can't join an ended call" one line each.
- `room_members` is a separate table because people and rooms are many-to-many.
  Leaving sets `left_at` instead of deleting the row, so history is kept.
- Neon gives `postgresql://` addresses; SQLAlchemy needs `postgresql+psycopg://`.
  `pool_pre_ping` tests each connection because Neon's free tier sleeps idle ones.

## 2. Sign-in

- Passwords are stored as salted PBKDF2 hashes with 200,000 rounds: slow on
  purpose, so guessing is expensive.
- A wrong password and an unknown email give the same message, so nobody can
  find out which emails have accounts.
- HTTP has no memory: a random token is stored per signed-in browser and sent as
  `Authorization: Bearer ...` on every request.
- `Depends(require_user)` protects a route in one line.
- Google sign-in: never trust the page. The server verifies Google's signature,
  that the token was made for this app, and that it has not expired.

## 3. Rooms

- Join codes skip 0/O and 1/I/L because people read them aloud.
- Every rule is checked on the server. The page hiding a button is convenience,
  not security.
- Two people taking the last seat at the same moment is a race condition.
  `with_for_update()` locks the row on PostgreSQL.
- Presence: each room poll counts as a check-in; 90 seconds of silence removes
  someone. 10 seconds was too short, because background tabs slow their timers.
- Measured: a 20-step scenario with four users, every result as expected.

## 4. AI content

- A JSON schema (`response_json_schema`) makes Gemini answer in a fixed shape the
  code can use directly.
- One example in the prompt (one-shot) noticeably improved results.
- Model output is checked before use, even with a schema.
- Every failure (no key, no network, quota, busy model, bad JSON, 15-second
  timeout) falls back to the built-in library. The user never sees an error.

## 5. The pages

- One HTML page; the part after `#` picks what to draw. Invite links work and are
  kept through sign-in.
- Polling every three seconds, redrawing only when the JSON actually changed,
  so buttons do not flicker.
- Everything typed by other people is escaped before it becomes HTML. Tested with
  a room title containing tags.

**Bugs:**
- `form.title` returned an empty string. Every element has a built-in `title`
  property that wins over the input with that name. `form.elements.title` is safe.
- The loading helper restored a button's old label after the action had set a new
  one ("Suggest another" became "Suggest a topic" again).
- The first headline echoed the wording of the demo that inspired the idea too
  closely. Rewritten in SpeakCircle's own voice.

## 6. Practice formats

- Pure logic (formats, roles, rotation) lives in its own file with no database
  or web code, so it can be tested alone.
- The server builds a different response per viewer. The interview candidate's
  response contains no panel questions at all; hiding them in the page would not
  have been enough.
- One schema serves five formats; the instructions say which fields to fill and
  `is_usable()` checks each format's needs.
- Fairness details: roles are shuffled, a late debater joins the smaller side,
  *Next candidate* follows join order so everyone gets a turn.

**Bug:** my own test for late joiners failed. The room had two seats, so the
third person was correctly refused. The app was right; the test was wrong.

## 7. Brand, clean-up, installable app

- Brand: five people around one voice. The first version, a dashed ring, looked
  like a loading spinner.
- Pillow replaces pixels when drawing with transparency instead of blending them;
  the faint ring had to be drawn on its own layer and composited.
- Marigold is too light for small text on white, so a darker `--accent-strong`
  exists for tags.
- The service worker is network first. Cache first would serve old code after
  every update. API answers are never cached.
- Ruff found 18 issues. The one worth remembering: inside `except`, use
  `raise ... from error` so the original cause is not lost.

## 8. Tests and documentation

- Each test starts from empty tables and never calls the internet.
- A fake Gemini client that raises proves the fallback works without a network.
- Numbers in the README were checked against reality before committing; two test
  counts and a line count were wrong in the first draft.
