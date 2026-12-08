from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from psycopg import Connection

from . import repo
from .commitment import format_commitment
from .db import get_conn, pool
from .schemas import CommitmentUpdate, Fund, FundCreate


@asynccontextmanager
async def lifespan(_: FastAPI):
    pool.open()
    yield
    pool.close()


app = FastAPI(title="Funds API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def present(row: dict) -> dict:
    """Add the derived, deprecated display string to a row read from the database."""
    return {**row, "commitment": format_commitment(row["commitment_cents"], row["currency"])}


def resolve(body):
    try:
        return body.resolve_commitment()
    except ValueError as e:
        raise HTTPException(422, str(e)) from None


@app.get("/api/health")
def health(conn: Connection = Depends(get_conn)):
    conn.execute("SELECT 1")
    return {"status": "ok"}


@app.get("/api/funds", response_model=list[Fund])
def list_funds(
    q: str | None = None,
    strategy: str | None = None,
    conn: Connection = Depends(get_conn),
):
    return [present(row) for row in repo.list_funds(conn, q, strategy)]


@app.get("/api/funds/{fund_id}", response_model=Fund)
def get_fund(fund_id: str, conn: Connection = Depends(get_conn)):
    fund = repo.get_fund(conn, fund_id)
    if fund is None:
        raise HTTPException(404, "fund not found")
    return present(fund)


@app.post("/api/funds", response_model=Fund, status_code=201)
def create_fund(body: FundCreate, conn: Connection = Depends(get_conn)):
    c = resolve(body)
    fund = repo.create_fund(
        conn,
        {
            **body.model_dump(exclude={"commitment", "commitment_cents", "currency"}),
            "commitment": c.text,
            "commitment_cents": c.cents,
            "currency": c.currency,
        },
    )
    if fund is None:
        raise HTTPException(409, "fund_id already exists")
    return present(fund)


@app.patch("/api/funds/{fund_id}", response_model=Fund)
def update_commitment(fund_id: str, body: CommitmentUpdate, conn: Connection = Depends(get_conn)):
    if not body.model_fields_set:
        raise HTTPException(422, "send commitment, or commitment_cents and currency")
    c = resolve(body)
    fund = repo.update_commitment(conn, fund_id, c.text, c.cents, c.currency)
    if fund is None:
        raise HTTPException(404, "fund not found")
    return present(fund)
