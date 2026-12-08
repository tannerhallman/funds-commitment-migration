# Funds

A minimal app over `data/funds.csv`: Postgres, a Python API (FastAPI + psycopg, hand-written SQL), and a React frontend.

`main` is the starting point: `commitment` is stored exactly as it arrives, as free text.

## Run it

Needs Docker, [uv](https://docs.astral.sh/uv/) and Node 20+.

```sh
make db                 # start Postgres 16 in Docker on localhost:5433
make seed               # drop and recreate the database, load the CSV
make migrate            # apply every migration up to the current checkout
make serve PORT=8000    # run the API on that port
make web PORT=8000      # React dev server on :5173, proxying /api to that API
```

Every target reads `DATABASE_URL` (default `postgresql://funds:funds@localhost:5433/funds`), so you can
point it at any Postgres instead of the Docker one.

## Replaying two versions against one database

`make seed` always produces the same baseline state (the raw CSV, `commitment` as text) no matter which
branch is checked out. `make migrate` then brings the schema up to the checkout. So, to see whether an
older step still serves correctly against a newer step's schema:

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
| PATCH | `/api/funds/{fund_id}` | set or clear the commitment |

The write endpoints exist on purpose: with a read-only app, changing a column under a rolling deploy is
nearly trivial. It is concurrent writers on different versions that make the ordering matter.

## Layout

```
api/            FastAPI app; repo.py holds every SQL statement
api/migrate.py  forward-only migration runner (advisory-locked, tracks schema_migrations)
api/seed.py     recreate database + load CSV
migrations/     ordered .sql / .py migrations
scripts/        smoke.py, the two-version compatibility check
web/            Vite + React + TypeScript
```
