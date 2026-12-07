# Putting NeuroLearn online

Two ways to run NeuroLearn for a pilot:

- **A. Free hosting (PythonAnywhere).** Use this for demos and a first trial.
- **B. A school's own server or computer.** Use this for a real pilot with a school.

Nothing here has been deployed yet. Each step needs the owner's go-ahead.

## Before either option

- You need a Groq API key (free plan) in `.env`. It makes the lessons and reads photos.
- Copy `.env.example` to `.env` and fill it in.
  - Make `SECRET_KEY` a long random value. To get one, run:
    `python -c "import secrets; print(secrets.token_hex(32))"`
  - Set `ADMIN_USERNAMES` to your own NeuroLearn username. That lets you open `/admin/pilot`, the private pilot numbers page.
  - Never share `.env`. Never put it in git.

## A. Free hosting: PythonAnywhere

**Why this host**

- Render's free plan deletes the database every time the app restarts. Most free hosts do the same.
- PythonAnywhere's free plan keeps files, and it gives an `https://yourname.pythonanywhere.com` address.
- Groq (`api.groq.com`) is on its list of sites a free account may reach. We checked this in December 2026.

**Limits of the free plan**

- The free plan allows only a small amount of processing time each day.
- You must press "Run until 3 months from today" once every three months, or the site stops.
- You can't use your own domain name.
- Outgoing email may be blocked. If consent emails don't send, use the "Send the email again" button after upgrading, or move to option B.
- The servers are outside India. Tell the school this before you store real student data there.

**Steps**

1. Create a free account at pythonanywhere.com.
2. Open a Bash console and run:
   ```
   git clone <your repo URL> neurolearn
   cd neurolearn/output_project_modified
   python3.13 -m venv .venv && . .venv/bin/activate
   pip install -r requirements.txt
   ```
3. Upload your `.env` file into `output_project_modified` using the Files tab. Add these lines to it:
   - `HTTPS=1`
   - `TRUST_PROXY=1`
   - `DATABASE_PATH=/home/<you>/neurolearn/output_project_modified/neurolearn.db`
4. Set up the web app:
   1. On the Web tab, choose "Add a new web app", then "Manual configuration", then Python 3.13.
   2. Set the virtualenv to `/home/<you>/neurolearn/output_project_modified/.venv`.
   3. Edit the WSGI file so it contains only:
      ```python
      import sys
      sys.path.insert(0, "/home/<you>/neurolearn/output_project_modified")
      from wsgi import application
      ```
   4. Under "Static files", map the URL `/static/` to the directory `/home/<you>/neurolearn/output_project_modified/static`.
   5. Turn on "Force HTTPS", then press Reload.
5. Set up daily backups. On the Tasks tab, add a daily task:
   `/home/<you>/neurolearn/output_project_modified/.venv/bin/python /home/<you>/neurolearn/output_project_modified/tools/backup_db.py`
6. Check that it works:
   1. Open the site.
   2. Sign up a test teacher.
   3. Add a test student.
   4. Upload a photo of a textbook page.
   5. Open `/admin/pilot`.

## B. A school's own server or computer

Any Windows or Linux computer that stays on during school hours will work. Run:

```
cd output_project_modified
python -m venv .venv
.venv\Scripts\activate          (Linux: . .venv/bin/activate)
pip install -r requirements.txt
python serve.py
```

- **Who can open it:** Students on the school network go to `http://<that computer's address>:8000`.
- **Webcam:** Browsers only allow the webcam on `https://` addresses or on the computer itself. On a school network without https, the mood feature will not start. Lessons, quizzes and everything else still work.
- **Getting https:** The school's IT team can put the app behind their usual web server, such as IIS, nginx or Caddy. If they do, set `HTTPS=1` and `TRUST_PROXY=1` in `.env`.
- **Start automatically:** Use Windows Task Scheduler with "At startup", or a Linux systemd service, to run `python serve.py`.
- **Backups:** Run `python tools/backup_db.py` once a day with Task Scheduler or cron. Copies go to `backups/` and contain student data. Keep them on the school's protected machine, or on an encrypted drive.
- **Restore a backup:**
  1. Stop the app.
  2. Copy a file from `backups/` over `neurolearn.db`.
  3. Start the app.

## After any update

Run the tests before restarting:

```
python -m pytest -q
```

All tests must pass.
