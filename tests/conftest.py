"""Scratch databases for tests, next to the real one so tests never drop the database
you are using. Each is the CSV seeded at baseline, then migrated to a chosen point:

  seeded        baseline only: exactly what `make seed` produces
  before_drop   up to the constraints (0005): the legacy text column still exists, which
                the backfill tests need
  migrated      every migration in this checkout: `make seed && make migrate`
"""

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from api.config import DATABASE_URL
from api.migrate import migrate
from api.seed import BASELINE, load_csv, recreate_database

LAST_WITH_TEXT_COLUMN = "0005_validate_commitment_constraints"


def build(suffix: str, upto: str | None) -> str:
    name = conninfo_to_dict(DATABASE_URL)["dbname"] + "_test" + suffix
    url = make_conninfo(DATABASE_URL, dbname=name)
    recreate_database(url)
    migrate(url, upto=BASELINE)
    load_csv(url)
    if upto != BASELINE:
        migrate(url, upto=upto)
    return url


@pytest.fixture(scope="session")
def seeded():
    return build("_seeded", BASELINE)


@pytest.fixture(scope="session")
def before_drop():
    return build("_before_drop", LAST_WITH_TEXT_COLUMN)


@pytest.fixture(scope="session")
def migrated():
    return build("", None)


def _rolled_back(url):
    with psycopg.connect(url) as connection:
        yield connection
        connection.rollback()


@pytest.fixture
def conn(migrated):
    """A connection whose work is rolled back, so tests do not see each other's rows."""
    yield from _rolled_back(migrated)


@pytest.fixture
def conn_before_drop(before_drop):
    yield from _rolled_back(before_drop)
