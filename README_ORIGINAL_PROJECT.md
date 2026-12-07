# NeuroLearn: how the original project worked

This describes NeuroLearn as it was first uploaded on 10 April 2026 (git commit `9144cdf`), before any of the repair work. To see that version of the code, run `git checkout 9144cdf`. Run `git checkout main` to come back.

For the current version, see [README_CURRENT_BUILD.md](README_CURRENT_BUILD.md).

## What it was

NeuroLearn took a PDF or pasted text and used AI to turn it into a course. The course had:
- a syllabus of 7 to 10 chapters;
- a narrated lesson for each chapter, with a voice;
- a mini-game and a quiz for each chapter;
- points (XP), badges and a public leaderboard.

It was built for students with learning differences. A parent form described the student's needs, and the AI changed the lessons to match.

## Technology

| Part | What was used |
|---|---|
| Server | Python with Flask 3.0, one big `app.py` file (about 2,100 lines) |
| Data | SQLite file `neurolearn.db`: users, topics, chapters, emotion logs, leaderboard |
| AI text | OpenRouter (free router) and Groq (Llama 3.3 70B and Llama 3.1 8B) |
| Voice | Microsoft Edge text-to-speech (`edge-tts`) |
| Pictures | Hugging Face image model, for comic panels |
| Webcam | face-api.js, loaded from a public CDN, read facial expressions in the browser |
| Look | Dark "neuro-futuristic" style: glassmorphism and gradients, Tailwind loaded from a CDN |

## How a student used it

1. **Sign up or log in.** Username, email and a password of 6 or more characters. Any role could be chosen. There was also a guest mode.
2. **Upload.** A PDF (text PDFs only) or pasted text on the home page.
3. **Onboarding.** Name, learning style ("Focus" calm prose or "Energy" raps and songs), voice and mood.
4. **Parent form (optional).** A long form about needs: ADHD, dyslexia, dysgraphia, dyscalculia, autism, anxiety, sensory, processing speed and memory. The page said "No data is stored permanently", but the answers were kept in the session.
5. **Syllabus.** The AI split the material into chapters on a roadmap page.
6. **Lesson.** For each chapter the AI wrote a 400 to 600 word script.
   - The page read it aloud and showed diagrams.
   - Background music started by itself.
   - Extra modes: a comic ("manga") version with AI pictures, a "simple mode" with picture cards, and an AI tutor chat.
7. **Webcam mood detection.** This was on for everyone. Moods were shown on screen and saved, and the page could change itself in response.
8. **Game.** A canvas game: sequence sort, label match, true/false with a timer, word builder or concept connect.
9. **Quiz.** The browser worked out the score and sent it to the server.
10. **Results.** XP, a badge, the public leaderboard, and a shareable "Learning DNA" picture that included mood readings.

**Other parts**
- A parent dashboard showing emotion analytics.
- "Study Battle": a pretend video-call quiz against a simulated opponent.

## How to run it (as it was)

```
pip install -r requirements.txt
# .env with OPENROUTER_API_KEY and GROQ_API_KEY
python app.py           # opened on http://localhost:8000
```

## Problems found when the repair started (December 2026)

These were found and fixed in Phases 0 to 6. The details are in [README_CURRENT_BUILD.md](README_CURRENT_BUILD.md).

**Safety and privacy**
- The secret key was hard-coded in the source.
- Debug mode could run code on the machine.
- There was no parent consent for children.
- The webcam ran for everyone.
- Children's names and moods were public on the leaderboard.

**Students could see each other's data**
- Lessons were stored by chapter number only, so every user shared one list.
- Starting a topic wiped everyone's lessons.

**Cheating**
- Quiz scores and battle points came from the browser, so they could be faked.

**Script injection**
- AI text and leaderboard names were inserted into pages as HTML. A crafted name or AI answer could run code in other users' browsers (cross-site scripting).

**AI reliability**
- AI answers were not checked. Broken answers became generic placeholder questions.
- Some fallback paths crashed.

**Honesty**
- The parent form wrongly said nothing was stored.
- Study Battle pretended to be a live video call.
- The landing page claimed "clinical" results.

**Accessibility**
- The games were mouse-only and unreadable on phones.
- Some choices could not be reached by keyboard.
- Timers pressured students with anxiety.
- Animations looped.

**Upkeep**
- There were no tests.
- About 40 debug messages printed student content into the server log.
- Several unused files were left in the project.
