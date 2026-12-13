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

The table below records the initial 05.4.3A preparation, not the subsequent correction. Correction evidence and gates are recorded separately below.

| Command | Result |
|---|---|
| `uv run --locked --extra test python -m pytest -q tests/evaluation/test_four_module.py tests/evaluation/test_deepseek_runner.py tests/unit/providers/test_openrouter.py tests/unit/services/test_grouped_factory.py tests/integration/test_grouped_execution.py` | **213 passed** in 75.22s |
| `uv run --locked --extra test python -m evaluation.four_module_runner validate-dataset` | Validated **21 draft V4 variants** and **4 synthetic probes** |
| `uv run --locked --extra test python -m evaluation.runner validate-dataset` | Historical dataset valid: **16 cases**, 10 development and 6 holdout |
| `uv run --locked --extra test python -m evaluation.four_module_runner preflight smoke --mode live` | Non-generating; correctly **blocked** on missing credential and capability evidence, wrong model/timeouts, dirty worktree and absent phase authorization |
| `test_live_cli_preflight_reports_pending_without_calling_provider` | **1 passed**; no provider call |
| `git diff --check` | Passed |

### Correction validation and gate status

The correction starts at commit `21d6115`; local tests ran on the working tree subsequently committed as `10adffd837a7236e30daea6436b833e719b3f886`. `uv sync --locked --extra test --python 3.12` passed (30 packages resolved, 27 checked). `uv run --locked --extra test pytest -q` passed **3314 tests in 705.59 seconds**. The focused evaluation suite passed 38 tests in 90.53 seconds; both validators passed (16 historical cases and 21 V4 requests with four synthetic probes). Scripted preflight recorded runtime SHA `5b2dd449f0e0369932c29360bba63334aae00d6491905c009fba7bfaad316ce9` against base `21d6115` with `worktree_clean=false` and source SHA `7b36d7a45121fe54a2ed34013b735cfbe13fce6b5ed3b6de8d84c4582ae2e160`. This is not a live freeze. CI #84 passed on the correction commit, as recorded below.

