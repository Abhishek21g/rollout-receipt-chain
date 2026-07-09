"""Generate coordinator challenges for untrusted workers."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from rollout_receipt_chain.config import PolicyRegistry


@dataclass
class Challenge:
    challenge_id: str
    issued_at: str
    trainer_policy_version: int
    trainer_policy_hash: str
    nonce: str
    expected_binding: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "challenge_id": self.challenge_id,
            "issued_at": self.issued_at,
            "trainer_policy_version": self.trainer_policy_version,
            "trainer_policy_hash": self.trainer_policy_hash,
            "nonce": self.nonce,
            "expected_binding": self.expected_binding,
            "instructions": (
                "Worker must roll out with this policy binding and return "
                "policy_hash_claimed, policy_hash_evidence, and optional TOPLOC attestation."
            ),
        }


def _binding_digest(registry: PolicyRegistry, nonce: str) -> str:
    payload = json.dumps(
        {
            "trainer_policy_version": registry.trainer_policy_version,
            "trainer_policy_hash": registry.trainer_policy_hash,
            "nonce": nonce,
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def issue_challenge(registry: PolicyRegistry, *, nonce: str = "intellect-2-demo") -> Challenge:
    issued = datetime.now(timezone.utc).isoformat()
    challenge_id = hashlib.sha256(f"{registry.run_name}:{issued}".encode()).hexdigest()[:12]
    return Challenge(
        challenge_id=challenge_id,
        issued_at=issued,
        trainer_policy_version=registry.trainer_policy_version,
        trainer_policy_hash=registry.trainer_policy_hash,
        nonce=nonce,
        expected_binding=_binding_digest(registry, nonce),
    )
