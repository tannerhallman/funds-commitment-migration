# Funds

A minimal app over `data/funds.csv`: Postgres, a Python API (FastAPI + psycopg, hand-written SQL), and a React frontend.

`main` is the starting point: `commitment` is stored exactly as it arrives, as free text. The step
branches below migrate it to `commitment_cents bigint` + `currency char(3)` without downtime.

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
| 6 | `step-6-drop-commitment` | schema | Drop `commitment` |

Schema steps and code steps alternate on purpose. A schema step is only safe if the code already running
tolerates it, and a code step is only safe if the schema it needs is already there, so each kind of change
gets its own deploy and its own PR. `make replay` (and CI, on every PR) checks each pair.

### Gates between steps

| Before shipping | This must be true | Because |
|---|---|---|
| 2 | Step 1 migrated | The dual-write needs the columns to exist |
| 3 | Step 2 on **100%** of instances | A step-1 instance writes text only, and would re-stale rows behind the backfill |
| 4 | Step 3 migrated | Reads move to columns that must already be complete |
| 5 | Step 4 on **100%** of instances | A step-3 instance reads the text, which step 5 stops maintaining |
| 6 | Step 5 on **100%** of instances | A step-4 instance still writes the column being dropped |

The rule in the brief covers adjacent versions. These gates are what keep non-adjacent versions from
ever overlapping.

### Rolling back

Migrations are forward-only; rolling back means redeploying older code.

- From step 2, 3 or 4: redeploy the previous step's code. The text column is still complete and current.
- From step 5: back to step 4 is safe. Back to step 3 is not, because the text has gone stale; it would
  first need rebuilding from the structured columns.
- From step 6: nothing to roll back to. The column is gone, and with it what only the text held (below).

### Decisions about the data

Only 318 of the 500 rows look like `$1,200,000 USD`. `tests/test_commitment.py` lists every shape.

- **`commitment_cents` is the amount x 100 for every currency, including JPY**, so the column means the
  same thing on every row. ISO 4217 minor units (yen x 1) would be the alternative; either is defensible,
  mixing them is not.
- **A bare `$` is USD.** Every `$` in the file that also has a code is USD.
- **`~$1,000,000 USD` keeps the amount and loses the `~`.**
- **`Undisclosed`, `TBD`, `Not reported` and blank all become NULL.**
- **Four currencies are accepted: USD, EUR, GBP, JPY.** Anything else, or a symbol and code that
  disagree, is treated as unknown rather than guessed at.

### Out of scope

- **Keeping "approximate" and the reason a commitment is unknown.** Both are lost when the text is
  dropped. If they matter they want their own columns, added before step 6.
- **Removing the `commitment` string from API responses and the legacy text input.** They are kept so
  older clients keep working. Retiring them is the same expand/contract sequence one layer up, between
  the API and its clients.
- **Backfill at production scale.** It is batched and resumable, but a large table would also want
  throttling, replication-lag checks, and to run as a job outside the deploy.
- **Enforcing the gates.** Here they are stated in each PR. In production the deploy pipeline should
  refuse to run a migration until the required code version is on every instance.
- **Down migrations, auth, pagination, an ORM, frontend tests.**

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
api/            FastAPI app; repo.py holds every SQL statement, commitment.py the parsing rules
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
