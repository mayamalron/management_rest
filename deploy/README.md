# Running the app on a server

One Linux server with Docker runs everything: the app, the database, HTTPS and nightly backups ([`docker-compose.prod.yml`](../docker-compose.prod.yml)).

## What you need

- A server with Ubuntu 24.04, 2 CPUs and 4 GB of memory. Turn on the provider's own server backups too: the nightly backups are on the same disk.
- A domain name such as `wine.example.com`, with a DNS **A record** pointing to the server's IP address.
- In the provider's firewall, open only ports 22 (SSH, ideally only from your address), 80 and 443.
- The Tel Aviv font needs a Fontef website licence registered for this domain. Without the font files the app uses Heebo.

## First time

On the server:

```bash
curl -fsSL https://get.docker.com | sh
git clone https://github.com/mayamalron/management_rest.git && cd management_rest
cp .env.example .env && chmod 600 .env
```

Edit `.env`. The server uses these; leave the others as they are:

| Setting | Value |
|---|---|
| `SITE_ADDRESS` | the domain, without `https://` |
| `POSTGRES_PASSWORD` | `openssl rand -hex 24` (letters and digits only) |
| `JWT_SECRET` | `openssl rand -hex 32`. Not the one from your computer |
| `ANTHROPIC_API_KEY` | optional |
| `INVOICE_EMAIL`, `INVOICE_EMAIL_PASSWORD` | optional: [invoices by email](MAILBOX.md) |

Then start it. The HTTPS certificate is created by itself once the domain points to the server.

```bash
docker compose -f docker-compose.prod.yml up -d --build --wait
```

## Move the data from your computer

On your computer, in the project folder. The first command prints the folder it made:

```bash
deploy/export.sh
scp -r backups/NAME USER@SERVER:management_rest/backups/
scp frontend/public/fonts/*.woff2 USER@SERVER:management_rest/frontend/public/fonts/
```

On the server:

```bash
deploy/restore.sh backups/NAME
docker compose -f docker-compose.prod.yml up -d --build --wait   # includes the fonts
docker compose -f docker-compose.prod.yml exec api python -m app.set_password owner@example.com --new-email YOU@EXAMPLE.COM
```

**Set the new password before sharing the address:** the restored data has the demo login. From then on work only on the server; changes made on the computer don't reach it.

## Afterwards

- **Update to the newest version on `main`:** `deploy/update.sh`. It makes a backup first.
- **Backups:** every night at 04:00 into `backups/`, kept for 14 days (`BACKUP_KEEP_DAYS`). Copy one elsewhere now and then. They hold real data: never commit them.
- **Back up now:** `docker compose -f docker-compose.prod.yml run --rm backup sh /deploy/backup.sh once`
- **Go back to a backup:** `deploy/restore.sh backups/NAME`. It saves the current data first.
- **What is happening:** `docker compose -f docker-compose.prod.yml logs --tail 100 api` (or `web`, `backup`)

After 10 wrong passwords for one email, or 50 from one address, logging in from that address is blocked for 15 minutes.
