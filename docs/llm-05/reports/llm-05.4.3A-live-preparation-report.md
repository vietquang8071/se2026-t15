# LLM-05.4.3A — Live Evaluation Preparation Report

- **Date:** 2026-12-13
- **Branch:** `feature/llm-05-evaluation-framework`
- **Base revision inspected:** `034d017a3854daee4cb22c6188ba39d5efda3758`
- **Status:** Live path implemented and exercised with MockTransport. No live phase is authorized or ready to run.

## Changes

- Extended the existing `four_module_runner.py` with explicit `scripted` and `live` modes. Live mode composes the existing `OpenRouterAdapter`; Grouped still uses the FOUR_MODULE service, and Combined/probes still use the shared source validation, V15 verification, temporal resolution and publication safeguards.
- Added strict capability evidence bound to model, phase, planned variant IDs, and runtime digest. Preflight reports actual effective settings, whether a credential is present without printing it, dataset integrity, planned stages, runtime identity, and any missing prerequisites.
- Capability output-capacity checks follow the selected phase: 12288 tokens for Grouped/smoke/probes and 16384 when Combined is planned, preserving the contract's conditional Combined cap.
- Added live authorization checks for exact plan/runtime/phase/variant identity, call and case limits, confirmed account restrictions, a conservative per-generation bound, and a required owner policy reference. The runner reserves a request's full stage allowance before its first call and checks authorization and remaining budget before each provider invocation.
- Added a persistent exclusive replay ledger under the user's XDG state directory for live runs. The authorization is consumed before output creation; failures and cancellations do not release it. A canceled run records its partial attempt and all remaining requests as `not_attempted`, writes the digest index, then propagates cancellation.
- Restored capability records are checked against the frozen phase, exact variant list, runtime digest and configured model. Canceled invocations retain the distinct `cancelled` outcome.
- Preserved model, route, prompt/output hashes, token and reasoning usage, cost, finish reason, provider/stage/total latency, observed HTTP status on failed provider calls, and partial traces. Unknown cost remains `null` and prevents the next provider invocation.
- Expanded runtime source inventory to include dependency declarations/lock, the evaluation runtime/runner, provenance, V4 data loaders/schemas/validation, verifier fixtures, and service source. Production callbacks remain unset; the production TEMPORAL default and historical DeepSeek runner are unchanged.
- Updated evaluation usage documentation with preflight, authorization, run, review, score and report commands, capability evidence shape, policy limitations, and V4 phase sizes.

## Validation evidence

The following checks were run from `apps/llm-service` against the current uncommitted implementation. All provider-path tests use synthetic providers or `httpx.MockTransport`; none contacted OpenRouter.

| Command | Result |
|---|---|
| `uv run --locked --extra test python -m pytest -q tests/evaluation/test_four_module.py tests/evaluation/test_deepseek_runner.py tests/unit/providers/test_openrouter.py tests/unit/services/test_grouped_factory.py tests/integration/test_grouped_execution.py` | **213 passed** in 75.22s |
| `uv run --locked --extra test python -m evaluation.four_module_runner validate-dataset` | Validated **21 draft V4 variants** and **4 synthetic probes** |
| `uv run --locked --extra test python -m evaluation.runner validate-dataset` | Historical dataset valid: **16 cases**, 10 development and 6 holdout |
| `uv run --locked --extra test python -m evaluation.four_module_runner preflight smoke --mode live` | Non-generating; correctly **blocked** on missing credential and capability evidence, wrong model/timeouts, dirty worktree and absent phase authorization |
| `test_live_cli_preflight_reports_pending_without_calling_provider` | **1 passed**; no provider call |
| `git diff --check` | Passed |

Coverage includes Grouped, six-case Combined and four-probe adapter composition through MockTransport; strict request settings and no gold leakage; telemetry persistence and offline restore; settings/capability mismatches including exact variant/runtime binding; phase mismatch before calls; insufficient generation reservation; cost exhaustion; unknown-cost stop; replay across result directories; failed stage and HTTP error hash without retry; cancellation persistence as a distinct terminal outcome; and historical runner compatibility. The live preflight emitted `ready=false` and made no provider request.

The full locked `pytest -q` suite and GitHub CI were **not** rerun for these changes. The offline acceptance gates must be revalidated on a clean committed revision before any live phase. No live inference, API spending, fresh holdout access, or production activation occurred.

## Effective configuration and timeout review

The runtime was inspected at base revision `034d017...`; this worktree is dirty, so live preflight deliberately blocks. The current process environment had no OpenRouter credential and resolved to the checked-in defaults: model `nvidia/nemotron-3.5-super-vl:free`, request/provider timeouts 180/60 seconds, temperature 0, JSON mode, and the standard OpenRouter base URL. These values do not meet the approved live profile. The runner does not silently replace them.

