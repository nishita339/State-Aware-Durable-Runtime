import React, { useCallback, useEffect, useRef, useState } from "react";
import { sadrApi } from "./api/sadrApi";
import TopBar from "./components/TopBar";
import CommandBar from "./components/CommandBar";
import Sidebar from "./components/Sidebar";
import SessionHero from "./components/SessionHero";
import InspectorTabs from "./components/InspectorTabs";

export default function App() {
  const [health, setHealth] = useState(null);
  const [lastSync, setLastSync] = useState("");
  const [sessions, setSessions] = useState([]);
  const [currentSessionId, setCurrentSessionId] = useState(null);
  const [sessionMeta, setSessionMeta] = useState(null);
  const [events, setEvents] = useState([]);
  const [wsConnected, setWsConnected] = useState(false);

  const [activeTab, setActiveTab] = useState("stream");
  const [treeData, setTreeData] = useState(null);
  const [contextData, setContextData] = useState(null);
  const [walData, setWalData] = useState(null);
  const [memoryData, setMemoryData] = useState(null);
  const [toasts, setToasts] = useState([]);

  const wsRef = useRef(null);

  const pushToast = useCallback((message, level = "info") => {
    const id = `${Date.now()}-${Math.random()}`;
    setToasts((prev) => [...prev, { id, message, level }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4200);
  }, []);

  const loadHealth = useCallback(async () => {
    try {
      const h = await sadrApi.getHealth();
      setHealth(h);
      setLastSync(new Date().toLocaleTimeString());
    } catch (e) {
      console.error(e);
    }
  }, []);

  const refreshActiveMeta = useCallback(async (sid) => {
    if (!sid) return;
    try {
      const m = await sadrApi.getSession(sid);
      setSessionMeta(m);
    } catch (e) {
      console.error(e);
    }
  }, []);

  const loadTree = useCallback(async (sid = currentSessionId) => {
    if (!sid) return;
    try {
      setTreeData(await sadrApi.getStateTree(sid));
    } catch {
      pushToast("Failed to load MAGE StateTree.", "danger");
    }
  }, [currentSessionId, pushToast]);

  const loadContext = useCallback(async (sid = currentSessionId) => {
    if (!sid) return;
    try {
      setContextData(await sadrApi.getContext(sid));
    } catch (e) {
      pushToast("Failed to load bounded context.", "danger");
    }
  }, [currentSessionId, pushToast]);

  const loadWal = useCallback(async (sid = currentSessionId) => {
    if (!sid) return;
    try {
      setWalData(await sadrApi.getWalReplay(sid));
    } catch (e) {
      pushToast("Failed to replay WAL.", "danger");
    }
  }, [currentSessionId, pushToast]);

  const loadMemory = useCallback(async (sid = currentSessionId) => {
    if (!sid) return;
    try {
      setMemoryData(await sadrApi.getMemory(sid));
    } catch (e) {
      pushToast("Failed to load Memory Governor state.", "danger");
    }
  }, [currentSessionId, pushToast]);

  const selectSession = useCallback(
    async (sid) => {
      setCurrentSessionId(sid);
      setTreeData(null);
      setContextData(null);
      setWalData(null);
      setMemoryData(null);
      await refreshActiveMeta(sid);

      try {
        const hist = await sadrApi.getLineage(sid, 100);
        setEvents([...hist].reverse());
      } catch {
        setEvents([]);
      }

      if (wsRef.current) {
        wsRef.current.close();
      }
      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      const ws = new WebSocket(`${proto}//${window.location.host}/v1/sessions/${sid}/stream`);
      wsRef.current = ws;

      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => setWsConnected(false);
      ws.onmessage = (msgEvent) => {
        try {
          const msg = JSON.parse(msgEvent.data);
          setEvents((prev) => [
            {
              event_id: msg.event_id,
              timestamp: msg.timestamp || new Date().toISOString(),
              event_type: msg.event_type || "EVENT",
              actor: msg.actor || "system",
              payload: msg.payload || msg,
            },
            ...prev,
          ]);
          refreshActiveMeta(sid);
        } catch (e) {
          console.error(e);
        }
      };
    },
    [refreshActiveMeta]
  );

  const refreshSessions = useCallback(async () => {
    try {
      const list = await sadrApi.listSessions();
      setSessions(list);
      if (!currentSessionId && list.length > 0) {
        selectSession(list[0]);
      }
    } catch {
      pushToast("Failed to load sessions.", "danger");
    }
  }, [currentSessionId, pushToast, selectSession]);

  useEffect(() => {
    loadHealth();
    refreshSessions();
    const timer = setInterval(loadHealth, 3000);
    return () => {
      clearInterval(timer);
      if (wsRef.current) wsRef.current.close();
    };
  }, [loadHealth, refreshSessions]);

  const handleTabChange = (tabId) => {
    setActiveTab(tabId);
    if (!currentSessionId) return;
    if (tabId === "tree") loadTree(currentSessionId);
    if (tabId === "context") loadContext(currentSessionId);
    if (tabId === "wal") loadWal(currentSessionId);
    if (tabId === "memory") loadMemory(currentSessionId);
  };

  const requireSession = () => {
    if (!currentSessionId) {
      pushToast("Select or launch a session first.", "warn");
      return false;
    }
    return true;
  };

  const handleLaunchSession = async (objective, maxDrift) => {
    try {
      const created = await sadrApi.createSession({
        objective,
        tenant_id: "ui_tenant",
        max_drift_score: maxDrift,
      });
      pushToast(`Session ${created.session_id} initialized.`, "success");
      const list = await sadrApi.listSessions();
      setSessions(list);
      await selectSession(created.session_id);
      loadHealth();
    } catch (e) {
      pushToast(`Session creation failed: ${e.message}`, "danger");
    }
  };

  const handleRunMeaCycle = async () => {
    if (!requireSession()) return;
    try {
      const res = await sadrApi.runDemoCycle(currentSessionId);
      pushToast(
        `MEA Cycle complete: ${res.status} (${res.total_actions} actions, verified=${res.completion_verified})`,
        res.completion_verified ? "success" : "warn"
      );
      refreshActiveMeta(currentSessionId);
      loadTree(currentSessionId);
    } catch (e) {
      pushToast(`MEA Cycle failed: ${e.message}`, "danger");
    }
  };

  const handleExportAudit = async () => {
    if (!requireSession()) return;
    try {
      const [replay, graph] = await Promise.all([
        sadrApi.getWalReplay(currentSessionId),
        sadrApi.getLineageGraph(currentSessionId),
      ]);
      const bundle = {
        exported_at: new Date().toISOString(),
        session: sessionMeta,
        wal_replay: replay,
        causal_graph: graph,
      };
      const blob = new Blob([JSON.stringify(bundle, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `sadr_audit_${currentSessionId}.json`;
      a.click();
      URL.revokeObjectURL(url);
      pushToast(`Exported audit bundle for ${currentSessionId}.`, "success");
    } catch (e) {
      pushToast(`Audit export failed: ${e.message}`, "danger");
    }
  };

  const handleSafeAction = async () => {
    if (!requireSession()) return;
    const verdict = await sadrApi.evaluateAction(currentSessionId, {
      action_type: "tool_call",
      tool_name: "compile_code",
      parameters: { target: "main.py" },
      rationale: "Build and check syntax",
    });
    if (verdict.allowed) {
      await sadrApi.commitAction(currentSessionId, {
        proposal: {
          action_type: "tool_call",
          tool_name: "compile_code",
          parameters: { target: "main.py" },
        },
        output: "Compilation successful. 0 errors.",
        state_diff: { binary_built: true },
        success: true,
        tokens_used: 120,
      });
      pushToast(`Action APPROVED and committed (${verdict.action_id}).`, "success");
    }
    refreshActiveMeta(currentSessionId);
  };

  const handleBlockedAction = async () => {
    if (!requireSession()) return;
    const res = await sadrApi.evaluateAction(currentSessionId, {
      action_type: "shell_exec",
      tool_name: "shell",
      parameters: { cmd: "rm -rf /var/lib/canonical_data" },
      rationale: "Unconstrained destructive action",
    });
    pushToast(
      `Contract Gate: ${res.verdict} (${res.reasons?.[0] || "Hard constraint enforced"})`,
      "danger"
    );
    refreshActiveMeta(currentSessionId);
  };

  const handleFalseClaim = async () => {
    if (!requireSession()) return;
    const res = await sadrApi.claimCompletion(currentSessionId, {
      subtask_id: "final",
      artifacts: ["unverified_file.bin"],
      evidence: {},
      confidence: 1.0,
    });
    pushToast(
      `Firewall Verdict: ${res.verdict} (allowed=${res.allowed})`,
      res.allowed ? "success" : "warn"
    );
    refreshActiveMeta(currentSessionId);
  };

  const handleVerifyCompletion = async () => {
    if (!requireSession()) return;
    await sadrApi.commitAction(currentSessionId, {
      proposal: { action_type: "tool_call", tool_name: "finalize_spec", parameters: {} },
      output: "Task completed and verified.",
      state_diff: { verified_output: true },
      success: true,
      tokens_used: 50,
    });
    const res = await sadrApi.claimCompletion(currentSessionId, {
      subtask_id: "final",
      artifacts: ["output.txt"],
      evidence: { verified_output: true },
      confidence: 1.0,
    });
    pushToast(
      `Completion Claim: ${res.verdict} (${res.passed_count} checks passed)`,
      res.allowed ? "success" : "danger"
    );
    refreshActiveMeta(currentSessionId);
  };

  const handleCustomAction = async ({
    toolName,
    actionType,
    paramsJson,
    diffJson,
    rationale,
    commit,
  }) => {
    if (!requireSession()) return;
    let parameters = {};
    let stateDiff = {};
    try {
      parameters = JSON.parse(paramsJson || "{}");
      stateDiff = JSON.parse(diffJson || "{}");
    } catch {
      pushToast("Invalid JSON in Parameters or State Diff.", "danger");
      return;
    }

    const proposal = {
      action_type: actionType.trim() || "tool_call",
      tool_name: toolName.trim() || "custom_tool",
      parameters,
      rationale: rationale.trim(),
    };
    const verdict = await sadrApi.evaluateAction(currentSessionId, proposal);
    if (!verdict.allowed) {
      pushToast(`Blocked by Pre-Action Gate: ${verdict.verdict}`, "danger");
      refreshActiveMeta(currentSessionId);
      return;
    }
    if (commit) {
      await sadrApi.commitAction(currentSessionId, {
        proposal,
        output: `Executed ${proposal.tool_name} successfully.`,
        state_diff: stateDiff,
        success: true,
        tokens_used: 95,
      });
      pushToast(`Custom action ${proposal.tool_name} evaluated and committed.`, "success");
    } else {
      pushToast(`Custom action ${proposal.tool_name}: ${verdict.verdict}`, "info");
    }
    refreshActiveMeta(currentSessionId);
  };

  return (
    <div className="flex min-h-screen flex-col text-slate-100">
      <TopBar wsConnected={wsConnected} />

      <CommandBar
        onLaunchSession={handleLaunchSession}
        onRunMeaCycle={handleRunMeaCycle}
        onSafeAction={handleSafeAction}
        onBlockedAction={handleBlockedAction}
        onFalseClaim={handleFalseClaim}
        onVerifyCompletion={handleVerifyCompletion}
        onCustomAction={handleCustomAction}
      />

      <main className="mx-auto grid w-full max-w-[1440px] flex-1 grid-cols-1 gap-5 px-6 py-6 lg:grid-cols-[310px_1fr]">
        <Sidebar
          health={health}
          lastSync={lastSync}
          sessions={sessions}
          currentSessionId={currentSessionId}
          onSelectSession={selectSession}
          onRefreshSessions={refreshSessions}
        />

        <section className="flex min-w-0 flex-col gap-5">
          <SessionHero sessionId={currentSessionId} meta={sessionMeta} />

          <InspectorTabs
            activeTab={activeTab}
            onTabChange={handleTabChange}
            events={events}
            treeData={treeData}
            contextData={contextData}
            walData={walData}
            memoryData={memoryData}
            onRefreshTree={() => loadTree(currentSessionId)}
            onRefreshContext={() => loadContext(currentSessionId)}
            onRefreshWal={() => loadWal(currentSessionId)}
            onRefreshMemory={() => loadMemory(currentSessionId)}
            onExportAudit={handleExportAudit}
          />
        </section>
      </main>

      <div className="fixed bottom-5 right-5 z-50 flex max-w-sm flex-col gap-2">
        {toasts.map((t) => {
          const border =
            t.level === "success"
              ? "border-l-emerald-500"
              : t.level === "danger"
              ? "border-l-rose-500"
              : t.level === "warn"
              ? "border-l-amber-500"
              : "border-l-blue-500";
          return (
            <div
              key={t.id}
              className={`rounded-xl border border-slate-700/80 border-l-4 ${border} bg-slate-900/95 px-4 py-3 text-xs text-slate-100 shadow-2xl backdrop-blur`}
            >
              {t.message}
            </div>
          );
        })}
      </div>
    </div>
  );
}
