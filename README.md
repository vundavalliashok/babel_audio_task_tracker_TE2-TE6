# Babel Audio Task & Earnings Tracker

A Streamlit application for tracking daily task completion and USD earnings across two Babel Audio projects:

1. **TE Alphanumerics v2**
2. **Telugu Emotion Improv**

## Features

- Configure a daily target of 50–70 tasks for each project (default: 60).
- Track each task by its task number.
- Mark tasks complete independently.
- Enter the USD amount earned for each task.
- Review today's, weekly, and monthly earnings.
- View historical daily, weekly, and monthly reports.
- Select a date to review or update that day's tasks.
- Export all saved records to CSV.
- SQLite for local development; PostgreSQL for persistent cloud hosting.

## Run locally on Windows 11

Open PowerShell in this project folder.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

If `py` is not recognized but `python` works, use `python` instead of `py`.

The app opens at `http://localhost:8501`.

Local data is stored in `babel_audio_tracker.db` in the project folder.

## Push to GitHub

Create a new empty repository on GitHub, for example `babel-audio-task-tracker`.

Then run these commands from the project folder:

```powershell
git init
git add .
git commit -m "Build Babel Audio task and earnings tracker"
git branch -M main
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/babel-audio-task-tracker.git
git push -u origin main
```

Replace `YOUR_GITHUB_USERNAME` with your GitHub username. If Git asks you to authenticate, complete the browser sign-in prompt.

## Deploy on Streamlit Community Cloud

1. Push this project to GitHub.
2. Sign in at https://share.streamlit.io/ using GitHub.
3. Select **Create app**.
4. Choose the repository, branch `main`, and main file path `app.py`.
5. Deploy.

### Important: persistent cloud storage

The default SQLite database is suitable for local testing. Streamlit Community Cloud does not guarantee that files written to the app's local filesystem will persist across restarts or redeployments.

For reliable cloud storage, create a PostgreSQL database (for example, a Supabase project), copy its PostgreSQL connection string, and add it in Streamlit Community Cloud:

**App → Settings → Secrets**

```toml
DATABASE_URL = "postgresql://USER:PASSWORD@HOST:5432/DATABASE?sslmode=require"
```

Use the connection string supplied by your database provider. Keep the password private. Never commit `.streamlit/secrets.toml` or database credentials to GitHub.

The app creates its tables automatically when it starts.

## Data model

Each task is uniquely identified by:

- Work date
- Project
- Task number

A record stores completion status, earnings in USD, and last update time.

## Notes

- Earnings are stored per task and aggregated by calendar date, Monday-starting week, and calendar month.
- Reports include amounts entered for tasks, even if the completion checkbox is not ticked. This makes it possible to record a payment before marking a task complete.
- The task count setting is shared across dates for each project. Changing the target does not delete historical records.
