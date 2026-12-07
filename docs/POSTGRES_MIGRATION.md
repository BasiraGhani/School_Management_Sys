# Moving a school from SQLite to PostgreSQL

The application runs on SQLite (one file, `backend/sayeq.db`) or PostgreSQL. The code, the
migrations and the whole test suite work on both (the CI runs the suite on each). This page
describes how to move an existing SQLite installation to PostgreSQL without losing anything.

## What you need

- PostgreSQL 16 or newer, and an **empty** database with a user who owns it.
  For development: `docker compose -f docker-compose.dev.yml up -d` gives database `sayeq`
  (user and password `sayeq`) on `localhost:5432`, plus `sayeq_test` for the tests.
- The application's code at the same version as the SQLite database (run
  `uv run alembic upgrade head` against SQLite first).
- A backup of `sayeq.db` (copy the file while the application is stopped).

## Steps

1. **Stop the application**, so nothing changes while it is copied.
2. **Build the schema** in the new database:

   ```
   cd backend
   DATABASE_URL=postgresql://sayeq:sayeq@localhost:5432/sayeq uv run alembic upgrade head
   ```

3. **Copy the data**:

   ```
   uv run python ../scripts/sqlite_to_postgres.py sqlite:///./sayeq.db postgresql://sayeq:sayeq@localhost:5432/sayeq
   ```

   The script refuses to start unless the target has the schema at the same migration
   revision as the source and every table is empty. It copies every table in foreign-key
   order inside one transaction, sets each table's id sequence past the largest copied id (so
   new rows do not collide), and compares, table by table, the number of rows, and the control
   totals: invoice totals and amounts paid, payments, payment allocations, marks and expenses.
   It prints them side by side. If anything does not match, nothing is committed and it exits
   with status 1.

4. **Point the application at PostgreSQL**: set `DATABASE_URL` in the environment (or `.env`)
   to the PostgreSQL URL and start it. Uploaded files (`UPLOAD_DIR`) are not in the database;
   keep the same folder.
5. **Check** a few screens (a student, an invoice, a receipt) and keep the SQLite file until
   you are sure.

## Notes

- URLs may be written `postgresql://…`; the application uses the psycopg 3 driver
  (`postgresql+psycopg://`) either way.
- Running numbers (admission, staff, invoice, receipt, certificate) live in the `sequences`
  table and are copied with it, so numbering continues where it was. On PostgreSQL the counter
  row is locked while a number is taken, so two people saving at the same time never get the
  same number.
- To run the tests against PostgreSQL: `TEST_DATABASE_URL=postgresql://sayeq:sayeq@localhost:5432/sayeq_test uv run pytest`.
  The test database is emptied (its `public` schema dropped and rebuilt) at the start of the run;
  never point it at a database with real data.
