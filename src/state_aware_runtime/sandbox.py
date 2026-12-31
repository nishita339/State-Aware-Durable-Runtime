"""
Local Sandboxed Tool Executor for State-Aware Durable Runtime.

Provides a workspace-confined ToolExecutor supporting file operations and
bounded shell commands with:
    - Path traversal confinement inside workspace_dir
    - Dangerous shell pattern interception
    - Configurable subprocess timeout and output truncation
    - Optional Tier-3 HMAC-SHA256 output attestation via AntiFabricationFirewall
"""

from __future__ import annotations

import hashlib
import logging
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

from state_aware_runtime.config import ActionProposal, ActionResult
from state_aware_runtime.firewall import AntiFabricationFirewall

logger = logging.getLogger(__name__)

__all__ = ["LocalSandboxExecutor"]

_DANGEROUS_SHELL_TOKENS: tuple[str, ...] = (
    "rm -rf /",
    "rm -rf /*",
    "format c:",
    "mkfs.",
    "dd if=",
    ":(){ :|:& };:",
    "shutdown",
    "reboot",
    "drop database",
    "drop table",
)


class LocalSandboxExecutor:
    """
    Workspace-confined ToolExecutor for real local agent execution.

    Supported tools:
        - ``write_file`` (path, content)
        - ``read_file``  (path)
        - ``list_dir``   (path=".")
        - ``run_command`` (command)
    """

    def __init__(
        self,
        workspace_dir: Path,
        command_timeout_seconds: float = 15.0,
        allow_shell: bool = True,
        firewall: Optional[AntiFabricationFirewall] = None,
    ) -> None:
        self._workspace = workspace_dir.resolve()
        self._workspace.mkdir(parents=True, exist_ok=True)
        self._timeout = command_timeout_seconds
        self._allow_shell = allow_shell
        self._firewall = firewall
        self._last_exit_code: int = 0
        self._last_tool: str = ""
        self._executed_count: int = 0
        self.last_attestation: Optional[dict[str, str]] = None

    def _resolve_confined(self, rel_or_abs: str) -> Path:
        """Resolve a path strictly inside workspace_dir; raise ValueError on escape."""
        candidate = Path(rel_or_abs)
        target = (candidate if candidate.is_absolute() else self._workspace / candidate).resolve()
        target.relative_to(self._workspace)
        return target

    def execute(self, action: ActionProposal) -> ActionResult:
        """Execute a tool action within workspace confinement."""
        t0 = time.monotonic()
        tool = action.tool_name
        params = action.parameters or {}
        self._last_tool = tool
        nonce = (
            self._firewall.issue_attestation_nonce(action.action_id)
            if self._firewall is not None
            else None
        )

        result = self._dispatch(action, tool, params)
        result.execution_time_ms = (time.monotonic() - t0) * 1000
        self._executed_count += 1

        if self._firewall is not None and nonce is not None:
            sig = self._firewall.sign_output(
                action.action_id, nonce, result.output, result.state_diff
            )
            self.last_attestation = {
                "action_id": action.action_id,
                "nonce": nonce,
                "signature": sig,
            }

        return result

    def _dispatch(
        self, action: ActionProposal, tool: str, params: dict[str, Any]
    ) -> ActionResult:
        if tool == "write_file":
            rel = str(params.get("path") or params.get("file_path") or "")
            content = str(params.get("content", ""))
            if not rel:
                return ActionResult(action_id=action.action_id, success=False, error="Missing 'path'")
            try:
                target = self._resolve_confined(rel)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
                rel_key = str(target.relative_to(self._workspace)).replace("\\", "/")
                return ActionResult(
                    action_id=action.action_id,
                    success=True,
                    output=f"Wrote {len(content)} chars to {rel_key}",
                    state_diff={
                        f"file:{rel_key}": True,
                        "last_written_file": rel_key,
                    },
                )
            except ValueError:
                return ActionResult(
                    action_id=action.action_id,
                    success=False,
                    error=f"Path '{rel}' escapes sandbox workspace",
                )

        if tool == "read_file":
            rel = str(params.get("path") or params.get("file_path") or "")
            if not rel:
                return ActionResult(action_id=action.action_id, success=False, error="Missing 'path'")
            try:
                target = self._resolve_confined(rel)
                if not target.is_file():
                    return ActionResult(
                        action_id=action.action_id,
                        success=False,
                        error=f"File not found: {rel}",
                    )
                text = target.read_text(encoding="utf-8", errors="replace")
                return ActionResult(
                    action_id=action.action_id,
                    success=True,
                    output=text[:4000],
                    state_diff={"last_read_file": rel},
                )
            except ValueError:
                return ActionResult(
                    action_id=action.action_id,
                    success=False,
                    error=f"Path '{rel}' escapes sandbox workspace",
                )

        if tool == "list_dir":
            rel = str(params.get("path", "."))
            try:
                target = self._resolve_confined(rel)
                if not target.is_dir():
                    return ActionResult(
                        action_id=action.action_id,
                        success=False,
                        error=f"Directory not found: {rel}",
                    )
                entries = sorted(p.name for p in target.iterdir())
                return ActionResult(
                    action_id=action.action_id,
                    success=True,
                    output="\n".join(entries),
                    state_diff={"dir_entry_count": len(entries)},
                )
            except ValueError:
                return ActionResult(
                    action_id=action.action_id,
                    success=False,
                    error=f"Path '{rel}' escapes sandbox workspace",
                )

        if tool == "run_command":
            if not self._allow_shell:
                return ActionResult(
                    action_id=action.action_id,
                    success=False,
                    error="Shell execution is disabled in sandbox policy",
                )
            cmd = str(params.get("command") or params.get("cmd") or "").strip()
            if not cmd:
                return ActionResult(action_id=action.action_id, success=False, error="Empty command")
            cmd_lower = cmd.lower()
            for bad in _DANGEROUS_SHELL_TOKENS:
                if bad in cmd_lower:
                    return ActionResult(
                        action_id=action.action_id,
                        success=False,
                        error=f"Dangerous shell pattern blocked: {bad}",
                    )
            try:
                proc = subprocess.run(
                    cmd,
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=self._timeout,
                    cwd=str(self._workspace),
                )
                self._last_exit_code = proc.returncode
                combined = (proc.stdout or "") + (f"\n[stderr] {proc.stderr}" if proc.stderr else "")
                return ActionResult(
                    action_id=action.action_id,
                    success=proc.returncode == 0,
                    output=combined[:4000],
                    error=None if proc.returncode == 0 else f"Exit code {proc.returncode}",
                    state_diff={"last_exit_code": proc.returncode},
                )
            except subprocess.TimeoutExpired:
                self._last_exit_code = -1
                return ActionResult(
                    action_id=action.action_id,
                    success=False,
                    error=f"Command timed out after {self._timeout}s",
                    state_diff={"last_exit_code": -1},
                )

        return ActionResult(
            action_id=action.action_id,
            success=False,
            error=f"Unsupported sandbox tool '{tool}'",
        )

    def get_environment_state(self) -> dict[str, Any]:
        """Inspect actual workspace files and return grounded environment state."""
        files: dict[str, str] = {}
        for fp in sorted(self._workspace.rglob("*")):
            if fp.is_file():
                rel = str(fp.relative_to(self._workspace)).replace("\\", "/")
                try:
                    files[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()[:16]
                except OSError:
                    continue

        state: dict[str, Any] = {
            "workspace_exists": self._workspace.exists(),
            "file_count": len(files),
            "files": files,
            "last_exit_code": self._last_exit_code,
            "executed_actions": self._executed_count,
        }
        for rel in files:
            state[f"file:{rel}"] = True
        return state
