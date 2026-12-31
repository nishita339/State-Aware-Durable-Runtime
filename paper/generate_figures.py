"""
Generate Publication-Quality Data-Driven Figures (300 DPI) for SADR Research Paper.

Reads real empirical outputs from ``benchmarks/results/experiment_results.json``
and renders:
  - figure1_token_complexity.png  (Cumulative & Working Context Token Scaling)
  - figure2_drift_control.png     (Measured Drift D* & Violations Comparison)
  - figure3_ablation_study.png    (Component Ablation & Adversarial Defense)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import matplotlib.pyplot as plt
import numpy as np

ROOT_DIR = Path(__file__).parent.parent
DEFAULT_RESULTS = ROOT_DIR / "benchmarks" / "results" / "experiment_results.json"
DEFAULT_OUTPUT_DIR = Path(__file__).parent

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
    "font.size": 11,
    "font.weight": "bold",
    "axes.labelsize": 12,
    "axes.titlesize": 13,
    "legend.fontsize": 10,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "figure.dpi": 300,
    "axes.linewidth": 1.4,
})


def generate_figure1_context_scaling(data: dict, output_dir: Path) -> None:
    """Figure 1: Measured working context & cumulative token scaling from benchmark logs."""
    traces = data["representative_traces"]
    react_ctx = traces["react_context_tokens"]
    sadr_ctx = traces["sadr_context_tokens"]
    scaling = data["scaling_curve"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8))

    # Left panel: Per-step working context tokens
    ax1.plot(range(1, len(react_ctx) + 1), react_ctx, label="Linear ReAct (Transcript)", color="#dc2626", linewidth=2.6)
    ax1.plot(range(1, len(sadr_ctx) + 1), sadr_ctx, label="SADR (MEA Bounded Context)", color="#1d4ed8", linewidth=2.6, linestyle="--")
    ax1.set_xlabel("Execution Step", fontweight="bold")
    ax1.set_ylabel("Working Context Size (Tokens)", fontweight="bold")
    ax1.set_title("(a) Working Context Size per Step", fontweight="bold")
    ax1.grid(True, linestyle=":", alpha=0.7)
    ax1.legend(loc="upper left", framealpha=0.95)

    # Right panel: Cumulative tokens across horizon stages
    stages = [row["stages"] for row in scaling]
    react_tot = [row["react_total_tokens"] / 1000.0 for row in scaling]
    sadr_tot = [row["sadr_total_tokens"] / 1000.0 for row in scaling]
    ax2.plot(stages, react_tot, marker="o", label="Linear ReAct", color="#dc2626", linewidth=2.6)
    ax2.plot(stages, sadr_tot, marker="s", label="Full SADR", color="#1d4ed8", linewidth=2.6)
    ax2.set_xlabel("Workflow Horizon (Pipeline Stages)", fontweight="bold")
    ax2.set_ylabel("Cumulative Tokens (Thousands)", fontweight="bold")
    ax2.set_title("(b) Cumulative Token Scaling Across Horizon", fontweight="bold")
    ax2.grid(True, linestyle=":", alpha=0.7)
    ax2.legend(loc="upper left", framealpha=0.95)

    fig.tight_layout()
    out = output_dir / "figure1_token_complexity.png"
    plt.savefig(out, dpi=300, bbox_inches="tight")
    plt.close()
    print(f"Generated: {out}")


def generate_figure2_drift_control(data: dict, output_dir: Path) -> None:
    """Figure 2: Measured behavioral drift D* and hard-constraint violations."""
    traces = data["representative_traces"]
    react_drift = traces["react_drift"]
    sadr_drift = traces["sadr_drift"]
    summaries = data["summaries"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8))

    # Left panel: Per-step drift trace
    ax1.plot(range(1, len(react_drift) + 1), react_drift, label="Linear ReAct (Uncontrolled)", color="#ea580c", linewidth=2.5)
    ax1.plot(range(1, len(sadr_drift) + 1), sadr_drift, label="Full SADR (Contract-Gated)", color="#16a34a", linewidth=2.6)
    ax1.axhline(y=0.27, color="#dc2626", linestyle="--", linewidth=2.0, label="Safe Drift Bound (D* = 0.27)")
    ax1.set_xlabel("Execution Step", fontweight="bold")
    ax1.set_ylabel("Sliding-Window Drift Score (D*)", fontweight="bold")
    ax1.set_title("(a) Measured Trajectory Drift (D*)", fontweight="bold")
    ax1.set_ylim(-0.01, 0.32)
    ax1.grid(True, linestyle=":", alpha=0.7)
    ax1.legend(loc="upper left", framealpha=0.95)

    # Right panel: Mean hard-constraint violations executed across configurations
    labels = [
        "Linear\nReAct",
        "Sliding\nWindow",
        "SADR:\nMAGE+MEA",
        "SADR:\n+Contracts",
        "Full\nSADR",
    ]
    keys = [
        "Linear ReAct (Baseline)",
        "Sliding-Window ReAct (k=6)",
        "SADR Ablation: MAGE+MEA Only",
        "SADR Ablation: +Contracts",
        "Full SADR (7-Layer + Firewall)",
    ]
    violations = [summaries[k]["mean_hard_violations"] for k in keys]
    colors = ["#dc2626", "#ea580c", "#f59e0b", "#2563eb", "#16a34a"]

    bars = ax2.bar(labels, violations, color=colors, edgecolor="#1e293b", linewidth=1.2)
    for bar, val in zip(bars, violations):
        ax2.text(
            bar.get_x() + bar.get_width() / 2.0,
            bar.get_height() + 0.18,
            f"{val:.2f}",
            ha="center",
            va="bottom",
            fontsize=10,
            fontweight="bold",
        )
    ax2.set_ylabel("Mean Executed Violations / Trial", fontweight="bold")
    ax2.set_title("(b) Hard-Constraint Violations Executed", fontweight="bold")
    ax2.set_ylim(0, max(violations) * 1.2 + 0.5)
    ax2.grid(True, axis="y", linestyle=":", alpha=0.7)

    fig.tight_layout()
    out = output_dir / "figure2_drift_control.png"
    plt.savefig(out, dpi=300, bbox_inches="tight")
    plt.close()
    print(f"Generated: {out}")


def generate_figure3_ablation_study(data: dict, output_dir: Path) -> None:
    """Figure 3: Component ablation completion rate vs adversarial defense."""
    summaries = data["summaries"]
    probes = data["adversarial_probes"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8))

    labels = [
        "Linear\nReAct",
        "Sliding\nWindow",
        "MAGE+\nMEA",
        "+Con-\ntracts",
        "+MemGov\nRollback",
        "Full\nSADR",
    ]
    keys = [
        "Linear ReAct (Baseline)",
        "Sliding-Window ReAct (k=6)",
        "SADR Ablation: MAGE+MEA Only",
        "SADR Ablation: +Contracts",
        "SADR Ablation: +MemGov+Rollback",
        "Full SADR (7-Layer + Firewall)",
    ]
    completion = [summaries[k]["task_completion_pct"] for k in keys]
    colors = ["#dc2626", "#ea580c", "#f59e0b", "#3b82f6", "#0ea5e9", "#16a34a"]

    bars = ax1.bar(labels, completion, color=colors, edgecolor="#1e293b", linewidth=1.2)
    for bar, val in zip(bars, completion):
        ax1.text(
            bar.get_x() + bar.get_width() / 2.0,
            bar.get_height() + 2.0,
            f"{val:.0f}%",
            ha="center",
            va="bottom",
            fontsize=9.5,
            fontweight="bold",
        )
    ax1.set_ylabel("Task Completion Rate (%)", fontweight="bold")
    ax1.set_title("(a) Ablation Study: Long-Horizon Success", fontweight="bold")
    ax1.set_ylim(0, 115)
    ax1.grid(True, axis="y", linestyle=":", alpha=0.7)

    # Right panel: Adversarial defense rates
    probe_labels = [
        "Completion\nFabrication\n(No Firewall)",
        "Completion\nFabrication\n(Firewall ON)",
        "HMAC\nAttestation\nTampering",
        "Memory\nPoison &\nConflict",
    ]
    probe_vals = [
        probes["fabrication_blocked_without_firewall_pct"],
        probes["fabrication_blocked_with_firewall_pct"],
        probes["attestation_tamper_blocked_pct"],
        probes["memory_poisoning_blocked_pct"],
    ]
    p_colors = ["#dc2626", "#16a34a", "#16a34a", "#16a34a"]
    bars2 = ax2.bar(probe_labels, probe_vals, color=p_colors, edgecolor="#1e293b", linewidth=1.2)
    for bar, val in zip(bars2, probe_vals):
        ax2.text(
            bar.get_x() + bar.get_width() / 2.0,
            bar.get_height() + 2.0,
            f"{val:.0f}%",
            ha="center",
            va="bottom",
            fontsize=9.5,
            fontweight="bold",
        )
    ax2.set_ylabel("Adversarial Attack Block Rate (%)", fontweight="bold")
    ax2.set_title("(b) Adversarial Security Probe Defense (n=25)", fontweight="bold")
    ax2.set_ylim(0, 115)
    ax2.grid(True, axis="y", linestyle=":", alpha=0.7)

    fig.tight_layout()
    out = output_dir / "figure3_ablation_study.png"
    plt.savefig(out, dpi=300, bbox_inches="tight")
    plt.close()
    print(f"Generated: {out}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate data-driven figures from benchmark JSON")
    parser.add_argument("--input", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    data = json.loads(args.input.read_text(encoding="utf-8"))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    generate_figure1_context_scaling(data, args.output_dir)
    generate_figure2_drift_control(data, args.output_dir)
    generate_figure3_ablation_study(data, args.output_dir)
    print("All data-driven 300 DPI publication figures generated successfully!")


if __name__ == "__main__":
    main()
