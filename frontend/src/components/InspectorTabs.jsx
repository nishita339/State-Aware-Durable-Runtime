import React, { useState } from "react";
import { RefreshCw, ShieldCheck, AlertTriangle, Download, GitBranch } from "lucide-react";

const TABS = [
  { id: "stream", label: "Lineage Stream" },
  { id: "tree", label: "MAGE StateTree" },
  { id: "context", label: "O(1) Context & State" },
  { id: "wal", label: "WAL Replay & Hashes" },
  { id: "memory", label: "Memory Governor" },
];

function phaseBadge(phase = "") {
  const p = phase.toUpperCase();
  if (p === "COMPRESSED" || p === "VERIFIED") {
    return "border-emerald-500/35 bg-emerald-500/15 text-emerald-300";
  }
  if (p === "FAILED" || p === "ROLLED_BACK") {
    return "border-rose-500/35 bg-rose-500/15 text-rose-300";
  }
  if (p === "ACTIVE") {
    return "border-blue-500/35 bg-blue-500/15 text-blue-300";
  }
  return "border-slate-700 bg-slate-800 text-slate-300";
}

function badgeStyle(eventType = "") {
  const t = eventType.toLowerCase();
  if (t.includes("block") || t.includes("reject") || t.includes("fail") || t.includes("violat")) {
    return "bg-rose-500/15 text-rose-300 border-rose-500/30";
  }
  if (t.includes("verified") || t.includes("executed")) {
    return "bg-emerald-500/15 text-emerald-300 border-emerald-500/30";
  }
  if (t.includes("warn") || t.includes("quarantine") || t.includes("drift")) {
    return "bg-amber-500/15 text-amber-300 border-amber-500/30";
  }
  return "bg-blue-500/15 text-blue-300 border-blue-500/30";
}

