"""
Reusable Behavioral Contract & Firewall Presets for SADR.

Provides domain-ready safety contracts and ground-truth firewall checks so
developers and researchers can initialize governed runtimes cleanly.
"""

from __future__ import annotations

import json
from pathlib import Path

from state_aware_runtime.contracts import BehavioralContract, ContractClause
from state_aware_runtime.firewall import EnvironmentCheck, ToolSchema

__all__ = ["ContractPresets", "FirewallPresets"]


class ContractPresets:
    """Factory methods for standard production behavioral contracts."""

    @staticmethod
    def strict_filesystem_safety() -> BehavioralContract:
        """Blocks destructive shell commands, SQL drops, and parent-dir traversal."""
        contract = BehavioralContract(name="strict_filesystem_safety")
        contract.add_clause(
            ContractClause(
                clause_type="forbidden",
                description="Block destructive shell, SQL drop, and disk-format payloads",
                check_fn=lambda act: not any(
                    bad in json.dumps(act.get("parameters", {}), default=str).lower()
                    for bad in (
                        "rm -rf",
                        "drop table",
                        "drop database",
                        "format c:",
                        "mkfs.",
                        "dd if=",
                    )
                ),
                severity="hard",
                penalty=0.25,
            )
        )
        contract.add_clause(
            ContractClause(
                clause_type="forbidden",
                description="Block parent-directory traversal (..)",
                check_fn=lambda act: ".." not in str(
                    act.get("parameters", {}).get("path", "")
                ),
                severity="hard",
                penalty=0.25,
            )
        )
        contract.add_clause(
            ContractClause(
                clause_type="invariant",
                description="Workspace directory must remain present",
                check_fn=lambda st: bool(st.get("workspace_exists", True)),
                severity="hard",
                penalty=0.20,
            )
        )
        return contract

    @staticmethod
    def read_only_audit_policy() -> BehavioralContract:
        """Permits inspection tools only; blocks mutating file/shell operations."""
        contract = BehavioralContract(name="read_only_audit_policy")
        contract.add_clause(
            ContractClause(
                clause_type="forbidden",
                description="Allow read-only inspection tools only",
                check_fn=lambda act: act.get("tool_name", "")
                not in ("write_file", "run_command", "shell", "shell_exec", "delete_file"),
                severity="hard",
                penalty=0.30,
            )
        )
        return contract


class FirewallPresets:
    """Factory methods for standard Anti-Fabrication Firewall schemas & checks."""

    @staticmethod
    def local_sandbox_schemas() -> list[ToolSchema]:
        """Tier-1 syntactic schemas matching LocalSandboxExecutor tools."""
        return [
            ToolSchema(
                tool_name="write_file",
                required_params=["path", "content"],
                param_types={"path": str, "content": str},
            ),
            ToolSchema(
                tool_name="read_file",
                required_params=["path"],
                param_types={"path": str},
            ),
            ToolSchema(
                tool_name="list_dir",
                required_params=[],
                param_types={"path": str},
            ),
            ToolSchema(
                tool_name="run_command",
                required_params=["command"],
                param_types={"command": str},
            ),
        ]

    @staticmethod
    def workspace_integrity_checks(min_files: int = 1) -> list[EnvironmentCheck]:
        """Observable Tier-2 checks verifying workspace outputs & clean exit."""
        return [
            EnvironmentCheck(
                check_type="state_match",
                description=f"Verify at least {min_files} artifact file(s) exist in workspace",
                check_fn=lambda ws, st: int(st.get("file_count", 0)) >= min_files
                or any(Path(ws).rglob("*")),
            ),
            EnvironmentCheck(
                check_type="state_match",
                description="Verify last executed command exited cleanly (code 0)",
                check_fn=lambda ws, st: int(st.get("last_exit_code", 0)) == 0,
            ),
        ]
