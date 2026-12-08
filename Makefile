# All three required targets read DATABASE_URL, so two checkouts can share one database.
DATABASE_URL ?= postgresql://funds:funds@localhost:5433/funds
PORT ?= 8000
export DATABASE_URL

.PHONY: db seed migrate serve web test smoke replay

db: ## start local Postgres (docker) and wait until it accepts connections
	docker compose up -d --wait db

seed: ## drop and recreate the database, load the CSV (starts the Docker Postgres if none is running)
	uv run python -m api.seed

migrate: ## apply every migration up to the current checkout
	uv run python -m api.migrate

serve: ## run the API on PORT
	uv run uvicorn api.main:app --host 127.0.0.1 --port $(PORT)

web: ## run the React dev server, proxying /api to the API on PORT
	cd web && npm install --silent && API_URL=http://127.0.0.1:$(PORT) npm run dev

test: ## unit + database tests (uses a separate <dbname>_test database)
	uv run pytest -q

# Black-box check that two running API versions agree while sharing one database.
# usage: make smoke OLD=http://127.0.0.1:8001 NEW=http://127.0.0.1:8002
smoke:
	uv run python scripts/smoke.py $(OLD) $(NEW)

# Replay a rolling deploy: previous step's code and this checkout's code, side by side,
# against this checkout's schema. Drops and recreates the database first.
# usage: make replay            (previous step inferred from the branch name)
#        make replay PREV=main
replay:
	./scripts/replay.sh $(PREV)
