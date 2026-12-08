# Deployment guide

How to install the school management system on the school's server, keep it running, upgrade
it and fix common problems. Follow it from top to bottom on a new machine; every command is
given in full.

The system runs as four Docker containers described in `docker-compose.yml`:

| Service | What it does | Reachable from the network |
|---|---|---|
| `web` | Serves the app and handles HTTPS (Caddy); forwards `/api` to `backend` | yes, ports 80 and 443 |
| `backend` | The API; applies database updates (migrations) every time it starts | no |
| `db` | PostgreSQL 17, the database | no |
| `backup` | Takes a backup every day at `BACKUP_TIME` | no |

`backend`, `db` and `backup` are on an internal network with no route to the internet, so the
system works the same with the cable unplugged. Everything the school owns lives in Docker
volumes: `db-data` (the database), `uploads` (photos, documents, the logo), `backups` (daily
and manual backups) and `caddy-data` (HTTPS certificates and the local certificate authority).

## 1. Requirements

- **Server**: a PC or small server on the school network (or a VPS), 64-bit, 4 GB RAM or more,
  20 GB free disk plus room for backups. Linux (Ubuntu 24.04 LTS or Debian 13 recommended) or
  Windows 10/11 Pro with Docker Desktop. Keep it on a UPS if power cuts are common.
- **Docker Engine 24+ with the Compose plugin** (`docker compose version` must work). On
  Windows/macOS: Docker Desktop.
- **A fixed address** for the server on the school network (set a DHCP reservation in the
  router, or a static IP), and either:
  - a **LAN name** that the school's computers resolve to that address (an entry in the
    router's DNS, e.g. `sayeq.lan`) — or just use the **IP address**; or
  - a **public domain** pointing at the server, if it is on the internet.
- Ports **80 and 443** free on the server.
- Internet access is needed only to **build or download the images**. To install on a server
  that never has internet, prepare the images on another computer (section 4).

## 2. First installation (server with internet)

1. Get the code onto the server, e.g. `git clone <repository> /opt/sayeq` (or copy the folder),
   and open a terminal in it: `cd /opt/sayeq`.
2. Create the settings file and build the images (the build takes a few minutes the first
   time):

   ```
   cp .env.example .env
   docker compose build
   ```

3. Open `.env` in an editor and set:

   - `SITE_ADDRESS`: what people will type in the browser: `sayeq.lan`, `192.168.1.10`, or
     `sms.myschool.af`.
   - `TLS_MODE`: `internal` for a school network (see section 3), or your e-mail address for a
     public domain with a free Let's Encrypt certificate.
   - `SECRET_KEY` and `POSTGRES_PASSWORD`: two different long random values. Run this twice
     and paste one result into each:

     ```
     docker compose run --rm --no-deps backend python -c "import secrets; print(secrets.token_hex(32))"
     ```

     Keep a copy of `.env` somewhere safe (not on the same disk): without `POSTGRES_PASSWORD`
     the database volume cannot be opened, and a changed `SECRET_KEY` only signs everyone out.
   - `TIMEZONE` (default `Asia/Kabul`), `BACKUP_TIME` (default `22:00`) and `BACKUP_KEEP`.

4. Start everything:

   ```
   docker compose up -d --wait
   ```

   `--wait` returns when all services are healthy (about a minute). `docker compose ps` should
   show `db`, `backend` and `web` as *healthy* and `backup` as *running*.
5. Create the first admin and the usual grades, shifts and fee types:

   ```
   docker compose exec backend python -m app.cli create-admin --username admin --full-name "School Administrator"
   docker compose exec backend python -m app.cli seed-reference
   ```

   The first command asks for the password (at least 8 characters, typed twice).
6. On a school computer, open `https://<SITE_ADDRESS>` (with `TLS_MODE=internal`, first do
   section 3 on that computer). The login page appears; sign in as `admin`.
7. In the app: *Settings* (school name, logo, calendar, currency), then *Academic years*,
   *Users* for the staff accounts, and so on. Check *System*: it shows the version and that no
   backup has been taken yet; press *Back up now* once.

## 3. HTTPS on a school network (`TLS_MODE=internal`)