export default function InspectorTabs({
  activeTab,
  onTabChange,
  events,
  treeData,
  contextData,
  walData,
  memoryData,
  onRefreshTree,
  onRefreshContext,
  onRefreshWal,
  onRefreshMemory,
  onExportAudit,
}) {
  const [eventFilter, setEventFilter] = useState("");

  const filteredEvents = events.filter((e) => {
    const q = eventFilter.trim().toLowerCase();
    if (!q) return true;
    return (
      (e.event_type || "").toLowerCase().includes(q) ||
      (e.actor || "").toLowerCase().includes(q) ||
      JSON.stringify(e.payload || {}).toLowerCase().includes(q)
    );
  });

  const memStats = memoryData?.stats || {};

  return (
    <div className="rounded-2xl border border-slate-800/80 bg-[#0d1322]/90 p-5 shadow-xl">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/80 pb-3">
        <div className="flex flex-wrap gap-1.5">
          {TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => onTabChange(t.id)}
              className={`rounded-lg border px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === t.id
                  ? "border-blue-500/40 bg-blue-500/15 text-blue-300"
                  : "border-transparent text-slate-400 hover:bg-slate-900 hover:text-slate-100"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2.5">
          <input
            type="text"
            value={eventFilter}
            onChange={(e) => setEventFilter(e.target.value)}
            placeholder="Filter events..."
            className="w-40 rounded-lg border border-slate-800 bg-[#070b14] px-2.5 py-1.5 text-xs text-slate-200 placeholder-slate-500 outline-none focus:border-blue-500"
          />
          <button
            type="button"
            onClick={onExportAudit}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-[11px] font-medium text-slate-300 transition hover:border-slate-700 hover:text-white"
          >
            <Download className="h-3 w-3" />
            <span>Export Audit</span>
          </button>
          <span className="font-mono text-[11px] text-slate-500">
            {events.length} events
          </span>
        </div>
      </div>

      {/* Tab 1: Lineage Stream */}
      {activeTab === "stream" && (
        <div className="h-[420px] overflow-y-auto rounded-xl border border-slate-800/80 bg-[#070b14] p-2.5 font-mono text-[11.5px]">
          {filteredEvents.length === 0 ? (
            <div className="py-16 text-center font-sans text-xs text-slate-500">
              Select or launch a session to inspect real-time causal lineage events.
            </div>
          ) : (
            filteredEvents.map((ev, idx) => (
              <div
                key={ev.event_id || `${ev.timestamp}-${idx}`}
                className="grid grid-cols-1 gap-2 rounded-lg border-b border-slate-900 px-3 py-2 hover:bg-slate-900/60 md:grid-cols-[84px_155px_80px_1fr]"
              >
                <span className="text-slate-500">
                  {ev.timestamp
                    ? new Date(ev.timestamp).toLocaleTimeString()
                    : "--:--:--"}
                </span>
                <span
                  className={`inline-block w-fit rounded border px-1.5 py-0.5 text-[10px] font-bold uppercase ${badgeStyle(
                    ev.event_type
                  )}`}
                >
                  {ev.event_type || "EVENT"}
                </span>
                <span className="text-slate-400">{ev.actor || "system"}</span>
                <span className="break-all text-slate-300">
                  {JSON.stringify(ev.payload || {})}
                </span>
              </div>
            ))
          )}
        </div>
      )}

      {/* Tab 2: MAGE StateTree */}
      {activeTab === "tree" && (
        <div>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <span className="font-mono text-[11px] text-slate-400">
              Hierarchical StateTree Nodes (total: {treeData?.stats?.total_nodes ?? 0}, active depth: {treeData?.stats?.active_depth ?? 0})
            </span>
            <button
              type="button"
              onClick={onRefreshTree}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1 text-[11px] font-medium text-slate-300 hover:border-slate-700 hover:text-white"
            >
              <RefreshCw className="h-3 w-3" />
              <span>Refresh Tree</span>
            </button>
          </div>
          <div className="max-h-[390px] space-y-2.5 overflow-y-auto rounded-xl border border-slate-800/80 bg-[#070b14] p-3">
            {!treeData?.nodes?.length ? (
              <div className="py-12 text-center text-xs text-slate-500">
                Select a session or run an MEA cycle to inspect MAGE StateTree nodes.
              </div>
            ) : (
              treeData.nodes.map((node) => {
                const isActive = node.node_id === treeData.active_node_id;
                return (
                  <div
                    key={node.node_id}
                    style={{ marginLeft: `${Math.min(node.depth * 18, 90)}px` }}
                    className={`rounded-xl border p-3 transition ${
                      isActive
                        ? "border-blue-500/50 bg-blue-950/20"
                        : "border-slate-800 bg-[#0d1322]/90"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2 font-mono text-xs">
                        <GitBranch className="h-3.5 w-3.5 text-indigo-400" />
                        <span className="font-bold text-slate-100">{node.node_id}</span>
                        <span className="text-slate-500">depth {node.depth}</span>
                      </div>
                      <span
                        className={`rounded border px-2 py-0.5 font-mono text-[10px] font-bold uppercase ${phaseBadge(
                          node.phase
                        )}`}
                      >
                        {node.phase}
                      </span>
                    </div>
                    <div className="mt-1.5 text-xs font-medium text-slate-200">
                      {node.objective}
                    </div>
                    {node.summary && (
                      <div className="mt-1 font-mono text-[11px] text-emerald-300/90">
                        {node.summary}
                      </div>
                    )}
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {(node.state_keys || []).map((k) => (
                        <span
                          key={k}
                          className="rounded border border-slate-800 bg-[#070b14] px-1.5 py-0.5 font-mono text-[10px] text-slate-400"
                        >
                          {k}
                        </span>
                      ))}
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}

      {/* Tab 3: O(1) Context & State */}
      {activeTab === "context" && (
        <div>
          <div className="mb-2.5 flex items-center justify-between">
            <span className="font-mono text-[11px] text-slate-400">
              Decision-relevant O(1) context projection from MAGE StateTree
            </span>
            <button
              type="button"
              onClick={onRefreshContext}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1 text-[11px] font-medium text-slate-300 hover:border-slate-700 hover:text-white"
            >
              <RefreshCw className="h-3 w-3" />
              <span>Refresh Context</span>
            </button>
          </div>
          <pre className="max-h-[390px] overflow-auto whitespace-pre-wrap break-words rounded-xl border border-slate-800/80 bg-[#070b14] p-4 font-mono text-xs text-slate-300">
            {contextData
              ? JSON.stringify(contextData, null, 2)
              : "Select a session to inspect O(1) canonical context."}
          </pre>
        </div>
      )}

      {/* Tab 3: WAL Replay & Hashes */}
      {activeTab === "wal" && (
        <div>
          <div
            className={`mb-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border p-3.5 text-xs ${
              walData
                ? walData.integrity_verified
                  ? "border-emerald-500/40 bg-emerald-500/10"
                  : "border-rose-500/40 bg-rose-500/10"
                : "border-slate-800 bg-[#070b14]"
            }`}
          >
            <div className="flex items-start gap-2.5">
              {walData?.integrity_verified ? (
                <ShieldCheck className="mt-0.5 h-4 w-4 text-emerald-400" />
              ) : (
                <AlertTriangle className="mt-0.5 h-4 w-4 text-slate-400" />
              )}
              <div>
                <div className="font-semibold text-slate-100">
                  {walData
                    ? walData.integrity_verified
                      ? `WAL Integrity Verified (${walData.total_events} hash-chained events)`
                      : `WAL Integrity Errors (${walData.integrity_errors?.length || 0})`
                    : "Cryptographic WAL Verification"}
                </div>
                <div className="mt-0.5 break-all font-mono text-[11px] text-slate-400">
                  Head SHA-256: {walData?.head_hash || "--"}
                </div>
              </div>
            </div>

            <button
              type="button"
              onClick={onRefreshWal}
              className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-blue-500"
            >
              Verify &amp; Replay WAL
            </button>
          </div>
          <pre className="max-h-[340px] overflow-auto whitespace-pre-wrap break-words rounded-xl border border-slate-800/80 bg-[#070b14] p-4 font-mono text-xs text-slate-300">
            {walData
              ? JSON.stringify(walData, null, 2)
              : 'Click "Verify & Replay WAL" to validate CRC32 + SHA-256 hash chain continuity.'}
          </pre>
        </div>
      )}

      {/* Tab 4: Memory Governor */}
      {activeTab === "memory" && (
        <div>
          <div className="mb-3 flex items-center justify-between">
            <span className="font-mono text-[11px] text-slate-400">
              Tiered Memory Governance &amp; Anti-Poisoning Quarantine
            </span>
            <button
              type="button"
              onClick={onRefreshMemory}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1 text-[11px] font-medium text-slate-300 hover:border-slate-700 hover:text-white"
            >
              <RefreshCw className="h-3 w-3" />
              <span>Refresh Memory</span>
            </button>
          </div>

          <div className="mb-3 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-800 bg-[#070b14] p-3">
              <div className="text-[11px] text-slate-400">Total Entries</div>
              <div className="mt-1 font-mono text-lg font-bold text-slate-100">
                {memStats.total_entries ?? 0}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-[#070b14] p-3">
              <div className="text-[11px] text-slate-400">Quarantined</div>
              <div className="mt-1 font-mono text-lg font-bold text-amber-400">
                {memStats.quarantined ?? 0}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-[#070b14] p-3">
              <div className="text-[11px] text-slate-400">Rejected</div>
              <div className="mt-1 font-mono text-lg font-bold text-rose-400">
                {memStats.rejected_writes ?? 0}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-[#070b14] p-3">
              <div className="text-[11px] text-slate-400">Total Writes</div>
              <div className="mt-1 font-mono text-lg font-bold text-blue-400">
                {memStats.total_writes ?? 0}
              </div>
            </div>
          </div>

          <pre className="max-h-[300px] overflow-auto whitespace-pre-wrap break-words rounded-xl border border-slate-800/80 bg-[#070b14] p-4 font-mono text-xs text-slate-300">
            {memoryData
              ? JSON.stringify(memoryData, null, 2)
              : "Select a session to inspect MemoryGovernor stats and quarantined entries."}
          </pre>
        </div>
      )}
    </div>
  );
}
