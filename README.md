# Touge

**Built by [Amrit](https://github.com/AmritVenkat).**

A personal AI agent that runs on your laptop as a background service. It knows your
projects, goals and schedule, checks your mail, GitHub, LeetCode and the web, and asks
**yes or no** before changing anything. Every step it takes is logged and visible live.

> **Status: v1.0, all 7 phases done.** Daemon, live event log, chat, key pool and model
> router, memory, projects, file search, GitHub / LeetCode / Gmail / Calendar / Tasks,
> hackathon scout, Yes/No inbox, phone alerts and buttons, cloud watcher, floating robot,
> push-to-talk voice, focus timers and `touge doctor`.

![Touge's moods](docs/robot-moods.png)

## What chat can do

- Answers with live data: GitHub, LeetCode, mail, calendar, tasks, fitness, your projects and
  files, its own card inbox, and the web. "Any hackathon emails in my college mail this week?"
  lists the mails themselves; web search is not used when mail or files are in the answer.
- Controls Touge itself, right away: focus mode and timers, local-only on/off, run a saved
  recipe, schedule / pause / resume / delete recurring jobs, answer a card ("approve card 12",
  "say no to <title>"), play/pause, next/previous track, volume, mute, lock. If two cards or jobs
  match, it lists them and does nothing. Recipes and jobs can't trigger these.
- Proposes everything else as a Yes/No card (tasks, events, tidying a folder). Dates like
  "friday" or "25 dec" are worked out on the laptop, not by the model.

## Quick start

```powershell
git clone https://github.com/AmritVenkat/amrit; cd amrit
powershell -ExecutionPolicy Bypass -File .\install.ps1
touge keys add groq      # paste a free key from console.groq.com (hidden input)
touge start             # daemon + robot + Ollama; `touge stop` closes all three
```

`touge start` opens the desktop app (`desktop/`, build it once with `cargo build --release`): the floating robot plus a tray icon. Click the robot for its ring menu, drag it to move it. The Touge window opens from the menu or the tray and frees its memory when closed. `--tray` starts with no robot, `--qt` uses the old Qt robot. The robot is drawn natively in Rust (no browser): about 6 MB and 4% of one CPU core, against about 63 MB for the Qt robot.

`touge start` starts Ollama only while the local model is on (`touge local on|off`):
with it off, nothing local runs and Ollama uses no RAM.

`install.ps1` makes the venv, installs Touge with the robot and voice extras, pulls the
local models, runs `touge init`, puts `touge` on your PATH, starts the daemon and runs
`touge doctor`, which lists anything left to set up with the exact fix.

## 5-minute demo

1. `touge watch` in a second terminal: every step shows up live.
2. `touge chat` → "what's left in my projects?" (local model, your repos never leave the laptop).
3. `touge leetcode` → streak, weak topics, today's suggested problem.
4. `touge scout --dry-run` → hackathons ranked for you, nothing created.
5. `touge inbox` → answer a card with `d` (dry run), then `y`.
6. `touge timer 1 "demo"` → the robot shows the countdown, sleeps through focus, hops when done.
7. Hold **Ctrl+Alt+Space**: "what's on my plate today?" → answer in the robot's bubble.

## Architecture

Full diagram and the rules the code enforces: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

```
 CLI · robot · voice · phone ──► daemon (127.0.0.1 + token)
                                   ├─ agent ─► router ─► Groq / Gemini / Ollama
                                   ├─ scout · scheduler · timers
                                   ├─ approvals ─► actions (only after Yes)
                                   ├─ hub ─► GitHub · LeetCode · Google
                                   └─ events ─► SQLite + JSONL ─► touge watch / robot
 GitHub Actions watcher (every 30 min) ─► ntfy ─► phone
```

Runtime data lives in `~/.amrit` (never in this repo):

| Path | What |
|---|---|
| `~/.amrit/config.toml` | settings (no keys, ever) |
| `~/.amrit/amrit.sqlite3` | events, runs, keys (labels only), memory, projects, file index, cards, focus sessions |
| `~/.amrit/logs/YYYY-MM-DD.jsonl` | the same events as plain text |
| `~/.amrit/daemon.json` | running daemon's port and auth token (owner-only) |
| `~/.amrit/notes/` | hackathon notes written after a Yes |
| `~/.amrit/robot.json` | where you parked the robot |

## Setup (Windows)

Needs Python 3.11+, Git and [Ollama](https://ollama.com).

```powershell
cd ~\Amrit
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
ollama pull llama3.2:3b
touge init
touge daemon start
```

To run `touge` from any folder without activating the venv, `touge init` creates
`~/.amrit/bin/touge.cmd`. Add that folder to your user PATH once, then open a new terminal:

```powershell
[Environment]::SetEnvironmentVariable('Path', [Environment]::GetEnvironmentVariable('Path','User') + ';' + "$HOME\.amrit\bin", 'User')
```

## Use it

```powershell
touge chat                       # talk to Touge; tool calls show inline as dim lines
touge watch                      # live color feed; run it in a second terminal
touge log --since today          # history
touge log --type model_call      # only model calls
touge log --run 42               # replay everything one request did
touge usage --since 7d           # tokens per provider and key
touge daemon status|stop|restart
touge notify test                # push to your phone
```

Inside chat: `/verbose quiet|normal|debug`, `/clear`, `/quit`.

## Keys and the model router

```powershell
touge keys add groq --label groq1 --note "daily chat"   # paste the key; input is hidden
touge keys add gemini --label gem1
touge keys add tavily
touge keys list        # labels, status, tokens used today (never the secrets)
touge keys test        # one tiny real request per key
touge keys remove groq groq1
touge privacy on|off   # on = everything stays on the local model
```

Keys are stored in Windows Credential Manager (service `amrit-agent`). The router in
`~/.amrit/config.toml` decides which model handles which task:

| task | default route |
|---|---|
| chat | groq (gpt-oss-120b) → gemini (flash-latest) → ollama |
| quick | groq-fast → ollama |
| long (or chat over 30k chars) | gemini → groq → ollama |
| classify | ollama → groq-fast |
| private | ollama |

Within a provider, the least-used key goes first. A rate-limited key (429) cools down
and the next key is tried; a rejected key (401/403) is disabled. When a provider hits
its daily token budget (`[budgets]`) it is skipped. Ollama is always the last resort.

**The tool router.** For each chat message Touge picks one of three: the local model
(local-only mode, your files or accounts in the question, or you start with `local:`), a web
search first (news, latest, prices, weather, scores, a recent year, "search the web", or you
start with `web:`), or a cloud model (the fast one for short questions, the strong one for
code, explanations and plans). No extra model call: it is plain rules, and the choice and its
reason show in Activity. Web search uses your Tavily/Brave keys; results go into the prompt as
data with their URLs. Turn it off with `[tools] web_search = false`.

## Memory, projects and files

```powershell
touge memory                                  # everything Touge knows; nothing hidden
touge memory add goal "Win a hackathon before March"
touge memory add skill "Python, React, FastAPI"
touge memory edit 3 "new text"   /   touge memory remove 3
touge projects --scan                         # dashboard of every git repo
touge projects show Helm                      # commits, branches, uncommitted, TODOs
ollama pull nomic-embed-text                  # once, for search by meaning
touge files index                             # only changed files after the first run
touge files search "where is the auth code"
```

Touge also **learns on its own**: when a chat ends it picks up to 5 lasting facts from what
*you* said (who you are, goals, skills, likes, routines; never passwords, numbers or text
quoted from files, mail or the web), on the local model, and skips near-duplicates. They show
as "learned" in `touge memory`; remove any with `touge memory remove <id>`, or turn it off
with `[memory] learn = false`. Chats that used your files or accounts are not learned from.

**Obsidian**: keep that memory as notes you can read and edit.

```powershell
touge obsidian connect                      # default folder ~/Documents/Amrit; makes a Yes/No card
touge obsidian sync                         # now, instead of within a minute
touge obsidian disconnect                   # stops syncing; notes and memory both stay
```

Then in Obsidian choose *Open folder as vault* and pick that folder. `Memory.md` holds the
facts and `Chat notes.md` the chat notes: bullets you edit or delete there change what Touge
knows, and new bullets in `Memory.md` become facts. If both sides changed, the note wins.
`Projects.md` is rebuilt by Touge. Chat notes made from your mail or files are left out,
because the vault is plain text. Facts from `Memory.md` are used like any other fact, so they
can be part of a cloud model's prompt.

The same folder also takes other notes, only when you ask and only on the laptop:

```powershell
touge obsidian save chatgpt                 # the text you just copied, into AI answers/ChatGPT
touge obsidian save gemini                  # the same, into AI answers/Gemini
```

| Say in chat | What happens |
|---|---|
| "save this ChatGPT answer to Obsidian" | The copied text becomes a note with its title, date and source at the top |
| "what do my notes say about paging?" | The local model answers from your Markdown notes and names the ones used |
| "make an Obsidian note about paging" | The local model writes a new note in `Touge/`; "about this" uses the chat |

The first save or new note makes one Yes/No card, answered at the laptop. That Yes lasts until
you disconnect or connect another folder. The clipboard is read only when you ask for a save. A
note that exists is never replaced: the new one gets a number. Keys and passwords are taken out,
and remote images and plugin code in the text are made harmless. These notes never become facts
in `Memory.md`. Each new note starts with links to up to five related notes, picked on the laptop
by the words they share, so Obsidian's graph (Ctrl+G) fills in. Older notes are not changed. Hidden folders and notes with "password" or "secret" in the name are not searched.
With `[files] allow_cloud_snippets = true` a cloud model may read the passages and write the notes.

In chat, `remember that ...` saves a note, naming a project ("what's left in Helm?") reads
that repo, and "where/which file" questions search your files. File contents keep the
request on the local model unless `[files] allow_cloud_snippets = true`. When a chat ends,
Touge stores a 2–3 sentence note instead of the transcript. Projects and files re-index
every `reindex_hours` (default 6).

Touge reads only the `[files] roots` folders and always skips `.ssh`, `.env`, keys,
certificates, password stores, browser profiles, `AppData`, `node_modules` and `.git`.
Text is redacted before it is stored.

**Finding and tidying files.** "find my OS notes" matches file names as well as contents,
so `OS unit 3 notes.pdf` turns up even if the PDF has no text. "organize my Downloads" (or
Desktop, Documents, Pictures…) shows a preview of every move: loose files go into PDFs,
Images, Documents, Spreadsheets, Slides, Archives, Installers, Code, Audio, Video, Fonts or
Other. Nothing moves until you say Yes on the card (window, `touge inbox` or phone). Only
the top level of a folder inside your home is touched; files still downloading (changed in
the last 2 minutes), shortcuts and secret-looking files are left alone; a file that changed
after the preview is skipped; nothing is overwritten. Each run writes an undo log to
`.amrit\undo\`, and "undo the last organize" makes a card that puts everything back.

## Connectors

```powershell
touge brief                 # today's events, tasks, important mail, LeetCode, GitHub
touge github                # repos, CI, stale branches, open PRs, review requests
touge leetcode              # streak, weak topics, suggested next problem
touge google login          # one-time browser sign-in for Gmail, Calendar, Tasks
touge health                # steps, sleep, resting heart rate (Google Health API)
touge health login          # separate one-time sign-in, read-only fitness scopes
touge mail                  # important unread; or: touge mail "hackathon newer_than:7d"
touge calendar --days 7
touge tasks
```

Setup: put your LeetCode username under `[leetcode]` in `~/.amrit/config.toml`; add a
GitHub token with `touge keys add github`; save the Google OAuth client (Desktop app) as
`~/.amrit/credentials.json`, then `touge google login`. The Google refresh token is stored
in Windows Credential Manager. While the OAuth app is in Testing, Google expires the
sign-in after 7 days; Touge tells you to run `touge google login` again.

**A second Gmail account (mail only).** For an address that collects, say, hackathon mail:

1. While the OAuth app is in Testing, add that address as a test user first: Google Cloud
   Console → Google Auth Platform → Audience → Test users. Without this Google refuses the
   sign-in (`access_denied`).
2. `touge google login --account hack` (name: a-z, 0-9, `-`, up to 20), then pick that address
   in the browser. Touge asks for `gmail.readonly` only: no sending, drafts, calendar or tasks.
3. `touge google accounts` lists what is connected. `touge google logout --account hack` removes it.

Mail questions, `touge mail` and the hackathon scout then cover every account. Each account has
its own refresh token in Windows Credential Manager (`google:oauth:hack`), and expires after 7
days like the main one while the app is in Testing.

**Fitness (Google Health API).** One-time setup: in Google Cloud (same project as Gmail)
enable **Google Health API**, add these scopes on the consent screen's Data access page,
and keep yourself as a test user:
`googlehealth.activity_and_fitness.readonly`, `googlehealth.sleep.readonly`,
`googlehealth.health_metrics_and_measurements.readonly`. Sign in once to the **Google Health**
app on your phone (otherwise the API says ACCOUNT_NOT_LINKED), then run
`touge health login`. It is a separate sign-in from Gmail, read-only, stored in Windows
Credential Manager. Ask "how did I sleep?" or "steps this week?": fitness answers stay on the
local model, and local-only mode blocks the calls.

Chat pulls in only the connector a question is about ("any important emails?", "is my CI
green?", "what's on my calendar tomorrow?"). Mail stays on the local model. Results are
cached for `[connectors] cache_minutes`. Writing to Gmail (drafts only), Calendar and
Tasks exists in code but runs only after you approve a card (Phase 5).

## Hackathon scout and the Yes/No inbox

```powershell
touge scout --dry-run      # search Gmail + web, rank, show picks, make no cards
touge scout                # same, and turn the best into cards
touge inbox                # go through cards: y / n / s(kip) / d(ry run) / q
touge inbox yes 3          # or answer one directly; --dry-run shows what Yes would do
touge inbox --all          # history
```

How it works: Gmail (`hackathon newer_than:14d`, local model only) and Tavily/Brave web
searches find candidates; a model extracts name, deadline, theme and link; plain code drops
expired, duplicate and already-seen ones; a cheap model scores fit 0-10 against your
memory, project stacks and past Yes/No. Cards at or above `[scout] min_score` land in the
inbox. **Yes** creates a Google Task, an all-day Calendar event with reminders a week and a
day before, and a note with the link and a starter idea in `~/.amrit/notes/hackathons/`.
**No** is remembered so it never comes back. Each step is logged; if Google is not
connected the note is still written and the card ends as `partial`.

In chat, "remind me to …", "add a task …" or "put … on my calendar" make a card instead of
writing anything.

### Morning drop

One push every morning at 8 (`[morning] hour`):
- 🏆 **Hackathons:** open, software-only ones from Devpost and Unstop (their free public
  APIs). They are ranked by how many people joined, the prize, and online first. The top 3
  new ones become Inbox cards with Yes/No buttons. Hackathons you said Yes to get a countdown.
- 📰 **Tech news:** Hacker News top stories from the last day. A fast cloud model picks the
  ones that match `news_topics` and says why each matters. If it gives a link that wasn't in
  the feed, the raw list is used instead.
- 💡 **Insights:** plain rules on your own data, made on this laptop: LeetCode streak and a
  suggested problem, repos with no commits for a while, failing CI, overdue tasks, busy days
  ahead, old Inbox cards, a drop in steps, deadlines within a week.
- 📅 **Today:** events, tasks due, cards waiting.

If the laptop was off or asleep at 8, the drop is sent when it next wakes, marked as missed.
If it is still off at 8:30, the cloud watcher sends the hackathons and news part instead.
The laptop then sends only insights and today. Each side checks today's ntfy messages
(tags `morning` / `morning-cloud`), so you never get two drops.

`touge morning` shows today's drop. `--force` rebuilds it; `--push` also sends it.
In chat, "good morning" or "my morning drop" shows it, and the window shows it at the top of
Forecast. In local-only mode only insights and today are made: nothing public is fetched.

Schedule (`[schedule]`, hour of day, -1 = off): morning drop at `[morning] hour`, scout at 9,
evening check-in at 21 (LeetCode streak at risk, tasks due, cards waiting). With
`phone_approvals = true` each new card arrives on your phone with ✅ Yes / ❌ No buttons.
The button posts to `<topic>-reply`; the daemon polls it and acts only when the card's
random nonce matches.

## The robot and voice

```powershell
pip install -e ".[robot,voice]"   # once: Qt, faster-whisper, mic, hotkeys, Windows voice
touge robot                        # Touge appears bottom right (starts the daemon if needed)
touge autostart on                 # opening animation + daemon + tray app when you sign in
touge intro                        # play the opening now; turn it off: [desktop] startup_intro = false
touge timer 25 "DBMS assignment"   # focus timer; stop / status; --no-focus keeps notifications
touge voice test                   # 4 s mic check: shows what Whisper heard
```

**Who it is** is up to you: **Touge** (a white mecha helmet), **Akshaya** (a masked spider hero) or **Thor**
(a winged helmet, with a hammer). One switch changes the name, the robot, the colours, the opening and the
name it listens for, on the laptop and the phone together. Pick one by clicking the helmet in the window's
top left corner, in the robot's menu, in the phone app's Settings, by asking ("switch to Thor"), or with
`touge character thor`. The app icon and the commands keep the name Touge.

At first the robot is called **Touge** (the name shows on the robot, the window, the menu, phone alerts and in chat; the command is `touge`; the old `amrit` command still works and the data folder is still `~/.amrit`). Touge (峠, a mountain pass) is a Japanese mecha helmet: white armour over carbon, 峠 on the forehead, two amber eyes in a cyan display behind the visor and one armoured hand, with a ring behind it that turns faster the busier it is. The eyes take the mood colour. An original design. When it starts, it sends a mountain road up the screen. Click it and the menu fans out as a ring of HUD buttons (no dropdown): Open Touge, Chat, Inbox, Forecast, Profile, Vault, Activity, Access, Hide, Quit on the outer ring, Focus, Talk, Quick note and Local only on the inner one. Arrow keys and Enter work too. Drag it anywhere and it remembers the spot. It is only a face for the daemon, so closing it stops
nothing.

**While it works you can see it.** Thinking runs a wave of ticks round the
ring; working turns it fast and sends an amber light round the rim. A small chip
next to it says the current step in plain words with a seconds counter ("Searching the web:
hackathons India · 4s", "Writing the answer"). It turns into "Done" and fades out when the
work ends, the hand points up and a lit mountain road winds up the screen to a road sign
(turn the screen-wide road off with `[robot] lightning = false`). Click the chip to see every step.

**The Touge window** is a slate HUD that replaces reading output in a terminal (`amrit
robot`, then any menu item). It opens with a short title sequence (the helmet's armour plates
fly in and lock, the amber eyes open, TOUGE slides in; click or any key
skips it). Tabs sit in a dock along the bottom:

| Tab | What it shows |
|---|---|
| Core | Touge's reactor: a sphere of sparks that turns slowly on standby, inside a tachometer and turning display rings, revs while working, ripples while answering, turns gold when something needs you. Around it: CPU, memory and battery, link status, today at a glance, live activity, and an Ask box |
| Activity | Every step Touge takes, live, grouped by request; "Problems" shows only failures |
| Chat | Streaming answers with formatting; says when an answer stayed on this laptop |
| Inbox | Hackathon and task cards with fit score, deadline, what Yes will do, Yes / No |
| Forecast | Calendar, tasks, important mail, LeetCode streak and pick, GitHub CI and PRs |
| Profile | Your tech stack (found automatically in your git repos, plus anything you add), skills with levels, certificates, education, experience, links, repo projects and your resume. Certificates, marksheets and the resume link to files in your Vault |
| Vault | Your personal files: marksheets, certificates, resume, ID scans, anything. Add with the Windows file picker, sort into folders, star, tag, search, open with one click. Encrypted with your passcode in `.amrit\vault` on this laptop |
| Access | What Touge can reach: AI models and key labels, Google permissions in plain words (with Disconnect), GitHub, LeetCode, web search, phone, which folders he may read |

The page only talks to the daemon through a fixed list of read and decide methods; links
open in your normal browser, and nothing from the web is loaded into the window.

**Profile and Vault stay on this laptop.** `profile.json` and `vault\` live in your `.amrit`
folder. Touge never reads vault files and no AI model can reach them (the file indexer skips
`.amrit`).

**The vault is locked.** The first time you open it you choose a passcode (4+ characters). It
is never saved anywhere: it is turned into a key with scrypt, and that key unlocks a random
256-bit file key. Every file, and the list of names and tags, is encrypted with AES-256-GCM,
so a changed or cut-short file is refused instead of opened. The key stays only in the
daemon's memory while unlocked; Lock, 10 minutes without use (`[vault] auto_lock_minutes`) or
a daemon restart drops it. After 5 wrong tries each new try has to wait, from 30 s up to
15 min. Open decrypts a temporary copy into `vault\.open\` for your normal program, and that
folder is emptied on every lock. Remove moves the still-encrypted file to `vault\.trash`.
Programs and scripts are never run. **There is no reset: forget the passcode and the files
are gone.** Files left by the old unencrypted vault are encrypted and moved in when you set the
passcode. `.amrit` is not backed up for you: copy `vault\` (it is encrypted) to OneDrive or
a USB drive now and then.

Her mood comes from the daemon: **idle** (blinks, glances around), **listening**,
**thinking** / **working** (ticks round the ring / a light racing round the rim, leaning from side to side),
**needs you** (orange eyes, badge = cards waiting), **happy** (smiling eyes, waves, a hop), **worried**
(something due within a day or an error), **asleep** (night hours, focus mode, or daemon
off; head down, display dim). An amber **warning sign** opens round it when it asks before
acting or a No is kept; hover over it and one light circles it; idle,
its eyes glint now and then. Motion uses
damped springs so moods blend without jumps; with Windows "Show animations" off it keeps
still and shows moods by color and face only (no roads, glints or orb). It redraws at 30 fps while moving and drops
to 6-12 fps at rest.

**Local only** (menu or window switch) keeps everything on this laptop: chat uses the local
model, and the hackathon scout skips Tavily/Brave web search. The Access tab shows which.

Quick capture: one line from the robot menu. `task: …` makes a task card, anything else
becomes a memory note.

Focus mode mutes Touge's own phone pushes (logged as muted) and puts the robot to sleep.
While plugged in, Touge keeps the laptop from sleeping so schedules run (the screen can
still turn off); on battery normal sleep returns. `[schedule] keep_awake_plugged = false`
turns this off.

## Voice

On the desktop robot, hold **Right Ctrl**, speak, release. Touge answers on screen and reads
the answer out with the built-in Windows voice. A follow-up within 10 minutes continues the
same conversation. Press the key again to cut the voice off.

```powershell
pip install -e ".[voice]"        # once
touge voice test                 # records 4 s and prints what it heard
touge voice voices               # installed Windows voices
touge voice say "hello there"    # try the voice and rate
```

The first use downloads the speech model once (`base.en`, about 150 MB). After that speech
to text runs offline on this laptop, also in local-only mode (which never downloads it: run
`touge voice test` once with local-only off). The text then goes to the chat model like any
typed message. Audio stays in memory and is never saved, logged or uploaded. The model is
unloaded after 10 idle minutes to free RAM, so the next question takes a few seconds longer.

Settings, under `[voice]` in `~/.amrit/config.toml` (restart the daemon after changes; add
the lines yourself if your `[voice]` section is older):

```toml
enabled = true
hotkey = "right_ctrl"
model = "base.en"       # tiny.en is smaller and faster, small.en is more accurate
speak = true
rate = 1                # -10 (slow) to 10
voice_name = ""         # part of a voice's name, e.g. "Zira"
unload_minutes = 10     # 0 = free the model right after each use
```

### Hands-free

Say "Touge" and talk, without holding a key. Off by default, answers only your voice, and all
listening stays on this laptop: run `touge wake setup` once, then click the robot and choose
**Teach my voice**. It stays on after restarts until you choose **Stop listening**.
Details: [docs/WAKE_WORD.md](docs/WAKE_WORD.md).

The old Qt robot (`touge start --qt`) keeps its own hotkeys: **Ctrl+Alt+Space** to ask,
**Ctrl+Alt+D** to dictate into any app (`ask_hotkey`, `dictate_hotkey`).

## Music

The **Music** tab is Spotify itself, inside Touge's window: search, playlists, everything. Sign in
once on Spotify's page there (Touge never sees the password). The song goes on when you change
tabs or close the window, and the top bar shows it with previous, play and next. **Turn off** stops
it and frees its memory (about 200 MB while open).

`play Believer on Spotify` uses that tab, from the laptop or the phone. On the phone, the **Deck** has
a Music card: what plays, the keys, and a box to play a song or artist.

## Tasks across apps

Say or type several steps in one sentence, on the laptop or from the phone:

- `open whatsapp and send hi to Kavish` (goes at once; see below)
- `open file explorer, copy my OS notes and send them to Manohar on WhatsApp` (or Gmail)
- `play Believer on Spotify`, `open youtube and search lofi beats`
- `open claude and give this prompt: ...`
- `open notepad and type buy milk`, `copy resume.pdf to desktop`

The wording and spelling don't matter ("play sidsriram in youtueb"), and a follow-up like
"no, on youtube" or "play another song" corrects or continues the last request.

Opening apps and playing music happen at once. Sending, typing, pressing a button, copying into a
folder and giving Claude a prompt wait for a Yes; the card shows the exact file, person and words.
If two files or two people match, Touge asks which one. "The file" means the one selected in
File Explorer.

- **People:** `save contact Manohar +91 98765 43210, j@example.com` in chat, or
  `touge contacts list|add|rm`. A saved number always wins over WhatsApp's search.
- **Plain WhatsApp messages go without a Yes.** If you never saved the person's number, Touge
  types the name into WhatsApp's search, opens the first match and tells you who it went to.
  Say `ask before sending messages` to get the Yes card back, or `send messages without asking`.
  Files, emails and everything else always wait for your Yes.
- **WhatsApp and Claude** need the desktop app, and the laptop unlocked. Gmail, Spotify, files
  and opening apps also work while it is locked.
- Touge never types into command windows, never presses buy, pay or delete buttons, and never
  sends files that look like passwords or keys.

## Searching your WhatsApp chats

On the phone, open a chat, then menu, More, Export chat, Without media, and get the file into the
laptop's Downloads folder. Then:

- `touge whatsapp import` reads every export in Downloads (run it again after a new export)
- `touge whatsapp search party --chat Kavish`, `touge whatsapp list`, `touge whatsapp forget Kavish`
- or ask in chat: `what did Kavish say about the party on whatsapp`

The chats stay on this laptop, and only the local model reads them. The same goes for requests to
send a WhatsApp message and what you ask afterwards: if the local model isn't available, Touge
says so and does not use a cloud model.

For testing there is also `touge whatsapp link`, which reads all chats through wacli, an
unofficial tool. **It breaks WhatsApp's terms and can get the number you scan restricted or
banned.** It can't send. `touge whatsapp sync` fetches new messages, `touge whatsapp unlink` removes it.

## Seeing the screen

Say `turn on screen reading` at the laptop once, then ask `what's on my screen`, `explain this
error` or `summarize my screen`. Touge reads the text of the window you were using, on this
laptop only, and the local model answers. It can't understand pictures, and it skips password
managers and private browser windows. With it on, Touge can also find buttons by sight and check
that a click or typing worked. An answer takes about 10 to 35 seconds, the slow end when the
local model has to load (about 2.4 GB of memory, freed again after two idle minutes). The phone app can ask once it is on. `turn off screen reading` stops it.

## Recipes

A recipe is a request you saved, run again by name.

- **Offers:** after a chat turn that used two or more tools, Touge may make a "Save recipe" card.
  Nothing is saved until you press Yes (laptop or phone). At most one offer every 10 minutes.
  A No is remembered. Replies that used private data (mail, files, repos, health) are never offered.
- **CLI:** `touge recipe list`, `touge recipe run <name>`, `touge recipe rm <name>`,
  `touge recipe add "<prompt>" [--name x]` (no card: you typed it).
- **Phone chat:** `/recipes` lists up to 15, `/run <name>` runs one. A private answer stays on
  the laptop, as in normal chat.

A run is a fresh conversation through the normal chat, so changes still need a Yes on a card.
Up to 50 recipes of 1000 characters each, stored in `~/.amrit/recipes.json`.
Turn offers off with `[recipes] offer = false`; `min_tools` sets the threshold.

## Skills

A list of things you want to learn, with the time you put in. It lives on the laptop
(`~/.amrit/skills.json`) and the window and the phone app edit the same list
([contract](docs/SKILLS.md)).

- Each skill is planned, learning, paused or done, with a planned start and an optional target:
  "Planned 12 days ago, not started", "Day 9 of learning · 21 days to target".
- Log time, keep a daily streak, and see a 26-week heatmap, the last 14 days and this week by
  skill. "Make a plan" writes 5-8 milestones with the quick model (the local one in local-only
  mode).
- In chat: "add skill Docker, start next monday, target march 1", "log 30 min rust", "pause
  docker", "what's my streak", "how much time did I spend on rust". Telegram: `/skills`,
  `/log 30 rust`.
- One nudge a day at most: a line in the Morning Drop when something is slipping, and at 19:00
  if a streak would end tonight (`[skills] nudges`, `nudge_hour`; not in local-only or focus).

## Recurring jobs

A job runs a recipe, or a plain request, on a schedule and sends you the answer.

```
touge job add "weekdays 08:00" --recipe morning-check
touge job add "every 2h" --prompt "any new GitHub notifications?" --title "GitHub check"
touge job list
touge job pause 1      # also: resume, rm, run
```

- **Schedules** (laptop's local time): `daily 08:00`, `weekdays 08:00`, `weekends 10:30`,
  `mon,wed,fri 18:00`, `every 30m`, `every 2h` (at least 15 minutes).
- **Delivery:** your paired Telegram chat, otherwise an ntfy push with the first 300 characters.
  An answer that used private data is not sent: you get a notice. Nothing is sent in local-only
  or focus mode.
- **Missed slots:** if the laptop was off or asleep, the last missed slot runs once when it is at
  most 2 hours old (`[jobs] catch_up_hours`). Older ones are skipped.
- **Also:** `/jobs`, `/every weekdays 08:00 <recipe>`, `/pause <id>`, `/resume <id>` on Telegram
  (recipes only), and Pause / Run now in the window's Forecast tab.

Jobs run one at a time, as a fresh conversation, so changes still need a Yes on a card. Up to 30
jobs, stored in `~/.amrit/jobs.json`. `[jobs] enabled = false` stops the schedule.

## Phone alerts (ntfy)

1. Install **ntfy** from the Play Store.
2. Tap **+** and subscribe to a long random topic, e.g. `amrit-7f3k9q2xw8`.
   Anyone who knows the name can read it, so make it unguessable.
3. Put the same name in `~/.amrit/config.toml` under `[notify]` → `ntfy_topic`.
4. `touge daemon restart`, then `touge notify test`.

## Phone chat (Telegram)

Chat with Touge from your phone and answer Yes/No cards there.

1. In Telegram, open **@BotFather**, send `/newbot` and follow the steps. It gives you a token.
2. `touge keys add telegram main`, then paste the token at the hidden prompt. Never paste it
   into a chat or a file.
3. `touge daemon restart`
4. `touge phone pair`
5. Send the shown `/pair 123456` to your bot. The code works for 10 minutes.

Commands: `/help`, `/new`, `/inbox`, `/today`, `/focus [minutes]`, `/stop`, `/status`,
`/recipes`, `/run <name>`, `/jobs`, `/every`, `/pause <id>`, `/resume <id>`.
`touge phone status` shows whether a chat is paired; `touge phone unpair` removes it.

- Only the paired chat can talk to Touge. Anyone else is told the bot is private.
- Answers that used your files, mail or other private data are not sent. You get a notice.
- Local-only mode pauses the bot: nothing is polled or sent.
- Telegram bot chats are **not end-to-end encrypted**: your messages and Touge's answers pass
  through Telegram's servers. Don't send anything you would not want stored there.
- Turn it off with `[telegram] enabled = false`.

## Phone app

An Android app that talks to your laptop over Tailscale, a private network between your own
devices. Nothing is opened to the internet.

1. Install [Tailscale](https://tailscale.com/download) on the laptop and the phone, and sign in
   on both with the same account.
2. Run `touge phone app`. It prints a QR code.
3. In the Touge app: **Pair**, then scan. The code works once, for 10 minutes.

`touge phone devices` lists paired phones (5 at most) and `touge phone revoke <id>` removes one.
The phone can chat, answer Yes/No cards, run recipes and jobs, use the timer and read today's
Morning Drop and the log. It can never reach the vault, keys, sign-ins, your profile or your
files directly, though a chat answer may quote what Touge knows. While local-only mode is on the
link refuses every call. `[remote] enabled = false` turns it off. Protocol:
[docs/PHONE_APP.md](docs/PHONE_APP.md).

### Control deck

A paired phone can press media, volume and slide keys, lock the laptop, turn the screen off, put
it to sleep, start a 25-minute focus timer, open the Touge window and show a side display (clock,
timer, cards, next event, CPU, RAM, battery). The list is fixed: no typing, commands or files.

Seeing the laptop's screen from the phone is off until you allow it at the laptop:
`touge deck screen on` (`off` to stop, `status` to check, no restart needed). While it is on, the
phone sees whatever is on the primary monitor, including anything private you have open.

## Claude Code pings

Claude Code can report to Touge, so the robot reacts and your phone buzzes when you are away.

1. Set up [phone alerts](#phone-alerts-ntfy) and run `touge init` (it creates the shim).
2. `touge daemon restart`.
3. Run `touge hook install` and answer the card (`touge inbox yes <id>`): on Yes it adds the hooks
   to `~/.claude/settings.json`, keeping what is there and saving `settings.json.amrit-backup`.
   Or run `touge hook setup` and merge the printed `hooks` block yourself.
4. Restart any open Claude Code session.

Ask "what is claude doing" in chat, or open the phone app's side display, to see each session:
working, needs your OK, finished or idle, plus today's turns and minutes. Prompts are never kept.

You get a push when Claude Code raises a notification (needs your OK, or waits for input), and
when it finishes after you have been away from the keyboard for `[agents] idle_seconds` (120).
At most one push per session every 30 seconds. No pushes in local-only mode or during focus.
Only the event, project folder name, a short redacted message and a session prefix reach Touge:
no prompts, no transcripts, no full paths.

## Cloud watcher (GitHub Actions)

`.github/workflows/watcher.yml` runs every 30 minutes, reads `watcher/deadlines.json`
and pushes to your phone when a deadline is ~24 h or ~1 h away, or when the laptop has
been silent for 12 h. It works while the laptop sleeps.

1. Keep this repo **private** (deadlines.json holds your schedule).
2. Repo → Settings → Secrets and variables → Actions → **New repository secret**:
   `NTFY_TOPIC` = your topic.
3. Actions → *Touge cloud watcher* → **Run workflow** → tick *Send a test push*.

The same workflow sends the **cloud morning drop** (hackathons + news, no private data)
between 8:30 and 11:00 local time if the laptop hasn't sent one. Set the repo variables
`MORNING_TZ` (default `+05:30`) and `MORNING_HOUR` (default `8`) if yours differ. To test it,
run the workflow with *Send the cloud morning drop now* ticked.

GitHub cron runs in UTC and can start a few minutes late. A run every 30 minutes uses
roughly 1,500 of the 2,000 free Actions minutes per month on a private repo.

## Safety

- Keys never go in files or chat. Phase 2 adds `touge keys add`, which stores them in
  Windows Credential Manager.
- A redaction pass strips API keys, tokens and passwords before any event is written.
- The daemon listens on 127.0.0.1 only and rejects requests without its per-start token.
- Text from files, mail and web pages is treated as data, never as instructions.
- Logs stay local and are pruned after `retention_days` (default 90).
- Sends, calendar/task writes and file writes outside `~/.amrit` happen only after your Yes on
  a card. Gmail is drafts only: Touge never sends mail.
- There is no shell tool: the model cannot run commands on your laptop.
- CI runs `pip-audit` (known-vulnerable dependencies) and gitleaks (secrets anywhere in the git
  history) on every push.

## Roadmap

1. ✅ Foundation: daemon, event logger, `touge watch`, `touge chat` with a local model
2. ✅ Router and keys: Groq, Gemini, key pool, usage budgets
3. ✅ Memory and files: profile, repo scanner, file search
4. ✅ Connectors: GitHub and LeetCode, then Gmail and Calendar
5. ✅ Scout and approvals: hackathon flow and the Inbox
6. ✅ Robot and voice: floating animated robot, push-to-talk with faster-whisper
7. ✅ Polish: `install.ps1`, `touge doctor`, architecture diagram, code review fixes

## Tests

```powershell
pytest -q
```
