-- Step 1 (expand): add the destination columns. Schema only, no code reads or writes them yet.
--
-- Safe under a rolling deploy:
--   * both columns are nullable with no default, so this is a catalog-only change
--     (no table rewrite, no scan) and existing INSERTs that do not mention them still work
--   * the running code names its columns explicitly, so it never sees the new ones
--
-- ADD COLUMN still needs a brief ACCESS EXCLUSIVE lock. lock_timeout makes the migration
-- fail fast and be retried rather than queue behind a long transaction and stall every
-- query on the table behind it.
SET LOCAL lock_timeout = '5s';

ALTER TABLE funds
    ADD COLUMN commitment_cents bigint,
    ADD COLUMN currency         char(3);
