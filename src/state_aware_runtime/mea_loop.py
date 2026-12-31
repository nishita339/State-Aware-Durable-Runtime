"""
Manage-Execute-Audit (MEA) Loop
================================

Implements the strict role-boundary execution cycle where:
- The Manager reads canonical state and defines subtask contracts
- The Executor operates in a fresh, isolated context per subtask
- The Auditor independently verifies results against environment state

Key Innovation: By strictly segregating planning (Manager) from execution
(Executor) and verification (Auditor), the agent is structurally barred
from verifying its own faulty output. The Auditor inspects the physical
workspace, not the executor's transcripts.

The MEA loop discards execution history at each boundary, committing only
clean, audited state changes to the persistent log. This maintains O(1)
context complexity and reduces token usage by ~55% compared to accumulating
full execution traces (as shown in MAGE evaluations).

References:
    - MAGE Framework: Hierarchical state management with grow/compress/maintain/revise
    - CaveAgent (Ran et al., 2026): Persistent Python runtime as central state
    - InfiAgent (Yu et al., 2026): Bounded context reconstruction
    - Agent Cognitive Compressor (Bousetouane, 2026): Bounded internal state
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional, Protocol

from state_aware_runtime.config import (
    ActionProposal,
    ActionResult,
    ActionVerdict,
    CompletionVerdict,
    DriftSeverity,
    MemoryVerdict,
    NodeId,
    RecoveryStrategy,
    RuntimeConfig,
    StatePhase,
    SubtaskContract,
    generate_id,
)

logger = logging.getLogger(__name__)

__all__ = [
    "AgentInterface",
    "Manager",
    "Executor",
    "Auditor",
    "MEALoop",
    "MEAResult",
    "SubtaskResult",
]


# ============================================================================
# Agent Interface Protocol
# ============================================================================


class AgentInterface(Protocol):
    """
    Protocol defining the interface that an LLM agent must implement
    to be used within the MEA loop.

    The agent is a pure proposer — it suggests actions and plans, but
    the runtime decides what gets executed and committed.
    """

    def plan_subtasks(
        self, objective: str, current_state: dict[str, Any], history_summary: str
    ) -> list[SubtaskContract]:
        """
        Given the overall objective and current canonical state, decompose
        into a sequence of bounded subtask contracts.

        Args:
            objective: The high-level goal to achieve.
            current_state: Current canonical workspace state (decision-relevant view).
            history_summary: Compressed summary of completed work so far.

        Returns:
            List of SubtaskContracts, each with clear objectives, bounds, and
            verification criteria.
        """
        ...

    def propose_action(
        self, subtask: SubtaskContract, context: dict[str, Any]
    ) -> ActionProposal:
        """
        Propose a single action to advance the current subtask.

        The agent operates inside a fresh, bounded context containing only
        the subtask contract and decision-relevant state — NOT the full
        execution history.

        Args:
            subtask: The current subtask contract with objectives and constraints.
            context: Reconstructed O(1) context with relevant state only.

        Returns:
            An ActionProposal describing the proposed tool call or state mutation.
        """
        ...

    def claim_completion(
        self, subtask: SubtaskContract, state: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Claim that the current subtask is complete and provide evidence.

        Returns:
            Dict with 'completed' (bool), 'evidence' (dict), 'artifacts' (list[str]),
            and 'confidence' (float).
        """
        ...


# ============================================================================
# Tool Executor Protocol
# ============================================================================


class ToolExecutor(Protocol):
    """Protocol for executing tool calls in a sandboxed environment."""

    def execute(self, action: ActionProposal) -> ActionResult:
        """Execute a single tool action and return the result."""
        ...

    def get_environment_state(self) -> dict[str, Any]:
        """Get current observable environment state for auditing."""
        ...


# ============================================================================
# MEA Components
# ============================================================================


@dataclass
class SubtaskResult:
    """Result of executing one subtask through the MEA loop."""
    subtask: SubtaskContract
    success: bool = False
    actions_taken: int = 0
    tokens_used: int = 0
    time_elapsed_ms: float = 0.0
    state_changes: dict[str, Any] = field(default_factory=dict)
    audit_summary: str = ""
    failure_reason: str = ""
    recovery_action: RecoveryStrategy = RecoveryStrategy.RETRY
    verified: bool = False
    context_tokens_per_step: list[int] = field(default_factory=list)
    peak_context_tokens: int = 0


