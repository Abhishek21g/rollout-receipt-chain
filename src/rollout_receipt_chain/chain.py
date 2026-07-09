"""Build and verify rollout receipt chains."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from rollout_receipt_chain.config import AuditManifest, PolicyRegistry, RolloutBundle
from rollout_receipt_chain.numerics import score_token


@dataclass
class ChainLink:
    link_index: int
    rollout_id: str
    worker_id: str
    policy_version_claimed: int
    trainer_policy_version: int
    policy_hash_claimed: str
    policy_hash_evidence: str
    trainer_policy_hash: str
    policy_binding_ok: bool
    version_lag: int
    max_log_ratio: float
    overflow_token_count: int
    masked_nan_token_count: int
    toploc_attestation: str | None
    toploc_status: str
    train_safe: bool
    severity: str
    reasons: list[str] = field(default_factory=list)
    token_verdicts: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "link_index": self.link_index,
            "rollout_id": self.rollout_id,
            "worker_id": self.worker_id,
            "policy_version_claimed": self.policy_version_claimed,
            "trainer_policy_version": self.trainer_policy_version,
            "policy_hash_claimed": self.policy_hash_claimed,
            "policy_hash_evidence": self.policy_hash_evidence,
            "trainer_policy_hash": self.trainer_policy_hash,
            "policy_binding_ok": self.policy_binding_ok,
            "version_lag": self.version_lag,
            "max_log_ratio": self.max_log_ratio,
            "overflow_token_count": self.overflow_token_count,
            "masked_nan_token_count": self.masked_nan_token_count,
            "toploc_attestation": self.toploc_attestation,
            "toploc_status": self.toploc_status,
            "train_safe": self.train_safe,
            "severity": self.severity,
            "reasons": self.reasons,
            "token_verdicts": self.token_verdicts,
        }


@dataclass
class ReceiptChain:
    schema_version: str = "1.0"
    generated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    run_name: str = ""
    trainer_policy_version: int = 0
    trainer_policy_hash: str = ""
    links: list[ChainLink] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(link.train_safe for link in self.links)

    @property
    def unsafe_count(self) -> int:
        return sum(1 for link in self.links if not link.train_safe)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "generated_at": self.generated_at,
            "run_name": self.run_name,
            "trainer_policy_version": self.trainer_policy_version,
            "trainer_policy_hash": self.trainer_policy_hash,
            "passed": self.passed,
            "unsafe_count": self.unsafe_count,
            "links": [link.to_dict() for link in self.links],
        }


def _toploc_status(bundle: RolloutBundle, binding_ok: bool) -> str:
    if bundle.toploc_attestation is None:
        return "missing"
    if not binding_ok:
        return "hash_mismatch"
    att = bundle.toploc_attestation
    if att.endswith("-bad") or att.endswith(":bad") or ":failed" in att:
        return "failed"
    return "consistent"


def audit_rollout(registry: PolicyRegistry, bundle: RolloutBundle, link_index: int) -> ChainLink:
    binding_ok = (
        bundle.policy_hash_claimed == bundle.policy_hash_evidence
        and bundle.policy_hash_evidence == registry.trainer_policy_hash
    )
    version_lag = registry.trainer_policy_version - bundle.policy_version_claimed

    token_verdicts = [
        score_token(
            t.token_id,
            t.trainer_logprob,
            t.rollout_logprob,
            in_loss_mask=t.in_loss_mask,
        ).to_dict()
        for t in bundle.tokens
    ]
    overflow_count = sum(1 for tv in token_verdicts if tv["overflows"])
    masked_nan_count = sum(1 for tv in token_verdicts if tv["masked_nan"])
    max_log_ratio = max((tv["log_ratio"] for tv in token_verdicts), default=0.0)

    critical: list[str] = []
    warnings: list[str] = []
    if not binding_ok:
        critical.append("policy_hash binding failed (claimed vs evidence vs trainer)")
    if version_lag > registry.max_off_policy_lag:
        critical.append(
            f"policy version lag {version_lag} exceeds max_off_policy_lag={registry.max_off_policy_lag}"
        )
    if overflow_count and registry.importance_ratio_max is None:
        critical.append(f"{overflow_count} token(s) overflow importance ratio without cap")
    if masked_nan_count:
        critical.append(f"{masked_nan_count} masked token(s) still produce NaN")
    toploc = _toploc_status(bundle, binding_ok)
    if toploc == "failed":
        critical.append("TOPLOC attestation failed")
    elif toploc == "hash_mismatch":
        critical.append("TOPLOC attestation inconsistent with policy binding")
    elif toploc == "missing":
        warnings.append("no TOPLOC attestation on permissionless worker")
    if version_lag > registry.async_policy_lag:
        warnings.append(f"rollout stale by {version_lag} trainer steps (async lag)")

    reasons = critical + warnings
    train_safe = len(critical) == 0
    if critical:
        severity = "error"
    elif warnings:
        severity = "warn"
    else:
        severity = "info"

    return ChainLink(
        link_index=link_index,
        rollout_id=bundle.rollout_id,
        worker_id=bundle.worker_id,
        policy_version_claimed=bundle.policy_version_claimed,
        trainer_policy_version=registry.trainer_policy_version,
        policy_hash_claimed=bundle.policy_hash_claimed,
        policy_hash_evidence=bundle.policy_hash_evidence,
        trainer_policy_hash=registry.trainer_policy_hash,
        policy_binding_ok=binding_ok,
        version_lag=version_lag,
        max_log_ratio=max_log_ratio,
        overflow_token_count=overflow_count,
        masked_nan_token_count=masked_nan_count,
        toploc_attestation=bundle.toploc_attestation,
        toploc_status=toploc,
        train_safe=train_safe,
        severity=severity,
        reasons=reasons,
        token_verdicts=token_verdicts,
    )


def build_chain(manifest: AuditManifest) -> ReceiptChain:
    links = [
        audit_rollout(manifest.registry, bundle, idx)
        for idx, bundle in enumerate(manifest.rollouts)
    ]
    return ReceiptChain(
        run_name=manifest.registry.run_name,
        trainer_policy_version=manifest.registry.trainer_policy_version,
        trainer_policy_hash=manifest.registry.trainer_policy_hash,
        links=links,
    )


def planned_checks() -> list[str]:
    return [
        "policy_hash_binding",
        "policy_version_lag",
        "importance_ratio_overflow",
        "masked_overflow_nan",
        "toploc_attestation",
        "train_safe_verdict",
    ]
