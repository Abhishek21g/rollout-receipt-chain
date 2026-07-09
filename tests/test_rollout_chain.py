"""Tests for rollout-receipt-chain."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from rollout_receipt_chain.chain import audit_rollout, build_chain, planned_checks
from rollout_receipt_chain.challenge import issue_challenge
from rollout_receipt_chain.cli import main
from rollout_receipt_chain.config import (
    AuditManifest,
    PolicyRegistry,
    RolloutBundle,
    TokenRecord,
    load_audit_manifest,
)
from rollout_receipt_chain.numerics import (
    FLOAT32_LOG_RATIO_OVERFLOW,
    importance_ratio,
    log_importance_ratio,
    masked_pg_nan,
    ratio_overflows,
    score_token,
)
from rollout_receipt_chain.receipt import write_receipt
from rollout_receipt_chain.report import render_report

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def _registry(**kwargs) -> PolicyRegistry:
    defaults = dict(
        run_name="test",
        trainer_policy_version=100,
        trainer_policy_hash="sha256:test",
        importance_ratio_max=20.0,
        max_off_policy_lag=8,
        async_policy_lag=2,
    )
    defaults.update(kwargs)
    return PolicyRegistry(**defaults)


def _bundle(**kwargs) -> RolloutBundle:
    defaults = dict(
        rollout_id="r-1",
        worker_id="w-1",
        policy_version_claimed=99,
        policy_hash_claimed="sha256:test",
        policy_hash_evidence="sha256:test",
        toploc_attestation="toploc:ok",
        tokens=[TokenRecord(1, -1.0, -1.1, True)],
    )
    defaults.update(kwargs)
    return RolloutBundle(**defaults)


class TestNumerics:
    def test_log_ratio(self):
        assert log_importance_ratio(-1.0, -2.0) == pytest.approx(1.0)

    def test_ratio_overflow_threshold(self):
        assert ratio_overflows(0.0, -FLOAT32_LOG_RATIO_OVERFLOW - 1)

    def test_masked_nan_on_overflow(self):
        assert masked_pg_nan(0.0, -95.0, in_loss_mask=False)

    def test_importance_ratio_finite(self):
        r = importance_ratio(-1.0, -1.5)
        assert r > 1.0

    def test_score_token_dict(self):
        verdict = score_token(7, -1.0, -1.2, in_loss_mask=True)
        d = verdict.to_dict()
        assert d["token_id"] == 7
        assert "ratio" in d


class TestChain:
    def test_honest_rollout_train_safe(self):
        link = audit_rollout(_registry(), _bundle(), 0)
        assert link.train_safe
        assert link.policy_binding_ok

    def test_stale_policy_fails(self):
        link = audit_rollout(_registry(), _bundle(policy_version_claimed=80), 0)
        assert not link.train_safe
        assert link.version_lag == 20

    def test_malicious_hash_fails(self):
        link = audit_rollout(
            _registry(importance_ratio_max=None),
            _bundle(policy_hash_evidence="sha256:wrong"),
            0,
        )
        assert not link.train_safe
        assert not link.policy_binding_ok

    def test_overflow_without_cap_fails(self):
        tokens = [TokenRecord(1, 0.0, -95.0, False)]
        link = audit_rollout(
            _registry(importance_ratio_max=None),
            _bundle(tokens=tokens),
            0,
        )
        assert not link.train_safe
        assert link.overflow_token_count >= 1

    def test_missing_toploc_warns_but_passes(self):
        link = audit_rollout(_registry(), _bundle(toploc_attestation=None), 0)
        assert link.train_safe
        assert link.severity == "warn"

    def test_toploc_bad_fails(self):
        link = audit_rollout(_registry(), _bundle(toploc_attestation="toploc:bad"), 0)
        assert not link.train_safe

    def test_planned_checks_count(self):
        assert len(planned_checks()) >= 6


class TestExamples:
    @pytest.mark.parametrize(
        "name,expected_pass",
        [
            ("honest-worker.yaml", True),
            ("stale-policy-worker.yaml", False),
            ("malicious-policy-claim.yaml", False),
            ("overflow-risk.yaml", False),
        ],
    )
    def test_example_manifests(self, name: str, expected_pass: bool):
        chain = build_chain(load_audit_manifest(EXAMPLES / name))
        assert chain.passed is expected_pass


class TestChallenge:
    def test_issue_challenge(self):
        reg = _registry()
        ch = issue_challenge(reg, nonce="test-nonce")
        assert ch.trainer_policy_hash == reg.trainer_policy_hash
        assert len(ch.expected_binding) == 16


class TestCLI:
    def test_plan_json(self, capsys):
        code = main(["plan", str(EXAMPLES / "honest-worker.yaml"), "--json"])
        assert code == 0
        out = json.loads(capsys.readouterr().out)
        assert out["rollout_count"] == 1

    def test_verify_honest(self, tmp_path, capsys):
        code = main(
            [
                "verify",
                str(EXAMPLES / "honest-worker.yaml"),
                "--out",
                str(tmp_path),
                "--run-id",
                "test-run",
                "--json",
            ]
        )
        assert code == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["passed"]

    def test_verify_stale_fails(self, tmp_path):
        code = main(
            [
                "verify",
                str(EXAMPLES / "stale-policy-worker.yaml"),
                "--out",
                str(tmp_path),
            ]
        )
        assert code == 1

    def test_challenge_writes_file(self, tmp_path):
        out = tmp_path / "ch.json"
        code = main(
            [
                "challenge",
                str(EXAMPLES / "honest-worker.yaml"),
                "--out",
                str(out),
            ]
        )
        assert code == 0
        assert out.exists()

    def test_report_from_receipt(self, tmp_path):
        manifest = load_audit_manifest(EXAMPLES / "honest-worker.yaml")
        chain = build_chain(manifest)
        receipt_dir = write_receipt(chain, tmp_path, "r1")
        code = main(["report", str(receipt_dir)])
        assert code == 0


class TestReceiptAndReport:
    def test_write_receipt_files(self, tmp_path):
        chain = build_chain(load_audit_manifest(EXAMPLES / "honest-worker.yaml"))
        receipt_dir = write_receipt(chain, tmp_path, "demo")
        assert (receipt_dir / "summary.json").exists()
        assert (receipt_dir / "chain.json").exists()

    def test_render_report_contains_verdict(self):
        chain = build_chain(load_audit_manifest(EXAMPLES / "overflow-risk.yaml"))
        text = render_report(chain, "x")
        assert "FAIL" in text
        assert "overflow" in text.lower() or "Overflow" in text


class TestConfig:
    def test_manifest_rollout_count(self):
        m = load_audit_manifest(EXAMPLES / "honest-worker.yaml")
        assert isinstance(m, AuditManifest)
        assert m.registry.trainer_policy_version == 1200
