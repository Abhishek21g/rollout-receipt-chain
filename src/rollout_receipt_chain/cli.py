"""CLI entrypoint."""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

from rollout_receipt_chain import __version__
from rollout_receipt_chain.chain import build_chain, planned_checks
from rollout_receipt_chain.challenge import issue_challenge
from rollout_receipt_chain.config import load_audit_manifest, load_yaml
from rollout_receipt_chain.receipt import write_receipt
from rollout_receipt_chain.report import write_report


def _plan_payload(manifest_path: Path) -> dict:
    manifest = load_audit_manifest(manifest_path)
    return {
        "manifest": str(manifest_path),
        "run_name": manifest.registry.run_name,
        "trainer_policy_version": manifest.registry.trainer_policy_version,
        "trainer_policy_hash": manifest.registry.trainer_policy_hash,
        "rollout_count": len(manifest.rollouts),
        "checks": planned_checks(),
    }


def cmd_plan(args: argparse.Namespace) -> int:
    payload = _plan_payload(Path(args.manifest))
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"Audit plan: {payload['run_name']}")
        print(f"  Trainer policy v{payload['trainer_policy_version']} {payload['trainer_policy_hash']}")
        print(f"  Rollouts to verify: {payload['rollout_count']}")
        print("  Checks:")
        for check in payload["checks"]:
            print(f"    - {check}")
    return 0


def cmd_challenge(args: argparse.Namespace) -> int:
    manifest = load_audit_manifest(Path(args.manifest))
    challenge = issue_challenge(manifest.registry, nonce=args.nonce)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(challenge.to_dict(), indent=2), encoding="utf-8")
    if args.json:
        print(json.dumps(challenge.to_dict(), indent=2))
    else:
        print(f"Challenge {challenge.challenge_id} -> {out}")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    manifest_path = Path(args.manifest)
    manifest = load_audit_manifest(manifest_path)
    chain = build_chain(manifest)
    run_id = args.run_id or uuid.uuid4().hex[:12]
    out_dir = Path(args.out)
    receipt_dir = write_receipt(chain, out_dir, run_id)
    write_report(chain, run_id, receipt_dir)

    payload = {
        "run_id": run_id,
        "passed": chain.passed,
        "unsafe_count": chain.unsafe_count,
        "receipt_dir": str(receipt_dir),
        "chain": chain.to_dict(),
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        status = "PASS" if chain.passed else "FAIL"
        print(f"Verify {status}: {chain.unsafe_count} unsafe / {len(chain.links)} rollouts")
        print(f"Receipt: {receipt_dir}")
    return 0 if chain.passed else 1


def cmd_report(args: argparse.Namespace) -> int:
    receipt_dir = Path(args.receipt)
    summary_path = receipt_dir / "summary.json"
    report_path = receipt_dir / "report.md"
    if not summary_path.exists():
        print(f"Missing summary: {summary_path}", file=sys.stderr)
        return 2
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    if args.json:
        print(json.dumps(summary, indent=2))
    elif report_path.exists():
        print(report_path.read_text(encoding="utf-8"))
    else:
        print(json.dumps(summary, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rollout-chain",
        description="Untrusted Rollout Receipt Chain — audit permissionless RL rollouts.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_plan = sub.add_parser("plan", help="Show audit plan for a manifest")
    p_plan.add_argument("manifest", help="YAML audit manifest")
    p_plan.add_argument("--json", action="store_true")
    p_plan.set_defaults(func=cmd_plan)

    p_challenge = sub.add_parser("challenge", help="Issue coordinator challenge for workers")
    p_challenge.add_argument("manifest", help="YAML audit manifest")
    p_challenge.add_argument("--out", default="out/challenge.json")
    p_challenge.add_argument("--nonce", default="intellect-2-demo")
    p_challenge.add_argument("--json", action="store_true")
    p_challenge.set_defaults(func=cmd_challenge)

    p_verify = sub.add_parser("verify", help="Verify rollout bundle and build receipt chain")
    p_verify.add_argument("manifest", help="YAML audit manifest with rollouts")
    p_verify.add_argument("--out", default="out")
    p_verify.add_argument("--run-id")
    p_verify.add_argument("--json", action="store_true")
    p_verify.set_defaults(func=cmd_verify)

    p_report = sub.add_parser("report", help="Render report from receipt directory")
    p_report.add_argument("receipt", help="Receipt directory")
    p_report.add_argument("--json", action="store_true")
    p_report.set_defaults(func=cmd_report)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