| Gate | Scope | Status | Expected and observed evidence | Runtime SHA / evaluation fingerprint | Reviewer / reviewed at |
|---|---|---|---|---|---|
| G01 | Offline contract | passed | Public contract tests in the locked full suite passed. | Scripted SHA above / null | null / null |
| G02 | Offline compatibility | passed | LEGACY/TEMPORAL tests and production default checks passed in the full suite. | Scripted SHA above / null | null / null |
| G03 | Offline four modules | passed | Grouped behavior and publication tests passed in the full suite. | Scripted SHA above / null | null / null |
| G04 | Offline module subsets | passed | Full suite covers 15 supported masks, 37 fake generations and 48 rejected masks. | Scripted SHA above / null | null / null |
| G05 | Offline temporal | passed | Applicable canonical matrix passed; N09 Follow-up and X13 remain deferred. | Scripted SHA above / null | null / null |
| G06 | Offline evidence | passed | Lifecycle, absence, relationships and publication tests passed in the full suite. | Scripted SHA above / null | null / null |
| G07 | Offline security and provenance | passed | Injection, isolation, failures and cancellation tests passed in the full suite. | Scripted SHA above / null | null / null |
| G08 | Offline configuration | passed | Profile, settings, provider, provenance and usage tests passed in the full suite and focused evaluation suite. | Scripted SHA above / null | null / null |
| G09 | CI | passed | Locked local tests and both validators passed; [CI #84](https://github.com/vietquang8071/se2026-t15/actions/runs/49068428626) passed on `10adffd837a7236e30daea6436b833e719b3f886`. | Scripted SHA above / null | null / null |

The tested working tree was committed as `10adffd837a7236e30daea6436b833e719b3f886`. CI #84 completed successfully on that exact commit: `ci-web`, `ci-api`, `ci-app-integration`, `ci-audio`, and `ci-llm` all passed. This subsequent documentation-only evidence update is not the CI-tested commit.

Coverage includes Grouped, six-case Combined and four-probe adapter composition through MockTransport; strict request settings and no gold leakage; telemetry persistence and offline restore; settings/capability mismatches including exact variant/runtime binding; phase mismatch before calls; insufficient generation reservation; cost exhaustion; unknown-cost stop; replay across result directories; failed stage and HTTP error hash without retry; cancellation persistence as a distinct terminal outcome; and historical runner compatibility. The live preflight emitted `ready=false` and made no provider request.

The initial 05.4.3A preparation did not rerun the full suite or CI; the later correction results and CI evidence are recorded above. No live inference, API spending, fresh holdout access, or production activation occurred.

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

Owner-approved policies for this correction: LP-01 unknown incurred cost blocks subsequent invocations; LP-02 a charge exceeding the attested bound invalidates that assumption and blocks subsequent invocations; LP-03 reserve the full planned generation allowance before each request; LP-04 consumed authorization is never released after failure, timeout, or cancellation; LP-05 durable exclusive replay protection uses one designated host, account and state directory; LP-06 capability evidence must bind the exact runtime and phase; LP-07 each phase requires explicit authorization and an owner-approved policy reference. The replay ledger is local, not a distributed quota or provider billing cap.

Correction: capability evidence supplies a model-specific conservative token-per-UTF-8-byte bound, framing allowance and full input bounds per planned stage. Preflight checks each input bound plus its output budget against the attested context. Before each call, the runner measures the complete serialized rendered provider request, including dynamic hints and verifier claims, against the corresponding input bound. This relies on independently substantiated tokenizer and upstream framing evidence; an operator must not invent these values. The runner does not authenticate the evidence. An observed charge exceeding the attested bound marks the call and invalidates further invocations, including when observed on the final stage; the report counts violations. Preflight checks first-stage spending and full request generation reservation.

Public, non-generating research: [OpenRouter model listing](https://openrouter.ai/deepseek/deepseek-v4.1-flash-1017?view=api) advertises a 1,048,576 token context and structured output; [OpenRouter's data processing agreement](https://openrouter.ai/assets/data-processing-agreement.pdf) describes conditional zero-data-retention routing. These listings do not establish the actual account, selected upstream route, tokenizer bound, privacy settings, pricing bound or completion capacity for the planned requests. The owner must provide verifiable phase-bound evidence and a separate smoke authorization.

These implementation choices follow TC-10.12/CR-12 conservatively; they are not a spending authorization or acceptance decision.

- A request reserves all its planned application generations before stage one. No call allowance or authorization is released after timeout, failure, cancellation, or an unknown charge. The runner counts a call immediately before `client.post`, after local configuration and transport setup.
- The capability record supplies a per-generation conservative cost bound. `stage_bound_usd` must cover it. Before each next stage, the runner requires known incurred costs plus the next bound to fit under the authorized spend limit. If actual cost is unavailable, it stops before another invocation; a final unknown cost remains explicitly unavailable.
- Replay protection is durable on one local account and shared across local result paths. It is atomic and fsynced, but it is not a distributed quota; live execution must stay on one host/account ledger unless an owner-approved shared mechanism is provided. No hard billing cap is claimed.
- The live policy reference is required in the authorization record, but the runner does not cryptographically verify its issuer. The capability attestation schema, its nested evidence, and the operational meaning of an externally supplied cost bound remain provisional under §11.4 and require owner approval before live execution.

Remaining blockers:

1. LP-01–LP-07 are owner-approved; no dollar limit, capability schema approval, capability evidence, or per-phase authorization exists. The test-only authorizations and attestations are synthetic fixtures, not approvals.
2. Confirm the restricted OpenRouter account/key restrictions; exact model availability; planned input/context capacity; 16384-token output support for Combined phases; JSON mode; route; pricing bound; reasoning telemetry; privacy/retention; and external timeout/cancellation behavior.
3. Revalidate offline gates and CI if the executable or evaluation inputs change after `10adffd`. The documentation-only record of CI evidence is not itself the CI-tested revision.
4. CR-19 holdout custody and fresh data remain inaccessible and unresolved. CR-21 Combined safety acceptance remains pending and requires reviewed comparison evidence. No D15 or G10 claim follows from these preparations.

**Smoke readiness: blocked.** MockTransport confirms the software path only. Non-generating live preflight on clean commit `10adffd` found absent credentials, mismatched model and timeout defaults, missing external capability evidence, and absent phase authorization. Account restrictions, capability schema approval and model-specific tokenizer/framing evidence remain unverified. Production remains TEMPORAL by default; no profile, public endpoint, or activation policy changed.
