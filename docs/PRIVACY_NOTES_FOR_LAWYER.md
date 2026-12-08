# NeuroLearn: personal data notes for legal review (DRAFT)

**Status:** This is a draft written to help a lawyer review NeuroLearn against India's Digital Personal Data Protection Act, 2023 (DPDP Act) and the DPDP Rules, 2025. It is not legal advice and has not been reviewed by a lawyer.

Last updated: 7 December 2026.

## 1. What NeuroLearn collects

| Data | From whom | Why | Where it is kept | How long |
|---|---|---|---|---|
| Username, email, password (stored only as a hash) | Teachers, parents, students | Sign in | App database | Until the account is deleted (no deletion feature yet, see section 5) |
| Student first name and date of birth | Teacher or parent, or the student | Age check; consent; greeting | App database | As above |
| Parent's email | Students under 18 | Ask the parent to approve the account | App database; one email sent | As above |
| Learning profile (for example ADHD, dyslexia, autism, anxiety, reading preferences) | Teacher or parent | Adapt lessons | App database | As above |
| Uploaded study material (text, PDFs, photos of textbook pages) | Student | Make lessons | Text kept in the database; photos are not stored | As above |
| Quiz scores, finished chapters, points | Created by use | Progress and reports | App database | As above |
| Mood readings from the webcam (a label such as "focused" plus a confidence number; no images) | Only if a parent allows it | Suggest breaks | App database | Deleted after 30 days (setting `EMOTION_LOG_DAYS`) |
| Progress reports emailed to a parent | Teacher or parent | Share progress | Copy in the database; email | As above |

No third-party analytics or advertising tools are used. The owner's "pilot numbers" page shows only totals.

## 2. Who else receives data (processors)

- **Groq (AI service; OpenRouter only if configured).**
  - They receive the study material and lesson instructions derived from the learning profile. For example: "use short sentences, the reader has ADHD".
  - Photos of textbook pages are sent to Groq to read the text.
  - The student's name is not placed in the AI instructions. A photo could still show a name, for example a name written on a notebook.
  - **For the lawyer:** whether describing a learning need to an AI service is a disclosure that needs specific consent or notice.
- **Microsoft Edge text-to-speech.** Receives lesson text to read aloud.
- **Email provider (SMTP).** Receives parent emails, consent links and reports.
- **Hosting provider.**
  - Free trial: PythonAnywhere, servers outside India.
  - School pilot: the school's own server.
- **Webcam models.** These are now served by NeuroLearn itself. No outside site learns when the webcam is used. Face analysis runs only in the student's browser.

## 3. Children's data: what the law appears to require

These points are based on public summaries of the DPDP Act and Rules. Please check them against the official text, G.S.R. 846(E) of 13 November 2025.

- **Section 9 and Rule 10:** verifiable consent of a parent before processing a child's data (anyone under 18). Sources say this comes into force 18 months after the Rules were published, which is around **May 2027**.
- **Rule 10 checks:** the Rules ask the Data Fiduciary to check that the person giving consent is an adult. Methods mentioned include reliable identity and age details already held, a token from an authorised entity, or DigiLocker.
  - **NeuroLearn today:** the parent clicks a signed link sent to the email the student typed, and states they are the parent. **For the lawyer:** is this enough, or is a stronger check needed?
- **No tracking or behavioural monitoring of children, and no targeted advertising.**
  - The webcam mood feature may count as behavioural monitoring.
  - There is an exemption for educational institutions in Rule 12 and the Fourth Schedule. Sources disagree on whether it covers an outside learning app used by a school.
  - **For the lawyer:** should the webcam feature stay off for under-18s until this is clear?
- **Notice:** a plain-language notice in English, and in Hindi if possible, listing the data, its purpose, and how to withdraw consent or complain.

## 4. Questions for the lawyer

1. In a school pilot, who is the Data Fiduciary: the school or NeuroLearn? Do we need a data processing agreement with the school?
2. Is our parent-approval method enough for "verifiable" consent under Rule 10?
3. Is the learning profile (needs such as ADHD or autism) a special category we must treat differently? Can it be sent to an AI service outside India?
4. Can the webcam mood feature be used with under-18s at all, given the rule on behavioural monitoring?
5. Is hosting outside India acceptable for the free trial?
6. What wording do we need for the privacy notice, the consent screen, and the terms of use?
7. What should our data-breach response plan include (who to tell, and how quickly)?

## 5. What has been built since the first draft (8 December 2026)

- Download and delete:
  - "My account" lets anyone download or delete their own data.
  - Teachers and parents can do the same for each student.
  - Deleting removes the data from the live database at once. Backup copies are replaced within 14 days.
- A draft privacy notice at `/privacy`, linked from sign-up and the parent-approval page.
- A draft breach response plan in `docs/BREACH_RESPONSE_PLAN.md`.

Still open: a contact email for privacy questions (`SUPPORT_EMAIL`), and the lawyer's review of all three.
