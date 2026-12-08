# Backup and restore

A backup is one file, `sayeq-backup-<date>-<time>.zip` (the time is UTC), that holds everything
the school needs to come back after a broken disk or a lost computer:

- the **database** (students, staff, marks, fees, payments, settings, users, the audit log, …);
- every **uploaded file** (student and staff photos, scanned documents, the school logo);
- a **manifest** saying which version of the application made it and how many rows each table
  had, so a restore can prove it brought everything back.

Backups are written to the folder `BACKUP_DIR` (default `backend/backups`). Only the newest
`BACKUP_KEEP` (default 14) archives are kept there; older ones are deleted automatically after
each new backup. Every backup, successful or not, is listed on the **System** page.

> A backup on the same disk as the school's data does not survive that disk. Copy a recent
> backup somewhere else every week: a USB drive kept in the office, or another computer.

## Taking a backup

**From the System page** (admins only): *Menu → System → Back up now*. The new backup appears in
the list; *Download* saves a copy to your computer (every download is recorded in the audit
log). If a backup fails, the list shows it in red with the reason, and the *Last backup* card
turns red.

**From the command line** (this is what the daily schedule runs):

```
cd backend
uv run python -m app.cli backup
```

It prints the archive's path, or the reason and exit status 1 if the backup failed. Either way
the attempt is recorded and shown on the System page as *Scheduled*.

The application can keep running while a backup is taken.

### PostgreSQL

On PostgreSQL the backup uses the PostgreSQL client program `pg_dump` (and the restore uses
`pg_restore`). Install the client programs of the same major version as the server or newer
(for example `postgresql-client-17` on Ubuntu, or the *Command Line Tools* of the PostgreSQL
installer on Windows). If they are not on the `PATH`, set `PG_DUMP` and `PG_RESTORE` to their
full paths in `backend/.env`:

```
PG_DUMP=C:\Program Files\PostgreSQL\17\bin\pg_dump.exe
PG_RESTORE=C:\Program Files\PostgreSQL\17\bin\pg_restore.exe
```

The database password is passed to them through the environment, never on the command line.

## Scheduling a daily backup (NFR-REL-1)

Pick a time when the school is closed, for example 22:00.

### Linux (cron)

Run `crontab -e` as the user that runs the application and add one line (adjust the path):

```
0 22 * * * cd /opt/sayeq/backend && /usr/local/bin/uv run python -m app.cli backup >> /var/log/sayeq-backup.log 2>&1
```

cron uses the server's local time. Check the next morning that the System page shows the
backup.

### Windows (Task Scheduler)

1. Open **Task Scheduler** → *Create Basic Task…*. Name: `Sayeq daily backup`.
2. Trigger: *Daily*, at 22:00.
3. Action: *Start a program*.
   - Program/script: the full path of `uv.exe` (find it with `where uv` in a command prompt).
   - Add arguments: `run python -m app.cli backup`
   - Start in: the `backend` folder, for example `C:\Sayeq\backend`.
4. Finish, then open the task's *Properties* and tick **Run whether user is logged on or not**
   and, on *Settings*, **Run task as soon as possible after a scheduled start is missed** (for
   a computer that was switched off at 22:00).
5. Right-click the task → *Run* once, and check the System page.

### Docker

The deployment guide (`docs/DEPLOYMENT.md`, task P9-04) describes running the same command on a
schedule in the container setup.

## Restoring a backup

A restore **replaces** the whole database and the whole upload folder with the backup's. Use it
to recover after a failure, or to move the school to a new computer.

1. **Stop the application** (the backend server). Nobody may use it during the restore.
2. On a new computer, install the application first (same version as the backup or newer) and
   set `DATABASE_URL`, `UPLOAD_DIR` and, for PostgreSQL, an **empty** database, as in the
   installation guide. A SQLite database file does not need to exist yet.
3. Run:

   ```
   cd backend
   uv run python -m app.cli restore /path/to/sayeq-backup-20261208-170000.zip
   ```

   It shows what the backup contains and what will be replaced, and asks you to type
   `restore`. (In a script, add `--yes` to skip the question.)
4. The command restores the database and the files, then counts the rows in every table and
   compares them with the backup's manifest. It finishes with *the counts match the backup*,
   or with an error naming every table that differs.
5. If the application is newer than the backup, update the database structure:
   `uv run alembic upgrade head`.
6. Start the application and check a few screens: a student with a photo, an invoice and its
   receipt, the audit log.

Rules the restore enforces:

- A SQLite backup restores into SQLite and a PostgreSQL backup into PostgreSQL. To move from
  SQLite to PostgreSQL, restore into SQLite and then follow `docs/POSTGRES_MIGRATION.md`.
- A backup made by a newer version of the application than the one installed is refused
  (install that version or a newer one first).
- An archive that is not a backup of this application, or whose file names would write outside
  the upload folder, is refused before anything is changed.
- On PostgreSQL the database part runs in one transaction: if it fails, the database is left
  as it was.

## Practising the restore

A backup you have never restored is a hope, not a backup. Once a term, restore the latest
backup on a spare computer (or into a second database) following the steps above, start the
application there and compare a few numbers with the live system: the number of students, this
month's collections, the last receipt number.

## What is in the archive

| Member | Contents |
|---|---|
| `manifest.json` | format version, application version, time, database kind, migration revision, rows per table, number of uploaded files |
| `database.sqlite3` | SQLite: a consistent copy made with SQLite's online backup API |
| `database.pgdump` | PostgreSQL: `pg_dump --format=custom` of the application's schema, from the same snapshot as the row counts |
| `uploads/…` | every file under `UPLOAD_DIR`, with the same folder structure |

The archive is an ordinary ZIP file. It contains personal data (names, phone numbers, tazkira
numbers, photos): keep copies as carefully as the school's paper records, and do not send them
by e-mail or messaging apps.