@dataclass
class MEAResult:
    """Result of a full MEA loop execution."""
    session_id: str = ""
    objective: str = ""
    success: bool = False
    subtask_results: list[SubtaskResult] = field(default_factory=list)
    total_actions: int = 0
    total_tokens: int = 0
    total_time_ms: float = 0.0
    final_state: dict[str, Any] = field(default_factory=dict)
    drift_score: float = 0.0
    completion_verified: bool = False
    error: str = ""
    context_tokens_per_step: list[int] = field(default_factory=list)
    peak_context_tokens: int = 0


class Manager:
    """
    The Manager component of the MEA loop.

    Reads current canonical state and defines highly constrained subtask
    contracts. The Manager never executes actions directly — it only plans.

    This implements the "state reconstruction" paradigm from InfiAgent
    (Yu et al., 2026), where each planning step works from a clean,
    bounded view of canonical state rather than accumulated transcript.
    """

    def __init__(self, config: RuntimeConfig) -> None:
        self._config = config
        self._subtask_history: list[SubtaskContract] = []
        self._revision_count: int = 0

    def create_subtask(
        self,
        agent: AgentInterface,
        objective: str,
        current_state: dict[str, Any],
        completed_summary: str,
    ) -> list[SubtaskContract]:
        """
        Use the agent to decompose the objective into bounded subtasks.

        The Manager enforces that every subtask has:
        - A clear objective with measurable outcome
        - Bounded action and token budgets
        - Explicit verification criteria for the Auditor
        - Listed forbidden actions to prevent drift

        Args:
            agent: The LLM agent to use for planning.
            objective: The high-level task objective.
            current_state: Decision-relevant canonical state.
            completed_summary: Summary of already-completed work.

        Returns:
            List of SubtaskContracts ready for the Executor.
        """
        logger.info("Manager: Planning subtasks for objective: %s", objective[:100])

        subtasks = agent.plan_subtasks(objective, current_state, completed_summary)

        # Enforce budgets on each subtask
        for subtask in subtasks:
            subtask.max_actions = min(
                subtask.max_actions, self._config.max_total_actions // max(len(subtasks), 1)
            )
            subtask.max_tokens = min(
                subtask.max_tokens, self._config.max_total_tokens // max(len(subtasks), 1)
            )
            if not subtask.verification_criteria:
                subtask.verification_criteria = [
                    f"Verify: {subtask.objective} is complete and correct"
                ]
            self._subtask_history.append(subtask)

        logger.info("Manager: Created %d subtasks", len(subtasks))
        return subtasks

    def revise_plan(
        self,
        agent: AgentInterface,
        failed_subtask: SubtaskContract,
        failure_reason: str,
        current_state: dict[str, Any],
        completed_summary: str,
    ) -> list[SubtaskContract]:
        """
        Revise the plan after a subtask failure.

        The Manager creates a new plan that accounts for what went wrong,
        rather than blindly retrying the same approach.

        Args:
            agent: The LLM agent for replanning.
            failed_subtask: The subtask that failed.
            failure_reason: Why it failed.
            current_state: Current canonical state.
            completed_summary: Summary of completed work.

        Returns:
            Revised list of SubtaskContracts.
        """
        self._revision_count += 1
        logger.warning(
            "Manager: Revising plan (revision #%d) after failure: %s",
            self._revision_count,
            failure_reason[:200],
        )

        # Update the objective to include failure context
        revised_objective = (
            f"REVISED PLAN (attempt #{self._revision_count + 1}): "
            f"Previous subtask '{failed_subtask.objective}' failed because: {failure_reason}. "
            f"Find an alternative approach."
        )

        return self.create_subtask(agent, revised_objective, current_state, completed_summary)

    @property
    def revision_count(self) -> int:
        return self._revision_count

    @property
    def total_subtasks_planned(self) -> int:
        return len(self._subtask_history)


