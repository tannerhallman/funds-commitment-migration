# Funds

A minimal app over `data/funds.csv`: Postgres, a Python API (FastAPI + psycopg, hand-written SQL), and a React frontend.

`main` is the starting point: `commitment` is stored exactly as it arrives, as free text.

## Migrating `commitment` to `commitment_cents` + `currency`

One branch per step, each cut from the previous one. The rule every step obeys: the previous step's code
keeps serving correct traffic against this step's schema, because under a rolling deploy both run at once.

| # | Branch | Kind | What changes |
|---|---|---|---|
| 0 | `main` | | Starting point: `commitment text` |
| 1 | `step-1-add-columns` | schema | Add nullable `commitment_cents bigint`, `currency char(3)` |
| 2 | `step-2-dual-write` | code | Every write fills the new columns as well as the text; reads still use the text |
| 3 | `step-3-backfill` | data + schema | Reconcile every row from its text in batches, then add and validate constraints |
| 4 | `step-4-read-new-columns` | code | Read from the new columns; still write the text for step-3 instances |
| 5 | `step-5-stop-writing-text` | code | No code reads or writes `commitment` any more; frontend sends structured edits |

## Run it

Needs Docker, [uv](https://docs.astral.sh/uv/) and Node 20+.

```sh
make seed               # drop and recreate the database, load the CSV
                        #   (starts Postgres 16 in Docker on localhost:5433 if it is not running)
make migrate            # apply every migration up to the current checkout
make serve PORT=8000    # run the API on that port
make web PORT=8000      # React dev server on :5173, proxying /api to that API
```

Every target reads `DATABASE_URL` (default `postgresql://funds:funds@localhost:5433/funds`), so you can
point it at any Postgres instead of the Docker one. `make db` starts the Docker one on its own.

## Replaying two versions against one database

```sh
make replay              # previous step inferred from the branch name (step-3-* -> step-2-*)
make replay PREV=main    # or name any ref
```

That seeds, migrates to this checkout's schema, serves the previous step's code (from a temporary
worktree) and this checkout's code side by side on one database, and runs `scripts/smoke.py` against the
pair. CI runs the same thing on every PR against the PR's base branch.

By hand, it is: `make seed` always produces the same baseline state (the raw CSV, `commitment` as text)
no matter which branch is checked out, and `make migrate` then brings the schema up to the checkout.

```sh
git worktree add ../funds-old <older-branch>      # second checkout, same database

make seed && make migrate                         # here, on the newer branch
make serve PORT=8002                              # newer code
(cd ../funds-old && make serve PORT=8001)         # older code, newer schema

make smoke OLD=http://127.0.0.1:8001 NEW=http://127.0.0.1:8002
```

`scripts/smoke.py` checks that both versions list all funds, report the same amount and currency for
every one of them, and can each read what the other wrote.

## API

| Method | Path | |
|---|---|---|
| GET | `/api/funds?q=&strategy=` | list, optional search and strategy filter |
| GET | `/api/funds/{fund_id}` | one fund |
| POST | `/api/funds` | create |
| PATCH | `/api/funds/{fund_id}` | set or clear the commitment: `{commitment_cents, currency}`, or legacy `{commitment}` text |

The write endpoints exist on purpose: with a read-only app, changing a column under a rolling deploy is
nearly trivial. It is concurrent writers on different versions that make the ordering matter.

## Layout

```
api/            FastAPI app; repo.py holds every SQL statement
api/migrate.py  forward-only migration runner (advisory-locked, tracks schema_migrations)
api/seed.py     recreate database + load CSV
migrations/     ordered .sql / .py migrations
scripts/        replay.sh + smoke.py, the two-version compatibility check
tests/          pytest; database tests run against a separate <dbname>_test database
web/            Vite + React + TypeScript
```

## Part 2: where the migration is

`main` is only the starting point. Moving `commitment` to `commitment_cents bigint` + `currency char(3)`
is six steps, one branch and one open PR each, every branch cut from the one before:

| # | PR | Branch | Kind |
|---|---|---|---|
| 1 | [#1](https://github.com/tannerhallman/funds-commitment-migration/pull/1) | `step-1-add-columns` | schema |
| 2 | [#2](https://github.com/tannerhallman/funds-commitment-migration/pull/2) | `step-2-dual-write` | code |
| 3 | [#3](https://github.com/tannerhallman/funds-commitment-migration/pull/3) | `step-3-backfill` | data + schema |
| 4 | [#4](https://github.com/tannerhallman/funds-commitment-migration/pull/4) | `step-4-read-new-columns` | code |
| 5 | [#5](https://github.com/tannerhallman/funds-commitment-migration/pull/5) | `step-5-stop-writing-text` | code |
| 6 | [#6](https://github.com/tannerhallman/funds-commitment-migration/pull/6) | `step-6-drop-commitment` | schema |

The README on `step-6-drop-commitment` adds the gate before each step, where rollback stops being
possible, and the decisions made about the messy values in the CSV.

### Out of scope

- **Keeping "approximate" (`~`) and the reason a commitment is unknown** (`Undisclosed`, `TBD`,
  `Not reported`). Both are lost when the text column is dropped. If they matter they want their own
  columns, added before step 6.
- **Removing the `commitment` string from API responses and the legacy text input.** They are kept so
  older clients keep working. Retiring them is the same expand/contract sequence one layer up, between
  the API and its clients.
- **Backfill at production scale.** It is batched and resumable, but a large table would also want
  throttling, replication-lag checks, and to run as a job outside the deploy.
- **Enforcing the gates between steps.** They are stated in each PR. In production the deploy pipeline
  should refuse to run a migration until the required code version is on every instance.
- **Down migrations, auth, pagination, an ORM, frontend tests.**
