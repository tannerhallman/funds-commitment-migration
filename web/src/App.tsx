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

  async function save(fundId: string, text: string) {
    try {
      const updated = await updateCommitment(fundId, text.trim() === "" ? null : text);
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
                      onSave={(text) => save(f.fund_id, text)}
                      onCancel={() => setEditing(null)}
                    />
                  ) : (
                    <button
                      className="cell-button"
                      onClick={() => setEditing(f.fund_id)}
                      title="Edit commitment"
                    >
                      {f.commitment ?? <span className="muted">—</span>}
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

function CommitmentEditor(props: {
  fund: Fund;
  onSave: (text: string) => void;
  onCancel: () => void;
}) {
  const [text, setText] = useState(props.fund.commitment ?? "");
  return (
    <form
      className="editor"
      onSubmit={(e) => {
        e.preventDefault();
        props.onSave(text);
      }}
    >
      <input
        autoFocus
        value={text}
        placeholder="$1,200,000 USD"
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => e.key === "Escape" && props.onCancel()}
        aria-label={`Commitment for ${props.fund.fund_name}`}
      />
      <button type="submit">Save</button>
      <button type="button" onClick={props.onCancel}>
        Cancel
      </button>
    </form>
  );
}
