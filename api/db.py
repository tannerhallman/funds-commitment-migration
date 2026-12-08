from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import DATABASE_URL

# autocommit: every function in repo.py is exactly one SQL statement, so each is atomic on
# its own and is committed before the handler returns. Without it the commit would happen
# when the request's connection is released, which FastAPI does *after* the response has
# been sent: a client could get its 201 and then fail to read the row from another instance.
pool = ConnectionPool(
    DATABASE_URL,
    min_size=1,
    max_size=5,
    open=False,
    kwargs={"row_factory": dict_row, "autocommit": True},
)


def get_conn():
    with pool.connection() as conn:
        yield conn
