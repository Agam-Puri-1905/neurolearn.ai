# NeuroLearn: the current build and everything that changed

This describes NeuroLearn as it is now (December 2026), after the repair and pilot-readiness work (Phases 0 to 6).

- For how the original upload worked, see [README_ORIGINAL_PROJECT.md](README_ORIGINAL_PROJECT.md).
- For day-to-day commands, see [README.md](README.md).
- Each phase is one git commit: run `git log --oneline` to list them.

## 1. What NeuroLearn is

A calm learning app for school students, especially students with ADHD, dyslexia, autism, anxiety and other learning differences. It is being prepared for a pilot with a school's special-education teachers.

- **Students** learn from ready-made CBSE lessons (Classes 6 to 10), or from their own material:
  - a PDF;
  - a text file;
  - pasted text;
  - a photo of a textbook page;
  - a scanned PDF.
- **Teachers and parents** set up students, fill in each student's learning profile, give parent consent, and see progress reports.
- **Each lesson adapts to the student's profile.** It has:
  - a narrated lesson;
  - a practice game;
  - a quiz marked on the server;
  - optional comic and simple views.
- **The design follows the ARCS motivation model** (Attention, Relevance, Confidence, Satisfaction) **and UN SDGs 4, 8 and 10.**

## 2. How each person uses it

| Who | What they do |
|---|---|
| Teacher or parent (18+) | Signs up, adds students, fills in each learning profile (it opens pre-filled when edited), sets a PIN, and starts "student mode" on a device. Sees progress and emails reports to parents. |
| Parent of an under-18 student | Gets an email link, confirms they are the guardian, approves or declines, and chooses whether the webcam may be used. |
| Student | Picks a ready-made lesson or uploads material. If the material was read from a picture, the student checks the text first. Then: lesson, practice game, quiz, results. Study Battle (a friendly quiz against NeuroBot) is optional. |
| Reviewer (chosen on the server) | Imports the CBSE chapter list, has the AI draft 3 versions per chapter (standard, simplified, calm), edits them, and approves or rejects. Students only see approved ready-made lessons. |
| Owner | Opens `/admin/pilot` for totals only: accounts, active students, chapters, quizzes and average score. |

## 3. How it is built

| Part | Now |
|---|---|
| Server | Python (tested on 3.14), Flask 3.1. `serve.py` (Waitress) runs it on a school server; `wsgi.py` is used on PythonAnywhere. |
| Code layout | `app.py` covers lessons, quiz, game and Study Battle. The other modules are listed below the table. |
| Data | SQLite. Changes go through migrations in `db.py` that can be undone. `tools/backup_db.py` makes daily checked copies. |
| AI text | Groq: `openai/gpt-oss-120b` (main) and `openai/gpt-oss-20b` (backup). Checked against Groq's live list on 8 December 2026. |
| Reading pictures (OCR) | Groq `qwen/qwen3.8-27b` vision model. Photos and scans of up to 10 pages; the text is always shown for checking. |
| Voice | Microsoft Edge text-to-speech |
| Webcam | face-api.js and its model files, served from our own server. Off unless a parent allows it. Analysis happens in the browser only. |
| Look | "Calm Paper" design: warm paper background, deep teal, Lexend and Atkinson Hyperlegible fonts. Light, dark and high-contrast themes. No looping animation. Tailwind is compiled locally. |

The other modules:
- `accounts.py`: sign-up, consent, PIN and student mode.
- `library.py`: ready-made lessons.
- `reports.py`: progress reports.
- `security.py`: protection against forged posts and password guessing.
- `pilot_stats.py`: the owner's pilot numbers.
- `utils/`: the AI, OCR, voice and lesson checks.

**Why these AI models.** Groq retired the Llama 3 models the app used, and lesson-making had stopped working. Groq gives each model its own free daily allowance. Using one model for lessons, one for backup and one for reading pictures means they don't use up each other's allowance.

The free plan's limits, read from this account's responses on 8 December 2026: 1,000 requests a day and 8,000 tokens a minute, for each model.

## 4. Settings (`.env`)

Copy `.env.example` to `.env`. The most important settings:

