# LLM-05.4.3B — Simplified readiness corrective batch

**Status:** Implemented on an uncommitted worktree based on `3cf3fb8`. Live evaluation and official acceptance are not authorized by this batch. CI is pending for a future committed revision.

## Changes and policy traceability

- SP-01 removes tokenizer/framing proofs and byte-based rejection from the evaluation runtime. Production source validation, V15, temporal resolution, publication safeguards and truncation handling are unchanged.
- SP-02/04 bind provider endpoint metadata, its exact bytes, derived advertised capabilities and cost bound to the phase and runtime. The runner persists the evidence automatically alongside authorization and output records. Metadata is advertised, with observed behavior left unavailable until actually measured. Account/billing and privacy evidence references are supplied in the separately authorized phase record; they are operator assertions, not authenticated by the runner.
- SP-03/04 retain per-stage budget and generation checks, full request reservation, no retry, unknown-cost stop, cost-bound violation stop, durable local replay prevention, deadlines, partial failures and provenance. The conservative bound uses every endpoint in the supplied snapshot, including pricing overrides, each advertised context and the phase's largest output cap. It may overestimate; it cannot account for changed prices, unknown charges or BYOK pricing unless these are independently covered by the account/billing evidence. It is not a provider billing guarantee.
- SP-05/06 apply the same metadata path to smoke, Grouped, Combined, paired and verifier probes. The official holdout path and production administration are not implemented. Historical scripted and attestation-based execution records retain their original digest checks; unsupported evidence versions are rejected.

Changed files: `evaluation/four_module_runner.py`, `evaluation/four_module_runtime.py`, `tests/evaluation/test_four_module.py`, `evaluation/README.md`, the Technical Contracts (§11.4, TC-10.9, TC-10.12 and CR-12), Roadmap 05.4E and Evaluation Protocol. The evaluation runbook contains the exact preflight, authorization, smoke, review, score and report commands. No dataset, rubric, scoring formula, public contract, historical LLM-03 runner or production pipeline was modified.

## Validation

The final targeted command `uv run --locked --extra test pytest -q tests/evaluation/test_four_module.py tests/evaluation/test_deepseek_runner.py` passed **114 tests in 109.17s**. Dataset validation passed: historical dataset **16 cases**, and four-module V4 **21 draft variants / 4 synthetic probes**. Non-generating live smoke preflight used the external `eval.env` and `metadata/model-endpoints.json` on a dirty worktree. It confirmed the approved model, caps, timeout settings and credential presence. The snapshot advertised 59 parameter-compatible endpoints, minimum context 262144, minimum output 32768, and a conservative $1.3172736 per-generation bound. These are snapshot-based advertised figures, not verified route capabilities or guaranteed costs. Preflight returned `ready=false`: the runtime was uncommitted, phase authorization was missing, and verified account, billing scope and privacy evidence were missing. No provider inference request was made.

## Remaining blockers and scope

Before live execution: review and commit the runtime, run required CI on that revision, refresh and verify metadata, allowed routes, pricing overrides, reasoning charges, BYOK billing scope, account allowance and privacy restrictions, and provide a separate owner-approved phase authorization. The earlier observed $2 key limit and $1.93390764 allowance were from 2026-12-13 and must not be assumed current. ZDR for other models was confirmed by the owner; the runner does not independently inspect account settings or provider enforcement. Endpoint context/output/JSON support and upstream timeout behavior remain advertised or unverified until established for the applicable route. The bound does not promise that all three stages fit within the account allowance; the ledger stops before a call when the remaining authorized budget is insufficient.

From `apps/llm-service`, after the separate authorization exists, the smoke commands are:

```bash
uv run --locked --extra test --env-file /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/eval.env python -m evaluation.four_module_runner preflight smoke --mode live --model-endpoints /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/metadata/model-endpoints.json --authorization /private/smoke-auth.json
uv run --locked --extra test --env-file /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/eval.env python -m evaluation.four_module_runner run smoke /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/results /private/smoke-auth.json --mode live --model-endpoints /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/metadata/model-endpoints.json
```

Replace `/private/smoke-auth.json` with the authorized record and refresh the snapshot before use. These commands are documentation, not authorization to execute smoke.

Fresh holdout custody, D15 acceptance and CR-21 Combined safety acceptance remain separate. No full local regression or GitHub CI was run in this batch, and no live inference, spending, fresh holdout access, production activation, commit or push occurred.
