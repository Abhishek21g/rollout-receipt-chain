"""Persist receipt chains to disk."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rollout_receipt_chain.chain import ReceiptChain


def write_receipt(chain: ReceiptChain, out_dir: Path, run_id: str) -> Path:
    receipt_dir = out_dir / "receipts" / run_id
    receipt_dir.mkdir(parents=True, exist_ok=True)

    summary_path = receipt_dir / "summary.json"
    chain_path = receipt_dir / "chain.json"

    summary = {
        "run_id": run_id,
        "passed": chain.passed,
        "unsafe_count": chain.unsafe_count,
        "run_name": chain.run_name,
        "trainer_policy_version": chain.trainer_policy_version,
        "trainer_policy_hash": chain.trainer_policy_hash,
        "generated_at": chain.generated_at,
        "links": len(chain.links),
    }
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    chain_path.write_text(json.dumps(chain.to_dict(), indent=2), encoding="utf-8")
    return receipt_dir


def load_summary(receipt_dir: Path) -> dict[str, Any]:
    return json.loads((receipt_dir / "summary.json").read_text(encoding="utf-8"))
