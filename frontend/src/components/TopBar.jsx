import React from "react";
import { Layers, Activity, ExternalLink } from "lucide-react";

export default function TopBar({ wsConnected }) {
  return (
    <header className="sticky top-0 z-40 border-b border-slate-800/80 bg-[#070b14]/85 backdrop-blur-md">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-4 px-6 py-3.5">
        <div className="flex items-center gap-3.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 to-indigo-600 text-white shadow-lg shadow-blue-600/30">
            <Layers className="h-4.5 w-4.5" strokeWidth={2.2} />
          </div>
          <div>
            <h1 className="text-base font-bold tracking-tight text-slate-100">
              State-Aware Durable Runtime
            </h1>
            <p className="font-mono text-[11px] text-slate-400">
              SADR Governance Console &bull; v0.1.0
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          <div
            className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 font-mono text-[11px] font-semibold ${
              wsConnected
                ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-300"
                : "border-slate-700 bg-slate-900 text-slate-400"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                wsConnected ? "animate-pulse bg-emerald-400" : "bg-slate-500"
              }`}
            />
            <span>{wsConnected ? "WebSocket Live" : "Stream Idle"}</span>
          </div>

          <a
            href="/docs"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/90 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:border-slate-700 hover:bg-slate-800 hover:text-white"
          >
            <span>Swagger API</span>
            <ExternalLink className="h-3 w-3 opacity-70" />
          </a>

          <a
            href="/metrics"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/90 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:border-slate-700 hover:bg-slate-800 hover:text-white"
          >
            <Activity className="h-3.5 w-3.5 text-blue-400" />
            <span>Prometheus</span>
          </a>
        </div>
      </div>
    </header>
  );
}
