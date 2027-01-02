# StudyHub 2.0

A Flask study app: subjects and notes, AI study tools, flashcards, mind maps, exam countdowns,
a Pomodoro timer, study groups and an opt-in leaderboard.

Password reset is turned off until it can be done by email: the earlier version changed a
password for anyone who knew the account's address.

Group members can read notes shared with their group and use the study tools on them
(AI, flashcards, mind map, export). Only the owner can change a note.

## Admin panel

Set the first owner with SQL (register the account first):

```sql
UPDATE users SET role = 'owner' WHERE lower(email) = lower('you@example.com');
```

The owner appoints and removes admins at `/admin/users`. Admins publish sources, send
announcements, suspend students and set the daily AI limit. They can also write quizzes, draft
sources and quizzes with AI (saved only after review), send sources to study groups and see graphs.

## Past papers and image storage

Past-paper pages are stored in Cloudinary. Add `CLOUDINARY_URL`
(`cloudinary://API_KEY:API_SECRET@CLOUD_NAME`, from the Cloudinary console) to Vercel.
Browsers upload straight to Cloudinary with a short-lived signature, so the secret stays on the server.

## AI, maths and backups

Admins set the AI level, length, teaching style, models, limits and features at `/admin/ai`.
Maths and chemistry are written in LaTeX and drawn with KaTeX. The owner can download academic
content at `/admin/backup`; use Neon's restore tools for the whole database.

## Quiz competitions

Students host quizzes at `/compete`, share a six-character code or link, and others get one attempt
before the deadline. Answers are revealed when it closes.

## Password reset email

Set `MAIL_SERVER`, `MAIL_USERNAME`, `MAIL_PASSWORD` (and optionally `MAIL_PORT`, `MAIL_FROM`,
`APP_URL`). The "Forgot password?" link appears only when these are set. For Gmail use
`smtp.gmail.com`, port 587 and an app password.

## Coach, tutor and AI limits

Answers from quizzes, daily tests and lessons build each student's strengths, weaknesses and mistake
bank without AI calls. Tests, lessons and page explanations are saved so they are generated once.
Daily limits per student and for the whole site are set at `/admin/ai`.

## Listen, exam practice and tutor chats

Notes can be read aloud or explained part by part using the browser's own voice (no MP3 yet).
Exam practice opens three days before an exam date. The last 10 tutor chats are saved per account.

## Run locally

Python 3.12.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # Windows: copy .env.example .env
flask --app wsgi db upgrade        # creates the database
python run.py                      # http://127.0.0.1:5000
```

## Deploy to Vercel with Neon

1. Push the `v2` branch and import the repository in Vercel.
2. Keep production off this branch until you are happy: `v2` pushes create preview deployments.
3. Add Neon from the Vercel Marketplace and connect it to the project. It provides
   `DATABASE_URL` (pooled) and `DATABASE_URL_UNPOOLED` (direct). Use a separate Neon branch for
   previews, and choose a region close to the Vercel function region.
4. Add `SECRET_KEY` (`python -c "import secrets; print(secrets.token_hex(32))"`) and, for AI
   features, `OPENROUTER_API_KEY`. Do not set `APP_ENV`.
5. Create the tables from your computer, using the direct connection string of the database you
   are deploying against:
   ```bash
   DATABASE_URL_UNPOOLED="postgresql://...?sslmode=require" APP_ENV=development \
     flask --app wsgi db upgrade
   ```
   PowerShell: set `$env:DATABASE_URL_UNPOOLED` and `$env:APP_ENV` first, then run the command.
6. Redeploy, then register an account and create a subject and a note to confirm it works.

Migrations are never run automatically. Run step 5 again, for each database, after pulling a new one.

## Configuration

| Variable | Notes |
|---|---|
| `APP_ENV` | `development` locally. Unset means production. |
| `SECRET_KEY` | Required in production, at least 32 random characters. |
| `DATABASE_URL` | PostgreSQL URL; required in production. |
| `DATABASE_URL_UNPOOLED` | Direct connection for migrations. |
| `OPENROUTER_API_KEY` | Enables AI features. |
| `OPENROUTER_MODELS` | Optional comma-separated model list. |
| `TRUSTED_PROXIES` | Reverse proxies in front of the app (default 1 in production). |

## Develop

```bash
pytest
flask --app wsgi db migrate -m "describe the change"   # after editing models
```

To test on PostgreSQL, set `TEST_DATABASE_URL` to a disposable database: the tests drop all tables.

| Path | Contents |
|---|---|
| `wsgi.py` | Entry point |
| `app/routes/` | Request handlers by feature |
| `app/models/` | Database models |
| `public/static/` | CSS and JavaScript |
| `migrations/` | Database migrations |