The required evaluation profile remains DeepSeek `deepseek/deepseek-v4.1-flash-1017`, output caps 8192/8192/16384/12288, temperature 0, JSON mode, `require_parameters=true`, `allow_fallbacks=false`, concurrency 1, provider timeout 90 seconds, request timeout 300 seconds, and evaluation-client deadline 330 seconds.

The evaluation runner calls `OpenRouterAdapter` directly. The repository LLM HTTP route applies `llm_service_request_timeout_seconds`, and the adapter applies `llm_service_provider_timeout_seconds`; the evaluation path does not pass through the App API or a repository Gateway. No App/Gateway timeout for this direct runner path was found in repository configuration. Deployment routing, reverse-proxy limits, upstream cancellation behavior, and the actual model/account remain external and unverified. The current `.env.example` values do not satisfy the live profile.

## CLI

Run from `apps/llm-service`; keep settings, attestations, authorization, results, reviews, and reports outside the repository.

```bash
uv run --locked --extra test python -m evaluation.four_module_runner validate-dataset
uv run --locked --extra test --env-file /private/eval.env python -m evaluation.four_module_runner preflight smoke --mode live
uv run --locked --extra test --env-file /private/eval.env python -m evaluation.four_module_runner preflight smoke --mode live --capability-attestation /private/capabilities.json --authorization /private/smoke-auth.json
uv run --locked --extra test --env-file /private/eval.env python -m evaluation.four_module_runner run smoke /private/results /private/smoke-auth.json --mode live --capability-attestation /private/capabilities.json
uv run --locked --extra test python -m evaluation.four_module_runner prepare-review /private/results/<authorization-id> /private/reviews/template.json
uv run --locked --extra test python -m evaluation.four_module_runner score /private/results/<authorization-id> /private/reviews/final.json /private/reports/score.json
uv run --locked --extra test python -m evaluation.four_module_runner report /private/results/<authorization-id> /private/reviews/final.json /private/reports/report.json
```

Phases are `smoke` (1 Grouped request, 3 generations), `grouped` (21/63), `paired` (21 Grouped plus six exact Combined pairs, 27/75), `combined` (6/12), and `probes` (VP-01–04/4). `paired` is the only current phase that runs both strategies together. Smoke is separately authorized and is not reused by `paired`; no holdout phase exists. Preflight is non-generating. Live `run` requires a clean committed runtime and a separate authorization. The authorization JSON is phase-specific and binds `plan_sha256`, `runtime_sha256`, IDs, positive generation/case/spending limits, `account_limit_confirmed=true`, `hard_cap_enforced_by_runner=false`, `execution_mode="live"`, the capability digest, and an owner-approved `live_policy_approval_ref`.

## Proposed implementation details and remaining approvals

These implementation choices follow TC-10.12/CR-12 conservatively; they are not a spending authorization or acceptance decision.

- A request reserves all its planned application generations before stage one. No call allowance or authorization is released after timeout, failure, cancellation, or an unknown charge. The runner counts a call immediately before `client.post`, after local configuration and transport setup.
- The capability record supplies a per-generation conservative cost bound. `stage_bound_usd` must cover it. Before each next stage, the runner requires known incurred costs plus the next bound to fit under the authorized spend limit. If actual cost is unavailable, it stops before another invocation; a final unknown cost remains explicitly unavailable.
- Replay protection is durable on one local account and shared across local result paths. It is atomic and fsynced, but it is not a distributed quota; live execution must stay on one host/account ledger unless an owner-approved shared mechanism is provided. No hard billing cap is claimed.
- The live policy reference is required in the authorization record, but the runner does not cryptographically verify its issuer. The capability attestation schema, its nested evidence, and the operational meaning of an externally supplied cost bound remain provisional under §11.4 and require owner approval before live execution.

Remaining blockers:

1. No owner-approved live billing policy or dollar limit, capability schema approval, capability evidence, or per-phase authorization exists. The test-only authorizations and attestations are synthetic fixtures, not approvals.
2. Confirm the restricted OpenRouter account/key restrictions; exact model availability; planned input/context capacity; 16384-token output support for Combined phases; JSON mode; route; pricing bound; reasoning telemetry; privacy/retention; and external timeout/cancellation behavior.
3. Re-run the full LLM-05.4.2 offline acceptance suite and required CI on the clean committed implementation before any smoke. Targeted tests here do not revalidate G01–G09.
4. CR-19 holdout custody and fresh data remain inaccessible and unresolved. CR-21 Combined safety acceptance remains pending and requires reviewed comparison evidence. No D15 or G10 claim follows from these preparations.

**Smoke readiness: blocked.** MockTransport confirms the software path only. Live smoke remains blocked by the dirty worktree, currently absent credentials and mismatched defaults, missing external capability evidence, pending owner approval, unconfirmed account restrictions, and absent smoke authorization. Production remains TEMPORAL by default; no profile, public endpoint, or activation policy changed.
