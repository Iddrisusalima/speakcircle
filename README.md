# SpeakCircle

[![CI](https://github.com/Iddrisusalima/speakcircle/actions/workflows/ci.yml/badge.svg)](https://github.com/Iddrisusalima/speakcircle/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![FastAPI](https://img.shields.io/badge/backend-FastAPI-009688.svg)](https://fastapi.tiangolo.com/)
[![Model](https://img.shields.io/badge/model-gemini--3.5--flash--lite-4285F4.svg)](https://ai.google.dev/)
[![Frontend](https://img.shields.io/badge/frontend-no%20framework-3B2A91.svg)](#three-design-decisions-worth-stating)

**Speak up, in good company.** SpeakCircle is a web app for practising spoken
communication with small groups of real people. A host picks a practice format —
debate, mock interview, pitch, storytelling or open discussion — and SpeakCircle
gives the call a structure: an agenda everyone follows, roles handed out when the
call starts, and a private role card for each person, so nobody is ever stuck
wondering what to say next. The content for each call is written by Gemini, with
a built-in library taking over whenever the model is unavailable. It installs to
a phone's home screen like an app.

This is step 1 of a four-step roadmap: rooms, formats and roles work end to end;
live audio is step 2.

---

## Table of contents

- [Demo](#demo)
- [What makes it different](#what-makes-it-different)
- [Architecture](#architecture)
  - [Components](#components)
  - [One call, end to end](#one-call-end-to-end)
  - [Three design decisions worth stating](#three-design-decisions-worth-stating)
- [Project layout](#project-layout)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Usage](#usage)
- [API](#api)
- [Deployment](#deployment)
- [Verification](#verification)
- [What I Learned](#what-i-learned)
- [Roadmap and limitations](#roadmap-and-limitations)
- [Documentation](#documentation)
- [License](#license)

---

## Demo

| Sign in | Host a call |
| --- | --- |
| ![Sign-in page](docs/screenshots/sign-in.jpg) | ![Choosing a practice format](docs/screenshots/host-a-call.jpg) |

A live debate. The host (left, desktop) was given **For**; the other person
(right, phone) was given **Against**. Each sees only their own side's arguments.

| Host view | The other side, on a phone |
| --- | --- |
| ![Debate, host view](docs/screenshots/debate-host-view.jpg) | ![Debate, other side on a phone](docs/screenshots/debate-phone-other-side.jpg) |

---

## What makes it different

Most group practice tools stop at "a room with a topic". SpeakCircle adds structure:

| Format | The prompt | Roles, handed out at start | Private card | Host button |
| --- | --- | --- | --- | --- |
| Open discussion | A question | None | — | — |
| Debate | A motion | For / Against, balanced | Your side's three arguments | Swap sides |
| Mock interview | A job | One candidate, the rest panel | Candidate: tips. Panel: five questions | Next candidate |
| Pitch | A challenge | Speaker 1, 2, 3 ... | Pitch tips | New speaking order |
| Storytelling | A story prompt | Storyteller 1, 2, 3 ... | Questions to recall a story | New speaking order |

Every call also shows **How this round works**, a short agenda, so a group of
strangers knows what to do minute by minute. People who join a live call get a
role straight away: a late debater joins the smaller side.

---

## Architecture

### Components

```text
Browser (one HTML page, plain JavaScript)
  |  fetch + Bearer token, room polled every 3 seconds
  v
FastAPI (app.py)
  |-- src/auth.py      sign-up, sign-in, Google sign-in, tokens
  |-- src/rooms.py     rooms, joining, presence, starting, roles, secret cards
  |-- src/topics.py    content for each format: Gemini first, library fallback
  |-- src/formats.py   the formats and their role rules (pure logic, no I/O)
  v
SQLAlchemy -> SQLite locally, PostgreSQL (Neon) online
```

### One call, end to end

1. The host picks **Debate** and presses *Suggest a motion*. `topics.suggest()`
   asks Gemini for a motion plus three arguments per side, in a fixed JSON
   schema, then checks the answer before using it.
2. The host creates the call. The room is stored with a six-character code; the
   host is its first member.
3. A guest joins by code, invite link or the public list. Each open room page
   asks for the room every three seconds, and that request doubles as a
   "still here" check-in.
4. The host starts the call. `formats.assign_roles()` shuffles people into For
   and Against.
5. Every poll now returns a slightly different answer per person: the room is
   the same, but `role_card` contains only that person's side.
6. *Swap sides* flips every role; the next poll shows each person their new card.

### Three design decisions worth stating

**Secrets are filtered on the server.** Interview questions belong to the panel
only. If the server sent them to everyone and the page hid them, anyone could read
them in the browser's developer tools. `room_json()` builds a different answer for
each viewer instead, and a test checks that the candidate's response contains none
of the panel's questions.

**Polling, not WebSockets.** A room changes a few times a minute, so asking every
three seconds is simple, works on any free host, and gives presence for free:
anyone silent for 90 seconds is removed. 90 rather than 10, because browsers slow
down timers in background tabs. Live audio in step 2 will use a real-time service.

**No frontend framework.** One HTML page, one stylesheet, one script. The part of
the address after `#` decides which page is drawn, so invite links like
`/#/room/W3MZR9` work, and survive signing in first. The whole interface is about
1,100 lines of HTML, CSS and JavaScript that can be read top to bottom.

---

## Project layout

```text
app.py                   FastAPI app: mounts the API, serves the page, manifest
                         and service worker

src/
  config.py              Every setting, read from environment variables
  database.py            The four tables: users, login_sessions, rooms,
                         room_members (with each person's role)
  auth.py                Salted password hashes, tokens, Continue with Google
  formats.py             The five formats, agendas, role assignment, rotation
                         and role cards. Pure functions, tested on their own
  topics.py              Content per format: Gemini with a JSON schema, the
                         built-in library, and checks on model output
  rooms.py               The room rules and routes

static/
  index.html             The page shell
  style.css              The "Ink and Marigold" brand, all colours as variables
  app.js                 Router, pages, API calls, polling
  manifest.webmanifest   Add to Home Screen: name, colours, icons
  sw.js                  Service worker: network first, offline fallback
  icons/                 The mark (SVG) and app icons (PNG)

scripts/
  make_icons.py          Draws the PNG app icons from the brand colours

tests/                   51 pytest tests, see Verification
docs/screenshots/        The images in this README
notes/learning-log.md    What each step taught, including the bugs

Dockerfile               The image Render builds and runs
render.yaml              Render Blueprint: the web service and its settings
.dockerignore            Keeps .env, data and tests out of the image
requirements.txt         Pinned dependencies
pyproject.toml           Ruff (lint and format) and pytest settings
.env.example             Template for environment variables (tracked)
.github/workflows/ci.yml CI: ruff and the test suite on Python 3.11 and 3.12
```

---

## Prerequisites

| Requirement | Details |
| --- | --- |
| **Python** | 3.11 or newer. Developed on 3.12.5. |
| **Gemini key** | Optional. Free from [Google AI Studio](https://aistudio.google.com/apikey). Without it, content comes from the built-in library. |
| **Google Client ID** | Optional. Shows *Continue with Google*. Without it, email and password sign-in still works. |
| **Database** | Optional. Set `DATABASE_URL` to a PostgreSQL database such as Neon. Without it, a local SQLite file is used. |

Every setting is optional on purpose: a fresh clone runs with no accounts at all.

---

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/Iddrisusalima/speakcircle.git
cd speakcircle
```

### 2. Create a virtual environment

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

On macOS or Linux: `source venv/bin/activate`.

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Add your keys (optional)

```powershell
Copy-Item .env.example .env
```

On macOS or Linux: `cp .env.example .env`.

Then fill in `GOOGLE_API_KEY`, `GOOGLE_CLIENT_ID` or `DATABASE_URL` in `.env`.

### 5. Run it

```bash
python app.py
```

Open http://127.0.0.1:8000.

---

## Usage

- **Warm up alone:** get a topic, pick 1 to 5 minutes, and speak until the timer ends.
- **Host a call:** pick a format, a title, public or private, 2 to 6 people, then
  let SpeakCircle suggest the prompt or write your own. Share the code or the
  invite link.
- **Join a call:** type a code, or pick from the open public calls.
- **In the call:** the host starts it once at least two people are in. Follow the
  agenda; use your role card; the host rotates roles between rounds.
- **On a phone:** open the site and choose *Add to Home Screen*.

To try a group call alone on one computer, open the app at `http://localhost:8000`
in one tab and `http://127.0.0.1:8000` in another. Browsers treat these as
different sites, so each tab keeps its own sign-in.

---

## API

All routes are under `/api` and answer JSON. Interactive docs: `/docs`.

| Method and path | Who | What |
| --- | --- | --- |
| `POST /auth/signup`, `/auth/login`, `/auth/google` | anyone | Returns a token |
| `GET /auth/me`, `POST /auth/logout` | signed in | Who am I, sign out |
| `GET /topics/options` | anyone | Formats and categories |
| `POST /topics/suggest` | signed in | Content for a format |
| `POST /rooms` | signed in | Host a call |
| `GET /rooms/public`, `/rooms/current` | signed in | Open calls, the call you are in |
| `GET /rooms/{code}` | signed in | Room and your role card; counts as a check-in |
| `POST /rooms/{code}/join`, `/leave` | signed in | Take or give up a seat |
| `POST /rooms/{code}/start`, `/roles/next`, `/topic`, `/end` | host | Run the call |

---

## Deployment

SpeakCircle runs on free tiers only: a **Render** web service built from the
`Dockerfile`, and a **Neon** PostgreSQL database. `render.yaml` describes the
service, so Render can create it in a few clicks.

1. **Database.** In [Neon](https://neon.tech), create a project and copy its
   connection string (the *direct* one, not the pooled one).
2. **Service.** In [Render](https://render.com): *New* -> *Blueprint* -> pick this
   repository. Render reads `render.yaml` and asks for the secret values.
3. **Secrets.** Paste the Neon string into `DATABASE_URL` and your Gemini key into
   `GOOGLE_API_KEY`. They live in Render's settings, never in the repository:
   `.dockerignore` keeps `.env` out of the image.
4. **Deploy.** Render builds the image and checks `/health`. Every push to `main`
   redeploys.

Without `DATABASE_URL` the app still starts, but on a local SQLite file that is
wiped whenever Render restarts the service. The free service sleeps after 15
minutes without visitors and takes about a minute to wake.

For *Continue with Google*, add the Render address as an authorised JavaScript
origin on your Google OAuth client and set `GOOGLE_CLIENT_ID`.

---

## Verification

### Automated

```bash
ruff check .
python -m pytest
```

51 tests, all passing, run against a throwaway database with no Gemini key:

| File | Covers |
| --- | --- |
| `test_formats.py` (13) | Balanced debate sides, one interview candidate, unique speaking order, late joiners, rotation giving everyone a turn, cards for host-written prompts |
| `test_auth.py` (9) | Hashed passwords, duplicate email, short password, identical error for wrong password and unknown email, tokens dying at logout |
| `test_rooms.py` (18) | Code alphabet, validation, private rooms hidden, full rooms, one room at a time, host-only actions, host leaving ends the call, silent members removed, interview questions never reaching the candidate |
| `test_topics.py` (11) | Library content usable for every format, Gemini failure falling back, malformed model output rejected |

### Manual, in the browser

| Check | Result |
| --- | --- |
| Two accounts, an invite link opened before signing in | Lands in the call after sign-up |
| Guest joins | Host's page shows them within three seconds, Start becomes available |
| Debate started | Each side's card shows only its own arguments; Swap sides flips both |
| Interview started | Candidate sees three tips, panel sees five questions; Next candidate swaps them |
| A room title containing HTML tags | Shown as plain text, not rendered |
| Both tabs idle for several minutes | The call ended on its own (presence rule) |
| Phone width, 375 px | Single column, everything usable |
| Add to Home Screen | Manifest, four icons and the service worker load; service worker active |
| Real Gemini output | Debate, interview, pitch and story content all passed the checks, 6 to 8 seconds each |

---

## What I Learned

The full notes, lesson by lesson, are in [`notes/learning-log.md`](notes/learning-log.md).

- **The server decides what each person may see.** Hiding data in the page is not
  hiding it. The interview format only works because the response is built per viewer.
- **Structured output turns a chat model into a component.** A JSON schema plus a
  check on every field means the app never shows half an answer.
- **A fallback is a feature.** Free-tier models get busy. The library means the
  Suggest button has never shown an error.
- **Rules live on the server.** The page greys out *Start* for guests, but the
  server is what refuses them (403). Anyone can send requests without the page.
- **Race conditions are real even in small apps.** Two people pressing Join for the
  last seat at once is handled with a row lock (`with_for_update`) on PostgreSQL.

### Bugs I made and fixed

- `form.title` returned an empty string: every HTML element already has a `title`
  property. Fixed with `form.elements.title`.
- A loading helper restored a button's old label after the action had already
  changed it.
- The first logo, a dashed ring, read as a loading spinner. Replaced with five
  people around a voice.

---

## Roadmap and limitations

| Step | Status |
| --- | --- |
| 1. Rooms, formats, roles, AI content, installable web app | Done |
| 2. Live group audio (LiveKit Cloud, free tier) | Next |
| 3. AI feedback after a call: transcript, clarity, filler words | Planned |
| 4. Scheduled calls, team calls, plan-based limits | Planned |

Limitations today, stated plainly:

- **No audio yet.** Groups currently meet by phone or in person and use SpeakCircle
  for the structure.
- **Host leaving ends the call.** Passing the host role on would be friendlier.
- **Polling costs a request every three seconds per person.** Fine for small groups;
  a real-time channel would scale better.
- **No moderation or reporting** for public calls yet.

---

## Documentation

| Document | What it covers |
| --- | --- |
| [`README.md`](README.md) | This file |
| [`notes/learning-log.md`](notes/learning-log.md) | Each build step, what it taught, and what went wrong |
| `/docs` on a running server | Interactive API documentation, generated by FastAPI |
| [`.env.example`](.env.example) | Every setting, all optional |

---

## License

[MIT](LICENSE)