| Setting | What it does |
|---|---|
| `SECRET_KEY` | Required. The app refuses to start without it. |
| `GROQ_API_KEY` | Required for lessons, the tutor and photo reading. |
| `SYLLABUS_MODEL`, `CHAPTER_MODEL`, `TUTOR_MODEL`, `FALLBACK_MODEL`, `OCR_MODEL` | Model names. Leave them blank to use the current defaults. Write `openrouter:<model>` to use OpenRouter instead of Groq. |
| `SMTP_*`, `MAIL_FROM` | Email for parent consent and reports. Any provider. Without it, links are printed in the terminal, which is for local testing only. |
| `HTTPS=1`, `TRUST_PROXY=1` | Set these when the app is online behind https. |
| `ADMIN_USERNAMES` | Who can open `/admin/pilot`. |
| `LESSON_VOICE` | Narrator for picture lessons (default `af_heart`). Needs the free voice model: `python tools/get_voice_model.py` (about 350 MB, once). Without it, the free Edge Indian English voice is used. |
| `EMOTION_LOG_DAYS` | Days to keep webcam mood readings (default 30). |
| `DATABASE_PATH`, `BACKUP_DIR` | Where the data and its backups live. |

## 5. Running and testing

```
cd output_project_modified
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements-dev.txt
python tools/get_voice_model.py                         # free lesson voice, once (about 350 MB)
python tools/get_pictures.py                            # lesson pictures (already in the repo; re-run to refresh)
python -m playwright install chromium-headless-shell     # browser for the game tests
python -m pytest -q                                      # about 480 tests
python serve.py                                          # http://localhost:8000
```

How to put it online is in [docs/DEPLOY.md](docs/DEPLOY.md). How teachers use it is in [docs/TEACHER_GUIDE.md](docs/TEACHER_GUIDE.md).

## 6. Everything that changed, phase by phase

**Phase 0: safe start-up and tests**
- The secret key comes from `.env`. Before, a key written in the code was used.
- Debug mode and network-wide listening are off by default.
- Windows log crash fixed.
- First test suite.

**Phase 1: accounts, consent and separate data**
- Students give their date of birth. Under 18, a parent must approve by email link before learning, and chooses whether the webcam may be used.
- Teacher and parent accounts manage students. "Student mode" is locked by the adult's PIN, which locks after 5 wrong tries.
- Each student's topics, lessons and mood readings are kept apart. Before, everyone shared one lesson list.
- The public leaderboard, which showed children's names and allowed script injection, was removed. Guest mode was removed.
- Progress reports: teachers can email a parent a private 30-day link.

**Phase 2: reliable AI**
- Every AI syllabus and lesson is checked before a student sees it. Broken parts are dropped or retried.
- Quizzes are marked on the server, so scores can't be faked.
- AI tutor: child-safety rules, a 300-character limit, and student questions are not logged.
- The quiz timer is only shown to students without learning needs.

**Phase 3: ready-made CBSE lessons**
- Reviewers import the chapter list. The AI writes original drafts in 3 versions, with no NCERT text copied. Reviewers edit and approve.
- Students get the version that suits their profile. No AI call is made, so there is no AI cost per student.

**Phase 4: webcam safeguards**
- The student only sees "Camera on. Your video stays on this device." and a Turn camera off button.
- Readings are cleaned and deleted after 30 days. An empty seat no longer counts as "distracted".
- After 30 seconds of the same reading, the lesson changes once to a comic or simpler view, with a "Go back" button. Autistic students are asked first.
- Comic and simple views no longer insert AI text as HTML, which closes a script-injection hole.

**Phase 5: Calm Paper design**
- One palette for every page. All text passes WCAG AA contrast in every theme.
- No gradients or looping animation. Music is off by default.
- Keyboard-reachable choices. Honest wording: no "clinical" claims, and ARCS and the SDGs are explained.
- Study Battle became an honest quiz against a bot: marked on the server, no webcam, no pretend video call, no timer for students with needs.

**Phase 6: pilot readiness**

Stage 1:
- Photo and scanned-PDF reading (OCR), with a check step.
- Protection against forged form posts (CSRF).
- Limits on password guessing and sign-ups.
- The owner-only pilot numbers page.
- Webcam files served by NeuroLearn itself.
- Waitress server, daily backups.
- Deploy guide, teacher guide, and privacy notes for a lawyer.

