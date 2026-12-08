export interface Fund {
  fund_id: string;
  fund_name: string;
  manager: string;
  strategy: string;
  vintage_year: number;
  // Display string. Always present; derived by the API from step 4 on.
  commitment: string | null;
  // Structured commitment, in hundredths of the major unit. Absent when the response came
  // from an API instance older than step 4, which can happen mid-rollout.
  commitment_cents?: number | null;
  currency?: string | null;
  reported_at: string;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { "content-type": "application/json" },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    const detail =
      typeof body?.detail === "string"
        ? body.detail
        : Array.isArray(body?.detail)
          ? body.detail.map((d: { msg: string }) => d.msg).join("; ")
          : res.statusText;
    throw new Error(`${res.status}: ${detail}`);
  }
  return res.json();
}

export const listFunds = () => request<Fund[]>("/api/funds");

// Still sent as text: during the step 4 rollout some API instances are older and would
// reject the structured fields. The frontend switches once every instance accepts them.
export const updateCommitment = (fundId: string, commitment: string | null) =>
  request<Fund>(`/api/funds/${encodeURIComponent(fundId)}`, {
    method: "PATCH",
    body: JSON.stringify({ commitment }),
  });
