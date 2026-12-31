import React from "react";

export default function SessionHero({ sessionId, meta }) {
  const currentDrift = meta?.current_drift ?? 0;
  const driftPct = Math.min(100, (currentDrift / 0.27) * 100);
  const status = meta?.status || "READY";
  const isCompleted = status.toLowerCase() === "completed";

  return (
    <div className="rounded-2xl border border-indigo-500/25 bg-gradient-to-br from-[#121a2f] to-[#0c1322] p-5 shadow-xl">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-[240px] flex-1">
          <div className="text-[11px] font-bold uppercase tracking-wider text-indigo-400">
            Active Governed Session
          </div>
          <h2 className="mt-0.5 font-mono text-lg font-bold text-white">
            {sessionId || "No session selected"}
          </h2>
          <p className="mt-1 text-xs text-slate-300">
            {meta?.objective ||
              "Launch a new session or select an existing session from the sidebar."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="rounded-lg border border-slate-800 bg-[#070b14] px-3 py-1.5 text-xs">
            <span className="mr-1.5 text-slate-500">Actions</span>
            <span className="font-mono font-bold text-slate-100">
              {meta?.total_actions ?? 0}
            </span>
          </div>
          <div className="rounded-lg border border-slate-800 bg-[#070b14] px-3 py-1.5 text-xs">
            <span className="mr-1.5 text-slate-500">Tokens</span>
            <span className="font-mono font-bold text-slate-100">
              {meta?.total_tokens ?? 0}
            </span>
          </div>
          <div className="rounded-lg border border-slate-800 bg-[#070b14] px-3 py-1.5 text-xs">
            <span className="mr-1.5 text-slate-500">Depth</span>
            <span className="font-mono font-bold text-slate-100">
              {meta?.active_depth ?? 0}
            </span>
          </div>
          <div className="rounded-lg border border-slate-800 bg-[#070b14] px-3 py-1.5 text-xs">
            <span className="mr-1.5 text-slate-500">Drift D*</span>
            <span className="font-mono font-bold text-emerald-400">
              {currentDrift.toFixed(4)}
            </span>
          </div>
          <span
            className={`rounded-lg border px-3 py-1.5 font-mono text-[11px] font-bold uppercase tracking-wider ${
              isCompleted
                ? "border-blue-500/45 bg-blue-500/15 text-blue-300"
                : "border-emerald-500/35 bg-emerald-500/15 text-emerald-300"
            }`}
          >
            {status}
          </span>
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-4 border-t border-slate-800/80 pt-3">
        <span className="font-mono text-[11px] text-slate-400">
          Behavioral Drift Meter (threshold 0.2700)
        </span>
        <div className="h-2 min-w-[180px] flex-1 overflow-hidden rounded-full border border-slate-800 bg-[#070b14]">
          <div
            className="h-full rounded-full bg-gradient-to-r from-emerald-500 via-amber-400 to-rose-500 transition-all duration-300"
            style={{ width: `${driftPct.toFixed(1)}%` }}
          />
        </div>
        <span className="font-mono text-[11px] text-slate-400">
          {meta?.completion_verified ? "Firewall: Verified" : "Firewall: Pending"}
        </span>
      </div>
    </div>
  );
}
