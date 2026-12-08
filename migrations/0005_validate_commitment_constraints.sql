-- Scan existing rows against the constraints added in 0004. VALIDATE takes only
-- SHARE UPDATE EXCLUSIVE, so reads and writes carry on during the scan. It is a separate
-- migration (a separate transaction) so the scan never runs while 0004's ACCESS
-- EXCLUSIVE lock is held.
--
-- If this fails, a row violates a constraint: the backfill missed something. Nothing is
-- broken for traffic (new writes are already checked); fix the data and re-run.
ALTER TABLE funds VALIDATE CONSTRAINT funds_commitment_pair_ck;
ALTER TABLE funds VALIDATE CONSTRAINT funds_commitment_cents_nonnegative_ck;
ALTER TABLE funds VALIDATE CONSTRAINT funds_currency_format_ck;
