"""
Research-Grade Verification Tests for New SADR Primitives.

Covers:
  - Cryptographic hash-chained WAL + tamper detection + deterministic replay
  - Physical workspace snapshot & non-leaking rollback (Theorem 2)
  - Strict Auditor predicate evaluation (no blind len(env_state) > 0 fallback)
  - 3-Tier Firewall (ToolSchema, path confinement, HMAC-SHA256 attestation)
  - Semantic Memory contradiction & poisoning detection
  - ACID SQLiteStateStore persistence
  - Bounded O(1) MEA summary window & blocked-action feedback
  - SelfConsistencyMonitor loop detection with real tool_call actions
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

import pytest

from state_aware_runtime.config import (
    ActionProposal,
    ActionResult,
    ActionVerdict,
    ContractPolicy,
    FirewallPolicy,
    MemoryPolicy,
    MemoryTier,
    MemoryVerdict,
    RecoveryPolicy,
    RecoveryStrategy,
    RuntimeConfig,
    SubtaskContract,
)
from state_aware_runtime.contracts import BehavioralContract, ContractClause, ContractEngine
from state_aware_runtime.firewall import AntiFabricationFirewall, ToolSchema
from state_aware_runtime.lineage import LineageEvent, LineageLogger
from state_aware_runtime.mea_loop import Auditor, Executor, MEALoop, SubtaskResult
from state_aware_runtime.memory_governor import MemoryEntry, MemoryGovernor
from state_aware_runtime.recovery import CheckpointManager, RecoveryEngine, SelfConsistencyMonitor
from state_aware_runtime.state_store import SQLiteStateStore, StateTree


@pytest.fixture
def tmp_dir():
    d = tempfile.mkdtemp(prefix="sadr_res_")
    yield Path(d)
    shutil.rmtree(d, ignore_errors=True)


class TestCryptographicWAL:
    def test_hash_chain_and_replay(self, tmp_dir):
        log = LineageLogger(tmp_dir / "logs", "wal_sess")
        log.emit(LineageEvent(
            event_type="state_committed",
            actor="executor",
            payload={"state_diff": {"step": 1, "ready": True}},
        ))
        log.emit(LineageEvent(event_type="action_blocked", actor="governor", payload={"reason": "unsafe"}))

        ok, errors = log.verify_integrity()
        assert ok is True
        assert errors == []

        replay = log.replay()
        assert replay["integrity_verified"] is True
        assert replay["reconstructed_state"]["ready"] is True
        assert replay["violations_count"] == 1
        assert replay["total_events"] == 3

    def test_tamper_detection(self, tmp_dir):
        log_dir = tmp_dir / "logs"
        log = LineageLogger(log_dir, "tamper_sess")
        log.emit(LineageEvent(event_type="action_executed", actor="executor", payload={"ok": True}))

        log_file = log_dir / "lineage_tamper_sess.jsonl"
        lines = log_file.read_text(encoding="utf-8").splitlines()
        tampered = json.loads(lines[1])
        tampered["payload"]["ok"] = False
        lines[1] = json.dumps(tampered)
        log_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

        reloaded = LineageLogger(log_dir, "tamper_sess", emit_start=False)
        ok, errors = reloaded.verify_integrity()
        assert ok is False
        assert any("tamper" in e.lower() for e in errors)


class TestPhysicalRollback:
    def test_workspace_snapshot_and_restore(self, tmp_dir):
        ws = tmp_dir / "ws"
        ws.mkdir()
        clean_file = ws / "config.json"
        clean_file.write_text('{"version": 1}', encoding="utf-8")

        mgr = CheckpointManager(RecoveryPolicy(), tmp_dir / "ckpts")
        ckpt = mgr.create_checkpoint(
            session_id="s1",
            node_id="n1",
            state_tree={},
            memory_state={},
            workspace_dir=ws,
            contract_state={},
        )

        # Simulate speculative corruption + stray file
        clean_file.write_text("CORRUPTED", encoding="utf-8")
        stray_file = ws / "corrupt.tmp"
        stray_file.write_text("bad", encoding="utf-8")

        report = mgr.restore_workspace(ckpt, ws)
        assert report["hash_verified"] is True
        assert clean_file.read_text(encoding="utf-8") == '{"version": 1}'
        assert not stray_file.exists()


class TestThreeTierFirewall:
    def test_tier1_schema_and_tier2_confinement(self, tmp_dir):
        ws = tmp_dir / "ws"
        ws.mkdir()
        fw = AntiFabricationFirewall(FirewallPolicy(), ws)
        fw.register_tool_schema(ToolSchema(
            tool_name="write_file",
            required_params=["path", "content"],
            param_types={"path": str, "content": str},
        ))

        ok, errs = fw.validate_tool_call(ActionProposal(tool_name="write_file", parameters={"path": "a.txt", "content": "hi"}))
        assert ok is True and errs == []

        ok_bad_tool, _ = fw.validate_tool_call(ActionProposal(tool_name="rm_rf", parameters={}))
        assert ok_bad_tool is False

        ok_bad_type, _ = fw.validate_tool_call(ActionProposal(tool_name="write_file", parameters={"path": 123, "content": "x"}))
        assert ok_bad_type is False

        ok_escape, _ = fw.validate_tool_call(ActionProposal(tool_name="write_file", parameters={"path": "../../etc/passwd", "content": "x"}))
        assert ok_escape is False

    def test_tier3_hmac_attestation_and_replay_protection(self, tmp_dir):
        fw = AntiFabricationFirewall(FirewallPolicy(), tmp_dir)
        nonce = fw.issue_attestation_nonce("act_1")
        sig = fw.sign_output("act_1", nonce, "ok", {"x": 1})

        assert fw.verify_attestation("act_1", nonce, "ok", {"x": 1}, sig) is True
        # Single-use nonce blocks replay
        assert fw.verify_attestation("act_1", nonce, "ok", {"x": 1}, sig) is False

        nonce2 = fw.issue_attestation_nonce("act_2")
        sig2 = fw.sign_output("act_2", nonce2, "real", {})
        # Tampered output fails attestation
        assert fw.verify_attestation("act_2", nonce2, "fabricated", {}, sig2) is False


class TestStrictAuditorAndMemory:
    def test_auditor_rejects_unmet_predicates(self, tmp_dir):
        cfg = RuntimeConfig(workspace_dir=tmp_dir / "ws", state_dir=tmp_dir / "st", log_dir=tmp_dir / "lg")
        cfg.ensure_dirs()
        auditor = Auditor(cfg)

        subtask = SubtaskContract(
            objective="Migrate DB",
            postconditions=["migration_done = true", "file:schema.sql"],
        )
        res = SubtaskResult(subtask=subtask, success=True)

        # Even with non-empty env_state, missing file & false flag MUST fail
        verified, summary = auditor.audit(subtask, res, {"other_key": 123, "migration_done": False})
        assert verified is False
        assert "FAIL" in summary

        (cfg.workspace_dir / "schema.sql").write_text("CREATE TABLE t(id INT);", encoding="utf-8")
        verified2, _ = auditor.audit(subtask, res, {"migration_done": True})
        assert verified2 is True

    def test_semantic_contradiction_quarantined(self):
        gov = MemoryGovernor(MemoryPolicy(enable_write_validation=True, quarantine_on_conflict=True))
        gov.write(MemoryEntry(
            tier=MemoryTier.CANONICAL,
            content="Database server runs on port 5432 with TLS enabled",
            tags=["db"],
        ))
        verdict, _ = gov.write(MemoryEntry(
            tier=MemoryTier.EPISODIC,
            content="Database server runs on port 9999 with TLS disabled",
            tags=["db"],
        ))
        assert verdict == MemoryVerdict.QUARANTINE


class TestSQLiteAndLoopFixes:
    def test_sqlite_state_store_roundtrip(self, tmp_dir):
        store = SQLiteStateStore(tmp_dir / "sadr.db")
        tree = StateTree({"ready": True})
        tree.grow(SubtaskContract(objective="Subtask A"))
        store.save(tree, "sess_sql")

        assert "sess_sql" in store.list_sessions()
        loaded = store.load("sess_sql")
        assert loaded.total_nodes == 2
        assert store.delete("sess_sql") is True

    def test_bounded_summary_and_loop_detector(self):
        cfg = RuntimeConfig()
        loop = MEALoop(cfg)
        summary = ""
        for i in range(10):
            st = SubtaskContract(objective=f"Subtask {i}")
            summary = loop._compress_history(summary, st, SubtaskResult(subtask=st, actions_taken=2, verified=True))
        assert "[ARCHIVE: 7 earlier subtasks verified]" in summary
        assert summary.count("[COMPLETED]") == 3

        # Distinct tool_call params + changing state should NOT trigger false loop
        mon = SelfConsistencyMonitor()
        for i in range(5):
            mon.record_step(
                action={"action_type": "tool_call", "tool_name": "write", "parameters": {"i": i}},
                result={"success": True},
                state={"step": i},
            )
        assert mon.detect_loops(window=5) is False


class TestSandboxAndPresets:
    def test_local_sandbox_confinement_and_attestation(self, tmp_dir):
        from state_aware_runtime.presets import ContractPresets, FirewallPresets
        from state_aware_runtime.sandbox import LocalSandboxExecutor

        ws = tmp_dir / "sandbox_ws"
        fw = AntiFabricationFirewall(FirewallPolicy(min_verification_checks=2), ws)
        for s in FirewallPresets.local_sandbox_schemas():
            fw.register_tool_schema(s)
        for c in FirewallPresets.workspace_integrity_checks(min_files=1):
            fw.register_check(c)

        sb = LocalSandboxExecutor(ws, firewall=fw)

        # Write confined file + verify Tier-3 HMAC attestation
        act = ActionProposal(tool_name="write_file", parameters={"path": "notes/out.txt", "content": "hello sadr"})
        ok_schema, errs = fw.validate_tool_call(act)
        assert ok_schema is True and errs == []

        res = sb.execute(act)
        assert res.success is True
        assert sb.last_attestation is not None
        assert fw.verify_attestation(
            act.action_id,
            sb.last_attestation["nonce"],
            res.output,
            res.state_diff,
            sb.last_attestation["signature"],
        ) is True

        # Path traversal attempt must fail both firewall and sandbox
        esc = ActionProposal(tool_name="write_file", parameters={"path": "../../escape.txt", "content": "bad"})
        ok_esc, _ = fw.validate_tool_call(esc)
        assert ok_esc is False
        assert sb.execute(esc).success is False

        # ContractPresets block destructive shell & allow safe actions
        engine = ContractEngine(ContractPolicy())
        engine.register_contract(ContractPresets.strict_filesystem_safety())
        bad_shell = ActionProposal(tool_name="run_command", parameters={"command": "rm -rf /"})
        verdict, _ = engine.evaluate_proposal(bad_shell, sb.get_environment_state())
        assert verdict == ActionVerdict.BLOCK

    def test_runtime_end_to_end_with_mock_and_sandbox(self, tmp_dir):
        from state_aware_runtime import (
            ContractPresets,
            FirewallPresets,
            LocalSandboxExecutor,
            RuntimeConfig,
            StatefulRuntime,
        )
        from state_aware_runtime.llm_adapter import create_llm_agent

        cfg = RuntimeConfig(
            workspace_dir=tmp_dir / "ws",
            state_dir=tmp_dir / "st",
            log_dir=tmp_dir / "lg",
        )
        runtime = StatefulRuntime(cfg)
        runtime.register_contract(ContractPresets.strict_filesystem_safety())
        for s in FirewallPresets.local_sandbox_schemas():
            runtime.firewall.register_tool_schema(s)
        for c in FirewallPresets.workspace_integrity_checks(min_files=1):
            runtime.firewall.register_check(c)

        agent = create_llm_agent("mock")
        executor = LocalSandboxExecutor(cfg.workspace_dir, firewall=runtime.firewall)
        res = runtime.run(agent, executor, "End-to-end sandbox workflow")

        assert res.success is True
        assert res.completion_verified is True
        assert (cfg.workspace_dir / "plan.md").exists()
        assert (cfg.workspace_dir / "artifact.txt").exists()
        ok_wal, _ = runtime.lineage.verify_integrity()
        assert ok_wal is True
