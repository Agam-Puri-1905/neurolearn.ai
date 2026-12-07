# NeuroLearn

A learning web app that adapts lessons to how each student learns, including students with ADHD,
dyslexia, autism, anxiety and other learning needs. Built with Flask and SQLite. The app lives in
`output_project_modified/`.

## Set up

```
cd output_project_modified
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt -r requirements-dev.txt   # macOS/Linux: .venv/bin/pip
cp .env.example .env        # then fill in SECRET_KEY, the AI keys and the email settings
.venv/Scripts/python app.py  # http://127.0.0.1:8000
```

## Tests

```
.venv/Scripts/python -m pytest -q
```

Tests use a temporary database and fake AI and email, so they cost nothing and need no keys.

## Styles

The look ("Calm Paper") is defined once as colour variables at the top of `static/css/styles.css`
(light, dark and high-contrast). Pages use Tailwind classes such as `text-ink-2` or `bg-primary-soft`,
compiled into `static/css/tailwind.css`. After changing a template, rebuild it:

```
tools/tailwindcss.exe -i static/css/tailwind.input.css -o static/css/tailwind.css --minify
```

`tools/tailwindcss.exe` is the standalone Tailwind v3.4.17 compiler for Windows (not stored in git; download
`tailwindcss-windows-x64.exe` from the Tailwind v3.4.17 GitHub release and rename it). Do not use hex colours
in pages: use the palette names, so dark mode and high contrast keep working.

## Database

The app updates the database itself when it starts. By hand:

```
python db.py migrate             # apply pending changes
python db.py rollback <number>   # undo changes back to that version
```

## Ready-made CBSE lessons

Lessons are written fresh by the AI from the CBSE chapter list (NCERT textbook text is not used:
NCERT does not allow it inside software without written permission). Each chapter has three
versions: standard, simplified, and calm. Students only see versions a reviewer has approved.

1. Give a teacher or parent account reviewer access (from the server, not the website):
   `python db.py reviewer <username> on` (use `off` to remove it).
2. Sign in with that account and open **Review lessons**. Upload the chapter list as a CSV file:

   ```
   class,subject,chapter,title,learning_outcomes
   7,Science,1,Nutrition in Plants,Explain photosynthesis; Name the parts of a leaf
   ```

   Take titles and outcomes from the official syllabus at cbseacademic.nic.in.
3. Write drafts for a whole subject (uses the AI; about a minute per lesson):
   `python library.py generate --class 7 --subject Science`
   Add `--version calm` for one version only, or `--redo` to rewrite existing lessons.
4. Review each draft: correct the text and quiz if needed, then **Save and approve**, or **Reject** with a reason.

## Project overview

- [README_CURRENT_BUILD.md](README_CURRENT_BUILD.md): what NeuroLearn is now, how it is built, and every change by phase.
- [README_ORIGINAL_PROJECT.md](README_ORIGINAL_PROJECT.md): how the original upload worked and the problems found in it.

## Running a pilot

- [docs/DEPLOY.md](docs/DEPLOY.md): free hosting (PythonAnywhere) or a school's own server, HTTPS, daily backups (`tools/backup_db.py`).
- [docs/TEACHER_GUIDE.md](docs/TEACHER_GUIDE.md): setting up students, computer-lab and single-classroom-screen sessions.
- [docs/PRIVACY_NOTES_FOR_LAWYER.md](docs/PRIVACY_NOTES_FOR_LAWYER.md): DPDP draft notes and open questions (not legal advice).
- Owner-only pilot numbers: set `ADMIN_USERNAMES` in `.env`, then open `/admin/pilot`.
- Photos and scanned PDFs (up to 10 pages) are read with a Groq vision model (`OCR_MODEL`); the text is always shown for checking first.
