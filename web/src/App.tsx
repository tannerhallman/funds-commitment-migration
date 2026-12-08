import { useEffect, useMemo, useState } from "react";
import { Fund, listFunds, updateCommitment } from "./api";

export default function App() {
  const [funds, setFunds] = useState<Fund[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [strategy, setStrategy] = useState("");
  const [editing, setEditing] = useState<string | null>(null);

  useEffect(() => {
    listFunds().then(setFunds, (e) => setError(String(e.message ?? e)));
  }, []);

  const strategies = useMemo(
    () => [...new Set((funds ?? []).map((f) => f.strategy))].sort(),
    [funds],
  );

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return (funds ?? []).filter(
      (f) =>
        (!strategy || f.strategy === strategy) &&
        (!needle ||
          `${f.fund_id} ${f.fund_name} ${f.manager}`.toLowerCase().includes(needle)),
    );
  }, [funds, query, strategy]);

  const totals = useMemo(() => totalsByCurrency(visible), [visible]);

  async function save(fundId: string, commitment: { cents: number; currency: string } | null) {
    try {
      const updated = await updateCommitment(fundId, commitment);
      setFunds((prev) => prev!.map((f) => (f.fund_id === fundId ? updated : f)));
      setEditing(null);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <main>
      <header>
        <h1>Funds</h1>
        <p className="muted">
          {funds ? `${visible.length} of ${funds.length} funds` : "Loading…"}
        </p>
      </header>

      <div className="toolbar">
        <input
          type="search"
          placeholder="Search by fund, manager or ID"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label="Search funds"
        />
        <select
          value={strategy}
          onChange={(e) => setStrategy(e.target.value)}
          aria-label="Filter by strategy"
        >
          <option value="">All strategies</option>
          {strategies.map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
      </div>

      {totals.length > 0 && (
        <dl className="totals" aria-label="Total commitment by currency">
          {totals.map((t) => (
            <div key={t.currency}>
              <dt>
                {t.currency} <span className="muted">· {t.count} funds</span>
              </dt>
              <dd>{formatMoney(t.cents, t.currency)}</dd>
            </div>
          ))}
        </dl>
      )}

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Fund</th>
              <th>Manager</th>
              <th>Strategy</th>
              <th className="num">Vintage</th>
              <th className="num">Commitment</th>
              <th>Reported</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((f) => (
              <tr key={f.fund_id}>
                <td className="mono">{f.fund_id}</td>
                <td>{f.fund_name}</td>
                <td>{f.manager}</td>
                <td>{f.strategy}</td>
                <td className="num">{f.vintage_year}</td>
                <td className="num">
                  {editing === f.fund_id ? (
                    <CommitmentEditor
                      fund={f}
                      onSave={(commitment) => save(f.fund_id, commitment)}
                      onCancel={() => setEditing(null)}
                    />
                  ) : (
                    <button
                      className="cell-button"
                      onClick={() => setEditing(f.fund_id)}
                      title="Edit commitment"
                    >
                      <Commitment fund={f} />
                    </button>
                  )}
                </td>
                <td>{f.reported_at}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {funds && visible.length === 0 && <p className="muted empty">No funds match.</p>}
      </div>
    </main>
  );
}

function formatMoney(cents: number, currency: string) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
    minimumFractionDigits: cents % 100 === 0 ? 0 : 2,
    maximumFractionDigits: 2,
  }).format(cents / 100);
}

// Sums are only meaningful per currency, and only possible with the structured fields.
function totalsByCurrency(funds: Fund[]) {
  const byCurrency = new Map<string, { cents: number; count: number }>();
  for (const f of funds) {
    if (f.commitment_cents == null || f.currency == null) continue;
    const t = byCurrency.get(f.currency) ?? { cents: 0, count: 0 };
    byCurrency.set(f.currency, { cents: t.cents + f.commitment_cents, count: t.count + 1 });
  }
  return [...byCurrency]
    .map(([currency, t]) => ({ currency, ...t }))
    .sort((a, b) => b.count - a.count);
}

function Commitment({ fund }: { fund: Fund }) {
  // Tolerant reader: use the structured fields when the response has them, otherwise
  // fall back to the display string an older API instance sends.
  if (fund.commitment_cents != null && fund.currency != null) {
    return (
      <>
        {formatMoney(fund.commitment_cents, fund.currency)}{" "}
        <span className="muted code">{fund.currency}</span>
      </>
    );
  }
  return <>{fund.commitment ?? <span className="muted">—</span>}</>;
}

const CURRENCIES = ["USD", "EUR", "GBP", "JPY"];

// "1,200,000.50" -> 120000050. Done on the digits, never through a float, so no cent is
// lost to rounding. Returns null if the text is not an amount.
function amountToCents(text: string): number | null {
  const m = /^(\d+)(?:\.(\d{1,2}))?$/.exec(text.trim().replace(/,/g, ""));
  if (!m) return null;
  const cents = Number(m[1]) * 100 + Number((m[2] ?? "").padEnd(2, "0"));
  return Number.isSafeInteger(cents) ? cents : null;
}

function centsToAmount(cents: number): string {
  const fraction = cents % 100;
  return `${Math.floor(cents / 100)}${fraction ? "." + String(fraction).padStart(2, "0") : ""}`;
}

function CommitmentEditor(props: {
  fund: Fund;
  onSave: (commitment: { cents: number; currency: string } | null) => void;
  onCancel: () => void;
}) {
  const { fund } = props;
  const [amount, setAmount] = useState(
    fund.commitment_cents != null ? centsToAmount(fund.commitment_cents) : "",
  );
  const [currency, setCurrency] = useState(fund.currency ?? "USD");
  const [invalid, setInvalid] = useState(false);

  return (
    <form
      className="editor"
      onSubmit={(e) => {
        e.preventDefault();
        if (amount.trim() === "") return props.onSave(null); // empty means unknown
        const cents = amountToCents(amount);
        if (cents === null) return setInvalid(true);
        props.onSave({ cents, currency });
      }}
    >
      <input
        autoFocus
        inputMode="decimal"
        value={amount}
        placeholder="Amount, blank if unknown"
        aria-invalid={invalid}
        onChange={(e) => {
          setAmount(e.target.value);
          setInvalid(false);
        }}
        onKeyDown={(e) => e.key === "Escape" && props.onCancel()}
        aria-label={`Commitment amount for ${fund.fund_name}`}
      />
      <select
        value={currency}
        onChange={(e) => setCurrency(e.target.value)}
        aria-label="Currency"
      >
        {CURRENCIES.map((c) => (
          <option key={c}>{c}</option>
        ))}
      </select>
      <button type="submit">Save</button>
      <button type="button" onClick={props.onCancel}>
        Cancel
      </button>
    </form>
  );
}
