# LLM-06.2 — Grouped 1+3 implementation

LLM-06.2 implements the sole Grouped 1+3 runtime on `feature/llm-05-evaluation-framework`. Group A extracts Action Items. Group B extracts the requested subset of Meeting Summary, Decision Log and Open Issues. Each group receives the full transcript and meeting context. The service runs the groups sequentially within the provider and request deadlines and returns one draft after all requested groups succeed. [Approved decisions](../llm-06-overview.md)

## Runtime and contract

- Runtime identity is `grouped-1+3-v1`, prompt identity is `extract-v1.4` and candidate identity is `candidate-v4`. Strict JSON parsing rejects malformed payloads, duplicate keys, unknown fields, and incorrect module masks. Preflight rejects requests for deferred modules.
- Python normalizes sources, removes unusable list items and key topics, deduplicates exact matches, derives identifiers and timestamps, and maps the two review hints and deterministic findings to public review reasons. An unusable required Summary fails the request. Lists that become empty after cleanup return `[]`. Unrequested modules retain `null`.
- Action temporal resolution uses the retained calendar grammar, lexical raw-span checks and cited context. Grounded expressions with insufficient context or unresolved ambiguity remain `unresolved`. Unsupported deadline source or raw-span data clears the deadline and adds a review warning. N09 Action remains covered. N09 Follow-up and X13 are deferred.
- Contract v1 keeps the six slots and the existing error envelope. `processing.evidence_prompt_version` is required and nullable, with `null` for the Grouped 1+3 draft. Both Pydantic and the Backend AJV schema accept the revised field. [Contract v1](../../../llm-service-contract.md)

## Retained and retired components

The runtime reuses the OpenRouter provider, versioned prompt loading and rendering, body size limits, authentication, timeout and cancellation handling, notification isolation, and public response models. Backend request selection, persistence, fencing and retry policy retain their existing behavior. The new deployment uses the existing bounded API and provider calls without splitting or truncating transcripts.

The prior runtime profiles, evidence verifier, claim and relationship processing, semantic publication safeguards, prompts and implementation-specific tests were retired after scripted checks passed. The offline evaluator now runs Grouped 1+3 with scripted responses and retains human review, temporal scoring and generation provenance. Historical offline scoring and dataset validation remain available. Gold, datasets, evaluation evidence and the LLM-05 historical documentation were preserved. The tag `llm-05-experimental-baseline` resolves to `706a20962722c93841605118fc149d724872817f`. [Offline evaluation guide](../../../../../apps/llm-service/evaluation/README.md)

## Validation

| Check | Observed result |
| --- | --- |
| Targeted LLM pytest selection covering contract, draft extraction, HTTP runtime, temporal cases, provider behavior, body limits, notifications and evaluation | 553 passed |
| `python -m evaluation.four_module_runner validate-dataset` | 21 V4 variants validated |
| `python -m evaluation.runner validate-dataset` | 16 historical cases validated |
| Backend build with regenerated Prisma client | Passed |
| Backend request and response contract suites | Both passed |
| Backend client tests with loopback provider | 2 passed |
| Backend lifecycle suite with loopback provider and temporary PostgreSQL | 15 passed, including migration setup, expiry, retry and persistence fencing |
| `git diff --check`, active documentation link paths and removed Python imports | Passed |

The scripted runs cover all 15 supported subsets and their generation counts, the 48 masks containing deferred modules, artifact cleanup, review mapping, temporal downgrades, failure handling and cancellation. These results establish offline behavior. Provider quality, costs, latency, model capacity and end-to-end deployment readiness require LLM-06.3. Full regression and live evaluation were reserved for that milestone.

## Backend handoff

Deploy the revised Backend response schema alongside the LLM runtime. A completed response is an AI-generated draft, and an empty requested list can result from cleanup. The Backend default still requests Summary and Actions. Four-module activation requires LLM-06.3 acceptance and separate approval. Confirm model capacity and align gateway, API and worker deadlines before the staging handoff. Application remains responsible for Human Review Level 2 and export.

## Implementation commits

- `1561b9e` updates Contract v1 nullability.
- `8236052` adds Grouped 1+3 draft extraction with scripted pipeline coverage.
- `ac6b990` removes the superseded runtimes, adapts offline evaluation, and completes Backend compatibility and regression coverage.

## Remediation against `1b2b503`

| Finding | Resolution |
| --- | --- |
| F01 — Request-bound invariants | The producer and offline scorer use the same validator. It checks sequential artifact IDs, numeric source ordering of artifacts, transcript order for tied source starts, timestamp projection, and lexical grounding of raw temporal expressions against cited temporal sources. Backend validation mirrors sequential IDs and source ordering while retaining the existing wire schema. Scoring validates response and outcome consistency before awarding technical credit. Technical metrics remain visible while semantic review is pending. |
| F02 — Model capacity | `OPENROUTER_CONTEXT_CAPACITY_TOKENS` enables conservative preflight on every rendered group prompt. The estimate counts UTF-8 bytes of serialized messages, framing allowance, and each group's output budget. If either requested group exceeds capacity, the API returns non-retryable `413 TRANSCRIPT_TOO_LONG` before any provider call. |
| F03 — Orientation | At the beginning of a month, `cuối tháng` in a present-oriented utterance could become unresolved because all computed dates were ahead of the meeting date. Current week and current month-end accept present or future orientation per D14. Next-period phrases, weekday boundaries, and positive, negative, and zero offsets retain the established rules. Absolute expressions and the N09 dependency-only downgrade require no policy change. |
| F04 — Owner mapping | Keep an explicit extracted owner and use the confirmed participant mapping only when the owner is absent. The mapping has no precedence over a cited explicit owner. An unmapped self-reference retains the owner and speaker warnings, and candidate uncertainty hints still reach review. |
| F05 — Exact deduplication | Candidate deduplication retains its full normalized candidate key. A final pass removes duplicates that become identical after owner mapping and temporal cleanup, before assigning public IDs. Distinct published sources, content, temporal values, and review reasons still distinguish artifacts. |
| F06 — Raw spans | The draft builder reuses transcript positions and normalized cited text for deadline cleanup and final validation. Scoring reuses an index per transcript when checking temporal annotations. Cross-segment matches still require consecutive citations, a shared known speaker, and nonoverlapping segment boundaries. |
| F07 — Evaluation coverage | Existing historical matching and scoring tests still apply. New V4 tests cover one-to-one partition validation, failed requests and missing predictions, invalid or inconsistent saved responses, and incomplete human reviews. Failed requests count missed artifacts and do not earn technical success credit. |

### Remediation validation

| Check | Result |
| --- | --- |
| Targeted Python contracts, draft extraction, canonical temporal regressions, runtime safety, providers, and affected evaluation tests | 646 passed |
| Offline dataset validation | 21 V4 request variants and 16 historical cases validated |
| Backend build and request, response, client, and lifecycle suites against loopback fixtures and an isolated PostgreSQL container | 26 passed |
| `git diff --check` and historical baseline tag | Passed. Tag resolves to `706a20962722c93841605118fc149d724872817f` |

The remediation is ready for LLM-06.3 offline acceptance work. Set the context limit to the confirmed model and route capacity before provider evaluation. The preflight estimate is conservative and can reject earlier than the model tokenizer. Full regression, live evaluation, deployment capacity, and rollout acceptance remain LLM-06.3 work.
