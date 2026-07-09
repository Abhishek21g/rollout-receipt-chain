"""Markdown reports for receipt chains."""

from __future__ import annotations

from pathlib import Path

from rollout_receipt_chain.chain import ReceiptChain


def render_report(chain: ReceiptChain, run_id: str) -> str:
    status = "PASS" if chain.passed else "FAIL"
    lines = [
        f"# Rollout Receipt Chain — {chain.run_name}",
        "",
        f"- **Run ID:** `{run_id}`",
        f"- **Verdict:** **{status}**",
        f"- **Trainer policy:** v{chain.trainer_policy_version} `{chain.trainer_policy_hash}`",
        f"- **Unsafe rollouts:** {chain.unsafe_count} / {len(chain.links)}",
        "",
        "## Chain links",
        "",
    ]
    for link in chain.links:
        icon = "✓" if link.train_safe else "✗"
        lines.extend(
            [
                f"### {icon} {link.rollout_id} (worker `{link.worker_id}`)",
                "",
                f"- Policy claimed v{link.policy_version_claimed}, lag={link.version_lag}",
                f"- Binding: {'ok' if link.policy_binding_ok else 'FAILED'}",
                f"- TOPLOC: {link.toploc_status}",
                f"- Overflow tokens: {link.overflow_token_count}",
                f"- Masked NaN tokens: {link.masked_nan_token_count}",
            ]
        )
        if link.reasons:
            lines.append("- Reasons:")
            for reason in link.reasons:
                lines.append(f"  - {reason}")
        lines.append("")
    lines.extend(
        [
            "## Context",
            "",
            "Prime opened rollouts to the world with INTELLECT-2 and TOPLOC. "
            "This chain proves what each permissionless worker actually ran "
            "before the trainer consumes rollouts.",
            "",
        ]
    )
    return "\n".join(lines)


def write_report(chain: ReceiptChain, run_id: str, receipt_dir: Path) -> Path:
    path = receipt_dir / "report.md"
    path.write_text(render_report(chain, run_id), encoding="utf-8")
    return path
