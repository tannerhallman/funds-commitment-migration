-- Step 3, after the backfill: have the database enforce the shape of the new columns.
--
--   * both set or both NULL: an amount without a currency is not a commitment
--   * commitment_cents is never negative
--   * currency is three upper-case letters
--
-- NOT VALID means: enforce on every write from now on, but do not scan existing rows
-- yet. That keeps this ALTER to a brief ACCESS EXCLUSIVE lock. The scan happens in 0005,
-- in its own transaction, under a lock that does not block reads or writes.
--
-- The previous step's code already satisfies all three on every write (it sets the pair
-- together, from a parser that only yields non-negative amounts and upper-case codes).
SET LOCAL lock_timeout = '5s';

ALTER TABLE funds
    ADD CONSTRAINT funds_commitment_pair_ck
        CHECK ((commitment_cents IS NULL) = (currency IS NULL)) NOT VALID,
    ADD CONSTRAINT funds_commitment_cents_nonnegative_ck
        CHECK (commitment_cents >= 0) NOT VALID,
    ADD CONSTRAINT funds_currency_format_ck
        CHECK (currency ~ '^[A-Z]{3}$') NOT VALID;
