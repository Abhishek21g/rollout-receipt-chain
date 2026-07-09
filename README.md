# Rollout Receipt Chain

**Audit chain for untrusted async RL rollouts** — prove what each permissionless worker actually ran before the trainer consumes rollouts.

Prime opened rollouts to the world with [INTELLECT-2](https://www.primeintellect.ai/blog/intellect-2) and [TOPLOC](https://www.primeintellect.ai/blog/toploc). Someone needs to prove what each worker actually ran. This is the operator flight recorder.

## Quick start

```bash
pip install -e ".[dev]"
rollout-chain plan examples/honest-worker.yaml
rollout-chain challenge examples/honest-worker.yaml --out out/challenge.json
rollout-chain verify examples/honest-worker.yaml --out out/
rollout-chain report out/receipts/<run-id>/
```

All commands support `--json`.

## What it checks

| Check | Why |
|-------|-----|
| `policy_hash_binding` | Worker claimed vs evidence vs trainer canonical hash |
| `policy_version_lag` | Stale rollouts from old policy checkpoints |
| `importance_ratio_overflow` | fp32 ratio blow-up (RL preflight gate) |
| `masked_overflow_nan` | Masked tokens still poisoning gradients |
| `toploc_attestation` | Permissionless worker verification manifest |
| `train_safe_verdict` | Per-rollout + chain-level PASS/FAIL |

## Examples

| Manifest | Expected |
|----------|----------|
| `examples/honest-worker.yaml` | PASS |
| `examples/stale-policy-worker.yaml` | FAIL — 20-step policy lag |
| `examples/malicious-policy-claim.yaml` | FAIL — hash binding lie |
| `examples/overflow-risk.yaml` | FAIL — importance ratio overflow |

## Receipt layout

```
out/receipts/<run-id>/
  summary.json   # chain verdict
  chain.json     # full audit chain
  report.md      # human-readable report
```

## Demo

Live demo: https://enaguthi.com/rollout-receipt-chain/site/

## Tests

```bash
pytest -q
```

## Context

Built as an independent artifact for Prime Intellect's permissionless RL stack. RL run preflight numerics live here as one doctor rule inside the receipt chain — not the whole product.

**Contact:** enaguthiabhishek@gmail.com · https://enaguthi.com
