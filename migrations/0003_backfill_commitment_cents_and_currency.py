"""Step 3 (backfill): make commitment_cents/currency correct on every row.

The text column is still the source of truth, so this RECONCILES every row from its
text rather than only filling rows where the new columns are NULL. That matters: while
step 2 was rolling out, a step-1 instance could change the text of a row a step-2
instance had already dual-written, leaving cents that are present but wrong.

Precondition: step 2 (dual-write) is running on 100% of instances. From then on every
writer keeps the columns in step itself, so a row this pass has already visited cannot
go stale behind it.

Safe to run under live traffic:
  * keyset-paginated, one short transaction per batch, so row locks are held briefly and
    a failure loses at most one batch
  * each UPDATE derives the new values from the row's *current* text in the same
    statement, so a concurrent edit is never overwritten with a value computed from
    older text
  * rows that are already correct are skipped (no dead tuples, no WAL), which also makes
    the whole migration idempotent: re-running after a crash just finishes the job

The parsing rules are a frozen SQL copy of api/commitment.py. A migration must keep
meaning the same thing forever, so it does not import application code that will keep
changing; tests/test_backfill.py holds the two implementations to the same answers.
"""

BATCH_SIZE = 200

# Lives in pg_temp: it exists for this session only and leaves nothing behind in the schema.
PARSE_FUNCTION_SQL = r"""
CREATE OR REPLACE FUNCTION pg_temp.parse_commitment(raw text, OUT cents bigint, OUT currency char(3))
LANGUAGE plpgsql IMMUTABLE AS $fn$
DECLARE
    s      text;
    m      text[];
    stated text[];
    amount numeric;
BEGIN
    IF raw IS NULL THEN
        RETURN;
    END IF;
    s := btrim(raw, E' \t\n\r\f\v');
    s := regexp_replace(s, '^~[ \t\n\r\f\v]*', '');
    m := regexp_match(
        s,
        '^(?:([A-Za-z]{3})[ \t\n\r\f\v]+)?([$£€¥])?[ \t\n\r\f\v]*'
        '([0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.([0-9]{1,2}))?'
        '(?:[ \t\n\r\f\v]*([A-Za-z]{3}))?$'
    );
    IF m IS NULL THEN
        RETURN;
    END IF;

    -- Exactly one currency must be stated: a code before, a code after, or a symbol.
    SELECT array_agg(DISTINCT c) INTO stated
    FROM unnest(ARRAY[
        upper(m[1]),
        upper(m[5]),
        CASE m[2] WHEN '$' THEN 'USD' WHEN '£' THEN 'GBP' WHEN '€' THEN 'EUR' WHEN '¥' THEN 'JPY' END
    ]) AS c
    WHERE c IS NOT NULL;
    IF cardinality(stated) IS DISTINCT FROM 1
       OR stated[1] NOT IN ('USD', 'GBP', 'EUR', 'JPY') THEN
        RETURN;
    END IF;

    amount := replace(m[3], ',', '')::numeric * 100 + rpad(coalesce(m[4], ''), 2, '0')::numeric;
    IF amount > 9223372036854775807 THEN
        RETURN;
    END IF;
    cents := amount;
    currency := stated[1];
END
$fn$;
"""

NEXT_BATCH_SQL = "SELECT fund_id FROM funds WHERE fund_id > %s ORDER BY fund_id LIMIT %s"

RECONCILE_BATCH_SQL = """
UPDATE funds
SET commitment_cents = (pg_temp.parse_commitment(commitment)).cents,
    currency         = (pg_temp.parse_commitment(commitment)).currency
WHERE fund_id = ANY(%s)
  AND (commitment_cents IS DISTINCT FROM (pg_temp.parse_commitment(commitment)).cents
       OR currency      IS DISTINCT FROM (pg_temp.parse_commitment(commitment)).currency)
"""


def up(conn) -> int:
    """Returns the number of rows changed. `conn` is in autocommit mode, so each
    statement below is its own transaction."""
    conn.execute(PARSE_FUNCTION_SQL)
    scanned = changed = 0
    last_id = ""
    while True:
        ids = [r[0] for r in conn.execute(NEXT_BATCH_SQL, (last_id, BATCH_SIZE))]
        if not ids:
            break
        changed += conn.execute(RECONCILE_BATCH_SQL, (ids,)).rowcount
        scanned += len(ids)
        last_id = ids[-1]
    print(f"         backfill: scanned {scanned} rows, changed {changed}")
    return changed
