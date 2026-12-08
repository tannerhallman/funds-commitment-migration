export interface Fund {
  fund_id: string;
  fund_name: string;
  manager: string;
  strategy: string;
  vintage_year: number;
  commitment: string | null;
  reported_at: string;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { "content-type": "application/json" },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    const detail = typeof body?.detail === "string" ? body.detail : res.statusText;
    throw new Error(`${res.status}: ${detail}`);
  }
  return res.json();
}

export const listFunds = () => request<Fund[]>("/api/funds");

export const updateCommitment = (fundId: string, commitment: string | null) =>
  request<Fund>(`/api/funds/${encodeURIComponent(fundId)}`, {
    method: "PATCH",
    body: JSON.stringify({ commitment }),
  });
