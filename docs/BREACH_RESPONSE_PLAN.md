# NeuroLearn: what to do if personal data is exposed (breach response plan)

**Status:** DRAFT for legal review. Written 8 December 2026 from public summaries of the DPDP Rules 2025 and the CERT-In Directions 2022. It is not legal advice. Check every deadline with the lawyer.

**What counts as a breach:** any time personal data is seen, copied, changed, lost or deleted by someone who shouldn't have done it. For example:
- a stolen laptop or backup drive;
- a leaked `.env` file or API key;
- a student seeing another student's data;
- the database being copied off the server;
- an email or report sent to the wrong parent.

Most NeuroLearn users are children, and learning profiles describe conditions such as ADHD or autism. **Treat every breach as serious.**

## Who does what

| Role | Who (fill in) | Phone |
|---|---|---|
| Breach lead: decides and signs off | | |
| Technical lead: contains and investigates | | |
| Lawyer | | |
| School contact (during a pilot) | | |

## The first hour: contain

1. **Write down the time you found out.** The legal clocks start from when you became aware.
2. **Stop the leak without destroying evidence.**
   - If the server is compromised, take the site offline:
     - PythonAnywhere: Web tab, then Disable.
     - School server: stop `serve.py`.
   - If a key leaked, change it at once: `SECRET_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `HUGGINGFACE_API_KEY`, SMTP password. Changing `SECRET_KEY` signs everyone out and voids old consent links.
   - If a backup or laptop is lost, list exactly which backup files were on it.
3. **Keep evidence.** Copy server logs and the affected database file to a safe, encrypted place before changing anything else. Don't email the data around.
4. **Start a written log.** Record what happened, when, who did what, and every decision. Use the template below.

## Within 6 hours: CERT-In (if it is a cyber incident)

The CERT-In Directions of April 2022 require cyber security incidents, including data breaches, to be reported to CERT-In within **6 hours** of noticing them. Sources from 2026 describe the directions as still in force.

Report through the CERT-In incident reporting page (incident@cert-in.org.in). Confirm the current method and whether it applies with the lawyer.

## Without delay: tell the Data Protection Board (first notice)

DPDP Rules 2025, Rule 7(2)(a). Send a description of the breach:
- its nature;
- its extent;
- when it happened;
- where it happened;
- its likely impact.

## Without delay: tell each affected person

DPDP Rules 2025, Rule 7(1). For a child, tell the parent: use the parent email in the `learners` table, or the teacher who manages the student. Use plain, short language. Include:
1. what happened, how much data, and when;
2. what it is likely to mean for them;
3. what we have done and are doing to reduce the risk;
4. what they can do to protect themselves, for example changing their password;
5. who to contact with questions: name, email and phone.

A template message is below.

## Within 72 hours: detailed report to the Board

DPDP Rules 2025, Rule 7(2)(b). If you need longer, ask the Board in writing. Include:
- updated, detailed information about the breach;
- the facts and reasons that led to it;
- what was done, or is planned, to reduce the risk;
- anything known about who caused it;
- the fixes that will stop it happening again;
- a report of the notices sent to affected people.

**Dates:** sources say Rule 7 takes effect around **13 May 2027**, 18 months after the Rules were published on 13 or 14 November 2025. Follow it from the pilot's start anyway; it is good practice, and schools will expect it.

## During a school pilot

The school may be the party legally responsible for the students' data (see question 1 in `PRIVACY_NOTES_FOR_LAWYER.md`). Tell the school contact **at once**, and agree who sends which notice.

## Afterwards (within 2 weeks)

- **Fix the root cause.** Add a regression test so the same bug can't come back.
- **Review:**
  - What would have caught this sooner?
  - Do we keep data we don't need?
  - Should backups be shorter-lived or encrypted?
- **Update this plan.**

## Where NeuroLearn data lives (for the investigation)

| Data | Location |
|---|---|
| Accounts, students, learning profiles, lessons, quiz results, mood readings, reports | SQLite database (`DATABASE_PATH`, default `neurolearn.db`) |
| Copies of the above (14 days) | `backups/` (`BACKUP_DIR`) |
| Signed-in sessions (may hold a student's name, profile and current lesson) | `flask_session/` folder |
| Keys and passwords | `.env` (never in git) |
| What we send to outside services | Groq (study material, photos, lesson instructions), Microsoft text-to-speech (lesson text), Hugging Face and Wikimedia (picture prompts), email provider (consent emails, reports) |

## Templates

**Incident log entry**

```
Time found:            Found by:
What happened:
Data involved (which tables, how many students/adults):
Contained at (time, how):
CERT-In notified (time, ref):
Board first notice (time):     Board 72-hour report (time):
People notified (count, time, how):
Root cause:            Fix and test added:
```

**Message to a parent (adapt; plain words, no jargon)**

> Subject: Important: a problem with [student]'s NeuroLearn information
>
> On [date] we found that [what happened, in one sentence]. This affected [which information, e.g. "the learning profile and quiz results"].
> This could mean [likely consequence, e.g. "someone outside NeuroLearn may have seen this information"].
> We have [what we did, e.g. "closed the gap and changed all passwords"].
> You can [what they can do, e.g. "change your password" / "ask us to delete the account"].
> If you have questions, contact [name] at [email] or [phone].
> We are very sorry.
