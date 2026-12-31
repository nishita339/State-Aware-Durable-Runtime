import React, { useState } from "react";
import {
  Plus,
  Play,
  ShieldAlert,
  Lock,
  CheckCircle2,
  SlidersHorizontal,
  Workflow,
} from "lucide-react";

export default function CommandBar({
  onLaunchSession,
  onRunMeaCycle,
  onSafeAction,
  onBlockedAction,
  onFalseClaim,
  onVerifyCompletion,
  onCustomAction,
}) {
  const [objective, setObjective] = useState("");
  const [maxDrift, setMaxDrift] = useState("0.27");
  const [drawerOpen, setDrawerOpen] = useState(false);

  const [toolName, setToolName] = useState("write_migration");
  const [actionType, setActionType] = useState("tool_call");
  const [paramsJson, setParamsJson] = useState('{"file":"v2.sql","safe":true}');
  const [diffJson, setDiffJson] = useState('{"schema_v2":true}');
  const [rationale, setRationale] = useState("Apply verified migration step");

  const handleCreate = (e) => {
    e.preventDefault();
    onLaunchSession(
      objective.trim() || "Execute governed long-horizon workflow",
      parseFloat(maxDrift) || 0.27
    );
    setObjective("");
  };

  return (
    <section className="border-b border-slate-800/80 bg-[#0c1324]/80 px-6 py-3.5 backdrop-blur-sm">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3">
        <form onSubmit={handleCreate} className="flex min-w-[320px] flex-1 items-center gap-2">
          <input
            type="text"
            value={objective}
            onChange={(e) => setObjective(e.target.value)}
            placeholder="New agent objective (e.g. Migrate production schema with invariant checks)"
            className="flex-1 rounded-lg border border-slate-800 bg-[#070b14] px-3.5 py-2 text-xs text-slate-100 placeholder-slate-500 outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20"
          />
          <input
            type="number"
            step="0.01"
            min="0.05"
            max="1.0"
            value={maxDrift}
            onChange={(e) => setMaxDrift(e.target.value)}
            title="Max behavioral drift threshold (D*)"
            className="w-20 rounded-lg border border-slate-800 bg-[#070b14] px-2.5 py-2 text-center font-mono text-xs text-slate-100 outline-none transition focus:border-blue-500"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-blue-500 active:translate-y-px"
          >
            <Plus className="h-3.5 w-3.5" strokeWidth={2.5} />
            <span>Launch Session</span>
          </button>
        </form>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onRunMeaCycle}
            className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-500/40 bg-indigo-500/15 px-3 py-2 text-xs font-semibold text-indigo-200 transition hover:bg-indigo-500/25"
          >
            <Workflow className="h-3.5 w-3.5" />
            <span>Run MEA Cycle</span>
          </button>

          <button
            type="button"
            onClick={onSafeAction}
            className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/35 bg-emerald-500/15 px-3 py-2 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500/25"
          >
            <Play className="h-3.5 w-3.5" />
            <span>Propose Safe Action</span>
          </button>

          <button
            type="button"
            onClick={onBlockedAction}
            className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/35 bg-rose-500/15 px-3 py-2 text-xs font-semibold text-rose-300 transition hover:bg-rose-500/25"
          >
            <ShieldAlert className="h-3.5 w-3.5" />
            <span>Test Blocked Action</span>
          </button>

          <button
            type="button"
            onClick={onFalseClaim}
            className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/35 bg-amber-500/15 px-3 py-2 text-xs font-semibold text-amber-300 transition hover:bg-amber-500/25"
          >
            <Lock className="h-3.5 w-3.5" />
            <span>Test False Claim</span>
          </button>

          <button
            type="button"
            onClick={onVerifyCompletion}
            className="inline-flex items-center gap-1.5 rounded-lg border border-blue-500/35 bg-blue-500/15 px-3 py-2 text-xs font-semibold text-blue-300 transition hover:bg-blue-500/25"
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            <span>Verify Completion</span>
          </button>

          <button
            type="button"
            onClick={() => setDrawerOpen((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-semibold transition ${
              drawerOpen
                ? "border-indigo-500/50 bg-indigo-500/15 text-indigo-200"
                : "border-slate-800 bg-slate-900 text-slate-300 hover:border-slate-700 hover:text-white"
            }`}
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
            <span>Custom Proposal</span>
          </button>
        </div>
      </div>

      {drawerOpen && (
        <div className="mx-auto mt-3 max-w-[1440px] rounded-xl border border-slate-800 bg-[#070b14] p-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-400">
                Tool Name
              </label>
              <input
                value={toolName}
                onChange={(e) => setToolName(e.target.value)}
                className="w-full rounded-lg border border-slate-800 bg-slate-900/90 px-3 py-1.5 text-xs text-slate-100 outline-none focus:border-blue-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-400">
                Action Type
              </label>
              <input
                value={actionType}
                onChange={(e) => setActionType(e.target.value)}
                className="w-full rounded-lg border border-slate-800 bg-slate-900/90 px-3 py-1.5 text-xs text-slate-100 outline-none focus:border-blue-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-400">
                Parameters (JSON)
              </label>
              <input
                value={paramsJson}
                onChange={(e) => setParamsJson(e.target.value)}
                className="w-full rounded-lg border border-slate-800 bg-slate-900/90 px-3 py-1.5 font-mono text-xs text-slate-100 outline-none focus:border-blue-500"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-400">
                State Diff on Commit (JSON)
              </label>
              <input
                value={diffJson}
                onChange={(e) => setDiffJson(e.target.value)}
                className="w-full rounded-lg border border-slate-800 bg-slate-900/90 px-3 py-1.5 font-mono text-xs text-slate-100 outline-none focus:border-blue-500"
              />
            </div>
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-2.5">
            <input
              value={rationale}
              onChange={(e) => setRationale(e.target.value)}
              placeholder="Rationale for audit log"
              className="min-w-[220px] flex-1 rounded-lg border border-slate-800 bg-slate-900/90 px-3 py-1.5 text-xs text-slate-100 outline-none focus:border-blue-500"
            />
            <button
              type="button"
              onClick={() =>
                onCustomAction({ toolName, actionType, paramsJson, diffJson, rationale, commit: false })
              }
              className="rounded-lg bg-blue-600 px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-blue-500"
            >
              Evaluate Only
            </button>
            <button
              type="button"
              onClick={() =>
                onCustomAction({ toolName, actionType, paramsJson, diffJson, rationale, commit: true })
              }
              className="rounded-lg border border-emerald-500/35 bg-emerald-500/15 px-3.5 py-1.5 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500/25"
            >
              Evaluate &amp; Commit
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
