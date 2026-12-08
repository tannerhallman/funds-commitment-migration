-- Step 6 (contract): drop the legacy text column. The migration is complete after this.
--
-- Precondition: step 5 is running on 100% of instances. Its code does not mention this
-- column in any statement (tests/test_repo.py proves it), so nothing notices it go.
-- Any instance still on step 4 would fail every write the moment this commits.
--
-- DROP COLUMN is a catalog-only change: Postgres marks the column dropped and reclaims
-- the space lazily as rows are rewritten. It needs only a brief ACCESS EXCLUSIVE lock;
-- lock_timeout makes it fail fast and retry rather than queue behind a long transaction.
--
-- This is the one step that cannot be undone by redeploying. The text has been stale
-- since step 5 and nothing reads it, but what it uniquely held is gone for good: the
-- "~" approximate markers and the difference between "Undisclosed", "TBD" and
-- "Not reported". Take a backup of the column first if that might ever matter.
SET LOCAL lock_timeout = '5s';

ALTER TABLE funds DROP COLUMN commitment;