With `TLS_MODE=internal` the server makes its own certificates with a private certificate
authority that lives in the `caddy-data` volume. Browsers trust it once its **root
certificate** is installed on each computer, tablet or phone that uses the system. Until then
they show a warning page; do not teach users to click past it.

1. Copy the root certificate off the server:

   ```
   docker compose cp web:/data/caddy/pki/authorities/local/root.crt ./sayeq-root.crt
   ```

2. Install it on each device, as a **trusted root certification authority**:
   - **Windows**: double-click `sayeq-root.crt` → *Install Certificate* → *Local Machine* →
     *Place all certificates in the following store* → *Trusted Root Certification
     Authorities*. (Or for many PCs: `certutil -addstore -f Root sayeq-root.crt` as
     administrator, or a group policy.)
   - **macOS**: double-click it → *Keychain Access* → *System* keychain → open the certificate →
     *Trust* → *Always Trust*.
   - **Ubuntu/Debian**: `sudo cp sayeq-root.crt /usr/local/share/ca-certificates/ && sudo update-ca-certificates`.
     Firefox: *Settings → Privacy & Security → Certificates → View Certificates →
     Authorities → Import*, tick *Trust this CA to identify websites*.
   - **Android**: *Settings → Security → Encryption & credentials → Install a certificate → CA
     certificate*. **iPhone/iPad**: open the file, install the profile, then *Settings →
     General → About → Certificate Trust Settings* and switch it on.
3. Reload `https://<SITE_ADDRESS>`: no warning, a padlock.

The root certificate stays valid for 10 years and does not change while `caddy-data` is kept
(back it up with the rest, section 6). Changing `SITE_ADDRESS` later needs no reinstall.

**Public domain instead**: set `SITE_ADDRESS` to the domain and `TLS_MODE` to an e-mail
address. Ports 80 and 443 must be reachable from the internet; the certificate is fetched and
renewed automatically. No installation on the devices is needed.

## 4. Installing on a server without internet

On a computer **with** internet and Docker (any OS, same processor type as the server, usually
x86-64):

```
cd sayeq                       # the code, at the version to install
cp .env.example .env
docker compose build
docker pull postgres:17.12
docker save -o sayeq-images-0.1.0.tar sayeq-backend:0.1.0 sayeq-web:0.1.0 postgres:17.12
```

(Use the version in `SAYEQ_VERSION`.) Building on an Apple-silicon Mac for an
x86-64 server: add `DOCKER_DEFAULT_PLATFORM=linux/amd64` in front of `build` and `pull`.

Copy to the server (USB drive): `sayeq-images-0.1.0.tar`, `docker-compose.yml`, `.env.example`
and the `docs` folder. Docker itself must be installed on the server too: download its offline
packages beforehand (Docker Engine `.deb` packages, or the Docker Desktop installer).

On the server:

```
docker load -i sayeq-images-0.1.0.tar
cp .env.example .env           # fill it in as in section 2, step 3
```

To generate the two random values offline, run
`docker run --rm sayeq-backend:0.1.0 python -c "import secrets; print(secrets.token_hex(32))"`
twice. Then continue with section 2 from step 3 (skip its `docker compose build`), and start with
`docker compose up -d --wait --no-build`.

## 5. Everyday operation

- **Status**: `docker compose ps`. **Logs**: `docker compose logs --tail 100 backend` (or `web`,
  `db`, `backup`); add `-f` to follow.
- **Stop / start**: `docker compose stop` and `docker compose up -d --wait`. The containers
  restart by themselves after a power cut once Docker starts (enable Docker at boot:
  `sudo systemctl enable docker`; Docker Desktop: *Start when you sign in*).
- **Disk space**: the System page shows database, uploads and backups sizes;
  `docker system df` shows Docker's own.

## 6. Backups and restore

A backup is taken every day at `BACKUP_TIME` and can be taken at any time from *System → Back up
now*; the newest `BACKUP_KEEP` are kept in the `backups` volume. `docs/BACKUP_RESTORE.md`
explains what a backup contains. In this Docker setup:

- **Copy backups off the server** (do this every week): *System → Download*, or
  `docker compose cp backend:/data/backups/ ./backups-copy/`.
