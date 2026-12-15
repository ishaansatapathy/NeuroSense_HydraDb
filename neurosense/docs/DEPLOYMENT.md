# Deploying NeuroSense

One Linux server runs everything with Docker Compose: Caddy (HTTPS) → nginx (website) → FastAPI (API). The database is
PostgreSQL on Neon (or the optional local container). Staging and production are the same setup with a different
domain and a different database.

```
browser ──HTTPS──▶ caddy :443 ──▶ web (nginx :8080) ──/api──▶ api (uvicorn :8000) ──▶ PostgreSQL (Neon)
                                                                  └──▶ /app/data (scan images, volume)
```

## 1. Before the first deploy

| Decision | Why it matters |
|---|---|
| **Server region** | Scan images live on this server's disk. Pick a region your data rules allow (for patients in India, an India region). |
| **Database region** | Neon projects are created in one region and cannot move: create the project where the data may live. Staging uses a Neon *branch* of production's project, or a separate project with no real data. |
| **Domain** | Two DNS `A` records pointing at the server, for example `app.example.com` and `staging.example.com`. |
| **Who holds the keys** | `.env` on the server holds the database password and API keys. Only people who run the server should read it. |

Server: any Linux VM with 2 vCPU, 4 GB RAM and 30 GB disk is enough to start (the scan model runs on CPU). Install
Docker Engine with the Compose plugin and open ports 80 and 443 only.

## 2. First deploy

```bash
git clone https://github.com/<you>/NeuroSense_HydraDb.git && cd NeuroSense_HydraDb/neurosense
python3 train_rehab_model.py              # the rehab models the image copies (synthetic data, a few seconds)
scp brain_scan_classifier.pt brain_scan_classifier_meta.json <server>:NeuroSense_HydraDb/neurosense/models/   # the scan model is not in git
cp .env.example .env && nano .env         # DATABASE_URL, OPENAI_API_KEY, ELEVENLABS_API_KEY
mkdir -p backups && sudo chown 10001 backups

export SITE_DOMAIN=app.example.com APP_VERSION=$(git rev-parse --short HEAD)
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
docker compose exec api python scripts/create_admin.py --email you@example.com --name "Your Name"
curl -s https://$SITE_DOMAIN/api/health      # {"status": "ok", "version": "...", "storage": "postgres", ...}
```

`docker-compose.prod.yml` sets `APP_ENV=production`, `COOKIE_SECURE=1`, `ALLOW_GUEST_LOGIN=0` and `REQUIRE_CONSENT=1`.
In production the API **refuses to start** if any demo-only setting is still on, and names it.

## 3. Staging

Same commands on the same or another server, with `SITE_DOMAIN=staging.example.com` and a staging `DATABASE_URL`.
Use staging for every change first; it is also the safe place to run an investor or clinic demo with demo patients
(`scripts/seed_demo.py`). Never copy real patient data into staging.

## 4. Updating and rolling back

```bash
git pull && export APP_VERSION=$(git rev-parse --short HEAD)
docker compose exec api python scripts/backup.py            # always back up first
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

Database migrations (`db/migrations/`) run by themselves when the API starts, in one transaction. They only add, so the
previous version of the code still runs against a migrated database: to roll back, check out the previous commit and run
the same `up -d --build`.

## 5. Backups

```bash
docker compose exec api python scripts/backup.py      # → ./backups/neurosense-backup-<UTC time>.zip
```

The zip holds every table (as CSV) and every scan image, but no login sessions. Run it nightly from cron and copy the
zip off the server to **encrypted** storage with a retention rule (for example 30 daily, 12 monthly):

```cron
15 2 * * * cd /home/deploy/NeuroSense_HydraDb/neurosense && docker compose exec -T api python scripts/backup.py >> backups/backup.log 2>&1
```

Restore into an **empty** database (a new Neon branch or project) with
`docker compose exec api python scripts/backup.py --restore backups/<file>.zip`. Test a restore every quarter: a backup
nobody has restored is a hope, not a backup. Neon's point-in-time restore covers the database as well; the zip adds the
scan images and a copy that does not depend on one provider.

## 6. Watching it

- `docker compose logs -f api` shows one JSON line per API request (route, status, duration, role; no patient ids) and
  `server_error` / `client_error` lines. Every response carries an `X-Request-ID` header and every server error
  returns it in its body, so one failing request can be found in the log and in the audit trail.
- `GET /api/health` for an uptime monitor (UptimeRobot, Better Stack, ...): `status` is `degraded` when the database is
  unreachable.
- Optional Sentry: `pip install sentry-sdk` in the image and set `SENTRY_DSN`. Request bodies, cookies, headers, query
  strings and user details are stripped before anything is sent (`observability.scrub_event`).
- The audit trail: `GET /api/admin/audit` (admins), and each patient's own access log on the Privacy page.

## 7. Security checklist for a production server

- [ ] `APP_ENV=production` (the compose override sets it); the API starts without complaints
- [ ] HTTPS works and `http://` redirects to it
- [ ] Only ports 80 and 443 are open; SSH by key only
- [ ] `.env` readable by the deploy user only (`chmod 600 .env`)
- [ ] Nightly backup runs, is copied off the server encrypted, and a restore was tested
- [ ] The first admin's password is long and unique; no shared accounts
- [ ] Database and server in a region your data rules allow
- [ ] Data processing agreements with OpenAI, ElevenLabs and Neon reviewed (they process data for you)
- [ ] The consent text (`consent.py`) reviewed by a lawyer before real patients use the app
