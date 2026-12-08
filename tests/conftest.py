import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from api.config import DATABASE_URL
from api.migrate import migrate
from api.seed import BASELINE, load_csv, recreate_database


@pytest.fixture(scope="session")
def test_database_url():
    """A scratch database next to the real one, so tests never drop the database you are using."""
    return make_conninfo(DATABASE_URL, dbname=conninfo_to_dict(DATABASE_URL)["dbname"] + "_test")


@pytest.fixture(scope="session")
def seeded(test_database_url):
    """Baseline schema + CSV, exactly what `make seed` produces."""
    recreate_database(test_database_url)
    migrate(test_database_url, upto=BASELINE)
    load_csv(test_database_url)
    return test_database_url


@pytest.fixture(scope="session")
def migrated(seeded):
    """Seeded, then every migration in this checkout applied: `make seed && make migrate`."""
    migrate(seeded)
    return seeded


@pytest.fixture
def conn(migrated):
    """A connection whose work is rolled back, so tests do not see each other's rows."""
    with psycopg.connect(migrated) as connection:
        yield connection
        connection.rollback()