Stage 2 (this update):
- **AI models updated.** Groq had retired `llama-3.3-70b-versatile` and `llama-3.1-8b-instant`, so lesson-making failed with "model not found".
  - Now: `openai/gpt-oss-120b` with `openai/gpt-oss-20b` as backup.
  - Model routing was fixed: names with a "/" were wrongly sent to OpenRouter.
  - A retired or wrong model now switches to the backup at once, instead of retrying five times.
- **Profile form keeps its answers.** Editing a learning profile opens it pre-filled. Before, saving again wiped earlier answers. Older profiles are rebuilt as far as possible.
- **Practice game rebuilt with real buttons and menus** instead of a drawing canvas.
  - It works on a 360-pixel-wide phone, with touch, mouse, keyboard or screen reader, and on a classroom screen.
  - There is no clock: students press "Next" when ready.
  - Ordering uses up and down buttons. Matching uses menus. Every game gives feedback in words, not only colour.
- **Debug messages removed.** About 70 leftover messages were removed or replaced with short warnings. Several were writing student content into the server log: uploaded text, quiz questions and topic titles.
- **Browser tests with Playwright** for every game type, at phone size and with the keyboard.

Stage 3:
- **Download and delete data.**
  - Teachers and parents can download a student's data or delete the student. They must type the student's name to confirm.
  - Everyone has a "My account" page to download their own data or delete their account. They must type DELETE and enter their password.
  - Teachers and parents must delete their students before deleting their own account.
- **Privacy notice** at `/privacy`. It is a plain-language draft for legal review, with a short version for students. It is linked from every page footer, sign-up and the parent-approval page.
- **Breach response plan**: [docs/BREACH_RESPONSE_PLAN.md](docs/BREACH_RESPONSE_PLAN.md).
- **Three new practice games**, made from each chapter's own checked quiz:
  - **Answer Slice:** answer bubbles float up; slice, tap or press 1 to 4 for the right one.
  - **Sort Catcher:** steer a falling fact into the True or False basket.
  - **Memory Pairs:** match ideas with answers.
- **Two game speeds.** Calm is the default for students with any learning need: slow movement, no points taken away, and the game waits for "Next". Arcade is faster, takes points for misses, and moves on by itself.
  - Every game has a Pause button and works by keyboard or touch.
  - With "Less movement" turned on, nothing moves.
  - Sound is off unless switched on.
- **Fixed:** the tick on chosen option cards showed as "¹3" on every page.

Phase 7 (engagement), stage 1:
- **Picture lessons** at `/scenes/<chapter>`, and the chapters page now opens them first. The full lesson text is one tap away.
  - The AI rewrites each lesson as 6 to 8 short scenes of 40 to 110 words, starting with a hook a student in India would recognise.
  - Each scene has 1 to 3 pictures from Microsoft's free Fluent Emoji set (MIT licence; 206 school-topic pictures in `static/vendor/fluent-emoji`).
  - The narrator's words light up as they are spoken.
  - A tap question comes after every second scene, with a spoken explanation.
  - Scenes are made once per chapter and saved.
- **New narrator voice:** the free, open-source Kokoro voice (`utils/voice.py`), run on our own server.
  - Each clip is made once and kept in `audio_cache/`.
  - All scenes are voiced in the background as soon as the lesson is ready.
  - If Kokoro is missing or fails, the free Edge voice is used instead.
- **Experience setting** on the learning-profile form: Lively, Balanced or Calm.
  - If left blank: Balanced for a student with any listed need, Lively otherwise.
  - It sets the scene tone, movement, sound effects and voice speed.
  - It also sets the default game speed: Lively means Arcade; Balanced and Calm mean Calm.
  - Calm scenes never move on by themselves.

Phase 7, stage 2:
- **Owl Rocket**, the first game built with a real game engine (Phaser 3.90, MIT licence, kept in `static/vendor/phaser`).
  - Steer an owl on a rocket, catch stars, dodge storm clouds, then fly into the right answer.
  - Each right answer climbs higher, from the meadow to space. A missed question comes back once later on.
  - Calm speed has no storm clouds and no bonus bar, and waits for the student. "Less movement" skips the flying.
