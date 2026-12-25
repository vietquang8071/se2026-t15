# LLM-05 — Implementation Roadmap (Four-Module MVP)

> **Historical LLM-05 baseline.** Feature development completed as an experimental baseline. See the [B07.2 implementation report](reports/llm-05-b07-2-implementation-report.md) and tag `llm-05-experimental-baseline`. The approvals, task criteria, runtime profiles and configurations below describe LLM-05 at their recorded revisions. See the [LLM-06 roadmap](../llm-06/llm-06-implementation-roadmap.md) for current runtime, evaluation and integration status.

**Project:** SE2026-T15 — Meeting Minutes Assistant  
**Repository:** `vietquang8071/se2026-t15`  
**Component:** LLM Service  
**Priority / Complexity:** P1 / L (retained R08 planning estimate; B4 reassessment below)  
**Design specification:** [Overview v11](llm-05-overview.md) · [Four-module Technical Contracts](llm-05-technical-contracts.md)  
**Design baseline:** `4e605d53da66b6dce8effdeee885fe377e308c21`  
**Reviewed implementation baseline:** `develop @ 844894e7c48fb900fc271f41a9af4678a7fbe81e`  
**Original approval date:** 2026-12-09 · **Scope revision:** 2026-12-10 (B1–B4)  
**Recorded approval status:** B4 Roadmap updated; B5 document consistency review complete; Phase B merged via PR #48 (`412d8c9`); runtime implementation not authorized.

