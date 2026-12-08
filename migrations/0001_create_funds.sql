-- Baseline schema. `make seed` applies exactly this file, then loads the CSV.
-- commitment is deliberately free text here: it is loaded verbatim from the CSV.
CREATE TABLE funds (
    fund_id      text PRIMARY KEY,
    fund_name    text NOT NULL,
    manager      text NOT NULL,
    strategy     text NOT NULL,
    vintage_year integer NOT NULL,
    commitment   text,
    reported_at  date NOT NULL
);
