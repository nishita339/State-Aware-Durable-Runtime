import React, { useState } from "react";
import { RefreshCw, Search, ChevronRight } from "lucide-react";

export default function Sidebar({
  health,
  lastSync,
  sessions,
  currentSessionId,
  onSelectSession,
  onRefreshSessions,
}) {
  const [query, setQuery] = useState("");

  const filtered = sessions.filter((id) =>
    id.toLowerCase().includes(query.trim().toLowerCase())
  );

  return (
    <aside className="flex flex-col gap-5">
      {/* Cluster Telemetry */}
      <div className="rounded-2xl border border-slate-800/80 bg-[#0d1322]/90 p-4 shadow-xl">
        <div className="mb-3.5 flex items-center justify-between">
          <h2 className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
            Cluster Telemetry
          </h2>
          <span className="font-mono text-[11px] text-slate-500">
            {lastSync || "Syncing"}
          </span>
        </div>

        <div className="grid grid-cols-2 gap-2.5">
          <div className="rounded-xl border border-slate-800/80 bg-[#070b14] p-3">
            <div className="text-[11px] text-slate-400">Active Sessions</div>
            <div className="mt-1 font-mono text-xl font-bold text-slate-100">
              {health?.active_sessions ?? "--"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800/80 bg-[#070b14] p-3">
            <div className="text-[11px] text-slate-400">WS Streams</div>
            <div className="mt-1 font-mono text-xl font-bold text-emerald-400">
              {health?.active_ws_connections ?? "--"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800/80 bg-[#070b14] p-3">
            <div className="text-[11px] text-slate-400">Broadcasts</div>
            <div className="mt-1 font-mono text-xl font-bold text-blue-400">
              {health?.total_broadcasts ?? "--"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800/80 bg-[#070b14] p-3">
            <div className="text-[11px] text-slate-400">Drift Bound</div>
            <div className="mt-1 font-mono text-xl font-bold text-purple-400">
              &lt; 0.27
            </div>
          </div>
        </div>
      </div>

      {/* Session List */}
      <div className="flex flex-1 flex-col rounded-2xl border border-slate-800/80 bg-[#0d1322]/90 p-4 shadow-xl">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
            Sessions ({sessions.length})
          </h2>
          <button
            type="button"
            onClick={onRefreshSessions}
            className="inline-flex items-center gap-1 rounded-md border border-slate-800 bg-slate-900 px-2 py-1 text-[11px] font-medium text-slate-300 transition hover:border-slate-700 hover:text-white"
          >
            <RefreshCw className="h-3 w-3" />
            <span>Refresh</span>
          </button>
        </div>

        <div className="relative mb-3">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter session ID..."
            className="w-full rounded-lg border border-slate-800 bg-[#070b14] py-1.5 pl-8 pr-3 text-xs text-slate-200 placeholder-slate-500 outline-none focus:border-blue-500"
          />
        </div>

        <div className="flex max-h-[380px] flex-col gap-1.5 overflow-y-auto pr-1">
          {filtered.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-500">
              No matching sessions found.
            </div>
          ) : (
            filtered.map((id) => {
              const active = id === currentSessionId;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => onSelectSession(id)}
                  className={`flex w-full items-center justify-between gap-2 rounded-lg border px-3 py-2 text-left font-mono text-[11.5px] transition ${
                    active
                      ? "border-blue-500/60 bg-blue-600/15 text-white shadow-sm"
                      : "border-slate-800/80 bg-[#070b14] text-slate-300 hover:border-slate-700 hover:bg-slate-900"
                  }`}
                >
                  <span className="truncate">{id}</span>
                  <ChevronRight
                    className={`h-3.5 w-3.5 shrink-0 ${
                      active ? "text-blue-400" : "text-slate-600"
                    }`}
                  />
                </button>
              );
            })
          )}
        </div>
      </div>
    </aside>
  );
}