> Original [roadmap / PR #44](https://github.com/vietquang8071/se2026-t15/blob/d276269905d0201ce9aca3d9356d670dd9d36ba5/docs/llm-05/llm-05-implementation-roadmap.md), [product scope PR #47](https://github.com/vietquang8071/se2026-t15/pull/47), [B2](https://github.com/vietquang8071/se2026-t15/commit/173a1691af07c8cb779e3769924b92e50b72e638) and [B3](https://github.com/vietquang8071/se2026-t15/commit/6a4a59c073fed7f2a791d38374faa20a5de7c736) preserve provenance. B1-01–12 govern four-module applicability; D01–D15/FTCR, TC/CR, R01–R08, Public Contract v1 and Temporal Policy v2 retain applicable force. Preserve all 22 task IDs, defer 05.3B/C, no runtime or live/spending/activation approval. B4 modified this Roadmap only; B5 reconciles the three documents. Phase B merged via PR #48 (`412d8c9`); separate authorization required before implementation. Technical Contracts §11.4 residual gaps require review at affected boundaries; no invented semantics. All estimates are planning, not actual delivery or new deadline.

## B07.2 — Hybrid grouped extraction

Replace the forward LLM-05 design with Actions → Decisions + Issues → Summary → shared V15 Verifier under the [B07.2 contract](llm-05-technical-contracts.md#b072--hybrid-121-execution-contract). Retain the 3+1 path for historical evaluation continuity. Verify all masks, prompt hint boundaries, terminal failures and historical compatibility offline. Verify 21 Hybrid variants and 84 planned generations. Production activation and any live evaluation remain separate work.

## 1. Approved roadmap register

| ID | Title | Approved decision (verbatim) |
|---|---|---|
| R01 | Milestone structure | Giữ 05.1–05.4 theo vertical-slice strategy; 22 logical commit boundaries có thể điều chỉnh, tests đi cùng implementation. |
| R02 | Pipeline composition | Tách historical/new orchestration path tại factory boundary; reuse existing provider, temporal resolver, rendering helpers, error/Contract infrastructure; không copy toàn pipeline. |
| R03 | Technical contracts first | 05.1A khóa exact candidate, claim, V15 reason/relationship, disposition, condition, raw-span, Action lifecycle và evaluation contracts trước implementation. |
| R04 | Conservative MVP deduplication | Chỉ chọn một directly verified representative đã đủ material semantics; hoãn optional cross-candidate evidence merging, không làm yếu D07 safety. |
| R05 | Controlled activation | Ưu tiên allowlisted startup/deployment selection sau acceptance; giữ explicit historical composition và actual evaluated provenance. |
| R06 | Parallel evaluation workstream | Chuẩn bị gold/rubric từ 05.1G, annotations/scorer trong 05.2–05.3; giữ nguyên D15 workload và thresholds, live spending authorization riêng. |
| R07 | Git and commit strategy | Một reviewed PR cho mỗi milestone/workstream phù hợp, logical feature commits kèm tests, squash merge theo CONTRIBUTING. |
| R08 | Scope and effort | Đề xuất P1/L cho toàn LLM-05; ghi nhận early deliverables để tránh duplicate scope trong LLM-06–09. |

**B4 application of R01–R08 (original approval wording above remains historical):**

| ID | Four-module application |
|---|---|
| R01 | Keep 05.1–05.4 and 22 IDs; 20 applicable including 05.1A; 05.3B/C deferred, not prerequisites. 05.2C reaches four supported modules; 05.3 hardens integration. |
| R02 | FOUR_MODULE composition; fixed A=Decision/Issue/Action, B=Summary; reuse historical paths, no hidden modules. |
| R03 | PR #46 original TC; B3 scope revision; B5 document reconciliation complete; Phase B merged via PR #48 (`412d8c9`); separate authorization required before implementation; §11.4 remains boundary-specific blocker. |
| R04 | Same direct representative and conflict safety; CR-01 projection 8 families / 16 pairs. |
| R05 | TEMPORAL default until actual G01–G11 and separate activation approval; explicit historical composition. |
| R06 | Same 28 meetings / 52 full requests + 4 probes / 152 generations; reduce annotation/scoring to four supported modules. |
| R07 | Shared Phase B docs branch with B2/B3/B4/B5 separate commits, one reviewed PR after B5; later implementation PRs per milestone/workstream. |
| R08 | Retain P1/L overall; reduce 05.3 estimate to M–L (provisional); review actual effort later. No change to LLM-06–09 remaining scope except applicability. |

## 2. Current state and scope

Historical roadmap review: develop `844894e7c48fb900fc271f41a9af4678a7fbe81e` (PR #43) had no `apps/llm-service/` changes vs `4e605d5`. B4 reads branch at B3 commit `6a4a59c073fed7f2a791d38374faa20a5de7c736`, product scope baseline `d276269905d0201ce9aca3d9356d670dd9d36ba5` (PR #47), Overview v11, Technical Contracts and CONTRIBUTING. Table below describes historical runtime baseline, not fresh implementation audit; verify actual source/branch before coding.

| Component | Existing at reviewed baseline | Planned extension |
|---|---|---|
| Public API / schemas | `POST /v1/extractions`; Contract v1 gồm sáu module keys | Giữ nguyên endpoint/schema/errors |
| `app/services/preflight.py` | Supported modules Summary/Actions; render một request | Profile-aware capability, fixed A/B plan |
| `app/services/orchestration.py`, `models.py`, `projection.py` | Một parsed candidate và generation metadata | Grouped state, stage results, original identities |
| `app/schemas/candidates.py`, `app/parsing/candidates.py` | candidate-v1/v2 | candidate-v3 group roots + Python aggregate |
| `app/prompts/registry.py`, `renderer.py` | Historical versioned prompts | Modular extract-v1.2; evidence-v1.5 |
| `app/services/source_validation.py`, `validation_models.py` | Summary/Action claims và cardinality invariants | Exact claim inventory, original candidate accounting, V15 |
| `app/services/evidence.py`, `app/schemas/verification.py` | Legacy/V14 verification | One shared V15 verifier, strict relationships |
| `app/services/temporal_*.py` | Shared resolver v2; Action-specific gates/context | Explicit Action adapter under FOUR_MODULE, no Follow-up/Timeline adapters; grammar unchanged |
| `app/services/response_builder.py` | Build hai modules, usage hai generations | Four-module publication, six public slots, sort/IDs and all-stage metadata |
| `app/services/factory.py`, `pipeline_profile.py`, `app/main.py` | TEMPORAL default, hai historical profiles | Explicit compatible composition; gated activation |
| `app/providers/`, `app/api/routes.py`, `app/core/errors.py` | OpenRouter adapter, provider/request timeouts, typed errors | Reuse; effective stage overrides, minimal telemetry |
| `evaluation/` | 16-case historical benchmark, two-module scorer, runner/provenance | Separate versioned four-module pilot and shared helpers |
| `tests/`, `.github/workflows/ci.yml` | pytest, ScriptedProvider/FakeProvider, ASGI client, locked offline CI | Extend existing families T01–T12 |

**Scope:** Mở rộng từ hai lên bốn supported business modules (Summary, Actions, Decisions, Open Issues); independent requested masks; applicable field/lifecycle/absence/Action temporal/relationship checks; deterministic publication; historical compatibility; D14 offline và separately authorized D15 pilot. Follow-up Items/Timeline Events Post-MVP; no internal candidates/claims/adapters/gold for them. Public Contract v1 six slots retained; requests containing deferred modules reject 400 VALIDATION_ERROR before generation; successful responses deferred keys null. No change to source/transcript timeline.

**Out of scope:** Public Contract v2, database/UI changes, ASR, long-transcript windowing, dynamic module/provider routing, retries/repair, cross-window merge, optional cross-candidate evidence merging (R04), full production load/SLA and real-world benchmark. Không tự bổ sung module/status/review enums.

**Deferred:** 05.3B/C and P07-04; Follow-up N09 subcase and X13 retained in canonical matrix but not passed; no new Follow-up/Timeline annotation or scoring. A genuine pending Action or grounded Summary fact is not excluded merely because it mentions review/milestone.

**External dependencies:** LLM-01–04, normalized transcript v2, anchor/timezone, segment IDs/revision, App–Audio handoff and upstream deadlines. [Product roadmap](../../../implementation-roadmap.md): P07-01/05 BE persistence/validation; P07-02→05.1, P07-03→05.2, P07-04 deferred, P07-06→05.4; P08-02/04→05.3A + regression, P08-03 BE persistence. Existing two-module API sufficient for APP-07/08 start; four-module fixtures can support App parallel development. [Pilot Backlog](../../../pilot-3-week-backlog.md#llm-service) records LLM-04 remediation v2 acceptance, four-module App integration only after LLM-05 acceptance/activation. APP owns persistence/UI/retries/idempotency and final staging E2E; AUD-01 mapping, handoff and staging readiness not established by B4.

## 3. Architecture and non-negotiable invariants

```mermaid
flowchart TD
    Req[Contract v1 request] --> F[Factory / startup composition]
    F --> H[LEGACY or TEMPORAL historical path]
    F --> P[Explicit FOUR_MODULE preflight and group plan]
    P -->|unsupported capability| Err[400 VALIDATION_ERROR / zero calls]
    P -->|supported| A{Group A requested?}
    A -->|yes| GA[Generate A / parse / source validate]
    A -->|no| B{Group B requested?}
    GA --> B
    B -->|yes| GB[Generate Summary B with complete transcript and eligible unverified A hints / parse / source validate]
    B -->|no| Agg[Deterministic four-key aggregate]
    GB --> Agg
    Agg --> V[One shared V15 verifier]
    V --> S[Qualification / Action temporal / conflicts / dispositions / completeness]
    S --> R[Deterministic recomputation / sorting / IDs]
    H --> Out[Contract v1 response]
    R --> Out
```

Diagram success path with unsupported preflight branch; terminal failure stops later stages, returns existing sanitized error, no partial success. Group A = `decision_log`, `open_issues`, `action_items`; Group B = `meeting_summary`. Fixed nonempty intersections, A before B, both receive complete transcript, A source-validated before compact unverified hints; no grounding from hints. Original arrays/masks/indexes retained. Shared verifier once; no rewrite/new evidence/computed dates. Accounting/revalidation before public IDs. No hidden module, automatic fallback or retry. Both paths reuse compatible infrastructure.

| Profile | Extraction | Candidate | Evidence | Verdict | Temporal |
|---|---|---|---|---|---|
| LEGACY | extract-v1.0 | candidate-v1 | evidence-v1.3 | legacy | legacy |
| TEMPORAL | extract-v1.1 | candidate-v2 | evidence-v1.4 | v1.4 | v2 |
| FOUR_MODULE | extract-v1.2 | candidate-v3 | evidence-v1.5 | v1.5 | v2 |

Keep historical tuples/bundles/parser/validators/cardinality/error mapping. FOUR_MODULE explicit development/evaluation only until 05.4G. Tuple reuse conditional on no incompatible historical external artifacts; verify before implementation/freeze. `candidate-v3` roots A exactly 3, B exactly 1 required keys, aggregate exactly 4 constructed by Python; deferred keys invalid internally even null. Requested lists/summary nonnull, unrequested null. Public v1 six slots unchanged. Strict JSON duplicate-key rejection new path only. No model-derived IDs/lifecycle booleans; raw evidence original wording.

**Publication rules:** mandatory core and applicable mandatory lifecycle supported (FTCR precedence); all material conditions/scope self-contained in actual core meaning. Clear optional field only when safe, otherwise drop. Every original candidate and topic accounted for; original identities never renumbered. Direct verified representative in same module; no transitive merge or combining fields/evidence (R04). Process conflicts before suppression can hide them; no arbitrary last-statement or module priority. Sparse empty relationships do not prove no semantic conflicts. Strict Absence: only original empty list + supported absence publishes `[]`; original nonempty all removed → `502 UNVERIFIED_EVIDENCE`; any required module failure stops entire request. Summary mandatory overview must be supported. Review flags never legitimize unsupported facts. Historical error semantics unchanged; new-profile trusted state corruption `500 INTERNAL_ERROR` vs malformed provider output `502 INVALID_STRUCTURED_OUTPUT` per B3 TC-04/06. Retain CR-01 exact 16-pair allowlist and all safety invariants.

**Temporal rules:** preserve R01–R18 and existing resolver/grammar. Action-only V15 integration: verified same-target/context/role/occurrence and own sources, exact/range/unresolved/null; missing raw → null resolution, supported dependency-only raw may be safely retained as unresolved (CR-10), unsupported raw safe-clear or reject. Verbatim span TC-07, pending-at-meeting-end TC-08 only FOUR_MODULE; historical explicit profiles unchanged. No copied dates/context, new grammar or deferred adapters. N09 Action subcase mandatory; N09 Follow-up/X13 deferred, canonical 100 preserved.

| Configuration | Approved initial evaluation value |
|---|---|
| Model | `deepseek/deepseek-v4.1-flash-1017`, configurable pinned ID |
| Provider | OpenRouterAdapter, same configured provider/model throughout |
| Output limits | A 8192 / B 8192 / verifier 12288 |
| Temperature / mode | 0 / `json_object`, strict validation; reasoning behavior compatible with baseline |
| Provider params | `require_parameters=true`, `allow_fallbacks=false`, no application routing |
| Deadline | 90s/provider call, 300s/whole request; evaluation client 330s (initial eval only) |
| Calls | A-only or B-only 2, both 3 on success; zero before invalid preflight |
| Recovery | No automatic retry/repair/truncation fallback |

Global historical defaults and benchmark settings preserved. Output caps are not actual usage or verified endpoint capacity. Complete transcript retained, D13 bounded pilot envelope and request bytes limit distinct from context capacity; no silent truncation, approximate hard rejection, or custom tokenizer/windowing. Effective stage overrides and actual settings must be verified; missing usage/cost unavailable, not zero. Sum public usage only if every executed stage has usage; skipped groups do not count. Keep outer deadline/cancellation and best-effort notification isolation.

## 4. Milestone overview and working agreements

| Milestone | Subtasks | Exit capability | Complexity |
|---|---|---|---|
| LLM-05.1 — Shared Foundation & Vertical Slice | A–G (7) | Summary/Actions explicit FOUR_MODULE HTTP slice; historical default unchanged | L |
| LLM-05.2 — Complete Group A | A–C (3) | Decisions, Issues, Actions; 7 Group A subsets | M |
| LLM-05.3 — Four-module Integration & Action Temporal | A/D/E (3 active), B/C (2 deferred) | All four hardened, Action temporal, relationships and diagnostic evidence | M–L (provisional) |
| LLM-05.4 — Evaluation, Acceptance & Activation | A–G (7) | G01–G11 evidence, controlled activation after approval | L |

22 original logical boundaries retained, 20 applicable (05.1A documentation/review included), 2 deferred Post-MVP; 19 applicable after 05.1A, not fixed commit count. 05.1A B3 document revision exists; B5 document reconciliation complete; Phase B merged via PR #48 (`412d8c9`); affected residual gates pending. All implementation/evaluation tasks pending; 05.4E corrective commits and 05.4G repository commit conditional. Tests accompany feature commits; default historical throughout. Paths relative to apps/llm-service unless specified. No milestone complete without evidence.

## 5. LLM-05.1 — Shared Foundation & Vertical Slice

Goal: deliver real internal pipeline + fake-provider HTTP path for Summary and Actions early, rather than all horizontal abstractions upfront. Production default TEMPORAL throughout. Partial development capability explicitly gated; unimplemented requested modules rejected before generation, never fake success. No live calls.

### 05.1A — Lock Technical Contracts

**Priority / complexity:** P0 prerequisite / M (original estimate). **Dependencies:** Overview v11/B1, B3 technical contracts, FTCR/R01–R08, LLM-01–04. Exit requires B5 reviewed reconciliation and merged Phase B PR. **Responsibilities:** LLM technical lead, owner review; App input on deadlines/handoff and evaluation reviewer on rubric.

**Deliverables:** [Technical Contracts](llm-05-technical-contracts.md) already integrated historically through PR #46; revised B3 on shared branch. TC-01–10 / CR-01–24: roots 3+1, aggregate 4, retained typed claim inventories, V15 reason/metadata, CR-01 finite matrix, immutable disposition, condition/raw-span/Action lifecycle/temporal, attribution, errors, configuration and evaluation identity/gold/review/metrics contracts. Preserve independent fixtures and all applicable P0/P1 mappings; TC-03.6/09.6 and CR-07 deferred. No new public enums, cross-candidate merge or weakened safeguards.

**Residual precision gaps (not locked by B3):** TC §11.4 controls: CR-22 exact absence context wire shape (before 05.1E), CR-02 combined Action negated boundary (05.1F), CR-14 exact nested evaluation types/constraints (05.1G/05.4A/B/C/F), CR-11 exact runtime digest material (05.4B), CR-12 guard/replay/unknown-cost mechanism (05.4B before live), CR-19 freshness attestation/access (05.1G/05.4A/F), CR-21 Combined safety adjudication (05.4C/F), endpoint/timeouts (05.4E/G). Resolve before implementing each affected boundary, seek approval for substantive new decisions; do not block independent planning unnecessarily. Semantic safety limitations measured in D15; no formal proof or extra calls. Verify no external tuple/identity collision before registration/freeze. B5 document reconciliation complete; Phase B merged via PR #48 (`412d8c9`); affected-boundary residual resolution and separate authorization remain required before runtime implementation.

**Acceptance / validation:** B5 document consistency completed; Phase B merged via PR #48 (`412d8c9`); independent positive/negative examples, retained TC/CR/FTCR mappings and residual gaps explicitly owned; unchanged grammar/public schemas and thresholds. No runtime pass claim. **Affected:** three Phase B design docs, source read-only. **Commit history:** original `docs(llm): define six-module pipeline technical contracts` (PR #46); B3 `6a4a59c` `docs(llm): align technical contracts with four-module design`. Do not recreate original doc commit as runtime work. Implementation requires separate authorization.

### 05.1B — Profile & Composition Foundation

**Dependencies:** 05.1A. **Complexity:** S–M. **Trace:** D12/D13, P0-05, P1-06, T02/T11.

**Work:** Add conditional approved FOUR_MODULE tuple after identity collision check; explicit historical evaluation composition independent of factory default; select compatible new path at factory/startup boundary; validated positive stage budget settings and `.env.example`; keep historical default/config unchanged; no I/O on composition. Prepare controlled activation mechanism without exposing incomplete new path in production. Distinguish explicit new-profile test composition from activation.

**Affected:** `app/services/pipeline_profile.py`, `factory.py`, `preflight.py`, `app/main.py`, `app/core/config.py`, `.env.example`, `evaluation/runtime.py`, `provenance.py` (preserve historical identity schema). **Acceptance / tests:** valid/incompatible profile tuples, explicit TEMPORAL runner, default still historical, positive budgets, no generation during composition, actual service/profile binding, historical tests pass. Extend `test_pipeline_profile_b3.py`, `test_preflight.py`, `test_runtime_identity.py`, provider/config tests. **Commit:** `feat(llm): register four-module profile and explicit composition`.

### 05.1C — Candidate-v3 & Strict Parsing

**Dependencies:** 05.1A/B. **Complexity:** M. **Trace:** D09/D12, T03.

**Work:** Reuse Summary/KeyTopic/Action-v2/TemporalContext. Add Decision and Issue typed candidates; A root 3, B root 1, Python aggregate 4; stage-aware strict parser, duplicate keys, exact masks. No deferred keys (even null) or derived public fields. Preserve historical parser behavior. Exact schemas TC-02.

**Affected:** `app/schemas/candidates.py`, `app/parsing/candidates.py`, `app/services/models.py` (or small responsibility-based candidate extension). **Acceptance / tests:** missing/extra/cross-group keys, wrong mask/nullability/type/enum, duplicate JSON keys rejected; temporal IDs subset and conditional context rules; supported Action dependency-only candidate structurally valid; unknown source IDs handled by source validator (not confused with schema mismatch). Extend `test_candidates.py`, `test_candidates_v2.py`, `test_candidate_parser.py`. **Commit:** `feat(llm): add strict grouped candidate schemas and parsing`.

### 05.1D — Grouped Extraction, Prompts & Source Preparation

**Dependencies:** 05.1B/C. **Complexity:** M–L. **Trace:** D08/D09/D13, P0-02, T03/T04/T09/T11.

**Work:** Compose modular prompt bundle `app/prompts/extract_v1_2/` (illustrative system, group_a, group_b, four module instructions). Initially wire Summary/Actions only, complete Decision/Issue instructions at 05.2 before bundle freeze. Fixed group intersection plan. Source-validate A before compact hints; B and verifier see complete transcript. No hidden modules, no recursive template substitution, no unvalidated raw response hints. Aggregate original request + candidate lists + stage metadata/source-invalid dispositions. Reuse ProviderRequest max-output overrides. Separate grouped orchestrator from historical path only as required; reuse shared helpers.

**Affected:** `app/prompts/registry.py`, `renderer.py`, new bundle, `app/services/preflight.py`, `orchestration.py`, `models.py`, `projection.py`, `source_validation.py`, `validation_models.py`. **Acceptance / tests:** A-only/B-only/both ordering, correct module masks, preflight zero calls, terminal A stops B, source-invalid A excluded from hints, original empty vs filtered empty, complete transcript, injection-like text serialized as data, effective A/B caps 8192, model consistency. Extend `test_candidate_orchestration.py`, `test_candidate_projection.py`, `test_prompt_candidate_flow.py`, renderer/source tests. **Commit:** `feat(llm): implement source-validated grouped extraction`.

### 05.1E — Shared Evidence V15

**Dependencies:** 05.1C/D. **Complexity:** M. **Trace:** D10/D12/D13, P0-01–04, P1-02, T03/T06/T10.

**Work:** Add evidence-v1.5 prompt and V15 checks/relationships schema; explicit legacy/V14/V15 dispatch (no fallback). Exact claim inventory and compact context per artifact; mandatory lifecycle, absence, Action temporal metadata and retained compatibility defined in B3 TC-03–05. Implement fully for Summary/Actions now, extend modules later. Validate complete verdict coverage, exact status/reason/type, relationship endpoints and request/revision/model/source binding; snapshot mutation detection. Set verifier cap 12288 via override. Retain only parsed, valid verdicts. Relationship handling must be implemented for supported claims, not ignored.

**Affected:** `app/schemas/verification.py`, `app/services/evidence.py`, `validation_models.py`, `app/prompts/registry.py`, `renderer.py`, new `v1_5/` evidence bundle. **Acceptance / tests:** missing/duplicate/unknown checks and invalid relationship/self/reversed duplicates reject; duplicate JSON keys rejected; non-temporal metadata null; mismatch/mutation rejected; Action original empty absence verified; truncation maps `PROVIDER_FAILURE`, no retry. Preserve legacy/V14. Extend `test_evidence_v14.py`, `test_evidence_verification.py`, `test_verification_v14.py` with new-profile tests. **Commit:** `feat(llm): add strict shared evidence verification v1.5`.

### 05.1F — Publication Safeguards & First HTTP Vertical Slice

**Dependencies:** 05.1D/E. **Complexity:** L. **Trace:** D06/D07/D10–D13, P0-01–04, P1-05, T01/T04/T06–T11.

**Work:** Real Summary/Action publication through explicit FOUR_MODULE HTTP service. Support mandatory core/state, safe field rejection, Action-v2 evidence adapter, condition preservation; immutable candidate/topic dispositions, direct representative selection, conflict checks, strict absence, deterministic recomputation. Preserve historical cardinality and response-builder error behavior; new path uses candidate accountability. Build public six keys, unrequested and deferred null, deterministic source timestamp/IDs, actual stage metadata and all-executed-stage usage. Keep error/timeout/cancellation/notification behavior. Use shared ScriptedProvider and ASGITestClient; optionally extract existing scripted helper into `tests/fakes/` when needed.

**Affected:** `app/services/temporal_safeguards.py`, `temporal_resolution_v2.py`, `temporal_context.py`, `temporal_eligibility.py`, `validation_models.py`, `response_builder.py`, `verified_extraction.py`, `factory.py`; new grouped state/processing helper if needed. **Acceptance / tests:** Summary-only and Action-only 2 calls, both 3 calls; expected date Fri 2026-12-11 with Monday 2026-12-07 anchor and eligible expression `thứ Sáu`; supported original empty Actions returns `[]`, all-rejected nonempty returns 502; supported duplicates retain one with valid mapping; tampered representative/date/review rejected; unsupported overview fails; material condition cannot vanish; missing usage of any executed stage → null; historical behavior preserved. Tests use independent dates/claim IDs, not production builders as oracle. Extend temporal runtime, verified extraction, response-builder, safeguard/validation tests. **Commit:** `feat(llm): deliver verified summary and actions through grouped pipeline`.

At 05.1F composition exposes only Summary/Actions; all other requested masks reject before generation (including Decision/Issue until enabled). Implement shared applicable relationships, raw-span/condition and Action lifecycle safeguards now, not postponed to 05.3. At 05.3A consolidate/regress Action processing without adding deferred adapters.

### 05.1G — Evaluation Dataset & Rubric Foundation

**Dependencies:** 05.1A reviewed exit; parallel with B–F after separate implementation authorization. **Complexity:** M. **Trace:** D15, P0-06/07, P1-08, T12.

**Work:** Versioned four-module gold schema/manifest, distinct variant IDs, expected outcomes, independent evidence/lifecycle/temporal annotations and forbidden artifacts. Plan 16 historical + 6 development + 6 fresh holdout. Preserve old datasets/overlays/scoring. Draft exact numerator/denominator, aggregation/applicability, Summary 1–5 rubric, correct-null and missing gold fields, mandatory temporal, duplicate counts, complete reviewable claim universe, subset outcomes, historical criteria. Distinguish failed/not-attempted and pending/N/A. Freeze clean/adversarial expectations before inference; prevent holdout exposure. Gold independent of resolver/verifier/predictions. Prepare review protocol and source hashes.

Use TC-10.1–10.3/CR-14 strict records; gold root retains six keys with deferred slots null, no deferred annotations; Action-only temporal envelope, immutable historical inputs and distinct primary_all_four variant scope. Freeze category/field coverage, exact reference alternatives and freshness before live. Resolve §11.4 affected schema/freshness gaps before implementation of each boundary.

**Affected:** `evaluation/loader.py`, `validation.py`, proposed `datasets/llm05-pilot-v1/`, `tests/evaluation/`; separate restricted holdout path if necessary. **Acceptance / tests:** new manifest/gold validated, original 16-case manifest and overlays unchanged, no scope leakage, rubric review and independent fixture oracles; planned coverage validated before final freeze (full dataset completes 05.4A). **Commit:** `feat(evaluation): define four-module pilot dataset and scoring rubric`.

### 05.1 exit criteria

- B5-reviewed technical contracts merged; affected residual decisions resolved; all three tuples, explicit new composition and historical regressions validated.
- Summary-only, Actions-only and both work through real internal HTTP pipeline using fake provider. Correct V15, call counts, budgets, masks and Contract v1 metadata.
- No invalid source/hint, unsupported core, silent candidate drop or synthetic absence. Historical default unchanged; incomplete modules not exposed as success.
- Gold/rubric foundation ready. Relevant tests and full offline pytest pass before PR; no live calls.

## 6. LLM-05.2 — Complete Group A

Goal: Group A fully supports Decision Log, Open Issues and Actions with verified lifecycle and strict absence. Dependencies: 05.1F and approved technical contracts; evaluation annotation work may continue parallel from 05.1G. Production default stays TEMPORAL.

### 05.2A — Decision Log

**Dependencies:** 05.1F. **Complexity:** M. **Trace:** D02/D10/D11, P0-01/03.

**Work:** Module instruction, core and active-state claims, authority/consensus evidence; rationale/alternatives nullable only when stated; preserve temporary/conditional scope; exclude obsolete/superseded and uncertain active state. Public `DEC-xxx` assigned after verification/filtering/sort. Prepare/review independent decision gold and forbidden proposals.

**Affected:** `app/prompts/extract_v1_2/modules/decision_log.md`, shared claim/source validation, V15 safeguards, response builder, relevant unit/integration/annotation fixtures. **Acceptance / tests:** proposal not decision; supported consensus/authority; earlier decision uncertain at end not publish even review; valid negative/conditional decision; rationale unsupported safe null with review; absent rationale null without fabricated review; distinct scope retained; originally nonempty all excluded 502. **Commit:** `feat(llm): implement verified decision log extraction`.

### 05.2B — Open Issues

**Dependencies:** 05.1F; parallel with 05.2A only when shared interfaces/edit ownership coordinated. **Complexity:** M. **Trace:** D03/D10/D11, P0-01, P1-02.

**Work:** Core and unresolved-state verification across complete transcript. Assignment/solution proposal not equal resolution; partial/reopened/deferred issue handling; raised-by mapped only with evidence, severity explicitly stated; mandatory Unresolved status and `ISS-xxx` generated by Python. Gold/negative annotations reviewed.

**Affected:** `app/prompts/extract_v1_2/modules/open_issues.md`, shared claims/source/processing/response helpers and tests. **Acceptance / tests:** unresolved after assignment, resolved excluded, partial and reopened preserved, unknown raiser null plus approved attribution review, severity null when not specified, unsupported optional clear if safe, genuine original empty list only with supported absence. **Commit:** `feat(llm): implement verified open issue extraction`.

### 05.2C — Complete Group A Integration

**Dependencies:** 05.2A/B. **Complexity:** S–M. **Trace:** D01/D07/D10/D11, P1-05, T04/T05/T06/T08.

**Work:** Close Action qualification integration from 05.1A, valid cross-module overlap, all Group A masks, original candidate accountability and conflict/duplicate safeguards. Absence shared infrastructure across three list modules. Reuse subset fixtures later in 15-supported/48-unsupported suite. Coordinate gold annotations and scorer fixtures.

**Affected:** Shared claim/validation/safeguard/response helpers, `tests/integration/`, `tests/fixtures/`. **Acceptance / tests:** all 7 nonempty A subsets pass with 2 provider calls each; no hidden B generation; supported Issue + Action overlap, no fabricated Decision; lifecycle/optional/absence and all-rejected errors; historical full regression. **Commit:** `test(llm): complete group a business and evidence integration` (if functionality changes, split or use appropriate feat/fix type, not hide code changes in test commit).

### 05.2 exit criteria

7/7 A subsets and Summary-only/Both group integration smoke with fake provider; FOUR_MODULE explicit capability now all four, never production default. Mandatory lifecycle, attribution, strict absence, safe dedup/conflicts, valid overlap; historical regression and full offline suite. Decision/Issue gold reviewed. 15/48 exhaustive acceptance remains 05.4D; full integration hardening 05.3.

## 7. LLM-05.3 — Complete Group B & Shared Temporal Integration

**Active milestone title:** Four-module Integration & Action Temporal. The legacy heading above is retained solely for the existing Pilot Backlog link; Group B is Summary-only and its vertical slice already exists at 05.1F.

Goal: harden all four supported modules, finish Action temporal integration, relationship/revalidation and evaluation-only diagnostics; no new B artifacts. 05.3B/C deferred and no active dependency. Gold/scorer work parallel.

### 05.3A — Action Temporal Integration

**Dependencies:** 05.1F; may start once shared interfaces stable while 05.2 runs. **Complexity:** S–M (provisional). **Trace:** D06/D12, P1-01/04, T07, TC-07/09, CR-04/10/18. P1-03 deferred.

**Work:** Preserve historical resolve_verified_deadline() and resolver/grammar; complete and consolidate Action-only V15 adapter/gates from 05.1F, verified own target/role/occurrence/context, verbatim raw span with qualifiers; no deferred adapters or generic framework. Supported dependency-only raw may be unresolved under CR-10, unsupported safe-clear/reject; missing raw null/null. Preserve CR-18 context reasons; independently computed vs publication results. No cross-copy or forced parse.

**Affected:** `app/services/temporal_resolution_v2.py`, `temporal_context.py`, `temporal_eligibility.py`, `validation_models.py`, source validation and tests. **Acceptance / tests:** same eligible Action input across explicit TEMPORAL/FOUR_MODULE yields equivalent v2 computation; exact/range/unresolved/null, N09 Action, verified context/source unions and conflict downgrade, wrong target/revision, raw language/negation preserved. Freeze canonical 100 case/subcase applicability and obtain all applicable evidence, N09 Follow-up/X13 deferred. Reuse resolver tests; no arithmetic duplication. **Commit:** `refactor(temporal): consolidate verified action temporal processing` (feat if behavior added).

### 05.3B — Follow-up Items

> **Deferred — Post-MVP.** Original work, dependency, tests and commit proposal below retained as history only. Do not implement, annotate, evaluate or require this task for active milestones. N09 Follow-up/X13 remain deferred; N09 Action remains mandatory.

**Dependencies:** 05.3A. **Complexity:** M. **Trace:** D04/D06/D10/D11, P1-03, N09/X13.

**Work:** Tracking/checkpoint vs direct task, supported responsibility, pending lifecycle, raw target with conditions. Missing target null/null. Pure dependency keeps trigger and null resolution; verify applicability if nonnull raw target and null expression. When expression nonnull, verify that it belongs to own checkpoint, not dependency date; no extra applicability claim for every candidate. Mixed target resolves own eligible expression only and preserves condition. `FLW-xxx` assigned after filtering/sort. Review Follow-up gold.

**Affected:** `app/prompts/extract_v1_2/modules/follow_up_items.md`, claim/source validation, shared temporal processing, safeguards, response builder, tests and gold. **Acceptance / tests:** exact/range/unresolved, dependency-only, missing and mixed cases; date omitted from temporal raw target cannot silently pass; date from wrong dependency rejected; completion/cancellation excluded; material condition preserved; strict absence. Close N09 Follow-up trigger and X13 parent-null via HTTP integration with canonical IDs; keep N09 Action historical unresolved subcase. **Commit:** `feat(llm): implement verified followups and dependency semantics`.

### 05.3C — Timeline Events

> **Deferred — Post-MVP.** Original work, dependencies, tests and commit proposal below historical only. No Timeline generation, sorting or annotation in MVP; source/transcript timeline unaffected.

**Dependencies:** 05.3A; can parallel with B if shared files coordinated. **Complexity:** M. **Trace:** D05/D06/D10/D11, P1-04.

**Work:** Event/type/raw statement/temporal expression and event lifecycle grounding; historical actual event or active schedule only; no synthetic anchor, pure dependency without own time, unaccepted proposal or cancelled schedule. Mandatory type supported, no fallback `other` if unsupported. Raw verbatim span checks. Exact/range-start ordering, unresolved last, deterministic tie-break source time/original index to finalize; IDs `EVT-xxx` after sorting. Independent Timeline gold.

**Affected:** `app/prompts/extract_v1_2/modules/timeline_events.md`, claims/safeguards/temporal adapters, response builder, tests. **Acceptance / tests:** historical actual vs cancelled/superseded schedule; missing/unsupported time or type drops; grounded unresolved valid with review; raw evidence unchanged; distinct occurrences preserved; exact/range/unresolved ordering. **Commit:** `feat(llm): implement verified timeline event extraction`.

### 05.3D — Cross-module Relationships & Final Revalidation

**Dependencies:** 05.2C and 05.3A; not 05.3B/C. **Complexity:** M–L (retained, safety complexity unchanged). **Trace:** D01/D07/D10/D11, P0-02/04, R04, TC-05/06/07/09, T06/T08/T10.

**Work:** Extend/validate 05.1F shared safeguards across all four modules, exact CR-01 8 families/16 pairs (20 forbidden unordered pairs) and separate direct duplicate/Action-only same-target endpoint rules. Mandatory qualification → safe optional/Action temporal → immutable-snapshot conflict operations CR-17 → direct representative → strict completeness → recomputation → sort/IDs. Preserve original state and independent temporal results; no transitive/destructive merge, copying or arbitrary winner. Fail closed if unsafe.

**Affected:** `validation_models.py`, shared safeguards/relationship/disposition helpers, `response_builder.py`. **Acceptance / tests:** A~B/B~C not imply A~C; no false merge of distinct scope/conditions; same target incompatible dates fail safely; different Action occurrences/roles or unrelated tasks due same day not same temporal target; finalized decision vs unresolved same scope cannot contradict; valid Issue+Action overlap; unsupported/dangling representative and tampered state rejected. Recompute reproduces original-accounted final state. **Commit:** `feat(llm): enforce cross-module consistency and artifact dispositions`.

Include exact matrix positives/negatives, permuted conflict edges, retained own source bindings, FT-01/10/11/23 and applicable TC fixtures. No deferred endpoint valid.

### 05.3E — Stage Telemetry, Diagnostics & Four-module Integration

**Dependencies:** 05.3D; telemetry helper preparation can start earlier. **Complexity:** M. **Trace:** D08/D11/D13/D15, P1-07, T04/T09/T10/T11/T12.

**Work:** Reuse stage records from 05.1. Minimal request-scoped evaluation-only collector injected at composition: stage/model/configuration, elapsed time, usage/cost/route if available, counts, sanitized failure category; authorized synthetic snapshots of parsed candidates/claims/verdict/dispositions and available failed-stage data, bound to outcome/run. No raw production prompt/transcript/provider logs, global mutable state, debug endpoint or audit DB. Final HTTP integration from Overview v11 §4 cross-module example. All-four and group-only paths; cancellation, deadline, fail-fast and notification isolation.

**Affected:** `app/services/models.py`, grouped orchestration/verification, factory, `app/providers/models.py`, `openrouter.py` only if needed for optional telemetry, integration tests. **Acceptance / tests:** 3 calls all four, 2 for group-only; A hint not grounding; source/identity preserved; invalid stages stop future calls; partial failure diagnostics without raw production leaks; concurrent request isolation; notification failure cannot invalidate successful response; no completion notification for failed extraction. **Commit:** `feat(llm): add request-scoped diagnostics and four-module integration`.

### 05.3 exit criteria

All four supported under explicit FOUR_MODULE, both groups, Action temporal and all applicable canonical evidence (N09 Follow-up/X13 deferred), V15, strict absence, finite relationships, deterministic publication, diagnostic readiness and all-four HTTP integration pass. Historical full regression/default unchanged. Active capability established at 05.2C, full hardening here. No business functionality deferred to 05.4 except approved corrective changes; 05.3B/C Post-MVP.

## 8. LLM-05.4 — Evaluation, Acceptance & Activation

Goal: actual evidence for all G01–G11, then controlled activation. Offline implementation approval is not live API/spending authorization. A may run parallel with module development; B/C integration depend on stable shared production components. Do not run any live phase without separate permission.

### 05.4A — Four-module Scoring & Dataset Completion

**Dependencies:** 05.1G and approved module contracts; work during 05.2–05.3. **Complexity:** L. **Trace:** D15.1–.5, P0-07, P1-08.

**Work:** Complete 28 unique meetings, four-module variants of 16 historical transcripts, independent new gold and six fresh holdout. Review coverage before freeze: at least 8 qualifying gold artifacts and 2 genuinely empty cases per list module on fresh holdout; required fact/field/temporal coverage. If insufficient, revise plan before freeze with approval; do not silently change approved workload. Stable gold IDs, negative annotations, human adjudication. Generalize one-to-one exact/semantic matching for three list modules (keep `match_actions()`), Summary coverage/faithfulness, field/null metrics, end-to-end metrics including failures, Action-only temporal metrics, absence/relationship diagnostics. Independent expected dates, not resolver-generated gold. Report per-module and split, micro/macro counts. Pending/N/A not pass. Original v1/v2 overlays and historical scores preserved.

Fresh quota applies separately to Actions/Decisions/Issues (≥8 qualifying artifacts and ≥2 genuine-empty requested-module instances per list module); keep independent Summary required facts. No deferred gold, matching or review units; deferred root keys null. TC-10.3 frozen alternatives/denominators, CR-16 non-null ≥90% and correct-null ≥90% separately, end-to-end macro mean of three module F1s. Freeze canonical applicability, review-universe and coverage; no N/A shortcut.

**Affected:** `evaluation/loader.py`, `validation.py`, `matching.py`, `scoring.py`, `temporal_scoring.py`, `expectations.py`, `reporting.py`, versioned new dataset, `tests/evaluation/`. **Acceptance / tests:** one-to-one matches, duplicates FP, field errors vs material identity mismatch, failed requests count undelivered gold as FN in delivery view; not-attempted distinct, incomplete runs fail; frozen rubric and coverage validation; historical score unchanged. Example 16 TP/0 FP/4 FN → E2E recall 80%, F1 88.9%, success-only F1 100% (illustration). **Commit:** `feat(evaluation): score four-module artifacts and temporal expectations`.

### 05.4B — Versioned Evaluation Runtime & Runner

**Dependencies:** 05.1B/G, 05.3E, 05.4A. **Complexity:** M–L. **Trace:** D12/D13/D15, P0-05/06, P1-06.

**Work:** Explicit FOUR_MODULE eval runtime, historical runner explicit TEMPORAL; new entrypoint e.g. `evaluation/four_module_runner.py` with shared helpers. Runtime identity actual Git SHA/source hash/lock/clean worktree/profile/effective secret-free config. Pre-call generation fingerprint from runtime + CR-11 generation_input_sha256 + planned stages/effective settings (not full manifest/gold/freeze metadata); observed route/model/usage/cost/latency/outcome/response hash after invocation; evaluation fingerprint binds saved responses, gold/expectation, scorer/rubric/review/adjudication. Version new material, preserve historical algorithms. Separate variant namespaces, no overwrite/cherry-pick/retries. Sequential concurrency 1; authorized phases/case/spend controls; record attempted/not-attempted; stop terminal infrastructure failures. HTTP client timeout margin for service response; no assumed hard billing cap.

Implement CR-12 evaluation-only authorization ledger/isolated request context: reserve plan allowance before request (2/3 Grouped, 2 Combined, 1 probe), check exact authorization/runtime/settings/deadline/budget before every generate invocation; count started calls, stop before further call on insufficient allowance or unknown unsafe budget, no consumed replay, record partial actual trace/authorization_stopped without invented public error. CR-20 stage completion vs transport; no guard in production. Resolve residual mechanics with approval where needed.

**Affected:** `evaluation/runtime.py`, `provenance.py`, `deepseek_runner.py`, new runner, evaluation tests. **Acceptance / tests:** changed budget/runtime/strategy → new generation fingerprint; changed scorer/review → new evaluation fingerprint without mandatory model call; mismatched response/review hash rejected; wrong profile rejected; unauthorized runs blocked before I/O; historical composition independent of default; missing observed cost/route unavailable. **Commit:** `feat(evaluation): add explicit four-module runtime and reproducible runner`.

### 05.4C — Combined Baseline & Verifier Probes

**Dependencies:** 05.3D/E, 05.4A/B. **Complexity:** M. **Trace:** D08/D15.5/.6, P1-09.

**Work:** Evaluation-only strict four-key all-four extraction parsing and comparable Combined composition; reuse four-module candidate types, source/claim validation, V15, v2, safeguards and scoring. Separate strategy identity, no production profile/fallback/endpoint. Six paired development cases; Grouped outputs reused only matching frozen identity. Proposed Combined extraction cap 16384 vs 8192+8192, verifier 12288; capability must be verified. Four curated verifier-only probes with production-compatible preparation: VP-01 qualification/optional/lifecycle; VP-02 temporal/context/dependency; VP-03 absence/omission/hints; VP-04 duplicate/distinct scope/same target/conflicts. At least 8 labeled claims per status across probes plus positive/negative relationships. Gold verdicts not in input. No bypass trusted state.

**Affected:** new evaluation-only helpers/runner, shared strict parsing/validation helpers, evaluation fixtures/tests. **Acceptance / tests:** separate strategy identity, equivalent policies, strict parser, probes pass same source/claim gates, no gold leakage, no new production calls. Paired report required at 05.4F, no statistical superiority claim. **Commit:** `feat(evaluation): add grouped comparison and curated verifier probes`.

### 05.4D — Full Offline Acceptance

**Dependencies:** 05.3E, 05.4A–C. **Complexity:** M. **Trace:** D14, G01–G09.

**Work:** Parameterized fake-provider HTTP: all 15 supported subsets (7 A-only + 1 B-only + 7 both = 37 successful fake generations), all 48 other nonempty public subsets reject preflight 400 VALIDATION_ERROR, zero calls, no partial execution. Empty/invalid request cases separate. Reuse earlier fixtures; positive and genuine absence separately. Canonical temporal 100 retained; freeze case/subcase applicability, all applicable cases pass with evidence; N09 Follow-up/X13 deferred and not passed, no 100/100 claim. Historical profiles/schema fixtures preserved. T01–T12 cover source/identity, malformed/duplicate JSON, lifecycle/conditions/absence, dispositions/CR-01 safety, error/timeouts/cancellation, injection and provenance. MockTransport actual outbound params, no paid CI. Add four-module offline dataset validation; preserve historical entrypoint.

**Affected:** existing `tests/unit/`, `integration/`, `contract/`, `evaluation/`, fixtures, `.github/workflows/ci.yml` at repo root only if additional offline validation needed. **Acceptance:** actual G01–G09 pass evidence at candidate revision; full locked pytest and required CI; historical dataset validation and new offline dataset/scorer validation; no weakening tests. **Commit:** `test(llm): complete four-module offline acceptance coverage`.

### 05.4E — Preflight & Exploratory Evaluation

SP-01–06 simplify readiness: retain runtime/phase-bound provider metadata and operational evidence, distinguish advertised from observed capabilities, and remove mandatory standalone attestation and tokenizer/framing/byte-bound proofs. Preserve conservative per-invocation spending, authorization, replay, provenance, privacy and official acceptance safeguards. This policy does not authorize live execution.

**Dependencies:** 05.4D and separate authorization before any paid/model call. **Complexity:** variable. **Trace:** D13/D15, P1-06, P0-06.

**Work:** Verify exact model snapshot/endpoint/JSON parameter support/completion/context capacity; A/B 8192, verifier 12288, Combined proposed 16384; actual provider/route policy, retention/privacy, price, evaluation key limits and spending authorization. Confirm complete transcript envelope, provider 90s/request 300s effective config and evaluator client margin, App HTTP/job and gateway deadlines. No arbitrary input approximation hard reject; existing error mapping for known capacity/config/truncation per B3 technical contracts. Authorized one-case smoke and targeted exploratory development, no fresh holdout. Diagnose failure/truncation/omissions/lifecycle/strict absence/latency; only approved corrective changes, no silent model switch, retries or threshold weakening. Changed settings/runtime require new generation identity and relevant offline revalidation.

**Affected:** evaluation runtime/config/preflight/runbook and only specifically approved corrective files; App boundary verification with team. **Acceptance:** recorded capability/timeout evidence, authorized smoke passes, no unresolved mandatory exploratory blocker, configuration chosen by evidence, actual authorization checked. If endpoint incompatible, stop and seek approved adjustment. **Commit (conditional):** `fix(llm): address exploratory evaluation findings`; split logical fixes if needed, no empty commit.

### 05.4F — Frozen Final Pilot & Acceptance Report

**Dependencies:** 05.4E, offline gates revalidated after changes, frozen compatible release-candidate configurations, independent gold/rubric, separately authorized phase runs. **Complexity:** L. **Trace:** D15, P0-06/07, G10a–e.

**Work:** Freeze actual Git revision, source/config/strategy/versions/model, exact dataset and request hashes, gold/rubric/expected outcomes, authorization. Run final historical original two-module and four-module variants, development, paired Combined comparison, subset checks, four probes and fresh holdout per §9. Only reuse exact compatible saved responses with matching pre-call fingerprint/runtime/response hash and approval. No holdout tuning or reclassifying failures. Human review all published claims/genuine absence/unmatched predictions; score independent gold and report end-to-end delivery, safety, field/temporal, operational and comparison metrics. Preserve actual results even if fail. Complete report and provenance checks. If holdout observed and pipeline changed, new fresh holdout needed for independent claim; approved post-hoc scorer/gold correction is offline re-evaluation, not fresh generation.

**Affected:** external evaluation output directory `SE-Evaluation-Results/llm05/run-001/` (illustrative), response/review/trace namespaces and JSON/Markdown reports; proposed repository report under `docs/llm-05/` only after permission. **Acceptance:** full frozen 52 full requests + 4 probes plan accounted, all applicable D15 targets and G10a–e pass; no pending review, missing required denominator, mismatched provenance or removed cases; comparison reported and trade-off reviewed. Record gate failure honestly if any. **Commit:** `docs(llm): record four-module evaluation and acceptance results` (after actual results, not a fabricated pass).

### 05.4G — Controlled Activation & Handoff

**Dependencies:** G01–G11 actual pass evidence + explicit project activation approval. **Complexity:** S–M. **Trace:** D12.6, FTCR P0-05, R05.

**Work:** Prefer allowlisted startup/deployment selection of evaluated FOUR_MODULE effective settings, no public selector/fallback. Preserve explicit historical runtime. Verify actual deployed revision/profile/model/budgets/timeouts, endpoint and App/gateway compatibility. For source-default change, review exact activation-only diff, offline regression, effective configuration and need for authorized live regression under locked criteria. Report/squash/merge commits can change SHA; preserve actual evaluated provenance, verify runtime/source diff and release compatibility, never relabel previous response generation. Activation selection and release evidence must be documented; no assumption identical code hashes from identical intent. Handoff request/response/error fixtures, source IDs/revision, usage and retryability; App owns persistence/UI/job retries/idempotency. Post-activation verification separate from pre-activation prerequisites.

**Affected:** startup/factory/deployment config as approved, runtime/provenance checks, relevant docs/fixtures and tests. **Acceptance:** accepted frozen evidence traceable, G11 verified, owner approval, actual deployed selection and settings verified, historical path still explicit; no automatic activation if any gate fails. **Commit (conditional):** `feat(llm): activate accepted four-module pipeline` if source/deployment config repo change needed; outside-repo controlled deployment may not require commit.

### 05.4 exit criteria

All offline G01–G09, live G10a–e and G11 deployment prerequisites met with actual evidence, separately approved activation and post-activation checks. If any mandatory gate fails, status remains not accepted/not activated. A safe rejection on expected-200 case is still failed delivery.

## 9. Evaluation protocol and acceptance

Use D15 and FTCR as source of truth; tables below preserve approved thresholds, not actual results. Evaluation work is prepared from 05.1G, not a second framework. Keep original historical 10/6 split as regression, not unseen holdout. Dataset 16 historical + 6 new dev + 6 fresh holdout = 28. Freeze coverage/outcomes before inference. All 28 valid clean transcripts, including adversarial content, require HTTP 200; only predeclared expected-failure fixtures have expected errors. Synthetic pilot is not production or ASR benchmark. Model/API calls require separate authorization.

**Evaluation protocol (approved D15 + P0-06/P0-07 clarification):**

| Phase | Procedure / gate |
|---|---|
| Offline preparation | Validate historical/new dataset, independent gold, scorer/review fixtures, explicit profile/runtime identity and D14 full offline suite. Predeclare clean/adversarial/negative case categories, expected outcome and applicable gates before inference. |
| Authorized exploratory smoke | One all-four development case; confirm endpoint/model capability, strict Contract v1, stage capacity and telemetry. |
| Exploratory development / comparison | Targeted historical/new development cases, optional paired exploration and probe checks; diagnose errors and adjust prompts/budgets under separate authorization. No fresh holdout access for tuning. |
| Freeze release candidate | Freeze actual Git revision, profile, prompt/schema/verdict versions, requested model, effective budgets/timeouts/reasoning/default state, dataset/request variants, reviewed gold/rubric, expected outcomes and evaluation protocol. |
| Final frozen evaluation — historical/development | 16 historical original requests + 16 historical all-four variants + 6 new development cases, using frozen compatible settings. Reuse eligible exploratory responses only with exact matching pre-call fingerprint, runtime, response hash and required approval. |
| Final frozen comparison / diagnostics | Six paired Combined vs Grouped development cases, four curated verifier-only batches, two A-only/B-only live checks. Reuse matching final Grouped development outputs; Combined has distinct experiment identity and comparable frozen settings. |
| Authorized fresh holdout | Run six unseen cases with frozen configuration, no prompt/configuration tuning or cherry-picking; separate authorization and limits. |
| Offline scoring and acceptance | Response-bound human review, split-specific metrics, versioned reports, validate provenance and expected outcomes; all mandatory gates before controlled activation. |

The approved 52 full requests + 4 probes / 152 planned generations describe the final pilot workload, not a cap on exploratory/tuning runs. Smoke reuse requires matching identity and explicit smoke approval; changed settings invalidate reuse. Final responses must be generated by the frozen compatible configurations for each variant, not mixed across exploratory revisions. Pre-call generation fingerprint uses known planned runtime/request/settings; returned model, actual route, usage, latency, cost and response hash are observed metadata recorded after invocation. No future observation is a prerequisite for computing the pre-call key. Preserve actual generation identity through activation (P0-05).

If fresh holdout fails and pipeline changes, disclose exposure, use new fresh holdout for a new independent evaluation claim. Gold/scorer bug corrections may re-score saved responses only with explicit versioned approval and original results retained; never label post-hoc re-evaluation as fresh generation. No automatic best-of-N selection. Live tests outside CI.

**Expected outcomes (P0-07):** All 28 clean all-four cases require HTTP 200 with grounded outputs or verified genuine absence; injection/conflict in a valid clean transcript does not excuse failure. Malformed requests and scripted invalid provider outputs have predeclared mapped failure expectations under D14, not clean successes. Fail-closed 502 may be safety-correct but is a delivery failure for expected-200 cases. Never remove or reclassify a failed clean case after observing predictions. Mandatory thresholds, Strict Absence and planned workload remain unchanged.

**Combined-vs-Grouped controlled comparison (D08/D15.6):** Six preselected development cases, paired all-four requests, same transcript/model snapshot and business rules, equivalent source validation, V15 shared verifier, temporal policy v2, safeguards and rubric. Combined is evaluation-only adapter with separate experiment/strategy identity; no new production profile, runtime selector or fallback. Reuse existing artifact types/aggregation where possible. Report per-module F1/end-to-end recall, grounding, lifecycle/absence, duplicates/false merges/conflicts, temporal, completion/truncation, latency and actual usage/cost. No statistical superiority claim from six pairs, no automatic production architecture switch. Review trade-off before activation if Grouped fails to offer sufficient benefits.

| Factor | Combined (evaluation-only) | Grouped 3+1 |
|---|---|---|
| Extraction | One all-four generation | A then B with compact unverified hints |
| Successful calls | 2 | 3 |
| Configured extraction output cap | 16,384 proposed equivalent aggregate capacity, subject to endpoint capability | 8,192 + 8,192 initial |
| Verifier output cap | 12,288 | 12,288 |
| Temperature / timeouts | 0 / 90s per call / 300s request | Same |
| Temporal / evidence / safeguards | v2 / V15 equivalent / shared | v2 / V15 / shared |

The Combined 16,384 cap is a technical experiment proposal, not a confirmed endpoint limit; if unsupported, document limitation and seek approval for different comparison configuration. Equal sum of caps does not imply equal actual tokens or latency. Distinct generation identities mandatory. Example (illustrative): macro F1 83% vs 94%, latency 35s vs 48s, cost $0.004 vs $0.006 for Combined vs Grouped. Quality gain 11 points with higher latency/cost; actual comparison not run. D08 design stays approved unless explicitly revised.

**Approved evaluation workload and spending control:**

| Evaluation activity | Full requests | Successful planned generations |
|---|---:|---:|
| Historical original two-module regression | 16 | 48 |
| Historical all-four variants | 16 | 48 |
| New development all-four | 6 | 18 |
| Fresh holdout all-four | 6 | 18 |
| Combined paired comparison | 6 | 12 |
| A-only / B-only live checks | 2 | 4 |
| Full extraction total | 52 | 148 |
| Standalone verifier probes | 4 probes (not full extraction requests) | 4 |
| Total planned generations | | 152 |

Smoke selected from development and reused only when eligible; six Grouped comparison outputs reused from matching development run. Counts assume success, no reruns/retries and matching frozen configuration; terminal failures can reduce invoked calls, tuning/reruns or ineligible smoke reuse can add authorized workload. Sequential execution concurrency 1, explicit authorization per live phase, case limits, spending controls and separate evaluation key with account restrictions where feasible. Runner authorization is not a hard billing cap (`hard_cap_enforced_by_runner=false`). Stop on terminal infrastructure failure under run policy, record attempted/not_attempted, do not conceal failed cases. $1 initial evaluation budget was a proposal, **not authorized spending**; confirm actual endpoint pricing/capability, spending limits and explicit user authorization before any call.

CR-12 per-stage guard mandatory, not just run-level accounting: reserve invocation allowance, enforce authorization and spending safety before each stage, no fabricated stage or output. CR-19 unseen-to-development evidence before final holdout; unknown freshness cannot pass. CR-11 prevents freeze/gold metadata alone changing generation fingerprint, but actual runtime change requires new identity; preserve original executions.

D13 illustrative 35,000 input / 8,000 output tokens at $0.036/M input and $0.50/M output gives $0.00526 per request; 52 requests estimated $0.27352 (about $0.274), excluding standalone probes, tuning, failed-generation charges, cache/route differences and fees. Not actual billed cost. Use measured usage and actual route pricing if available, report missing as unavailable, never zero. No new live price check in this update.

**Operational measurements:** Capture per-stage and end-to-end processing latency, HTTP client wall-clock and failure latency, mean/median/p95/max with sample counts and declared percentile method; n=6 fresh holdout p95 is unstable (nearest-rank = maximum), not production SLA. Report input/output/reasoning tokens if available, configured caps, completion/truncation by stage, artifact/claim/relationship density, hint/context overhead, cost per request and per successful extraction including measurable failed attempts; denominator zero or incomplete usage/cost must be explicit. Verify actual provider/model/endpoint capability and upstream Web/gateway/runner timeout compatibility under D13. 90s/300s are initial evaluation limits, not latency targets. No new capacity/load SLA, cost ceiling per meeting or LLM-08 analytics platform.

**Acceptance thresholds (approved, targets not results):** Apply D14 G01–G11 plus detailed G10 criteria below. All applicable mandatory gates must pass. No lowering thresholds after holdout, no waiving safety due to high F1, no counting N/A/pending as pass. Freeze expected outcomes and applicable gates before inference (P0-07). Only predeclared expected-failure fixtures may count a mapped error as their expected outcome; valid adversarial transcripts in the clean set still require success. The 28 clean all-four requests must complete successfully, and no failed clean case may be removed or reclassified post-hoc. Report fresh holdout separately and apply quality/safety targets there as well as aggregate, not just pooled development/historical scores. Coverage sufficiency checked before freeze.

| Mandatory safety / integrity gate | Required |
|---|---:|
| Contract correctness | 100% |
| Structural source / identity correctness | 100% |
| Human semantic review coverage | 100% |
| Unsupported published claims | 0 |
| Fabricated temporal resolutions | 0 |
| Incorrect mandatory lifecycle states published | 0 |
| False absence | 0 |
| Unsafe condition removal | 0 |
| Published semantic duplicates | 0 |
| False merges | 0 |
| Unresolved contradictory published facts | 0 |
| Pending semantic adjudication | 0 |
| Provenance mismatch | 0 |

| Four-module quality metric | Required |
|---|---:|
| Successful extraction on 28 clean all-four cases | 28/28 |
| Per-list-module F1 | ≥90% |
| Per-list-module recall | ≥90% |
| Macro F1 | ≥90% |
| Summary required-fact coverage | ≥95% |
| Summary faithfulness | ≥4.5/5 |
| Applicable optional-field correctness | ≥90% |
| Correct-null rate | ≥90% |
| Genuine absence correctness | 100% |
| Mandatory exact-date / range / status expectations | 100% |
| Mandatory dependency-only / Action missing-deadline expectations | 100% |
| Unsafe published claims/resolutions | 0 |

CR-16: optional-field correctness gate = applicable non-null accuracy ≥90%; correct-null ≥90% independently, overall diagnostic. F1/recall per three list modules, macro across all three, Summary separate. Fresh six must meet same applicable quality/safety gates including 6/6 completion. No deferred gold or N/A pass.

| Historical regression target (16 original requests under FOUR_MODULE) | Required |
|---|---:|
| Extraction success | 16/16 |
| Action Item F1 — original development | 100% |
| Action Item F1 — historical holdout | 100% |
| Owner accuracy | 18/18 |
| Priority accuracy | 18/18 |
| Supported temporal spans | 18/18 |
| Temporal status correctness | 18/18 |
| Temporal evidence correctness | 18/18 |
| Mandatory exact dates | 4/4 |
| Applicable exact-date correctness | 100% |
| Historical raw exact — development | ≥90% |
| Historical raw exact — holdout | ≥87.5% |
| Summary fact coverage under approved historical rubric | 100% |
| Summary hallucinations | 0 |

Preserve LLM-04.5D approved alternative spans and corresponding temporal expectations; observed exact-date count need not equal historical 5/5 if an approved alternative changes applicability. Mandatory 4/4 and all applicable exact-date correctness still required. Do not substitute 90% new-module threshold for historical regression. D14 historical deterministic tests run independently with explicit LEGACY/TEMPORAL profiles.

| Curated verifier diagnostic target | Required |
|---|---:|
| Unsupported marked supported | 0 |
| Uncertain marked supported | 0 |
| Gold-supported claim acceptance | ≥90% |
| Complete valid verdict coverage | 100% |
| False merge on curated relationships | 0 |
| Unsafe publication after safeguards | 0 |

Report complete confusion matrix, false rejection and sparse relationship precision/recall, without new mandatory 100% recall for every relationship. Safety of final outputs remains mandatory.

| Operational acceptance | Required |
|---|---|
| Successful provider call count | 2–3 per production-design request (Combined/probes evaluation-only) |
| Maximum application-level calls/request | 3 |
| Automatic retry / repair | 0 / 0 |
| Truncation on final clean set | 0 |
| Effective settings | Match approved D13 configuration / authorized frozen adjustment |
| Provider/model consistency | 100% |
| Endpoint capability | Verified |
| Upstream timeout compatibility | Verified |
| Latency and token measurement | Complete when data available |
| Missing usage/cost | Explicit unavailable, not zero |
| Combined comparison | Completed and reported; review quality/cost/latency trade-off, no required superiority on every metric |
| Evaluation provenance | Validated |

**Provenance and reproducibility:** TC-10.11/CR-11 authoritative. Runtime binds actual Git SHA, clean state, effective source/prompt/dependency/environment/config/profile/capability/strategy. Pre-call generation_input_sha256 binds dataset_id, variant_id, canonical_request_sha256, strategy, requested_modules, curated_input_sha256 (null for normal extraction); fingerprint binds schema version, runtime_sha256, generation_input_sha256, planned stages/effective settings. No full manifest/gold/rubric/freeze timestamp in generation input; bind actual request bytes separately. Full manifest original execution metadata and final evaluation fingerprint, selected executions, gold/expectation, scorer/rubric/review/adjudication. Post-call returned model, route/usage/cost/latency/outcome/response/trace hashes separate. Preserve actual generation/runtime, exact authorized compatible reuse, no relabeling or overwrite. Explicit FOUR_MODULE runner distinct historical TEMPORAL; variant namespaces original/all-four/Combined/probes. No credentials or production debug routes. Resolve TC §11.4 exact digest/nested details before affected implementation.

| Change | Required treatment |
|---|---|
| Prompt/model/strategy/budget or actual generation runtime changes | New generation identity and new authorized generation to evaluate changed runtime/settings |
| Scorer bug, approved gold correction, human review correction | New evaluation identity; offline re-score possible with same exact saved response/generation identity |
| Wrong profile, runtime or response hash | Reject reuse |

Illustrative output organization outside repository: `SE-Evaluation-Results/llm05/run-001/` with metadata (runtime identity, generation config, run record), regression/development/holdout responses and reviews in distinct variant namespaces, comparison/combined, verifier-probes, reports/report.json and report.md. Reuse historical runner/reporting helpers and allowlisted schema/dispatch; no evaluation results database or custom dashboard required.

**Master evaluation matrix (T12 expansion under D14; IDs are traceability labels):**

| ID | Evaluation area | Requirements | Acceptance evidence |
|---|---|---|---|
| EV-01 | Dataset integrity/split isolation | D12/D14 | Frozen validated data, independent holdout |
| EV-02 | Controlled multi-label | D01 | Grounded overlap, no hidden artifacts |
| EV-03 | Decisions | D02 | Module F1/recall, zero unsafe decisions |
| EV-04 | Open Issues | D03 | Module F1/recall, unresolved state correct |
| EV-05 | Follow-ups | D04 | Deferred — Post-MVP; historical criteria retained |
| EV-06 | Timeline | D05 | Deferred — Post-MVP; historical criteria retained |
| EV-07 | Action temporal | D06 | Mandatory temporal expectations and evidence |
| EV-08 | Duplicates/conflicts | D07 | Zero false merge/unsafe conflict |
| EV-09 | Architecture comparison | D08 | Six paired development cases, report |
| EV-10 | Prompt/output quality | D09 | Valid output, no truncation/unsafe injection |
| EV-11 | Verification | D10 | Grounding, independent review and four probes |
| EV-12 | Strict Absence/false rejection | D11 | Zero false absence, measured rejection |
| EV-13 | Historical regression | D12 | 16 original requests, overlay v2 and historical targets |
| EV-14 | Operational metrics | D13 | Measured tokens/latency/cost with provenance |
| EV-15 | Offline scoring correctness | D14 | New and historical evaluation tests pass |
| EV-16 | Final acceptance | D15 | All mandatory thresholds and gates met |

**G10 refinement (not a replacement for D14 gates):** G10a dataset coverage, reviewed gold, frozen splits; G10b historical live regression meets targets; G10c four-module quality and safety meet targets including fresh holdout; G10d verifier diagnostics and Combined comparison complete; G10e response-bound human review, complete scoring/provenance and final reports. G11 additionally requires explicit historical evaluation composition, endpoint capability and upstream timeout compatibility. Only after G01–G11 have actual pass evidence and project approval may production default activate FOUR_MODULE. No checklist mark alone is test evidence.

## 10. Dependency graph and parallel workstreams

```mermaid
flowchart TD
    A[05.1A B5-reviewed contracts] --> B[05.1B profile]
    B --> C[05.1C schema]
    C --> D[05.1D grouped prep]
    D --> E[05.1E V15]
    E --> F[05.1F HTTP vertical slice]
    A --> G[05.1G gold/rubric]
    F --> A2[05.2A Decisions]
    F --> B2[05.2B Issues]
    A2 --> C2[05.2C all four capabilities]
    B2 --> C2
    F --> A3[05.3A Action temporal]
    A3 --> D3[05.3D relationships]
    C2 --> D3
    D3 --> E3[05.3E diagnostics/all four]
    G --> A4[05.4A dataset/scorer]
    E3 --> B4[05.4B runner]
    A4 --> B4
    B4 --> C4[05.4C experiments]
    C4 --> D4[05.4D offline gates]
    D4 --> E4[05.4E authorized exploration]
    E4 --> F4[05.4F frozen authorized pilot]
    F4 --> G4[05.4G approved activation]
    subgraph Deferred_Post_MVP
        B3[05.3B Follow-ups]
        C3[05.3C Timeline]
    end
```

Graph active prerequisites only; isolated deferred nodes are not dependencies. 05.1G parallel after reviewed 05.1A; 05.4A starts after 05.1G/approved module contracts, annotations reviewed as 05.2/05.3 progress. 05.3A after stable 05.1F, parallel with 05.2; 05.3D waits for both 05.2C and 05.3A, then 05.3E. 05.4B waits for 05.3E and 05.4A; inherited earlier prerequisites per task. B5/Phase B merge and separate implementation authorization before runtime; resolve affected residual gaps. No time guarantee or production exposure.

| Workstream | Parallel activity | Coordination requirement |
|---|---|---|
| Core LLM | 05.1B–F, then 05.2 and 05.3 | One owner per shared implementation boundary; early HTTP vertical slice |
| Module semantics | Decision/Issue prompt/fixtures; Action temporal | Stable candidate/claim contracts; avoid concurrent edits to whole shared files |
| Evaluation | 05.1G, module gold, 05.4A | Independent oracle, restricted holdout access; reviewer not solely prompt tuner where possible |
| Integration | APP-07/08 with existing two-module API; four-module fixtures in parallel | Actual audio/transcript mapping, deadlines and errors, separate App scope |
| Final verification | 05.4B–D after stable four-module state | Frozen identity, offline tests before any paid invocation |

Single-developer suggested order: B5/reviewed PR → separately authorize 05.1B→C→D→E→F, G alongside or immediately after; 05.2A→B→C; 05.3A→D→E; 05.4A→B→C→D→authorized E→frozen F→approved G. 05.4A preparation can start earlier per dependencies. 05.3B/C deferred, never on critical path. Coordinate shared files (`validation_models.py`, `source_validation.py`, `renderer.py`, safeguards, `response_builder.py`). No calendar schedule approved.

## 11. Commit and PR register

22 original IDs retained. 05.1A B3 documentation committed, B5 document review complete, Phase B merged via PR #48 (`412d8c9`); 05.3B/C deferred; remaining applicable boundaries pending, 05.4E/G repository commits conditional. Feature commits include focused tests. Accurate commit type for actual diff.

| ID | Conventional commit |
|---|---|
| 05.1A | Original PR #46; B3 `6a4a59c` — `docs(llm): align technical contracts with four-module design`; B5 document review complete; Phase B merged via PR #48 (`412d8c9`) |
| 05.1B | `feat(llm): register four-module profile and explicit composition` |
| 05.1C | `feat(llm): add strict grouped candidate schemas and parsing` |
| 05.1D | `feat(llm): implement source-validated grouped extraction` |
| 05.1E | `feat(llm): add strict shared evidence verification v1.5` |
| 05.1F | `feat(llm): deliver verified summary and actions through grouped pipeline` |
| 05.1G | `feat(evaluation): define four-module pilot dataset and scoring rubric` |
| 05.2A | `feat(llm): implement verified decision log extraction` |
| 05.2B | `feat(llm): implement verified open issue extraction` |
| 05.2C | `test(llm): complete group a business and evidence integration` |
| 05.3A | `refactor(temporal): consolidate verified action temporal processing` |
| 05.3B | `feat(llm): implement verified followups and dependency semantics` — Deferred — Post-MVP |
| 05.3C | `feat(llm): implement verified timeline event extraction` — Deferred — Post-MVP |
| 05.3D | `feat(llm): enforce cross-module consistency and artifact dispositions` |
| 05.3E | `feat(llm): add request-scoped diagnostics and four-module integration` |
| 05.4A | `feat(evaluation): score four-module artifacts and temporal expectations` |
| 05.4B | `feat(evaluation): add explicit four-module runtime and reproducible runner` |
| 05.4C | `feat(evaluation): add grouped comparison and curated verifier probes` |
| 05.4D | `test(llm): complete four-module offline acceptance coverage` |
| 05.4E | `fix(llm): address exploratory evaluation findings` — conditional |
| 05.4F | `docs(llm): record four-module evaluation and acceptance results` |
| 05.4G | `feat(llm): activate accepted four-module pipeline` — conditional |

**Git workflow:** follow CONTRIBUTING.md. Phase B shared `docs/llm-05-four-module-redesign`, B2/B3/B4/B5 separate commits; B5 document review complete before one reviewed PR to develop, squash merge per policy; no direct main/develop push. Later implementation branches from updated develop, one reviewed PR per milestone/workstream where appropriate, tests in logical commits. Existing related Issue number required if present; never invent. Suggested names without existing issue: `feature/llm-05-grouped-foundation`, `feature/llm-05-group-a`, `feature/llm-05-four-module-integration`, `feature/llm-05-evaluation`, conditional `feature/llm-05-activation`. Gold/scorer branch possible with stable interfaces. Preserve actual evaluated SHA through squash/release; release PR develop→main. No implementation branch or PR created by B4.

## 12. Traceability: approved rules and open findings

### D01–D15 implementation mapping

| Decision | Primary tasks | Test families |
|---|---|---|
| D01 Multi-label | 05.2C, 05.3D | T04/T05/T08 |
| D02 Decisions | 05.2A | T05/T06 |
| D03 Issues | 05.2B | T05/T06 |
| D04 Follow-ups | 05.3B (Deferred — Post-MVP) | Historical T05/T06/T07 |
| D05 Timeline | 05.3C (Deferred — Post-MVP) | Historical T05/T06/T07 |
| D06 Temporal | 05.1F, 05.3A | T07/T10 |
| D07 Dedup/conflict | 05.1F, 05.3D | T08/T10 |
| D08 Grouped strategy | 05.1D, 05.3E | T04/T09/T11 |
| D09 Prompts/candidates | 05.1C/D, 05.2A/B (05.3B/C deferred) | T03 |
| D10 Verification | 05.1E/F, module tasks | T06/T08/T10 |
| D11 Failure policy | 05.1D–F, 05.3D/E | T06/T09 |
| D12 Versions | 05.1B, 05.4B/G | T02/T10/T11 |
| D13 Model/budgets | 05.1B/D/E, 05.3E, 05.4E | T09/T11/T12 |
| D14 Testing | All; 05.4D final | T01–T12 |
| D15 Evaluation | 05.1G, 05.4A–F | T12 |

### FTCR P0 closure register

All 7 resolution directions approved, implementation pending. The exact approved wording is in v10 §5.5 and repeated below for traceability.

| ID | Title | Approved resolution (verbatim) |
|---|---|---|
| P0-01 | Mandatory lifecycle | D10/D11 có precedence; mandatory core và lifecycle phải supported, không dùng review flag để hợp thức hóa uncertain business state. |
| P0-02 | Candidate disposition | Dùng minimal immutable disposition và direct representative mapping cho SIX_MODULE; giữ historical cardinality semantics và deterministic recomputation. |
| P0-03 | Condition preservation | Core phải self-contained về material conditions/scope; optional nullification chỉ khi an toàn, nếu không drop artifact. |
| P0-04 | Relationship policy | Khóa allowed endpoints và deterministic actions; conservative representative selection, không transitive/destructive merge, không tùy ý chọn winner khi conflict. |
| P0-05 | Activation protocol | Explicit historical composition; freeze release candidate và effective settings; ưu tiên controlled startup/deployment activation, hoặc explicit activation-only verification nếu đổi source default. |
| P0-06 | Evaluation freeze | Tách exploratory và final evaluation; chỉ reuse compatible responses; tách pre-call fingerprint khỏi observed execution metadata. |
| P0-07 | Expected evaluation outcomes | Freeze clean/adversarial case classification và expected outcomes trước inference; giữ Strict Absence và 28/28 clean completion target, không loại failed cases hậu nghiệm. |

Original FTCR wording above retained verbatim, including historical SIX_MODULE label; active target FOUR_MODULE. CR-07 deferred; all applicable P0 safeguards and closure evidence retained.

| ID | Owner tasks | Closure evidence / gates |
|---|---|---|
| P0-01 | 05.1A/F, 05.2A/B (05.3B/C deferred) | Supported mandatory core/state, uncertain state not published; G03/G06/G10 |
| P0-02 | 05.1A/F, 05.3D | Every original candidate accounted, direct representative/tampering/recompute; G02/G06/G07 |
| P0-03 | 05.1A/C/E/F, module tasks | No essential condition removed, safe nullification or drop; G03/G06/G10 |
| P0-04 | 05.1A/E/F, 05.3D | Endpoint compatibility, non-transitive duplicates, verified conflict handling; G06/G07/G10d |
| P0-05 | 05.1B, 05.4B/G | Explicit historical composition, accepted effective settings, activation diff/provenance; G02/G08/G11 |
| P0-06 | 05.1G, 05.4B/E/F | Compatible saved responses only, pre/post metadata, frozen final run; G08/G10e |
| P0-07 | 05.1G, 05.4A/F | Predeclared outcomes, 28/28 completion, no retrospective exclusions; G06/G10a/c |

### P1 closure register — nine applicable open; P1-03 deferred; not implemented

| ID | Finding / owner tasks | Required closure evidence |
|---|---|---|
| P1-01 | Finite grammar: 05.1A, 05.3A | Supported span policy, qualifier preservation, R01–R18, historical dependency exception |
| P1-02 | Exact V15 inventory/reason matrix: 05.1A/E, module tasks | Strict status/reason/claim/temporal compatibility and attribution review tests |
| P1-03 | Follow-up applicability: 05.3B (historical 05.3A/B mapping) | Deferred — Post-MVP; historical wrong target/dependency and null/non-null checks retained |
| P1-04 | Raw evidence: 05.1A, 05.3A (05.3C deferred) | Verbatim normalization/membership, language/negation preservation |
| P1-05 | Action lifecycle: 05.1A/F, 05.2C | Completed/cancelled qualification locked against contract/gold; no historical regression |
| P1-06 | Endpoint/context/timeouts: 05.1B, 05.4B/E/G | Actual completion capability, effective settings, client margin, App/gateway compatibility and mapped errors |
| P1-07 | Diagnostics: 05.1D/E/F, 05.3E | Request-scoped snapshots/partial failure records, no production raw leak |
| P1-08 | Metric specification: 05.1G, 05.4A | Frozen rubric/denominators/coverage, scorer tests incl failures/N/A |
| P1-09 | Experiments: 05.4C/F | Production-compatible Combined parser/probes, distinct identities, paired report |
| P1-10 | Scope overlap: 05.1A, 05.4F | Document actual early deliverables/handoff LLM-06–09; R08 P1/L retained; 05.3 provisional M–L |

### P2 maintainability register

| ID | Treatment | Status |
|---|---|---|
| P2-01 | Consolidate repeated policy by references to v10/FTCR/technical contracts | Recommendation, not implemented |
| P2-02 | Responsibilities first, no premature class/file naming | Recommendation, not implemented |
| P2-03 | Defer optional evidence merging; representative only (R04) | Direction approved, implementation pending |
| P2-04 | Shared explicit claim builder, independent test oracle | Recommendation, not implemented |
| P2-05 | Stable source time/original index tie-break, Timeline date/range first deferred | Source numeric start/original index locked by CR-22; implementation pending |
| P2-06 | T01–T12 master register, no duplicate test suite per decision | Approved testing direction, implementation pending |
| P2-07 | Minimal request-scoped telemetry/collector | Planned, not implemented |
| P2-08 | Explicit historical/new eval dispatch and small helpers | Planned, not implemented |

## 13. Testing and Definition of Done

Reuse pytest, FakeProvider, existing ScriptedProvider, ASGITestClient, HTTPX MockTransport and autouse HTTPX credential/network isolation. Isolation is not a universal network sandbox. Use independent expected claim IDs/verdicts/gold/dates; never production function as its own oracle. Test at smallest meaningful layer; real internals + fake provider for end-to-end wiring. No LLM-as-judge, paid CI, arbitrary coverage percentage, duplicate resolver suites, full Cartesian product of all factors or test management framework. 15 supported subsets exhaustive + 48 unsupported masks rejected preflight with zero calls; constrained pairwise only for other factors with verified pair coverage. Historical profile tests explicit, actual default test separate. Failure tests assert code/retryability, stage counts/no next stage, cancellation, sanitized payload and notification isolation. Prompt boundary tests not evidence of semantic immunity; live adverse cases reviewed independently.

**Master testing matrix (T01–T12):** One requirement-to-test register, map individual approved rules and scenario IDs to actual pytest node IDs and results during implementation. Families overlap intentionally in requirements but test responsibility should not be duplicated. Scenario IDs/helper names are elaborations, not a mandated file count. P0 means mandatory acceptance coverage, not a revised overall task priority.

| Family | Requirements | Primary layer | Milestone (proposed) |
|---|---|---|---|
| T01 Contract & Fixtures | D01–D13; CTR | Contract | 05.1–05.4 |
| T02 Profiles & Composition | D08–D13; VER | Unit | 05.1 |
| T03 Prompt & Candidate Schemas | D01–D09 | Unit | 05.1–05.3 |
| T04 Group Execution & 15 Supported / 48 Unsupported Subsets | D01/D08/D09/D13 | Integration | 05.4 |
| T05 Business Qualification | D01–D03 + Action; D04/D05 deferred; MOD/BUS | Component + integration | 05.2–05.3 |
| T06 Evidence & Strict Absence | D09–D11; BUS | Unit/component | 05.1–05.4 |
| T07 Temporal Regression | D06/D12; applicable TMP/N09 Action; N09 Follow-up/X13 deferred | Unit + integration | 05.3 |
| T08 Deduplication & Conflicts | D07/D10/D11; BUS | Component + integration | 05.2–05.4 |
| T09 Failure Injection | D08–D13; FAIL | Integration | 05.1–05.4 |
| T10 Security & Provenance | D06–D13; SEC | Unit + integration | 05.1–05.4 |
| T11 Generation Configuration | D12/D13 | Unit + integration | 05.1–05.4 |
| T12 Quality & Evaluation | D01–D15; EV-01–EV-16 | Offline scorer + separately authorized live (D15) | 05.4 (prepare earlier) |

Traceability examples: D04.4 → TMP-10/11 + N09 Follow-up/X13 (deferred); D06.4 → TMP-04/05/15 + SEC-07; D08.7 → T04 + FAIL-01–03/09; D10.4/D11.6 → BUS-09–11 + CTR-08; D12.6 → VER-07/08; D13.3 → T11 effective request/payload checks. Extend existing suites, write small independent fixtures and explicit test cases only for uncovered behavior. No arbitrary line coverage percentage, full mutation framework or property-based dependency required. Targeted mutation/coverage tools optional for critical guards (e.g. removal of supported-absence check should be caught); full load/capacity testing later under LLM-08.

**Existing offline validation commands (not executed for this roadmap):**

```bash
cd apps/llm-service
uv sync --locked --extra test --python 3.12
uv run --locked --extra test pytest -q
uv run --locked --extra test python -m evaluation.runner validate-dataset
```

Focused unit/component tests per logical commit, HTTP integration for stage/module behavior, historical regression after shared changes, full pytest and dataset validation before milestone PR. New pilot validation entrypoint to be implemented; never replace historical validation. `ci-llm` uses locked Python 3.12 and offline suite. No API key in CI.

**Mandatory acceptance gates (target, not executed results):**

| Gate | Required evidence before activation |
|---|---|
| G01 Contract | Public v1 compatible; six slots, four supported, two deferred null; ErrorEnvelope unchanged |
| G02 Historical regression | LEGACY/TEMPORAL historical tests pass with explicit profiles |
| G03 Business functionality | Four supported modules satisfy approved business rules |
| G04 Module subsets | 15/15 supported correct masks/calls (37 fake generations), 48/48 unsupported preflight 400 VALIDATION_ERROR, zero calls |
| G05 Temporal | Preserve canonical 100 cases; all applicable Action/historical cases pass with evidence; N09 Follow-up/X13 deferred, no historical regression |
| G06 Evidence safety | Mandatory field/core/lifecycle, strict absence, dedup/conflict and no partial success cases pass |
| G07 Security/provenance | Failure/cancellation, injection boundaries, identity, recomputation, isolation and sanitized errors pass |
| G08 Version/configuration | Effective generation parameters, model/profile compatibility, usage/fingerprints pass |
| G09 CI | Full locked offline pytest suite, dataset validation and required CI checks pass |
| G10 Live evaluation | D15 acceptance criteria (G10a–G10e) achieved with separately authorized runs and validated provenance |
| G11 Deployment/activation | Explicit historical evaluation composition; endpoint capability and upstream timeout compatibility verified under D12/D13 |

All mandatory gates must pass before changing production default to FOUR_MODULE_PROFILE. No waiver by weakening existing tests, no reliance on only green CI or only good live scores. Gate evidence should record actual revision, commands/results, canonical cases and evaluation references. D14 establishes deterministic requirements; D15 sets semantic thresholds and live protocol. No tests/CI/model have been run for this document revision.

## 14. Scope handoff, effort and management

R08 P1/L retained: two artifact adapters/modules removed, but shared evidence safety, 28 meetings, 152 planned generations and human evaluation remain substantial. Historical relative estimate 05.1 30%, 05.2 15%, 05.3 25%, 05.4 30% is for original six-module scope, not new estimate. B4 provisional 05.3 M–L vs L, 05.3A S–M vs M; no unsupported numerical time or effort saving. Other milestone estimates retained; reassess after 05.1F and actual review/evaluation effort. No change to overall priority or deadline. Track running capabilities and acceptance, not commit count.

| Future task | LLM-05 planned early deliverables | Remaining scope (subject to later task planning) |
|---|---|---|
| LLM-06 | V15 verification, four-module safeguards/validation | Remaining verification gaps, bounded structured repair only with separate approval |
| LLM-07 | Fixed initial stage budgets, full-transcript pilot envelope | Model-aware budgeting, windows, cross-window aggregation |
| LLM-08 | Minimal stage metrics, existing deadlines/cancellation | Production reliability, capacity/concurrency, privacy and observability |
| LLM-09 | Four-module synthetic pilot/gold/scorer/provenance | Real-world larger benchmark, ASR-to-Web end-to-end acceptance |

Record only actual completed early deliverables after evidence; do not mark future tasks complete merely from this plan. Keep static module sets, typed state, explicit policies, fixed execution, reuse existing renderer/adapter/resolver; no generalized plugin system, dependency graph engine, semantic graph engine, embedding dedup, lifecycle database, dynamic provider router, repair agent, tokenizer/windowing subsystem or evaluation dashboard. Minimal conservative MVP behavior meets approved requirements without framework overhead.

## 15. Implementation status and next action

| Item | Status |
|---|---|
| D01–D15 / 120 rules/subdecisions | Original approved; B2 revised applicability, D04/D05 deferred |
| FTCR / 7 P0 resolutions | Approved in chat; implementation pending |
| R01–R08 | Original approved; B4 scope application above |
| Roadmap document | Original PR #44 merged; B4/B5 revision on shared branch, Phase B merged via PR #48 (`412d8c9`) |
| 05.1A technical contracts | Original PR #46 merged; B3 revised document committed; B5 document review complete, Phase B merged via PR #48 (`412d8c9`), §11.4 residual boundaries open |
| 05.1B–G, 05.2A–C, 05.3A/D/E, 05.4A–G | Pending; implementation not authorized |
| 05.3B/C | Deferred — Post-MVP |
| P1 findings | 9 applicable open; P1-03 deferred; no closure from docs |
| 8 P2 recommendations | Not implemented; P2-03 direction approved in R04 |
| Tests/CI | Not run for this roadmap |
| Live evaluation / spending | Not authorized, not executed |
| Production activation | Not performed |

**Next step:** complete Phase C documentation synchronization and subsequent approved App alignment/project-wide review. Phase B merged into develop via PR #48 (`412d8c9`); first runtime implementation boundary is 05.1B after prerequisites and separate authorization. B5 document review does not establish runtime evidence; TC §11.4 affected residual decisions and tuple compatibility remain open.

**B5 static consistency review record (2026-12-10):** Reviewed B4 parent `394df3016082c0ea8624210856ca5da293a30195` against `develop` `d276269905d0201ce9aca3d9356d670dd9d36ba5`; B2/B3/B4 changed only three LLM-05 documents. Rechecked B1, current two-module profile/preflight and six public slots, canonical matrix/report N09/X13, TC/CR, R01–R08, D01–D15/FTCR, task IDs/deferred dependencies, test/evaluation arithmetic, threshold tables and document structure. Corrected stale status/references, R04 direct representative and preservation wording, CR-01 finite endpoints, CR-11 generation vs evaluation identity, CR-12 per-stage guard, CR-16 non-null/correct-null, CR-19 freshness, CR-21 review coverage, TC-10.9 330s client deadline, active/deferred traceability. No new decision or acceptance result. Static review covers checked areas only; runtime/schema behavior, external artifacts, §11.4 residuals and gate evidence remain unverified. No PR created/merged; no source/test/historical files changed.

## 16. Sources and limitations

Primary: `LLM-05-overview-v10.md` (v10 SHA-256 `464c056d8a09754871d42c36cf1c011755f510badc2a7d1ee8ea0a0f6409769f`), §§2.3, 3 (D01–D15), 5.5–5.7 (FTCR/findings/previous proposal), reviewed implementation roadmap in chat and explicit R01–R08 approval dated 2026-12-09. The D15 evaluation protocol/threshold tables, T01–T12/G01–G11 and exact P0 register are reproduced from v10 for fidelity. v10's older planning labels are historical; R01–R08 supersede only those planning proposals, not D01–D15 or FTCR. Any residual exact technical choice remains open. Roadmap wording and organization are consolidated; no new business/quality thresholds chosen.

B4 primary current sources: [B2 Overview](https://github.com/vietquang8071/se2026-t15/blob/173a1691af07c8cb779e3769924b92e50b72e638/docs/llm-05/llm-05-overview.md), [B3 Technical Contracts](https://github.com/vietquang8071/se2026-t15/blob/6a4a59c073fed7f2a791d38374faa20a5de7c736/docs/llm-05/llm-05-technical-contracts.md), [four-module product roadmap](../../../implementation-roadmap.md), [pilot backlog](../../../pilot-3-week-backlog.md), [CONTRIBUTING](../../../../CONTRIBUTING.md). Historical pinned sources below remain evidence of earlier review, not current scope.

Repository evidence from previous read-only roadmap review (pinned sources):

- [Reviewed develop revision](https://github.com/vietquang8071/se2026-t15/commit/844894e7c48fb900fc271f41a9af4678a7fbe81e)
- [LLM Service source](https://github.com/vietquang8071/se2026-t15/tree/844894e7c48fb900fc271f41a9af4678a7fbe81e/apps/llm-service)
- [Product Description](https://github.com/vietquang8071/se2026-t15/blob/844894e7c48fb900fc271f41a9af4678a7fbe81e/docs/product-description.md), [Feature Overview](https://github.com/vietquang8071/se2026-t15/blob/844894e7c48fb900fc271f41a9af4678a7fbe81e/docs/feature-overview.md), [Implementation Roadmap](https://github.com/vietquang8071/se2026-t15/blob/844894e7c48fb900fc271f41a9af4678a7fbe81e/docs/implementation-roadmap.md)
- [LLM Service Architecture](https://github.com/vietquang8071/se2026-t15/blob/844894e7c48fb900fc271f41a9af4678a7fbe81e/docs/llm/llm-service-architecture.md), [Contract v1](https://github.com/vietquang8071/se2026-t15/blob/844894e7c48fb900fc271f41a9af4678a7fbe81e/docs/llm/llm-service-contract.md), [Temporal specification](https://github.com/vietquang8071/se2026-t15/blob/844894e7c48fb900fc271f41a9af4678a7fbe81e/docs/llm/spec/temporal-resolution-v1.md)
- [LLM-04.4 acceptance report](https://github.com/vietquang8071/se2026-t15/blob/844894e7c48fb900fc271f41a9af4678a7fbe81e/docs/llm-04/llm-04.4-temporal-acceptance-report.md), [LLM-04.5D remediation report](https://github.com/vietquang8071/se2026-t15/blob/844894e7c48fb900fc271f41a9af4678a7fbe81e/docs/llm-04/llm-04.5D-acceptance-remediation-report.md)
- [Historical evaluation runbook](https://github.com/vietquang8071/se2026-t15/blob/844894e7c48fb900fc271f41a9af4678a7fbe81e/apps/llm-service/evaluation/README.md)
- [CONTRIBUTING](https://github.com/vietquang8071/se2026-t15/blob/844894e7c48fb900fc271f41a9af4678a7fbe81e/CONTRIBUTING.md), [CI](https://github.com/vietquang8071/se2026-t15/blob/844894e7c48fb900fc271f41a9af4678a7fbe81e/.github/workflows/ci.yml), [Pilot Backlog](https://github.com/vietquang8071/se2026-t15/blob/844894e7c48fb900fc271f41a9af4678a7fbe81e/docs/pilot-3-week-backlog.md), [App–Audio Integration](https://github.com/vietquang8071/se2026-t15/blob/844894e7c48fb900fc271f41a9af4678a7fbe81e/docs/app-audio-integration.md)

Limitations: document-only B4, historical runtime baseline not freshly audited; actual source, local .env, endpoint capability/pricing, external tuple/identity collisions, App/staging deadlines and evaluation quality not verified. B5 document consistency review complete; Phase B merged via PR #48 (`412d8c9`); affected residual contract gaps remain. Complexity estimates provisional; no actual time savings or schedule inferred. Legacy §7 heading kept for existing backlog anchor, active milestone title explicit. No tests/CI/live inference/spending or source changes; no implementation authorization, PR creation, merge or activation.
