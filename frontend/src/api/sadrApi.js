async function requestJson(url, options = {}) {
  const res = await fetch(url, options);
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json();
}

export const sadrApi = {
  getHealth: () => requestJson("/health"),
  listSessions: () => requestJson("/v1/sessions"),
  getSession: (id) => requestJson(`/v1/sessions/${encodeURIComponent(id)}`),
  getContext: (id) => requestJson(`/v1/sessions/${encodeURIComponent(id)}/context`),
  getLineage: (id, limit = 100) =>
    requestJson(`/v1/sessions/${encodeURIComponent(id)}/lineage?limit=${limit}`),
  getLineageGraph: (id) =>
    requestJson(`/v1/sessions/${encodeURIComponent(id)}/lineage/graph`),
  getStateTree: (id) =>
    requestJson(`/v1/sessions/${encodeURIComponent(id)}/tree`),
  getWalReplay: (id) => requestJson(`/v1/sessions/${encodeURIComponent(id)}/replay`),
  getMemory: (id) => requestJson(`/v1/sessions/${encodeURIComponent(id)}/memory`),

  runDemoCycle: (id) =>
    requestJson(`/v1/sessions/${encodeURIComponent(id)}/run-demo`, {
      method: "POST",
    }),

  createSession: ({ objective, tenant_id = "ui_tenant", max_drift_score = 0.27 }) =>
    requestJson("/v1/sessions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ objective, tenant_id, max_drift_score }),
    }),

  evaluateAction: (id, proposal) =>
    requestJson(`/v1/sessions/${encodeURIComponent(id)}/actions/evaluate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(proposal),
    }),

  commitAction: (id, payload) =>
    requestJson(`/v1/sessions/${encodeURIComponent(id)}/actions/commit`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  claimCompletion: (id, payload) =>
    requestJson(`/v1/sessions/${encodeURIComponent(id)}/claim-completion`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
};
