# Going live

Do this only after the `v2` preview works the way you want. Preview accounts and content do not
move to production: it starts with an empty database.

## 1. Password reset email (Gmail)
1. Turn on 2-Step Verification on the Google account that will send the email.
2. Create an app password at https://myaccount.google.com/apppasswords
3. In Vercel add `MAIL_SERVER=smtp.gmail.com`, `MAIL_PORT=587`, `MAIL_USERNAME=` your Gmail
   address and `MAIL_PASSWORD=` the app password. Tick Preview and test "Forgot password?" first.

## 2. Production settings in Vercel (tick Production)
- `SECRET_KEY`: a new one (`openssl rand -hex 32`), not the preview value
- `OPENROUTER_API_KEY` (and `OPENROUTER_MODELS` if you use it)
- `CLOUDINARY_URL`
- the four `MAIL_` values
- `APP_URL`: your production address, such as `https://studyhub1.vercel.app`
- Do not add `APP_ENV`.

## 3. Production database
1. Vercel > Storage > your Neon database: connect it to **Production** as well as Preview.
   Check `DATABASE_URL` is then listed for Production.
2. Neon > SQL Editor > select the **main** branch > paste `studyhub-production-setup.sql` > Run once.
   It expects an empty database. If it says a table already exists, stop and ask for help.

## 4. Release
1. On GitHub open a pull request from `v2` into `main`, wait for the green tick, then merge.
2. Wait for the Production deployment in Vercel to show Ready.

## 5. First use
1. Register your account on the live site.
2. In Neon (main branch) run:
   `UPDATE users SET role = 'owner' WHERE lower(email) = lower('you@example.com');`
3. Test: log in and out, reset a password, add a note, use one AI tool, upload a test paper,
   host a quiz and join it from a second account.

## Later
- Take any old Railway site offline: it still has the unsafe password reset.
- Free AI models can change or keep prompts; move to a paid or private model before wide use.
- Vercel's Hobby plan is for non-commercial use.