- **Also keep** `.env` and `sayeq-root.crt`; for a full rebuild of the HTTPS setup keep the
  `caddy-data` volume as well:
  `docker run --rm -v sayeq_caddy-data:/data -v "$PWD":/out alpine tar czf /out/caddy-data.tgz -C /data .`
- **Restore** (to recover, or to move to a new server):
  1. Install as in section 2 or 4 up to and including creating `.env`, but **do not start
     everything**: start only the database, `docker compose up -d --wait db`.
  2. Restore (the backup file in the current folder):

     ```
     docker compose run --rm --no-deps -v "$PWD/sayeq-backup-20261208-220000.zip:/restore/backup.zip:ro" backend python -m app.cli restore /restore/backup.zip
     ```

     Type `restore` to confirm. It ends with *the counts match the backup*.
  3. `docker compose up -d --wait`. If the installed version is newer than the backup, the
     backend applies the database updates as it starts.

  To restore over a running installation, first `docker compose stop backend backup web`, then
  run step 2 and step 3.

## 7. Upgrading to a new version

An upgrade keeps all data: the volumes stay, and the new backend applies any database updates
(migrations) when it starts.

1. Read the release notes. Take a backup and copy it off the server:
   `docker compose exec backend python -m app.cli backup`.
2. Get the new images:
   - with internet: update the code (`git pull`, or copy the new folder over the old one,
     keeping your `.env`) and `docker compose build`;
   - offline: `docker load -i sayeq-images-<new version>.tar` (made as in section 4).
3. Set `SAYEQ_VERSION` in `.env` to the new version.
4. `docker compose up -d --wait` (add `--no-build` when using loaded images).
5. Check: `docker compose logs backend | grep "Running upgrade"` lists the database updates
   applied; the System page shows the new version; open a few screens.

**Going back**: database updates are not undone automatically. To return to the previous
version, set `SAYEQ_VERSION` back, then restore the backup from step 1 (section 6) — data
entered after the upgrade is lost, so decide quickly.

The old images can be removed once the new version has run for a while:
`docker image rm sayeq-backend:<old> sayeq-web:<old>`.

## 8. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `docker compose` stops with *set SITE_ADDRESS in .env* (or `SAYEQ_VERSION`) | `.env` is missing, or that value is empty. Create and fill it (section 2, steps 2 and 3). |
| `backend` restarts again and again; logs say *SECRET_KEY must be set* or *at least 32 characters* | `SECRET_KEY` in `.env` is empty or too short. Generate one (section 2, step 3), then `docker compose up -d --wait`. |
| `db` stops at once; logs say *superuser password is not specified* | `POSTGRES_PASSWORD` in `.env` is empty. Generate one (section 2, step 3). |
| `backend` logs *password authentication failed* | `POSTGRES_PASSWORD` was changed after the first start. The database keeps the password it was created with: put the old value back. (To really change it, change it inside PostgreSQL first.) |
| `web` logs *address already in use*, or the page does not open | Another program uses port 80/443 (IIS, Apache, Skype…). Stop it, or set `HTTP_PORT`/`HTTPS_PORT` in `.env` and open `https://<address>:<port>`. |
| Browser warns *Your connection is not private* | `TLS_MODE=internal` and the root certificate is not installed on that device (section 3), or the address typed differs from `SITE_ADDRESS`. |
| Public domain: no certificate, `web` logs ACME errors | The domain does not point at the server, or ports 80/443 are not reachable from the internet. |
| The page opens but sign-in fails at once with *Cannot reach the server* | `backend` is not healthy: `docker compose ps`, then `docker compose logs backend`. |
| *Too many sign-in attempts* | The sign-in limit (per computer and per user name) was reached; wait a few minutes. A forgotten password is reset by an admin in *Users*. |
| The System page shows the last backup in red | Read its message in the list. *No space left on device*: free disk space or lower `BACKUP_KEEP`. The daily job's log: `docker compose logs backup`. |
| Times or the daily backup are an hour off | `TIMEZONE` in `.env` is wrong; set it and `docker compose up -d`. |
| After an upgrade a screen looks old | The browser kept the old app; reload once with Ctrl+F5. |

To start completely afresh **and delete all data** (only on a test server):
`docker compose down -v`.
