"""Parse rollout bundles and policy registry manifests."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class TokenRecord:
    token_id: int
    trainer_logprob: float
    rollout_logprob: float
    in_loss_mask: bool = True
    advantage: float = 1.0


@dataclass
class RolloutBundle:
    rollout_id: str
    worker_id: str
    policy_version_claimed: int
    policy_hash_claimed: str
    policy_hash_evidence: str
    toploc_attestation: str | None = None
    tokens: list[TokenRecord] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RolloutBundle:
        tokens = [
            TokenRecord(
                token_id=int(t["token_id"]),
                trainer_logprob=float(t["trainer_logprob"]),
                rollout_logprob=float(t["rollout_logprob"]),
                in_loss_mask=bool(t.get("in_loss_mask", True)),
                advantage=float(t.get("advantage", 1.0)),
            )
            for t in data.get("tokens", [])
        ]
        return cls(
            rollout_id=str(data["rollout_id"]),
            worker_id=str(data.get("worker_id", "unknown")),
            policy_version_claimed=int(data["policy_version_claimed"]),
            policy_hash_claimed=str(data["policy_hash_claimed"]),
            policy_hash_evidence=str(data.get("policy_hash_evidence", data["policy_hash_claimed"])),
            toploc_attestation=data.get("toploc_attestation"),
            tokens=tokens,
        )


@dataclass
class PolicyRegistry:
    """Coordinator view of the canonical trainer policy."""

    run_name: str
    trainer_policy_version: int
    trainer_policy_hash: str
    importance_ratio_max: float | None = 20.0
    max_off_policy_lag: int = 8
    async_policy_lag: int = 1

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PolicyRegistry:
        policy = data.get("policy", {})
        training = data.get("training", {})
        loss = data.get("loss", {})
        run = data.get("run", {})
        ratio_max = loss.get("importance_ratio_max", 20.0)
        return cls(
            run_name=str(run.get("name", "unnamed")),
            trainer_policy_version=int(policy["trainer_policy_version"]),
            trainer_policy_hash=str(policy["trainer_policy_hash"]),
            importance_ratio_max=None if ratio_max is None else float(ratio_max),
            max_off_policy_lag=int(training.get("max_off_policy_lag", 8)),
            async_policy_lag=int(training.get("async_policy_lag", 1)),
        )


@dataclass
class AuditManifest:
    registry: PolicyRegistry
    rollouts: list[RolloutBundle]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AuditManifest:
        return cls(
            registry=PolicyRegistry.from_dict(data),
            rollouts=[RolloutBundle.from_dict(r) for r in data.get("rollouts", [])],
        )


def load_yaml(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"expected YAML mapping: {path}")
    return data


def load_audit_manifest(path: Path) -> AuditManifest:
    return AuditManifest.from_dict(load_yaml(path))
