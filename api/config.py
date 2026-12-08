import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS_DIR = ROOT / "migrations"
CSV_PATH = ROOT / "data" / "funds.csv"

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://funds:funds@localhost:5433/funds"
)
