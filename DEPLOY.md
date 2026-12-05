# Publishing the app (cloud, reachable from anywhere)

The app is packaged as a Docker image (`Dockerfile`). Any host that runs a Docker container and gives you **HTTPS** will work.
Nothing was deployed from this machine: you create the host account and run the steps.

## Database: Neon PostgreSQL in production, SQLite locally
The app chooses its database from one setting:

| `DATABASE_URL` | Database | Used for |
|---|---|---|
| set | PostgreSQL (Neon) | the live app. Tables are created automatically on first start. **No persistent disk needed.** |
| not set | local SQLite file `data/tracker.db` | your computer and the automated tests |

- Use Neon's **pooled** connection string (the host name contains `-pooler`) on the live app.
- Put the app's host in the **same region as the Neon database** (for example `us-east-2`). Each request makes several database round trips, so distance adds up.
- If the connection string has ever been pasted into a chat or shared, **reset the password in the Neon console** and update the secret.
- Local `.env` has the Neon line commented out on purpose, so running on your own computer never touches production data.

## What the host must provide
| Need | Why |
|---|---|
| Run the `Dockerfile`, port **8080** | The app listens on `PORT` (default 8080 in the image) |
| **HTTPS** in front (hosts do this for you) | Passwords and login cookies must not travel in plain text |
| **Exactly one instance** | Login rate-limiting is held in memory. Do not run 2+ copies without moving that out |
| Health check path `/healthz` | Restarts the app if it hangs. It also proves the database is reachable |

## Settings (environment variables / secrets)
Set these on the host. Put them in the host's **secrets** feature, not in files you share.

| Variable | Value |
|---|---|
| `DATABASE_URL` | Your Neon pooled connection string |
| `INITIAL_ORDERER_EMAIL` / `INITIAL_ORDERER_PASSWORD` | Orderer login you choose (password at least 8 characters) |
| `INITIAL_STORE_EMAIL` / `INITIAL_STORE_PASSWORD` | Store person login you choose |
| `COOKIE_SECURE`, `HOST`, `PORT`, `FORWARDED_ALLOW_IPS` | Already set correctly inside the image. Only change `PORT` if your host needs a different one |

The starter logins are only created when the users table is empty (first start). To add or reset users later, run
`python add_user.py "Name" email orderer|store NewPassword123` in a shell on the running container (with `DATABASE_URL` set).

## Example: Fly.io (Docker, deploys from this folder, no GitHub needed)
Check Fly's current documentation first, since commands and prices change. Roughly:

1. Install `flyctl` and run `fly auth signup` (or `fly auth login`).
2. In the project folder: `fly launch --no-deploy` (accept the detected Dockerfile; set the internal port to 8080).
   Choose a region near your Neon database.
3. Add the secrets: `fly secrets set DATABASE_URL=... INITIAL_ORDERER_EMAIL=... INITIAL_ORDERER_PASSWORD=... INITIAL_STORE_EMAIL=... INITIAL_STORE_PASSWORD=...`
4. Keep a single machine: `fly scale count 1`.
5. `fly deploy`, then open the URL it prints (`https://<name>.fly.dev`).

Render, Railway and similar hosts work the same way: Docker deploy, the secrets above, one instance. No disk is needed because the data lives in Neon.

## After it is live
- Share logins in person or through a password manager, not chat or email.
- **Backups:** Neon keeps point-in-time history on its plans, but the length depends on your plan. Check it in the Neon console and consider periodic exports too.
- **Test first** with a fake order sheet: log in as both roles, upload, receive, restart the app, and confirm the data is still there.
- Free Neon databases can pause when idle, so the first request after a quiet period may be slow.
- Logins are limited to 5 wrong tries per address+email, then a 5-minute wait.
- The automated tests can also run on Postgres in a throwaway schema: set `TEST_DATABASE_URL` to Neon's **direct** (non-pooler) URL, then run `python -m unittest discover -s tests`.