class Executor:
    """
    The Executor component of the MEA loop.

    Runs inside a FRESH context for each subtask — no accumulated history.
    The Executor cannot modify planning files or canonical state directly;
    it can only propose actions within its sandbox.

    This implements the "history discarding" paradigm where raw execution
    transcripts are discarded at each boundary, preventing context pollution
    (MAGE framework, reducing token usage by ~55%).
    """

    def __init__(self, config: RuntimeConfig) -> None:
        self._config = config

    def execute_subtask(
        self,
        agent: AgentInterface,
        subtask: SubtaskContract,
        context: dict[str, Any],
        tool_executor: ToolExecutor,
        pre_action_gate: Optional[Callable[[ActionProposal, dict], tuple[ActionVerdict, list[str]]]] = None,
        action_monitor: Optional[Callable[[dict], tuple[bool, list[str]]]] = None,
        on_action_complete: Optional[Callable[[ActionProposal, ActionResult], None]] = None,
    ) -> SubtaskResult:
        """
        Execute a subtask within bounded resource limits.

        The Executor operates in a fresh context, executing actions one at a
        time with optional contract enforcement at each step.

        The key insight: each action is a PROPOSAL that must be approved
        before execution. The stochastic-deterministic boundary treats
        each model output as a proposal rather than an action (Srinivasan, 2026).

        Args:
            agent: The LLM agent proposing actions.
            subtask: The subtask contract defining bounds.
            context: Reconstructed O(1) decision-relevant context.
            tool_executor: Sandbox for executing approved actions.
            pre_action_gate: Optional contract gate (from ContractEngine).
            action_monitor: Optional invariant monitor (from ContractEngine).
            on_action_complete: Callback after each action for state tracking.

        Returns:
            SubtaskResult with execution outcome.
        """
        logger.info("Executor: Starting subtask '%s'", subtask.objective[:100])
        start_time = time.monotonic()

        result = SubtaskResult(subtask=subtask)
        actions_executed: list[tuple[ActionProposal, ActionResult]] = []
        consecutive_blocks = 0

        for step in range(subtask.max_actions):
            # Check resource bounds
            if result.tokens_used >= subtask.max_tokens:
                result.failure_reason = "Token budget exhausted"
                logger.warning("Executor: Token budget exhausted at step %d", step)
                break

            elapsed = (time.monotonic() - start_time) * 1000
            if elapsed >= subtask.timeout_seconds * 1000:
                result.failure_reason = "Timeout exceeded"
                logger.warning("Executor: Timeout at step %d", step)
                break

            # Measure actual bounded working context size for this step
            ctx_tokens = max(1, (len(json.dumps(context, default=str)) + 3) // 4)
            result.context_tokens_per_step.append(ctx_tokens)
            if ctx_tokens > result.peak_context_tokens:
                result.peak_context_tokens = ctx_tokens

            # ---- Step 1: Agent proposes an action ----
            try:
                action = agent.propose_action(subtask, context)
            except Exception as e:
                logger.error("Executor: Agent failed to propose action: %s", e)
                result.failure_reason = f"Agent proposal error: {e}"
                break

            # ---- Step 2: Pre-action gate (contract enforcement) ----
            if pre_action_gate is not None:
                verdict, reasons = pre_action_gate(action, context.get("canonical_state", context))
                if verdict in (ActionVerdict.BLOCK, ActionVerdict.REWRITE):
                    consecutive_blocks += 1
                    logger.warning(
                        "Executor: Action %s by contract: %s",
                        verdict.name,
                        "; ".join(reasons),
                    )
                    feedback = list(context.get("blocked_feedback", []))
                    feedback.append({
                        "tool": action.tool_name,
                        "verdict": verdict.name,
                        "reasons": reasons,
                    })
                    context["blocked_feedback"] = feedback[-3:]
                    context["last_verdict"] = verdict.name
                    context["last_block_reasons"] = reasons
                    if consecutive_blocks >= 3:
                        result.failure_reason = (
                            f"Action repeatedly blocked ({verdict.name}): {'; '.join(reasons)}"
                        )
                        result.recovery_action = RecoveryStrategy.BRANCH
                        break
                    continue
                elif verdict == ActionVerdict.ROLLBACK:
                    result.failure_reason = f"Contract triggered rollback: {'; '.join(reasons)}"
                    result.recovery_action = RecoveryStrategy.ROLLBACK
                    break
            consecutive_blocks = 0

            # ---- Step 3: Execute the approved action ----
            try:
                action_result = tool_executor.execute(action)
            except Exception as e:
                action_result = ActionResult(
                    action_id=action.action_id,
                    success=False,
                    error=str(e),
                )
                logger.error("Executor: Action execution failed: %s", e)

            if action_result.tokens_used == 0:
                adapter_tokens = int(getattr(agent, "last_tokens_used", 0) or action.estimated_cost or ctx_tokens)
                action_result.tokens_used = adapter_tokens

            result.actions_taken += 1
            result.tokens_used += action_result.tokens_used
            actions_executed.append((action, action_result))

            if action_result.success and action_result.state_diff:
                result.state_changes.update(action_result.state_diff)
                canon = context.get("canonical_state")
                if isinstance(canon, dict):
                    canon.update(action_result.state_diff)

            # ---- Step 4: Action-time invariant monitoring ----
            if action_monitor is not None:
                env_state = tool_executor.get_environment_state()
                invariants_hold, violations = action_monitor(env_state)
                if not invariants_hold:
                    logger.warning(
                        "Executor: Invariant violation: %s", "; ".join(violations)
                    )
                    result.failure_reason = f"Invariant violation: {'; '.join(violations)}"
                    result.recovery_action = RecoveryStrategy.ROLLBACK
                    break

            # ---- Step 5: Callback for state tracking ----
            if on_action_complete is not None:
                on_action_complete(action, action_result)

            # ---- Step 6: Check if agent claims completion ----
            if action_result.success:
                completion = agent.claim_completion(subtask, context.get("canonical_state", context))
                if completion.get("completed", False):
                    result.success = True
                    logger.info(
                        "Executor: Subtask completed in %d actions", result.actions_taken
                    )
                    break

            # Update context with latest result (bounded — only last action)
            context["last_action"] = action.to_dict()
            context["last_result"] = action_result.to_dict()

        result.time_elapsed_ms = (time.monotonic() - start_time) * 1000
        return result


class Auditor:
    """
    The Auditor component of the MEA loop.

    Independently and deterministically verifies subtask results by
    inspecting the PHYSICAL WORKSPACE — not the executor's transcripts.

    The Auditor is non-stochastic: it uses deterministic checks (file
    existence, content matching, command output verification) to confirm
    that claimed work was actually done correctly.

    This prevents false-finish scenarios where the executor reports
    success but the environment state doesn't match.
    """

    def __init__(self, config: RuntimeConfig) -> None:
        self._config = config
        self._custom_checks: list[Callable[[dict, SubtaskContract], tuple[bool, str]]] = []

    def register_check(
        self, check_fn: Callable[[dict, SubtaskContract], tuple[bool, str]]
    ) -> None:
        """
        Register a custom verification check.

        Args:
            check_fn: Function taking (environment_state, subtask_contract)
                      and returning (passed, reason).
        """
        self._custom_checks.append(check_fn)

    def audit(
        self,
        subtask: SubtaskContract,
        subtask_result: SubtaskResult,
        environment_state: dict[str, Any],
    ) -> tuple[bool, str]:
        """
        Independently verify that a subtask was genuinely completed.

        The Auditor checks:
        1. All postconditions from the subtask contract are met
        2. All verification criteria are satisfied
        3. No invariants have been violated
        4. Custom registered checks pass

        Args:
            subtask: The subtask contract with verification criteria.
            subtask_result: The executor's reported result.
            environment_state: Direct observation of the workspace.

        Returns:
            Tuple of (verified: bool, audit_summary: str).
        """
        logger.info("Auditor: Verifying subtask '%s'", subtask.objective[:100])

        findings: list[str] = []
        all_passed = True

        # Check 1: Did the executor report success?
        if not subtask_result.success:
            findings.append(f"FAIL: Executor reported failure: {subtask_result.failure_reason}")
            all_passed = False

        # Check 2: Verify postconditions against environment
        for postcond in subtask.postconditions:
            # Postconditions are stored as descriptive strings;
            # in a full implementation, these would be executable predicates.
            # Here we check if the environment state contains evidence.
            if not self._check_postcondition(postcond, environment_state):
                findings.append(f"FAIL: Postcondition not met: {postcond}")
                all_passed = False
            else:
                findings.append(f"PASS: Postcondition verified: {postcond}")

        # Check 3: Verify invariants still hold
        for invariant in subtask.invariants:
            if not self._check_invariant(invariant, environment_state):
                findings.append(f"FAIL: Invariant violated: {invariant}")
                all_passed = False
            else:
                findings.append(f"PASS: Invariant holds: {invariant}")

        # Check 4: Verification criteria
        for criterion in subtask.verification_criteria:
            if not self._check_criterion(criterion, environment_state):
                findings.append(f"FAIL: Verification criterion not met: {criterion}")
                all_passed = False
            else:
                findings.append(f"PASS: Criterion verified: {criterion}")

        # Check 5: Custom checks
        for check_fn in self._custom_checks:
            try:
                passed, reason = check_fn(environment_state, subtask)
                if not passed:
                    findings.append(f"FAIL: Custom check: {reason}")
                    all_passed = False
                else:
                    findings.append(f"PASS: Custom check: {reason}")
            except Exception as e:
                findings.append(f"ERROR: Custom check raised: {e}")
                all_passed = False

        audit_summary = "\n".join(findings)

        if all_passed:
            logger.info("Auditor: Subtask VERIFIED ✓")
        else:
            logger.warning("Auditor: Subtask FAILED verification ✗")

        return all_passed, audit_summary

    def _check_postcondition(
        self, postcondition: str, env_state: dict[str, Any]
    ) -> bool:
        """
        Deterministically evaluate a postcondition, invariant, or criterion
        against the observed environment state.

        Supports:
          1. Filesystem checks: ``file:<relative_or_abs_path>``
          2. Negation checks: ``not <key>``
          3. Structured predicates: ``==``, ``!=``, ``>=``, ``<=``, ``>``, ``<``, ``=``
          4. Exact key truthiness or grounded token match against truthy state entries.

        Never blindly falls back to ``len(env_state) > 0``.
        """
        expr = postcondition.strip()
        if not expr:
            return False

        # 1. File existence check
        if expr.lower().startswith("file:"):
            rel_path = expr[5:].strip()
            target = Path(rel_path)
            if not target.is_absolute():
                target = self._config.workspace_dir / target
            return target.exists()

        # 2. Negation check
        if expr.lower().startswith("not "):
            key = expr[4:].strip()
            return not bool(env_state.get(key, False))

        # 3. Direct literal key match (e.g. "requirements_analyzed = true" stored as key)
        if expr in env_state:
            return bool(env_state[expr])

        # 4. Structured comparison predicates
        for op in ("==", "!=", ">=", "<=", ">", "<", "="):
            if op in expr:
                key_raw, expected_raw = expr.split(op, 1)
                key = key_raw.strip()
                expected_str = expected_raw.strip()
                if key not in env_state:
                    return False
                actual = env_state[key]
                return self._compare_values(actual, expected_str, op)

        # 5. Grounded semantic token match against truthy state keys/values
        stop_words = {"the", "and", "for", "with", "all", "are", "must", "that", "this", "from"}
        tokens = [
            t for t in re.findall(r"[a-z0-9]+", expr.lower())
            if len(t) >= 3 and t not in stop_words
        ]
        if not tokens:
            return False

        def _stem(tok: str) -> str:
            return tok[:5] if len(tok) > 5 else tok

        expr_stems = {_stem(t) for t in tokens}
        matched_truthy = False
        for k, v in env_state.items():
            k_tokens = [t for t in re.findall(r"[a-z0-9]+", str(k).lower()) if len(t) >= 3]
            v_tokens = [t for t in re.findall(r"[a-z0-9]+", str(v).lower()) if len(t) >= 3]
            kv_stems = {_stem(t) for t in k_tokens + v_tokens}
            if expr_stems & kv_stems:
                if isinstance(v, bool) and v is False:
                    return False
                if v is not None and v is not False:
                    matched_truthy = True

        return matched_truthy

    @staticmethod
    def _compare_values(actual: Any, expected_str: str, op: str) -> bool:
        """Compare actual environment value against expected string using operator."""
        exp_lower = expected_str.lower()
        if exp_lower in ("true", "false"):
            exp_val: Any = exp_lower == "true"
            act_val: Any = bool(actual) if not isinstance(actual, str) else actual.lower() == "true"
        else:
            try:
                exp_val = float(expected_str)
                act_val = float(actual)
            except (TypeError, ValueError):
                exp_val = expected_str
                act_val = str(actual).strip()

        if op in ("=", "=="):
            return act_val == exp_val
        if op == "!=":
            return act_val != exp_val
        try:
            if op == ">=":
                return act_val >= exp_val
            if op == "<=":
                return act_val <= exp_val
            if op == ">":
                return act_val > exp_val
            if op == "<":
                return act_val < exp_val
        except TypeError:
            return False
        return False

    def _check_invariant(
        self, invariant: str, env_state: dict[str, Any]
    ) -> bool:
        """Check an invariant against environment state."""
        # Invariants use the same checking mechanism as postconditions
        return self._check_postcondition(invariant, env_state)

    def _check_criterion(
        self, criterion: str, env_state: dict[str, Any]
    ) -> bool:
        """Check a verification criterion against environment state."""
        return self._check_postcondition(criterion, env_state)


# ============================================================================
# MEA Loop Orchestrator
# ============================================================================


class MEALoop:
    """
    The complete Manage-Execute-Audit loop orchestrator.

    Ties together the Manager, Executor, and Auditor into a unified
    execution cycle with clean boundary commits, history discarding,
    and verified state transitions.

    Lifecycle:
        1. Manager creates subtask contracts from canonical state
        2. Executor runs each subtask in a fresh context
        3. Auditor independently verifies the result
        4. On verification: commit clean state change, discard raw history
        5. On failure: trigger recovery (rollback/branch/retry/escalate)
        6. Repeat until objective is complete or budgets exhausted

    Integration Points:
        - ContractEngine: Provides pre_action_gate, action_monitor, post_action_audit
        - MemoryGovernor: Provides memory write/read for state reconstruction
        - RecoveryEngine: Provides rollback/branch on failure
        - Firewall: Provides final completion verification
        - LineageLogger: Records all events for audit trail
    """

    def __init__(self, config: RuntimeConfig) -> None:
        self._config = config
        self._manager = Manager(config)
        self._executor = Executor(config)
        self._auditor = Auditor(config)

        # Callbacks for integration with other components
        self._on_subtask_start: Optional[Callable[[SubtaskContract], None]] = None
        self._on_subtask_complete: Optional[Callable[[SubtaskResult], None]] = None
        self._on_action_proposed: Optional[Callable[[ActionProposal], None]] = None
        self._on_action_complete: Optional[Callable[[ActionProposal, ActionResult], None]] = None
        self._on_audit_complete: Optional[Callable[[SubtaskResult, bool, str], None]] = None
        self._on_recovery_needed: Optional[
            Callable[[SubtaskResult], tuple[RecoveryStrategy, dict]]
        ] = None
        self._pre_action_gate: Optional[
            Callable[[ActionProposal, dict], tuple[ActionVerdict, list[str]]]
        ] = None
        self._action_monitor: Optional[Callable[[dict], tuple[bool, list[str]]]] = None
        self._memory_reader: Optional[Callable[[str], list[str]]] = None
        self._completed_milestones: list[str] = []
        self._archived_milestone_count: int = 0

    # ---- Integration Hooks ----

    def set_pre_action_gate(
        self, gate: Callable[[ActionProposal, dict], tuple[ActionVerdict, list[str]]]
    ) -> None:
        """Connect the ContractEngine's pre-action gate."""
        self._pre_action_gate = gate

    def set_action_monitor(
        self, monitor: Callable[[dict], tuple[bool, list[str]]]
    ) -> None:
        """Connect the ContractEngine's invariant monitor."""
        self._action_monitor = monitor

    def set_memory_reader(
        self, reader: Callable[[str], list[str]]
    ) -> None:
        """Connect a bounded memory retrieval function for O(1) context injection."""
        self._memory_reader = reader

    def set_on_subtask_start(self, callback: Callable[[SubtaskContract], None]) -> None:
        self._on_subtask_start = callback

    def set_on_subtask_complete(self, callback: Callable[[SubtaskResult], None]) -> None:
        self._on_subtask_complete = callback

    def set_on_action_complete(
        self, callback: Callable[[ActionProposal, ActionResult], None]
    ) -> None:
        self._on_action_complete = callback

    def set_on_audit_complete(
        self, callback: Callable[[SubtaskResult, bool, str], None]
    ) -> None:
        self._on_audit_complete = callback

    def set_on_recovery_needed(
        self, callback: Callable[[SubtaskResult], tuple[RecoveryStrategy, dict]]
    ) -> None:
        self._on_recovery_needed = callback

    def register_audit_check(
        self, check_fn: Callable[[dict, SubtaskContract], tuple[bool, str]]
    ) -> None:
        """Register a custom verification check with the Auditor."""
        self._auditor.register_check(check_fn)

    # ---- Main Execution ----

    def run(
        self,
        agent: AgentInterface,
        tool_executor: ToolExecutor,
        objective: str,
        initial_state: Optional[dict[str, Any]] = None,
    ) -> MEAResult:
        """
        Run the complete MEA loop for a given objective.

        This is the main entry point. It orchestrates the full cycle of
        planning, execution, verification, and recovery until the objective
        is complete or resource budgets are exhausted.

        Args:
            agent: The LLM agent (implements AgentInterface).
            tool_executor: The sandboxed tool execution environment.
            objective: The high-level task objective.
            initial_state: Starting canonical state (default: query from environment).

        Returns:
            MEAResult with full execution summary.
        """
        logger.info("MEA Loop: Starting for objective: %s", objective[:200])
        start_time = time.monotonic()

        result = MEAResult(
            session_id=str(self._config.session_id),
            objective=objective,
        )

        current_state = initial_state or tool_executor.get_environment_state()
        completed_summary = ""
        subtask_revisions: dict[int, int] = {}
        max_revisions_per_subtask = 3
        total_revisions = 0
        max_total_revisions = 25

        # ---- Phase 1: Manager creates initial plan ----
        subtasks = self._manager.create_subtask(
            agent, objective, current_state, completed_summary
        )

        if not subtasks:
            result.error = "Manager failed to create any subtasks"
            logger.error("MEA Loop: %s", result.error)
            return result

        # ---- Phase 2: Execute each subtask through Executor + Auditor ----
        subtask_index = 0
        while subtask_index < len(subtasks):
            subtask = subtasks[subtask_index]

            # Check global budgets
            if result.total_actions >= self._config.max_total_actions:
                result.error = "Global action budget exhausted"
                logger.warning("MEA Loop: %s", result.error)
                break

            if result.total_tokens >= self._config.max_total_tokens:
                result.error = "Global token budget exhausted"
                logger.warning("MEA Loop: %s", result.error)
                break

            elapsed_ms = (time.monotonic() - start_time) * 1000
            if elapsed_ms >= self._config.max_session_duration_seconds * 1000:
                result.error = "Session duration limit exceeded"
                logger.warning("MEA Loop: %s", result.error)
                break

            # ---- Notify subtask start ----
            if self._on_subtask_start is not None:
                self._on_subtask_start(subtask)

            # ---- Execute subtask with fresh context ----
            context = self._reconstruct_context(current_state, subtask, completed_summary)

            subtask_result = self._executor.execute_subtask(
                agent=agent,
                subtask=subtask,
                context=context,
                tool_executor=tool_executor,
                pre_action_gate=self._pre_action_gate,
                action_monitor=self._action_monitor,
                on_action_complete=self._on_action_complete,
            )

            # ---- Audit the result ----
            env_state = tool_executor.get_environment_state()
            verified, audit_summary = self._auditor.audit(
                subtask, subtask_result, env_state
            )
            subtask_result.verified = verified
            subtask_result.audit_summary = audit_summary

            if self._on_audit_complete is not None:
                self._on_audit_complete(subtask_result, verified, audit_summary)

            # ---- Process result ----
            if verified and subtask_result.success:
                # ---- Clean boundary commit ----
                # Discard raw execution history, commit only verified state change
                current_state.update(subtask_result.state_changes)
                completed_summary = self._compress_history(
                    completed_summary, subtask, subtask_result
                )
                result.subtask_results.append(subtask_result)
                result.total_actions += subtask_result.actions_taken
                result.total_tokens += subtask_result.tokens_used
                result.context_tokens_per_step.extend(subtask_result.context_tokens_per_step)
                if subtask_result.peak_context_tokens > result.peak_context_tokens:
                    result.peak_context_tokens = subtask_result.peak_context_tokens

                if self._on_subtask_complete is not None:
                    self._on_subtask_complete(subtask_result)

                subtask_index += 1
                logger.info(
                    "MEA Loop: Subtask %d/%d completed and verified ✓",
                    subtask_index,
                    len(subtasks),
                )
            else:
                # ---- Recovery ----
                logger.warning(
                    "MEA Loop: Subtask failed or unverified. Attempting recovery."
                )
                result.subtask_results.append(subtask_result)
                result.total_actions += subtask_result.actions_taken
                result.total_tokens += subtask_result.tokens_used
                result.context_tokens_per_step.extend(subtask_result.context_tokens_per_step)
                if subtask_result.peak_context_tokens > result.peak_context_tokens:
                    result.peak_context_tokens = subtask_result.peak_context_tokens

                recovery_strategy, recovery_context = self._determine_recovery(
                    subtask_result
                )

                sub_rev = subtask_revisions.get(subtask_index, 0)
                if recovery_strategy == RecoveryStrategy.RETRY:
                    if sub_rev < max_revisions_per_subtask and total_revisions < max_total_revisions:
                        subtask_revisions[subtask_index] = sub_rev + 1
                        total_revisions += 1
                        logger.info("MEA Loop: Retrying subtask %d (attempt %d)", subtask_index, sub_rev + 1)
                        continue
                    else:
                        recovery_strategy = RecoveryStrategy.BRANCH

                if recovery_strategy == RecoveryStrategy.BRANCH:
                    if sub_rev < max_revisions_per_subtask and total_revisions < max_total_revisions:
                        subtask_revisions[subtask_index] = sub_rev + 1
                        total_revisions += 1
                        remaining_subtasks = self._manager.revise_plan(
                            agent,
                            subtask,
                            subtask_result.failure_reason,
                            current_state,
                            completed_summary,
                        )
                        if remaining_subtasks:
                            subtasks = subtasks[:subtask_index] + remaining_subtasks
                            continue
                    recovery_strategy = RecoveryStrategy.ABORT

                if recovery_strategy == RecoveryStrategy.ROLLBACK:
                    if sub_rev < max_revisions_per_subtask and total_revisions < max_total_revisions:
                        subtask_revisions[subtask_index] = sub_rev + 1
                        total_revisions += 1
                        if "restored_state" in recovery_context:
                            current_state = recovery_context["restored_state"]
                        elif self._on_recovery_needed is not None:
                            _, ctx = self._on_recovery_needed(subtask_result)
                            if "restored_state" in ctx:
                                current_state = ctx["restored_state"]
                        continue
                    recovery_strategy = RecoveryStrategy.ABORT

                if recovery_strategy in (RecoveryStrategy.ESCALATE, RecoveryStrategy.ABORT):
                    result.error = (
                        f"Unrecoverable failure in subtask '{subtask.objective}': "
                        f"{subtask_result.failure_reason}"
                    )
                    logger.error("MEA Loop: %s", result.error)
                    break

        # ---- Finalize ----
        result.total_time_ms = (time.monotonic() - start_time) * 1000
        result.final_state = current_state
        result.success = (
            subtask_index >= len(subtasks) and not result.error
        )

        if result.success:
            result.completion_verified = True
            logger.info(
                "MEA Loop: Objective completed ✓ (%d subtasks, %d actions, %.0fms)",
                len(result.subtask_results),
                result.total_actions,
                result.total_time_ms,
            )
        else:
            logger.warning(
                "MEA Loop: Objective incomplete (%d/%d subtasks, error: %s)",
                subtask_index,
                len(subtasks),
                result.error or "unknown",
            )

        return result

    def _reconstruct_context(
        self,
        current_state: dict[str, Any],
        subtask: SubtaskContract,
        completed_summary: str,
    ) -> dict[str, Any]:
        """
        Reconstruct bounded O(1) context for the Executor.

        Instead of accumulating full execution history, we reconstruct
        a clean context containing only decision-relevant information:
        - Current canonical state (copy so mutations are controlled)
        - The subtask contract
        - Fixed-window compressed summary of completed work
        - Bounded top-k relevant memories (if memory reader connected)
        - NO raw execution traces from previous subtasks
        """
        relevant_memories: list[str] = []
        if self._memory_reader is not None:
            relevant_memories = self._memory_reader(subtask.objective)[:5]

        return {
            "canonical_state": dict(current_state),
            "subtask": subtask.to_dict(),
            "completed_work_summary": completed_summary,
            "relevant_memories": relevant_memories,
            "remaining_action_budget": subtask.max_actions,
            "remaining_token_budget": subtask.max_tokens,
        }

    def _compress_history(
        self,
        previous_summary: str,
        subtask: SubtaskContract,
        result: SubtaskResult,
    ) -> str:
        """
        Compress completed subtask into a strictly O(1) bounded summary window.

        Retains at most the 3 most recent milestone summaries and folds older
        milestones into a fixed-size count header so summary size stays O(1).
        """
        new_entry = (
            f"[COMPLETED] {subtask.objective[:100]} "
            f"({result.actions_taken} actions, "
            f"{'verified' if result.verified else 'unverified'})"
        )
        self._completed_milestones.append(new_entry)
        max_window = 3
        if len(self._completed_milestones) > max_window:
            overflow = len(self._completed_milestones) - max_window
            self._archived_milestone_count += overflow
            self._completed_milestones = self._completed_milestones[-max_window:]

        parts: list[str] = []
        if self._archived_milestone_count > 0:
            parts.append(f"[ARCHIVE: {self._archived_milestone_count} earlier subtasks verified]")
        parts.extend(self._completed_milestones)
        return "\n".join(parts)

    def _determine_recovery(
        self, subtask_result: SubtaskResult
    ) -> tuple[RecoveryStrategy, dict[str, Any]]:
        """Determine the appropriate recovery strategy for a failed subtask."""
        # If external recovery handler is set, delegate to it
        if self._on_recovery_needed is not None:
            return self._on_recovery_needed(subtask_result)

        # Default recovery logic
        if subtask_result.recovery_action != RecoveryStrategy.RETRY:
            return subtask_result.recovery_action, {}

        return RecoveryStrategy.RETRY, {}