- **The game is picked at random.** Students no longer choose. Every game comes up once before any repeats. `/game/<chapter>?game=rocket` (or `slice`, `catcher`, `pairs`, `chapter`) opens one directly.
- **New game sounds**, made by `tools/make_sounds.py`. On by default, except for the Calm experience.

Phase 7, stage 3 (owner feedback after trying the prototype):
- **Faster lesson voice:** narration plays sentence by sentence; the student's sentence always goes before background
  preparation; words wait up to 4 seconds for the voice, then show with a note.
- **Webcam on the picture lesson** (when a parent allowed it).
- **Sort Catcher** holds each fact still while it is read; its fall is timed in seconds, so phones get as long as big screens.
- **The chapter's own question game** is no longer in the random mix (`?game=chapter` still opens it).
- **Sunny Pop palette:** coral, teal and sunshine yellow, navy text on cream. Calm students get softer colours.
  `tests/test_palette.py` checks every text colour reaches 4.5:1.
- **Owl Surf** (`static/js/owl_surf.js`, `?game=surf`): a second Phaser game. Tap to jump for fish (and over rocks
  in Arcade), then leap onto the right answer; each right answer moves the day from sunrise to night.
  It shares Owl Rocket's answer cards, scoring and retries.
- **The owl mascot** (`templates/_owl.html`, an original drawing in the palette colours; styles in `styles.css`).
  On the picture lesson it walks on, talks while the voice plays, waves, cheers a right answer and looks puzzled at
  a wrong one. Pictures pop in sentence by sentence, and in Lively the scene zooms in slowly, like a cartoon.
  Calm: the owl stands still. Pause and "Less movement" stop all of it.
- **The owl steps in when the webcam sees a student drifting off** (the same mood for 30 seconds), at most once a scene:
  bored or distracted pauses the lesson and asks this scene's question early (then goes back to the scene), or asks
  "Still with me?"; stressed or anxious only gets "Take your time. There's no rush."
- **Phone top bar** now scrolls away on every page (it used to cover questions).
- On phones the top bar scrolls away on the game page, so it never covers a question.

Phase 7, stage 4 (owner asked for a real animated video feel and a Neo who looks alive):
- **Animated stage** (`static/js/scene_stage.js`, `static/css/scene_stage.css`). The AI now writes a short script for
  each scene: a background (meadow, sky, space, ocean, lab, classroom, city, body, earth or plain, all painted in CSS)
  and, for each sentence, which picture is in focus, an optional 1 to 3 word label, an arrow to another picture and an
  action (grow, shake, spin, bounce). Neo walks to the picture being talked about and points at it, and the camera
  glides towards it. Sentences without a move get one automatically. Calm: Neo stands beside the picture and the
  camera stays still. Pause and "Less movement" stop all of it.
- **A question after every scene**, about that scene only (`utils/scenes.py`, `SCENES_VERSION = 2`). Lessons saved in
  the old form are made again the first time they are opened.
- **3D Neo** (`static/js/neo3d.js`, three.js 0.170 in `static/vendor/three`, MIT licence, about 171 KB gzipped, loaded
  only on the picture lesson). He waddles on his feet, turns the way he is walking, breathes, blinks, glances around,
  talks with his beak, waves, cheers, tilts his head to think and points with a wing. Devices without WebGL and
  "Less movement" keep the flat drawing.
- **Longer AI replies** (`call_llm(..., long_reply=True)`: 6000 tokens, less hidden thinking) so the scene script is
  never cut off. A lesson costs about 2,400 tokens; Groq's free tier allows 8,000 tokens a minute, so about 3 new
  lessons a minute. Lessons already made are served from the database and cost nothing.

## 7. Known gaps (not yet built)

- A lawyer's review of the privacy notice, [docs/PRIVACY_NOTES_FOR_LAWYER.md](docs/PRIVACY_NOTES_FOR_LAWYER.md) and the breach plan.
- A contact email for privacy questions (`SUPPORT_EMAIL` in `.env`). Until it is set, the privacy notice says to ask the teacher.
- Names and phone numbers in the breach plan's "Who does what" table.
