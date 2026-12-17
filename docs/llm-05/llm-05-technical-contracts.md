# LLM-05 — Technical Contracts (Four-Module Integrated Specification)

> **Historical LLM-05 baseline.** Feature development completed as an experimental baseline. See the [B07.2 implementation report](reports/llm-05-b07-2-implementation-report.md) and tag `llm-05-experimental-baseline`. The approvals, task criteria, runtime profiles and configurations below describe LLM-05 at their recorded revisions. See the [LLM-06 roadmap](../llm-06/llm-06-implementation-roadmap.md) for current runtime, evaluation and integration status.

**Project:** SE2026-T15 — Meeting Minutes Assistant  
**Repository:** `vietquang8071/se2026-t15`  
**Task:** LLM-05.1A — Lock Technical Contracts  
**Original approval date:** 2026-12-09 · **Scope revision:** 2026-12-10 (B1/B2; B3 authorized)  
**Reviewed baseline:** `develop` @ `26d56f33382581996c8b198f7b1b53ebc5e9aec1` (PR #45)  
**Recorded approval status:** Four-module technical contracts (B3; B5 consistency revision); original 73 TC/24 CR approvals retained; Phase B merged via PR #48 (`412d8c9`); implementation and acceptance evidence not obtained.

This revises the [original integrated six-module specification](https://github.com/vietquang8071/se2026-t15/blob/d276269905d0201ce9aca3d9356d670dd9d36ba5/docs/llm-05/llm-05-technical-contracts.md). [Product scope PR #47](https://github.com/vietquang8071/se2026-t15/pull/47), [Overview v11 / B2–B5](llm-05-overview.md) and B1-01–12 govern active scope. Preserve Public Contract v1, Temporal Policy v2 (R01–R18), unaffected TC/CR/FTCR safeguards, T01–T12, G01–G11, applicable numeric thresholds and workload. [B4–B5 Roadmap](llm-05-implementation-roadmap.md) aligns tasks/dependencies; B5 reconciles three documents; Phase B merged via PR #48 (`412d8c9`); separate implementation authorization required. If exact contracts require substantive new decisions, stop and seek approval; §11.4 remains.

B3 authorized this document only; B5 authorized cross-document consistency revisions to the three design documents. No runtime, tests, historical artifacts, paid inference, spending or activation. v1–v4 approval-history files unchanged. No runtime tests, CI or endpoint checks performed.

**Reading map:** §1 scope and TC register; §2–7 TC-01–06; §8 examples; §9 validation; §10 implementation mapping and source evidence; §11 approved CR register, traceability, residual ambiguities and provenance; §12–14 TC-07–09; §15 TC-10. Existing section numbering is intentionally retained so earlier cross-references remain usable. CR clauses are integrated at the referenced technical decisions; the register in §11 is an index, not a parallel policy.

## B07.2 — Hybrid 1+2+1 execution contract

This amendment supersedes the 3+1 planning, hint and generation rules in TC-01 and TC-10 for the Hybrid profile. Historical Grouped records retain the original contract.

The Hybrid tuple is `extract-v1.3 / candidate-v3 / evidence-v1.5 / v1.5 / v2`. Its fixed order is Actions, Decisions + Issues, Summary, and one shared V15 Verifier. Intersect each extraction stage with the original request and skip empty masks. Every extraction sees the complete transcript. Each list stage reuses the three-key candidate root with required nulls for keys outside its own mask. The Summary and aggregate roots remain unchanged. All 15 supported masks remain valid and a successful request uses two to four calls.

Summary receives compact hints derived only from source-validated candidates in completed preceding stages. Omit Action deadline and temporal fields. Ground all Summary claims in the transcript, honor explicit corrections and supersession, and omit uncertain deadlines. Hints carry no independent evidence or authority. Aggregate source-valid and original candidates without renumbering. Keep strict V15 validation and publication. Invalid verifier output terminates execution and internal diagnostics may contain only bounded error categories and schema-owned paths, never values or arbitrary provider keys.

Use distinct versioned profile, strategy and stage identities. Budgets are independently configurable at 32,768 tokens per Hybrid stage. No retry, fallback, windowing or parallel execution. Public Contract v1 and the default TEMPORAL profile are preserved.

## 1. Scope, precedence and current state

### 1.1 Scope and authoritative references

- [Current approved design / Overview v11](llm-05-overview.md): D01–D15 (120 original rules/subdecisions), D04/D05 deferred, FTCR (7 P0 directions), 9 applicable open P1 plus P1-03 deferred, 8 P2 recommendations. Original approval sources retained in historical records.
- [Current implementation roadmap](llm-05-implementation-roadmap.md#051a--lock-technical-contracts): R01–R08, four milestones, 22 original IDs, 20 applicable including 05.1A; 05.3B/C deferred. 05.1A review/merge and §11.4 affected-boundary gaps remain prerequisites.
- [Public Contract v1](https://github.com/vietquang8071/se2026-t15/blob/26d56f33382581996c8b198f7b1b53ebc5e9aec1/docs/llm/llm-service-contract.md) và [Temporal Policy v2](https://github.com/vietquang8071/se2026-t15/blob/26d56f33382581996c8b198f7b1b53ebc5e9aec1/docs/llm/spec/temporal-resolution-v1.md) (R01–R18).


**B1 applicability:** supported runtime target: `meeting_summary`, `action_items`, `decision_log`, `open_issues`; deferred public keys: `follow_up_items`, `timeline_events`. Public v1 six keys; internal A/B roots 3/1; Python aggregate 4. Requests containing a deferred module reject the whole request before generation (`400 VALIDATION_ERROR`). No hidden deferred candidates, claims, verdicts, dispositions, adapters or gold/scoring obligations. Successful response deferred keys are null. Summary may describe grounded meeting events/checkpoints; qualifying pending Action commitments are classified independently of keywords. §§1.3–1.7 retain original approval wording; active specifications below take precedence for scope. Historical blocks marked Deferred are non-normative for MVP.

| B1 | Binding contract |
|---|---|
| 01/02/04 | FOUR_MODULE; A=Decisions/Issues/Actions, B=Summary; roots 3+1, internal aggregate 4, public 6; Combined evaluation-only |
| 03/12 | Action-only temporal adapter; preserve canonical 100 cases; all applicable pass; N09 Follow-up/X13 deferred |
| 05 | Finite CR-01 projection; preserve safety |
| 06 | 15 supported subsets / 37 successful fake calls; 48 unsupported / zero calls |
| 07/08/09 | 28 meetings, 52 requests + 4 probes / 152 generations; applicable quality thresholds and historical regression unchanged |
| 10/11 | Preserve IDs; defer 05.3B/C; initial settings unchanged; B4 Roadmap aligned; B5 consistency review |

Tuple reuse approved conditionally on absence of incompatible external six-module artifacts; only LEGACY/TEMPORAL exist in reviewed runtime. Verify before implementation/freeze; collision requires new approval.
Public Contract v1, approved design và FTCR vẫn là các ràng buộc bắt buộc; roadmap R01–R08 chốt cách tổ chức triển khai, không thay đổi approved business rules. FTCR có precedence đối với explanatory prose cũ nếu có mâu thuẫn. Không nhầm R01–R08 của roadmap với R01–R18 của Temporal Policy. TC-01–10 và approved CR-01–24 cụ thể hóa các quyết định này, không tạo public Contract v2 hoặc mở rộng calendar grammar. T01–T12, G01–G11 và D15 workload/thresholds được bảo toàn.

### 1.2 Repository current state

Kết quả static review tại baseline nêu trên:

| Component | Current implementation | Direction for FOUR_MODULE |
|---|---|---|
| `PipelineProfile` | LEGACY và TEMPORAL | Bổ sung profile thứ ba đã duyệt |
| `PreparedRequest` | Request + một rendered prompt | Giữ historical contract |
| `PreparedExtraction` | Một parsed candidate + generation metadata | Bổ sung grouped state |
| `MeetingSummaryCandidate` | Strict schema đã có | Reuse |
| `ActionItemCandidateV2` | Temporal sources/context đã có | Reuse |
| `TemporalContextCandidate` | Bounds và component validation đã có | Reuse |
| `parse_candidate()` | Candidate-v1/v2 dispatch | Bổ sung candidate-v3 stage-aware parsing |
| `ExtractionProjector` | Summary/Actions | Mở rộng projection phù hợp |
| `SourceValidator` | Source validation/claim generation cho Summary/Actions | Mở rộng bốn modules |
| `ClaimIdentity` | Request, revision, claim ID, content, sources | Bổ sung grouped claim contract |
| `SourceValidatedExtraction` | Source/claim coverage và provenance invariants | Bổ sung grouped validation state |

Historical pipeline hiện tại:

```text
ExtractionRequest
  -> CandidateExtractionOrchestrator (one extraction generation)
  -> ExtractionProjector
  -> SourceValidator
  -> EvidenceVerifier (one verification generation)
  -> TemporalReviewProcessor
  -> ResponseBuilder
  -> ExtractionResponse v1
```

Không coi các proposed grouped classes trong tài liệu này là code đã tồn tại. Source files liên quan được liệt kê tại §10. Production default tại baseline là `TEMPORAL_PROFILE`, hỗ trợ Summary và Action Items.

### 1.3 Decision register — approved Round 1 (preserved)

Original approval record (historical wording); active applicability is specified in the corresponding numbered contracts and §11.

| ID | Approved technical decision | Status |
|---|---|---|
| TC-01.1 | Tách historical/grouped orchestration tại composition boundary; fixed execution plan và capability masks. | Approved |
| TC-01.2 | Minimal typed states, isolated snapshots, original request/revision/candidate binding. | Approved |
| TC-01.3 | Exact compact unverified hints; phân biệt skipped group và empty candidates. | Approved |
| TC-01.4 | Request-scoped stage metadata, usage aggregation và existing error boundaries. | Approved |
| TC-02.1 | Strict common types, required nullable fields và existing enums. | Approved |
| TC-02.2 | Hai fixed group root schemas và một Python-constructed aggregate. | Approved |
| TC-02.3 | Reuse Summary/Action/TemporalContext; khóa exact fields của bốn candidate models mới. | Approved |
| TC-02.4 | Explicit stage parser dispatch, strict JSON và duplicate-key rejection. | Approved |
| TC-02.5 | Tách structural/source validation; giữ original candidates và indexes qua aggregation. | Approved |
| TC-03.1 | Typed claim identity với explicit module, target và claim type. | Approved |
| TC-03.2 | Fixed namespaces và zero-based original-index identities. | Approved |
| TC-03.3 | Exact claim inventory cho sáu modules; không thêm Action lifecycle claim riêng. | Approved |
| TC-03.4 | Canonical claim content, source binding và deterministic source ordering. | Approved |
| TC-03.5 | Absence claims chỉ sinh cho requested original-empty list modules. | Approved |
| TC-03.6 | Follow-up applicability claim khi expression null; verify temporal role khi non-null. | Approved historically; Deferred — Post-MVP |
| TC-03.7 | Compact verifier input; mỗi artifact context xuất hiện một lần. | Approved |
| TC-03.8 | Exact verdict coverage, uniqueness, deterministic claim ordering. | Approved |

Approval record: 2026-12-09, 17/17 Approved, không có yêu cầu điều chỉnh. Chỉ ghi nhận quyết định trong cuộc trò chuyện; chưa cấp quyền repository modification hoặc implementation.

### 1.4 Decision register — approved Round 2

Original approval record (historical wording); active applicability is specified in the corresponding numbered contracts and §11.

| ID | Approved technical decision | Status |
|---|---|---|
| TC-04.1 | Separate strict V15 schema; explicit profile dispatch; reject duplicate JSON keys. | Approved |
| TC-04.2 | Exact supported/uncertain/unsupported semantics và mandatory evidence gates. | Approved |
| TC-04.3 | 11 internal reason codes, gồm ba lifecycle-specific codes mới. | Approved |
| TC-04.4 | Exact global status/reason compatibility matrix. | Approved |
| TC-04.5 | Exact claim-family và lifecycle reason compatibility. | Approved |
| TC-04.6 | Temporal metadata chỉ áp dụng cho ba expression claim types. | Approved |
| TC-04.7 | Attribution/review mappings; giữ historical Action mapping, không suy đoán speaker failures. | Approved |
| TC-04.8 | Strict verification state validation, snapshot và error boundaries. | Approved |
| TC-05.1 | Three-field sparse relationship schema; không thêm relationship status. | Approved |
| TC-05.2 | Explicit duplicate, same-temporal-target và conflict endpoint compatibility. | Approved |
| TC-05.3 | Relationship identity, unordered pair uniqueness, valid multi-kind combinations. | Approved |
| TC-05.4 | Tách structural validity, semantic applicability và permitted operations. | Approved |
| TC-05.5 | Conservative representative, exact preservation checks, tie-break; fail nếu không có representative an toàn. | Approved |
| TC-05.6 | Direct-only suppression, no transitive inference, no chained representatives. | Approved |
| TC-05.7 | Temporal interval consistency; không copy dates/context. | Approved |
| TC-05.8 | Conflict operation matrix; safe field clearing/downgrade hoặc fail closed. | Approved |
| TC-06.1 | Five immutable disposition kinds và minimal five-field representation. | Approved |
| TC-06.2 | Finite causes, distinguish lifecycle exclusion và rejection. | Approved |
| TC-06.3 | Exact original-target accounting, gồm source-invalid candidates. | Approved |
| TC-06.4 | Disposition provenance và direct representative invariants. | Approved |
| TC-06.5 | Deterministic eight-step publication algorithm. | Approved |
| TC-06.6 | Strict Absence và final module completeness. | Approved |
| TC-06.7 | Recompute toàn bộ publication state; SIX_MODULE mismatch → 500; historical unchanged. | Approved |
| TC-06.8 | Final Contract v1 construction, sorting, source timestamps và public IDs. | Approved |

Approval record: 2026-12-09; 24/24 Approved, không có yêu cầu điều chỉnh. User explicitly preserved all 17 Round 1 decisions and authorized recording only, not repository modification or code implementation. Total 41 approved decisions, 6/10 technical contract groups. Approval does not close implementation findings or certify tests.

### 1.5 Additional current-state evidence reviewed in Round 2

| Component | Current implementation at baseline | FOUR_MODULE direction |
|---|---|---|
| `VerificationCheckV14` | Three statuses, six reasons, two temporal metadata fields | Separate V15 and explicit compatibility |
| `EvidenceVerifier` | Shared call, snapshots, consistency checks | V15 checks and sparse relationships |
| `VerificationVerdict` | Request-bound, V14 Action-only temporal recognition | Typed exact four-module claim binding |
| `EvidenceVerifiedExtraction` | Exact verdict coverage | Grouped verification state including relationships |
| `TemporalReviewProcessor` | Summary/Action safeguards | Four-module publication gates |
| `ValidatedExtraction` | Historical cardinality and source/review checks | Grouped original-target accounting, without weakening historical checks |
| `ResponseBuilder` | Recomputes historical safeguarded state | Recompute whole grouped publication and dispositions |

All source evidence remains static inspection at pinned SHA, not executed tests or proof of V15 support. Source references: §10.

### 1.6 Decision register — approved Round 3

Original approval record (historical wording); active applicability is specified in the corresponding numbered contracts and §11.

| ID | Approved technical decision | Status |
|---|---|---|
| TC-07.1 | Self-contained core: material condition/scope và standalone meaning được đánh giá bằng existing core claims. | Approved |
| TC-07.2 | Exact removable-field allowlist, tám safe-removal gates; không rewrite core khi safety chưa xác lập. | Approved |
| TC-07.3 | Verbatim raw evidence và material qualifier preservation; phân biệt generated content với raw wording. | Approved |
| TC-07.4 | Raw-span comparison dùng NFC và whitespace normalization, contiguous token-boundary matching, không casefold hoặc fuzzy rewrite. | Approved |
| TC-07.5 | Multi-segment span chỉ qua consecutive non-overlapping segments cùng non-null speaker, own cited sources và semantic gate. | Approved |
| TC-07.6 | Representative phải bảo toàn material information, supported values, conditions và unresolved material uncertainty. | Approved |
| TC-08.1 | Historical qualification baseline, bảo toàn toàn bộ 16 cases và 18 gold Actions. | Approved |
| TC-08.2 | Pending-at-meeting-end Action lifecycle cho SIX_MODULE, exclude completed/cancelled work, giữ conditional commitments hợp lệ. | Approved |
| TC-08.3 | Exact Action verdict/lifecycle disposition mapping, không thêm lifecycle claim hoặc reason code. | Approved |
| TC-08.4 | Verified corrections, reassignment, partial completion, deferred commitments và historical compatibility. | Approved |
| TC-09.1 | Shared temporal processor với ba explicit adapters; reuse existing resolver và historical entrypoint. | Approved |
| TC-09.2 | Explicit target/claim/profile/revision compatibility; không dùng arbitrary temporal inputs. | Approved |
| TC-09.3 | Shared temporal evidence gate, preserve grammar, reference/orientation rules và conservative uncertainty. | Approved |
| TC-09.4 | Verified context contract và exact own evidence/source-union semantics. | Approved |
| TC-09.5 | Exact Action/Follow-up/Timeline null, exact, range, unresolved và review semantics. | Approved |
| TC-09.6 | Follow-up applicability paths; raw-target/expression binding; reject mismatch thay vì tự recover. | Approved historically; Deferred — Post-MVP |
| TC-09.7 | Separate independent/publication temporal state, exact downgrade sources/reasons và representative temporal equality. | Approved |
| TC-09.8 | Canonical temporal regression và N09/X13 HTTP closure; chỉ ghi 100/100 sau actual tests. | Approved |

Approval record: 2026-12-09; 18/18 Approved, không có yêu cầu điều chỉnh. User explicitly preserved all 41 Round 1/2 decisions and authorized recording only. Total 59 decisions, 9/10 groups. Historical qualification observations and proposed shared temporal integration are documented in §12–14; no implementation or gate closure claimed.

### 1.7 Decision register — approved Round 4

Original approval record (historical wording); active applicability is specified in the corresponding numbered contracts and §11.

| ID | Approved technical decision | Status |
|---|---|---|
| TC-10.1 | Versioned dataset, frozen manifest/splits/request variants/expected outcomes và coverage quotas. | Approved |
| TC-10.2 | Independent six-module gold schemas, stable IDs, qualification, optional expectations, evidence và forbidden artifacts. | Approved |
| TC-10.3 | Coherent temporal gold alternatives, exact/range/unresolved/dependency/missing semantics và internal trace binding. | Approved |
| TC-10.4 | One-to-one matching với normalized exact proposals và response-bound human semantic adjudication. | Approved |
| TC-10.5 | Exact denominators, end-to-end quality, micro/macro, optional non-null/null correctness và temporal metrics. | Approved |
| TC-10.6 | Independent Summary fact coverage và frozen 1–5 faithfulness rubric. | Approved |
| TC-10.7 | Response-bound complete human review, absence metrics, safety findings và error attribution. | Approved |
| TC-10.8 | Historical-compatible regression trên 16 original requests, preserve overlays/scorer/thresholds và canonical temporal targets. | Approved |
| TC-10.9 | Configurable stage caps, capability verification, 330s proposed evaluation deadline và existing error boundaries. | Approved |
| TC-10.10 | Request-scoped evaluation diagnostics, partial failure traces, latency/token/cost measurement. | Approved |
| TC-10.11 | Versioned runtime, pre-call generation và evaluation fingerprints; observed execution identity và reuse integrity. | Approved |
| TC-10.12 | Explicit evaluation phases, freeze, authorization/case/generation/spend safeguards, no cherry-picking. | Approved |
| TC-10.13 | Evaluation-only Combined adapter, production-compatible curated probes và independent diagnostic scoring. | Approved |
| TC-10.14 | Preserve D14/D15 gates, controlled startup activation, equivalence verification và authorized rerun policy. | Approved |

Approval record: 2026-12-09; 14/14 Approved, không có yêu cầu điều chỉnh. User explicitly preserved all 59 prior decisions and D15 thresholds/workload, authorized recording only. Total 73/73 approved; no code/repository modification, live evaluation, spending or production activation permission. §15 contains the complete Round 4 contract elaborations. Final Review CR-01–CR-24 approved; §11.4 discloses remaining implementation precision gaps.

## 2. TC-01 — Pipeline Stage Contracts

**Traceability:** D08, D09, D11, D12; FTCR P0-02, P0-05.

### 2.1 TC-01.1 — Pipeline composition and execution plan

**Status: Approved**

Tách historical và grouped orchestration tại factory/composition boundary, tránh mở rộng `PreparedExtraction` lịch sử bằng nhiều optional fields làm yếu invariant. Tái sử dụng provider adapter, timeout, prompt infrastructure, common candidate types, source-validation helpers, TemporalResolver v2, error handling và Contract v1 response-building infrastructure khi tương thích. Không copy toàn bộ pipeline hoặc ép historical validator xử lý grouped state.

| Profile | Approved version tuple (extraction / candidate / evidence / verdict / temporal) | State |
|---|---|---|
| `LEGACY_PROFILE` | `extract-v1.0 / candidate-v1 / evidence-v1.3 / legacy / legacy` | Historical |
| `TEMPORAL_PROFILE` | `extract-v1.1 / candidate-v2 / evidence-v1.4 / v1.4 / v2` | Current production default |
| `FOUR_MODULE_PROFILE` | `extract-v1.2 / candidate-v3 / evidence-v1.5 / v1.5 / v2` | Approved target; implementation pending |

Group plan được Python tạo từ original `ExtractionRequest.extraction.requested_modules`.

| Group | Fixed order of module keys |
|---|---|
| A | `decision_log`, `open_issues`, `action_items` |
| B | `meeting_summary` |

Quy tắc execution:

1. Mỗi group mask là intersection giữa original requested modules và fixed group keys, theo thứ tự group đã định nghĩa.
2. Skip group có mask rỗng; chạy A trước B nếu cả hai group được yêu cầu.
3. Không sửa original request để giả lập group-specific request; không chạy hidden modules hoặc tạo hard dependency giữa modules.
4. Request có module chưa được hỗ trợ bởi actual composed capability set bị reject trước generation (`400 VALIDATION_ERROR`).
5. A và B nhận complete transcript. Nếu A đã chạy thành công ở mức parse/source validation, B có thể nhận compact unverified A hints theo TC-01.3.
6. Shared verifier chạy một lần sau tất cả requested extraction groups. Không thêm temporal/deduplication calls. Không retry, repair hoặc fallback trong LLM-05.
7. Giữ total request deadline, per-provider timeout và cancellation. Không bắt đầu stage sau khi request budget đã hết.

| Requested groups | Extraction calls | Verification calls | Total on success |
|---|---:|---:|---:|
| A only | 1 | 1 | 2 |
| B only | 1 | 1 | 2 |
| A + B | 2 | 1 | 3 |

Call budget tính application-level `generate()` invocations, không phải số upstream internal attempts hay billing. Web job retry là request execution khác, tuân theo existing Contract v1 policy.

**Capability progression:** chỉ explicit development/test composition dùng FOUR_MODULE chưa hoàn thiện; capability set cố định tại composition boundary, không dynamic capability registry.

| Milestone exit | Supported modules under explicit FOUR_MODULE development composition |
|---|---|
| 05.1F | Summary, Actions |
| 05.2C | Summary, Actions, Decisions, Open Issues |
| 05.3 | All four modules; Action temporal, relationships and diagnostics; 05.3B/C deferred |
| 05.4 + activation approval | Four-module profile eligible after G01–G11 |

Giữ production default TEMPORAL cho đến khi có acceptance và activation approval. Exact startup selection/activation rerun details còn thuộc TC-10.

Complete FOUR_MODULE: 7 A-only, 1 B-only, 7 both = 15 supported masks; all 48 other nonempty public masks contain deferred modules and reject before any generation. No partial execution.

### 2.2 TC-01.2 — Internal stage state and trust boundaries

**Status: Approved**

Các typed states tối thiểu (tên class đề xuất, không bắt buộc một file riêng cho mỗi state):

| State | Required responsibility |
|---|---|
| `GroupedExtractionPlan` | Original request binding, profile, requested masks, execution order |
| `SourceValidatedGroup` | Original parsed group, source-valid candidates, original indexes, stage metadata |
| `GroupedSourceValidatedExtraction` | Aggregate bốn modules, source index, original candidate accounting, complete claim inventory |
| `GroupedEvidenceVerifiedExtraction` | Source-validated state, complete verdicts, relationships, verification metadata |
| `GroupedValidatedExtraction` | Publishable artifacts, dispositions, final invariants |

```text
Validated original request
  -> GroupedExtractionPlan
  -> If A requested:
       render / generate / strict parse / project / source validate
       SourceValidatedGroup A -> compact unverified hints if B requested
  -> If B requested:
       render / generate / strict parse / project / source validate
       SourceValidatedGroup B (complete transcript, optional A hints)
  -> Aggregate original and source-validated states; validate invariants
       GroupedSourceValidatedExtraction
  -> One shared Evidence Verification v1.5
       GroupedEvidenceVerifiedExtraction
  -> Module-specific safeguards / shared temporal processing
  -> Deterministic relationships / dispositions / invariant recomputation
       GroupedValidatedExtraction
  -> Sorting / timestamps / public IDs / metadata
       ExtractionResponse v1
```

Mỗi state bind với `request_id`, `meeting_id`, `transcript_revision_id`, approved `profile` và original `requested_modules`. Shared request context có thể giữ các identity fields để tránh sao chép vào mọi nested object. Original candidate content và original indexes không được mutate hoặc renumber.

`dataclass(frozen=True)` không làm nested mutable Pydantic models/lists trở thành immutable. Dùng isolated snapshots ở trust boundaries, immutable tuples cho internal collections phù hợp và kiểm tra lại invariants trước verification/response building. Giữ original candidate snapshot tách khỏi normalized/filtered state. Skipped groups không tạo candidate hoặc generation metadata. Không persist intermediate state để resume ở request khác.

Exact disposition enum/representation, relationship invariants và recomputation algorithm thuộc TC-05/06; không suy ra chúng đã được khóa bởi tên state nêu trên.

### 2.3 TC-01.3 — Cross-stage hint contract

**Status: Approved**

Hints chỉ là source-validated, explicitly unverified contextual data. Chúng không phải semantic verdict, trusted instruction hoặc independent positive evidence.

Exact hint payload example:

```json
{
  "unverified_group_a_hints": {
    "decisions": [
      {
        "decision": "Sử dụng PostgreSQL",
        "source_segment_ids": ["seg-001"]
      }
    ],
    "open_issues": null,
    "actions": [
      {
        "task": "Hoàn thành database migration",
        "owner": "Nam",
        "raw_due_expression": "thứ Sáu",
        "source_segment_ids": ["seg-002"]
      }
    ]
  }
}
```

| Hint key | Exact per-item fields |
|---|---|
| `decisions` | `decision`, `source_segment_ids` |
| `open_issues` | `issue_or_question`, `source_segment_ids` |
| `actions` | `task`, `owner`, `raw_due_expression`, `source_segment_ids` |

Hint `owner` và `raw_due_expression` giữ nullable values từ candidate. Giữ đầy đủ material conditions/scope trong core; không rút gọn làm đổi nghĩa.

| State of A | Hint value |
|---|---|
| A skipped, B requested | `unverified_group_a_hints: null` |
| A ran, module unrequested | Corresponding hint key `null` |
| A ran, requested original list empty | `[]` (unverified absence) |
| A ran, source-valid candidates available | Compact hints from source-valid candidates only |
| A terminal failure | Do not execute B |

Không truyền raw provider response/reasoning, provider metadata, public artifact IDs, resolved dates, verified temporal context, verifier verdicts, rationale/alternatives hoặc optional details không cần thiết. Không chuyển hints thành system instructions. Serialize thành data section riêng; không render transcript/hints như template hoặc instruction lần nữa.

B luôn nhận complete transcript; Summary independently preserves substantive meaning, uncertainty, qualification, scope, temporal meaning and source grounding. Nếu hints mâu thuẫn với transcript, transcript có precedence. Semantic error của A không trở thành supported chỉ vì B lặp lại. Không thực thi A ẩn cho B-only request.

### 2.4 TC-01.4 — Stage metadata and failure boundaries

**Status: Approved**

Một request-scoped internal record cho mỗi executed generation. Các fields/semantics đã duyệt:

| Field | Type / meaning |
|---|---|
| `stage` | `group_a`, `group_b`, `verification` |
| `requested_modules` | Tuple module keys thuộc stage |
| `profile` | Approved profile tuple |
| `provider` | Configured provider identity |
| `requested_model_id` | Configured model ID |
| `returned_model_id` | Actual returned model ID; nullable nếu failure trước response |
| `started_at` | UTC timestamp |
| `completed_at` | UTC timestamp nếu stage đã kết thúc |
| `token_usage` | Existing `ProviderUsage` hoặc `null` |
| `effective_settings` | Effective generation settings, secret-free |
| `outcome` | `succeeded` hoặc `failed` đối với stage đã kết thúc |
| `error_code` | Existing public error code khi thất bại, nếu xác định được |

Version fields và request identity có thể lấy từ shared context. Actual provider/model phải nhất quán giữa executed stages theo D08/D12; không lấy model ID stage cuối che mismatch. Stage records follow TC-10.10–12 and CR-12/20 for cancellation, partial failure, effective settings and fingerprints. Không thêm public per-stage fields hoặc lưu raw transcript/provider response trong production logs.

**Public metadata:** giữ `processing.prompt_version=extract-v1.2`, `evidence_prompt_version=evidence-v1.5` cho successful FOUR_MODULE requests. `started_at` lấy từ generation đầu tiên đã thực thi; `completed_at` khi response hoàn thiện sau mandatory stages, không nhỏ hơn start/recorded completions; giữ UTC interval theo D12. Không tính wall time bằng tổng stage durations.

**Usage aggregation:** public `processing.token_usage` chỉ là tổng input/output tokens khi mọi executed generation cung cấp valid usage. Một executed stage thiếu usage thì toàn bộ public token usage là `null`, không dùng 0 thay missing. Skipped groups không tính là missing.

| Stage (illustrative, not measured) | Input tokens | Output tokens |
|---|---:|---:|
| A | 9,000 | 1,200 |
| B | 9,500 | 1,500 |
| Verification | 10,000 | 1,800 |
| Total | 28,500 | 4,500 |

A-only total: 19,000 / 3,000. B-only total: 19,500 / 3,300. Nếu verifier không trả usage, public `token_usage=null` trong cả ba trường hợp.

**Failure boundaries:** giữ existing public error contract và historical mappings.

| Failure | Outcome |
|---|---|
| Unsupported requested capability | `400 VALIDATION_ERROR` |
| Group JSON/schema/mask invalid | `502 INVALID_STRUCTURED_OUTPUT` |
| Requested module không còn source-valid candidate | `502 UNVERIFIED_EVIDENCE` |
| Verifier coverage invalid | `502 INVALID_STRUCTURED_OUTPUT` |
| Provider/model mismatch | `503 PROVIDER_CONFIGURATION_ERROR` |
| Provider timeout | `504 PROVIDER_TIMEOUT` |
| Total request timeout | `504 REQUEST_TIMEOUT` |
| Trusted grouped state mutation/provenance failure | `500 INTERNAL_ERROR` |

Bảng này không thay thế full D11 error taxonomy. Existing provider errors/retryability và historical mappings vẫn giữ nguyên.

Terminal A failure dừng B và verifier; terminal B failure dừng verifier; verifier failure không publish unverified artifacts. Một source-invalid artifact có thể được loại độc lập nếu module còn candidates đủ điều kiện xử lý. Không partial module success, không retry/repair/fallback bằng phần call budget chưa dùng.

## 3. TC-02 — Candidate-v3 Schemas

**Traceability:** D09, D10, D11, D12; FTCR P0-03; P1-03/P1-04.

### 3.1 TC-02.1 — Shared types and required nullability

**Status: Approved**

Reuse `app/schemas/common.py` và existing enums trong `app/schemas/response.py`.

| Notation | Exact type / constraint |
|---|---|
| `Text` | Existing `NonBlankString`: strict string, không chỉ chứa whitespace |
| `Text?` | `NonBlankString` or JSON `null` |
| `SourceIds` | Array of existing `OpaqueId` (nonblank, max 128 characters); min length 1, unique |
| `TemporalSourceIds` | Array of `OpaqueId`, unique; có thể rỗng tùy expression |
| `Priority` | Literal `High`, `Medium`, `Low` |
| `TemporalContext?` | Existing `TemporalContextCandidate` or `null` |

Mọi declared field đều required, kể cả nullable fields. `?` nghĩa là nullable, không phải optional key. Không implicit coercion, missing-field defaults hoặc extra fields. Existing `ContractModel` strict/extra-forbid behavior được tái sử dụng. Generated business content theo `output_language`; raw evidence fields giữ wording gốc, không dịch hoặc thay thế bằng resolved date. Names, identifiers và enums giữ chính xác theo D09.

### 3.2 TC-02.2 — Fixed root schemas and masks

**Status: Approved**

| Root model | Required keys and value types |
|---|---|
| `GroupACandidate` | `decision_log: list[DecisionCandidate] or null`; `open_issues: list[OpenIssueCandidate] or null`; `action_items: list[ActionItemCandidateV2] or null` |
| `GroupBCandidate` | `meeting_summary: MeetingSummaryCandidate or null` |
| `FourModuleCandidate` | All four keys with respective types; constructed and validated in Python |

Group A exactly 3 required keys, B exactly 1, aggregate exactly 4. No deferred key is legal in any internal root, including null.

| Module state | Required value |
|---|---|
| Requested list module | Array (may be `[]`) |
| Requested Summary | Object |
| Unrequested module in executed group | `null` |
| Outside executed group | Key absent |
| Module in skipped group, in aggregate | `null` |

Example request: `action_items` and `meeting_summary`.

Group A:
```json
{"decision_log":null,"open_issues":null,"action_items":[]}
```

Group B:
```json
{"meeting_summary":{"overview":"Nhóm thảo luận tiến độ.","key_topics":[],"source_segment_ids":["seg-001"]}}
```

Python aggregate:
```json
{"meeting_summary":{"overview":"Nhóm thảo luận tiến độ.","key_topics":[],"source_segment_ids":["seg-001"]},"action_items":[],"decision_log":null,"open_issues":null}
```

Action empty array still requires supported absence; Summary has no absence claim. Never parse aggregate from provider in grouped production. Combined evaluation-only (TC-10.13). Public response has six required slots, two deferred null.

### 3.3 TC-02.3 — Exact artifact schemas

**Status: Approved**

Tất cả field tables dưới đây định nghĩa required fields. Không yêu cầu model sinh public IDs, timestamps, review flags/reasons, resolved dates, processing metadata, claim IDs hoặc lifecycle booleans.

#### 3.3.1 Meeting Summary — reuse

`MeetingSummaryCandidate`:

| Field | Type |
|---|---|
| `overview` | `Text` |
| `key_topics` | `list[KeyTopicCandidate]` |
| `source_segment_ids` | `SourceIds` |

`KeyTopicCandidate`:

| Field | Type |
|---|---|
| `topic` | `Text` |
| `brief_discussion` | `Text` |
| `source_segment_ids` | `SourceIds` |

`key_topics=[]` hợp lệ về cấu trúc. Meeting title, anchor date, duration và participants do Python project từ validated request. Giữ existing Summary duration preflight. Overview và từng topic có evidence riêng; không thêm constraint topic sources phải là subset của overview sources.

#### 3.3.2 Action Items — reuse

`ActionItemCandidateV2`:

| Field | Type |
|---|---|
| `task` | `Text` |
| `owner` | `Text?` |
| `raw_due_expression` | `Text?` |
| `priority` | `Priority` or `null` |
| `context` | `Text?` |
| `source_segment_ids` | `SourceIds` |
| `temporal_source_segment_ids` | `TemporalSourceIds` |
| `temporal_context_candidate` | `TemporalContext?` |

Giữ existing invariants: raw expression null -> temporal sources `[]` và context null; non-null expression -> nonempty temporal sources; temporal/context sources là subset của artifact sources. Không thêm lifecycle booleans. Task core phải giữ commitment qualification và material meaning; exact final-state semantics thuộc TC-08.

#### 3.3.3 Decision Log — new

`DecisionCandidate`:

| Field | Type | Meaning |
|---|---|---|
| `decision` | `Text` | Decision content including material scope/condition |
| `rationale` | `Text?` | Supported rationale if available |
| `alternatives_considered` | `Text?` | Alternatives, nullable string (not array) |
| `source_segment_ids` | `SourceIds` | Evidence references |

```json
{
  "decision": "Sử dụng PostgreSQL cho MVP",
  "rationale": "Phù hợp với yêu cầu persistence",
  "alternatives_considered": null,
  "source_segment_ids": ["seg-001", "seg-002"]
}
```

Không thêm `is_finalized`, `is_active` hoặc `confidence`. Lifecycle proposition do Python tạo và verifier đánh giá.

#### 3.3.4 Open Issues — new

`OpenIssueCandidate`:

| Field | Type | Meaning |
|---|---|---|
| `issue_or_question` | `Text` | Unresolved problem/question |
| `raised_by` | `Text?` | Person who raised the issue |
| `blocker_severity` | `Priority` or `null` | Explicitly supported severity |
| `source_segment_ids` | `SourceIds` | Evidence references |

```json
{
  "issue_or_question": "API bị timeout với transcript dài",
  "raised_by": "Lan",
  "blocker_severity": null,
  "source_segment_ids": ["seg-003"]
}
```

Không có candidate `status`. Public `Unresolved` chỉ được Python gán sau mandatory unresolved-state qualification. Attribution/review mapping thuộc TC-04/06.

#### 3.3.5 Follow-up Items — new

> **Deferred — Post-MVP.** Historical approved specification below is retained for traceability only. No implementation, generation, scoring or acceptance obligation in FOUR_MODULE. Public Contract v1 remains unchanged.

`FollowUpCandidate`:

| Field | Type | Meaning |
|---|---|---|
| `item` | `Text` | Tracking/checkpoint core |
| `responsible_party` | `Text?` | Person, team or role |
| `target_trigger_or_date` | `Text?` | Raw target, original wording |
| `temporal_expression` | `Text?` | Expression belonging to checkpoint itself |
| `source_segment_ids` | `SourceIds` | Artifact evidence |
| `temporal_source_segment_ids` | `TemporalSourceIds` | Expression-specific evidence |
| `temporal_context_candidate` | `TemporalContext?` | Proposed context |

Structural invariants:

| Condition | Required state |
|---|---|
| Raw target null | Expression null, temporal sources `[]`, context null |
| Expression null | Temporal sources `[]`, context null |
| Expression non-null | Raw target non-null, temporal sources nonempty |
| Context non-null | Expression non-null |
| Temporal/context source IDs | Subset of artifact sources |

Illustrative representations (all examples assume corresponding source text; table fragments omit non-temporal fields):

| Raw target | Temporal expression | Temporal source IDs | Context | Expected semantic treatment |
|---|---|---|---|---|
| `null` | `null` | `[]` | `null` | Missing target; parent resolution null if publishable |
| `sau khi QA hoàn thành testing` | `null` | `[]` | `null` | Dependency; applicability must be verified, parent resolution null |
| `thứ Sáu` | `thứ Sáu` | `["seg-001"]` | `null` | Verify temporal role and apply v2 |
| `tuần sau nếu có đủ dữ liệu` | `tuần sau` | `["seg-001"]` | `null` | Mixed target, preserve condition in raw target and core |
| `sau khi QA hoàn thành trước thứ Sáu` | `null` | `[]` | `null` | Date belongs to dependency, not checkpoint; verify applicability |

A non-null raw target with omitted expression can pass schema even if semantic applicability is wrong. TC-03.6 covers that check; no generic semantic rule engine in Pydantic. Exact raw-span rules and downstream temporal handling remain TC-07/09.

#### 3.3.6 Timeline Events — new

> **Deferred — Post-MVP.** Historical approved specification below is retained for traceability only. No implementation, generation, scoring or acceptance obligation in FOUR_MODULE. Public Contract v1 remains unchanged.

`TimelineEventCandidate`:

| Field | Type | Meaning |
|---|---|---|
| `event` | `Text` | Event core |
| `event_type` | `EventType` | Existing event-type enum |
| `raw_statement` | `Text` | Verbatim relevant statement |
| `temporal_expression` | `Text` | Nonblank original expression |
| `source_segment_ids` | `SourceIds` | Artifact evidence |
| `temporal_source_segment_ids` | `SourceIds` | Nonempty expression evidence |
| `temporal_context_candidate` | `TemporalContext?` | Proposed date context |

```json
{
  "event": "Demo MVP",
  "event_type": "demo",
  "raw_statement": "Thứ Sáu cả nhóm demo MVP",
  "temporal_expression": "Thứ Sáu",
  "source_segment_ids": ["seg-005"],
  "temporal_source_segment_ids": ["seg-005"],
  "temporal_context_candidate": null
}
```

Expression bắt buộc và temporal/context sources là subset của artifact sources. Bắt buộc expression không đồng nghĩa bắt buộc exact date: `unresolved` có thể hợp lệ nếu mandatory event/temporal grounding và publication safeguards pass. Không tạo synthetic Meeting Anchor từ metadata. Không thêm candidate `resolved_date`, `temporal_resolution` hoặc `source_timestamp`.

#### 3.3.7 Shared temporal context — reuse

`TemporalContextCandidate`:

| Field | Type |
|---|---|
| `day` | Strict integer 1–31 or `null` |
| `month` | Strict integer 1–12 or `null` |
| `year` | Strict integer 1–9999 or `null` |
| `source_segment_ids` | `SourceIds` |

At least one component non-null. Calendar validity, verified target/context binding và resolution là downstream responsibilities, không phải candidate schema. Context candidate chưa được xác minh.

### 3.4 TC-02.4 — Strict parser contract

**Status: Approved**

| Candidate version | Trusted server-selected stage | Expected model |
|---|---|---|
| `candidate-v1` | Single | Existing `SummaryActionsCandidate` |
| `candidate-v2` | Single | Existing `SummaryActionsCandidateV2` |
| `candidate-v3` | Group A | `GroupACandidate` |
| `candidate-v3` | Group B | `GroupBCandidate` |

Aggregate được Python construct/revalidate, không phải provider output. Dispatch tường minh dựa vào trusted profile/stage; không infer từ keys hoặc thử parser dễ chấp nhận hơn.

Candidate-v3 rejects:

- Markdown-fenced JSON, malformed JSON, non-object root, nonfinite JSON constants (`NaN`, `Infinity`).
- Missing required keys (including nullable fields), extra keys, wrong types/enums.
- Duplicate JSON object keys ở mọi nesting level; không giả định `model_validate_json()` tự bảo đảm duplicate-key rejection.
- Wrong group keys, incorrect requested/null mask.
- Duplicate source list IDs, invalid temporal source/context subsets hoặc nested typed invariant failure.

Một nested schema failure làm cả group fail với `502 INVALID_STRUCTURED_OUTPUT`. Không salvage từng item, strip fences, tự thêm fields, coercion, sửa enum, repair JSON hoặc fabricated sources. Preserve historical parser semantics cho candidate-v1/v2.

### 3.5 TC-02.5 — Source validation and deterministic aggregation

**Status: Approved**

| Validation boundary | Example | Handling |
|---|---|---|
| Structural parser | Missing required Decision field | Whole group invalid |
| Source validator | Schema-valid Decision cites unknown segment | Exclude artifact if remaining module viable |
| Semantic verifier | Decision is merely a proposal | Verdict + lifecycle/publication safeguards |

Source validation chỉ kiểm tra references, structure, order và provenance trong original request/revision. Không xác nhận factual truth, không sửa source IDs. Với source-invalid nested temporal evidence của một artifact, giữ source failure ở artifact boundary nếu còn safe viable artifacts theo D11; schema-level subset/uniqueness violations đã bị reject trước đó.

Example: original Action array có ba items.

| Original identity | Sources | Source validation |
|---|---|---|
| `actions[0]` | `seg-001` | Source-valid |
| `actions[1]` | `seg-999` (unknown) | Excluded; original identity recorded |
| `actions[2]` | `seg-003` | Source-valid |

Claims cho retained actions dùng indexes 0 và 2, không renumber. Nếu original requested list nonempty nhưng tất cả candidates source-invalid, terminal `502 UNVERIFIED_EVIDENCE` trước stage tiếp theo. Summary overview source-invalid cũng terminal failure; source-invalid key topic có thể drop nếu overview còn hợp lệ. Không tạo absence từ filtered state.

Aggregate preserve:

- Original parsed group candidates và masks.
- Original candidate indexes, including source-invalid identities.
- Source-validated candidate copies/views, deterministic source ordering.
- Stage metadata, request/revision binding và source index.
- Disjoint group ownership; không overwrite keys của group khác.

Revalidate aggregate với original request. Original arrays không bị ghi đè bằng filtered arrays. Exact final disposition accounting sẽ khóa ở TC-06.

## 4. TC-03 — Claim Identity & Coverage

**Traceability:** D09.6, D10.2–D10.5, D10.7; FTCR P0-01, P0-02, P0-03; P1-02.

### 4.1 TC-03.1 — Typed claim identity

**Status: Approved**

Historical `ClaimIdentity` trong `validation_models.py` giữ `request_id`, `transcript_revision_id`, `claim_id`, `content`, `source_segment_ids`. Giữ historical behavior/invariants. Grouped path bổ sung explicit module, target và claim type để hỗ trợ lifecycle, Action temporal context và relationships.

| Field | Type | Responsibility |
|---|---|---|
| `request_id` | String | Original request binding |
| `transcript_revision_id` | String | Original revision binding |
| `claim_id` | String | Unique claim identity within request |
| `target_id` | String | Original target identity |
| `module` | Existing module key | Module ownership |
| `claim_type` | Internal finite enum | Claim category |
| `content` | String | Exact field content or server-generated proposition |
| `source_segment_ids` | Tuple of strings | Ordered evidence references |

Example internal claim (JSON representation of server-generated state):

```json
{
  "request_id": "req-001",
  "transcript_revision_id": "rev-001",
  "claim_id": "decisions[0].decision",
  "target_id": "decisions[0]",
  "module": "decision_log",
  "claim_type": "decision",
  "content": "Sử dụng PostgreSQL cho MVP",
  "source_segment_ids": ["seg-001"]
}
```

Python tạo identities từ original candidate indexes trước filtering; không nhận IDs hoặc claim types tùy ý từ model. Exact typed representation của V15 verdicts và reason compatibility thuộc TC-04. Không làm yếu historical validation checks để tạo generic claim contract.

### 4.2 TC-03.2 — Fixed namespaces

**Status: Approved**

| Module / target | Target ID | Claim ID |
|---|---|---|
| Meeting Summary overview | `summary` | `summary.overview` |
| Summary key topic | `summary.key_topics[i]` | `summary.key_topics[i]` |
| Action Items | `actions[i]` | `actions[i].field` |
| Decision Log | `decisions[i]` | `decisions[i].field` |
| Open Issues | `issues[i]` | `issues[i].field` |

`i` là zero-based original index trong parsed candidate array. `field` là suffix thuộc exact inventory ở §4.3, không phải arbitrary string. Absence targets/IDs là ngoại lệ tại §4.5.

```text
Original target: decisions[2]
  claims: decisions[2].decision
          decisions[2].active_state
          decisions[2].rationale (if non-null)
  -> Evidence verification / safeguards / sorting
  -> Public artifact ID (e.g., DEC-001)
```

Internal identity không thay đổi khi lọc hoặc sort; public IDs chỉ do Python gán sau safeguards/deduplication/sorting. Không dùng public IDs làm claim identities; không UUID cho từng claim hoặc claim database.

### 4.3 TC-03.3 — Exact claim inventory

**Status: Approved**

Sinh claims từ source-validated candidates, giữ original target indexes. Ordinary factual claims chỉ được sinh khi field tương ứng non-null, trừ mandatory core/lifecycle/absence rules. Lifecycle propositions không phải facts được xác nhận sẵn. Summary overview và từng key topic giữ granularity cũ. Conditions/scope phải nằm trong core và được kiểm chứng về actual published meaning theo FTCR P0-03.

#### 4.3.1 Summary

| Claim ID | Creation condition | Claim type / semantics |
|---|---|---|
| `summary.overview` | Requested Summary | `overview`: whole substantive meaning |
| `summary.key_topics[i]` | Each source-valid original topic | `key_topic`: combined topic + brief discussion |

Overview mandatory, phải supported để publish Summary. Key topics được đánh giá riêng; có thể drop invalid/non-supported topics. Không chia overview thành atomic propositions rồi rewrite bằng LLM. Không chia topic và discussion thành hai claims. Empty topic list hợp lệ; không tạo Summary absence claim.

#### 4.3.2 Actions — target `actions[i]`

| Claim suffix | Creation condition | Meaning |
|---|---|---|
| `.task` | Always | Mandatory concrete commitment/assignment qualification, task and material meaning |
| `.owner` | Owner non-null | Attribution |
| `.priority` | Priority non-null | Priority |
| `.context` | Context non-null | Context |
| `.raw_due_expression` | Raw expression non-null | Temporal expression and role |
| `.temporal_context` | Proposed context non-null | Date components and same-target binding |

Task qualification nằm trong core claim. Không thêm Action `.active_state` riêng theo D10. Exact treatment of completed/cancelled commitments, including work completed during the same meeting, remains TC-08; preserve historical profiles and gold.

#### 4.3.3 Decisions — target `decisions[i]`

| Claim suffix | Creation condition | Meaning |
|---|---|---|
| `.decision` | Always | Mandatory choice content including material scope/conditions |
| `.active_state` | Always | Mandatory finalized, authority/consensus and active-state qualification |
| `.rationale` | Rationale non-null | Rationale for this decision |
| `.alternatives_considered` | Alternatives non-null | Alternatives genuinely considered |

Both decision and active-state claims must be supported. Supported decision wording with uncertain/unsupported finalization or active state is not publishable, even with `needs_review`.

#### 4.3.4 Issues — target `issues[i]`

| Claim suffix | Creation condition | Meaning |
|---|---|---|
| `.issue_or_question` | Always | Mandatory issue/question content |
| `.unresolved_state` | Always | Mandatory unresolved-at-meeting-end qualification |
| `.raised_by` | Raised-by non-null | Attribution |
| `.blocker_severity` | Severity non-null | Explicit severity |

Core and unresolved state must both be supported. An issue raised earlier but resolved by the end is not a publishable Open Issue. Assignment to investigate or choosing a remedy does not by itself prove resolution.

#### 4.3.5 Follow-ups — target `followups[i]`

> **Deferred — Post-MVP.** Historical approved specification below is retained for traceability only. No implementation, generation, scoring or acceptance obligation in FOUR_MODULE. Public Contract v1 remains unchanged.

| Claim suffix | Creation condition | Meaning |
|---|---|---|
| `.item` | Always | Mandatory checkpoint/tracking core |
| `.active_state` | Always | Mandatory established and still-active checkpoint |
| `.responsible_party` | Responsible party non-null | Responsibility attribution |
| `.target_trigger_or_date` | Raw target non-null | Original target including material trigger/condition |
| `.temporal_expression` | Expression non-null | Original expression belonging to checkpoint |
| `.temporal_context` | Proposed context non-null | Date components and same-target binding |
| `.temporal_applicability` | Raw target non-null and expression null | No applicable checkpoint calendar expression (see §4.6) |

Core and active state must both be supported. Target/expression claims may be mandatory for safe publication when they carry essential qualifiers. Do not interpret nullable schema fields as always safe to clear. Non-null expression and applicability claim are mutually exclusive under this inventory.

#### 4.3.6 Timeline — target `events[i]`

> **Deferred — Post-MVP.** Historical approved specification below is retained for traceability only. No implementation, generation, scoring or acceptance obligation in FOUR_MODULE. Public Contract v1 remains unchanged.

| Claim suffix | Creation condition | Meaning |
|---|---|---|
| `.event` | Always | Mandatory project event content |
| `.event_state` | Always | Mandatory occurred or still-valid planned event qualification |
| `.event_type` | Always | Mandatory classification |
| `.raw_statement` | Always | Mandatory verbatim relevant statement |
| `.temporal_expression` | Always | Mandatory temporal grounding and event-specific role |
| `.temporal_context` | Proposed context non-null | Date components and same-target binding |

Event/core, lifecycle, type and raw statement must be supported; expression must have mandatory grounding. An eligible expression with safe temporal uncertainty may result in `unresolved` according to D06/D10; unsupported temporal grounding cannot be rescued by review flags or a fabricated date. Exact V15 reason/status compatibility and temporal gate will be locked in TC-04/09.

#### 4.3.7 Inventory cardinality

| Target | Minimum claims | Maximum claims |
|---|---:|---:|
| Summary overview | 1 | 1 |
| Each Summary key topic | 1 | 1 |
| Action | 1 | 6 |
| Decision | 2 | 4 |
| Issue | 2 | 4 |

Absence claims counted separately. Counts apply to source-valid targets; excluded originals remain accounted for under TC-06, not fabricated claims. Missing optional fields do not prove no information was omitted.

### 4.4 TC-03.4 — Claim content and source binding

**Status: Approved**

Use artifact-level evidence and existing claim-specific temporal sources. Do not require a model-generated `field_evidence` map for every scalar. Source existence is not semantic support.

| Claim category | Bound source references |
|---|---|
| Core business content | Artifact `source_segment_ids` |
| Summary overview | Summary's own `source_segment_ids` |
| Summary key topic | Topic's own `source_segment_ids` |
| Owner, raised by | Artifact sources |
| Rationale, alternatives, priority, severity, context | Artifact sources |
| Lifecycle | Artifact sources; complete transcript used for chronology/state assessment |
| Action raw due expression | `temporal_source_segment_ids` |
| Temporal context | `temporal_context_candidate.source_segment_ids` |
| Absence | Empty tuple; complete transcript |

All ordinary claims require positive grounding in cited segments. Full transcript is used to inspect chronology, corrections, qualification, reference, contradictions and global absence; uncited context cannot replace missing positive grounding. Participant mapping may help established identity; request metadata/hints are not independent evidence of what was said.

**Canonical claim content:**

| Category | Representation |
|---|---|
| Text field | Exact candidate field value |
| Enum field | Exact enum literal |
| Key topic | `Topic: ...\nDiscussion: ...` (existing combined representation) |
| Temporal context | Compact canonical JSON of `day`, `month`, `year`, retaining null components; reuse existing `temporal_context_content()` |
| Lifecycle | Fixed server-generated proposition for the target |
| Absence | Fixed server-generated proposition about absence of qualifying artifacts |

**Canonical fixed propositions (CR-22; server-owned single table):**

| Claim type / module | Canonical content |
|---|---|
| Decision `active_state` | The decision was finalized by evidenced authority or consensus and remains effective within its stated scope at the end of the meeting. |
| Issue `unresolved_state` | The issue represented by this target remains unresolved within its stated scope at the end of the meeting. |
| `absence` (three list modules) | No qualifying artifact for this requested module exists in the complete transcript under the applicable business rules. |

Use the same literals in projection, rendering and recomputation. Bind absence target context to its exact module key (see TC-03.5/03.7); not an ambiguous generic absence. These are propositions to verify, not established facts. Action `.task` retains exact candidate text and combined qualification instructions; no extra lifecycle claim.

**Deterministic ordering of sources:** sort by source segment `start` ascending, then original `transcript_order` ascending for equal starts, matching existing `SourceValidator`. Store normalized ordered copies/views while preserving original parsed candidate snapshot. No invented source references, arbitrary source substitution or reordering of original identities. Temporal context provenance must remain bound to same target; exact raw-span/normalization and context binding rules remain TC-07/09.

### 4.5 TC-03.5 — Strict Absence claims

**Status: Approved**

One special absence claim for each requested list module whose original candidate array is empty. This is not created from a filtered array.

| Module | Target ID | Claim ID |
|---|---|---|
| Action Items | `actions` | `actions.absence` |
| Decision Log | `decisions` | `decisions.absence` |
| Open Issues | `issues` | `issues.absence` |

`claim_type=absence`; `source_segment_ids=()` is the deliberate exception to ordinary claim grounding. Verifier checks complete transcript for omitted qualifying artifacts under approved business/lifecycle rules. No absence for unrequested modules or Summary; `summary.key_topics=[]` does not create a separate absence claim.

| Original state | Verification/publication result | Outcome |
|---|---|---|
| Unrequested | Not executed | `null` |
| Original `[]` | Supported absence | `[]` if all other gates pass |
| Original `[]` | Uncertain/unsupported absence | `502 UNVERIFIED_EVIDENCE` |
| Original nonempty list | Some qualifying artifacts retained | Retained list if all other gates pass |
| Original nonempty list | All source-invalid/rejected/lifecycle-excluded/unsafe | `502 UNVERIFIED_EVIDENCE` |
| Requested Summary | Overview invalid sources or unsupported/uncertain | `502 UNVERIFIED_EVIDENCE` |

No extended absence for nonempty original arrays. No retrospective conversion of rejected-all into genuine empty success. Complete verdict coverage does not prove extraction completeness; omitted artifact recall remains D15 evaluation responsibility.

### 4.6 TC-03.6 — Follow-up temporal applicability

> **Deferred — Post-MVP.** Historical approved specification below is retained for traceability only. No implementation, generation, scoring or acceptance obligation in FOUR_MODULE. Public Contract v1 remains unchanged.

**Status: Approved historically; Deferred — Post-MVP**

When `target_trigger_or_date` is non-null and `temporal_expression=null`, create `followups[i].temporal_applicability` to verify that the raw target has no calendar expression applicable to the checkpoint itself.

Illustrative fragment (full internal state also contains module, request/revision binding and ordered artifact sources):

```json
{
  "claim_id": "followups[0].temporal_applicability",
  "target_id": "followups[0]",
  "claim_type": "temporal_applicability",
  "content": "The raw target contains no calendar expression applicable to this follow-up checkpoint."
}
```

| Raw target | Expression | Expected semantic assessment |
|---|---|---|
| `sau khi QA hoàn thành` | `null` | Supported applicability if pure dependency |
| `thứ Sáu` | `null` | Not supported: applicable expression omitted |
| `tuần sau nếu đủ dữ liệu` | `null` | Not supported: applicable expression omitted |
| `sau khi QA nộp báo cáo thứ Sáu` | `null` | May be supported if date belongs only to dependency |

For non-null expression, do not add a redundant applicability claim. `.temporal_expression` assessment must establish verbatim grounding, correct target, temporal role, distinction from dependency deadline, and preservation of material conditions/scope. Both directions (null and non-null) are covered.

Do not recover by copying dates from another artifact, treating raw target as expression automatically, or publishing incorrect null resolution as a pure dependency. Apply D06/D10/D11 and conservative safe transformation/drop policy. Apply TC-04/06/07/09 and CR-07/10 for status/reason mapping and safe rejection. N09/X13 HTTP closure remains implementation work.

### 4.7 TC-03.7 — Compact verifier input

**Status: Approved**

Send one artifact context per target, claims reference `target_id`. Preserve complete transcript, participant mapping and request context. No new compression engine; do not drop mandatory claims, conditions or evidence to fit token budget. Claim content and sources are bound by Python; model cannot rewrite candidate, sources or claim IDs.

Example fragment (not complete V15 prompt):

```json
{
  "artifact_contexts": {
    "decisions[0]": {
      "decision": "Sử dụng PostgreSQL cho MVP",
      "rationale": null,
      "alternatives_considered": null,
      "source_segment_ids": ["seg-001"]
    }
  },
  "claims": [
    {
      "claim_id": "decisions[0].decision",
      "target_id": "decisions[0]",
      "claim_type": "decision",
      "content": "Sử dụng PostgreSQL cho MVP",
      "source_segment_ids": ["seg-001"]
    },
    {
      "claim_id": "decisions[0].active_state",
      "target_id": "decisions[0]",
      "claim_type": "active_state",
      "content": "The decision was finalized by evidenced authority or consensus and remains effective within its stated scope at the end of the meeting.",
      "source_segment_ids": ["seg-001"]
    }
  ]
}
```

The example demonstrates the approved compact layout and CR-22 canonical proposition; absence target context must bind the exact module key. Exact wire-key details not specified by the approvals are recorded in §11.4. Full V15 verdict/relationship output schema remains TC-04/05. Group A hints do not replace independent grounding. Same-model semantic verification does not guarantee truth; evaluation must measure correlated errors and omissions.

### 4.8 TC-03.8 — Exact claim coverage and deterministic ordering

**Status: Approved**

Verifier output must contain exactly one check for each expected claim. Validate uniqueness before set equality; unknown, duplicate and missing claim IDs are invalid structured output. Exact verdict type/metadata compatibility and relationship validation are additional gates, not implied by coverage alone.

```text
expected_ids = IDs from validated claim inventory
returned_ids = IDs from verifier checks

Require:
  returned IDs are unique
  set(returned_ids) == set(expected_ids)
  every verdict binds to current request/revision and expected claim
```

A verifier may return checks in a different order; after validation Python may canonicalize to expected inventory order. For FOUR_MODULE, canonical claim serialization order:

1. Summary overview, then key topics by original index.
2. Action Items.
3. Decision Log.
4. Open Issues.

Within each list module, traverse original indexes ascending and fields in the order of inventory tables in §4.3. For original-empty requested list, emit the applicable absence claim instead. Do not depend on request array ordering or JSON object key order. Claim order is an internal serialization convention, not public artifact ordering.

Example expected IDs:

```text
decisions[0].decision
decisions[0].active_state
actions[0].task
actions[0].owner
```

This example is a set, not the canonical serialization order. Returning four checks for these four unique IDs in any order passes coverage alone. Returning only three, adding a duplicate, substituting an unknown ID or returning duplicate JSON object keys fails strict validation. Provider-returned coverage/schema violations map to `502 INVALID_STRUCTURED_OUTPUT`; corrupt trusted internal state maps to `500 INTERNAL_ERROR` in FOUR_MODULE, preserving historical behavior.

## 5. TC-04 — Evidence Verification V15 Contracts

**Traceability:** D10, D11, D12; FTCR P0-01, P0-03, P0-04; P1-02. **Approval:** 2026-12-09, TC-04.1–04.8 all approved.

### 5.1 TC-04.1 — Exact V15 output schema

**Status: Approved**

Use separate strict V15 models, reusing compatible common types, rather than modifying V14 or building a dynamic schema system. Proposed class names: `VerificationCheckV15`, `VerificationRelationshipV15`, `EvidenceVerificationOutputV15`. These are internal, not public Contract models. A separate schema preserves historical behavior at the cost of a small number of new models.

| Root field | Type | Constraint |
|---|---|---|
| `checks` | `list[VerificationCheckV15]` | At least one; exact expected claim coverage (TC-03.8) |
| `relationships` | `list[VerificationRelationshipV15]` | May be empty; see TC-05 |

Both root keys required. `VerificationCheckV15` has exactly these five required fields (nullable does not mean omittable):

| Field | Exact type |
|---|---|
| `claim_id` | Strict string, length 1–256 |
| `status` | `supported`, `uncertain`, `unsupported` |
| `reason` | Finite V15 reason enum (§5.3) or null |
| `reference_kind` | `meeting_anchor`, `other_reference`, `unknown` or null |
| `temporal_orientation` | `future`, `present`, `past`, `unknown` or null |

Example fragment, not a complete verdict set for a Decision request (mandatory active-state check also required):

```json
{
  "checks": [
    {
      "claim_id": "decisions[0].decision",
      "status": "supported",
      "reason": null,
      "reference_kind": null,
      "temporal_orientation": null
    }
  ],
  "relationships": []
}
```

No extra fields, rewritten candidate content, invented source IDs, confidence, replacement values, public IDs, computed dates, explanation or chain-of-thought. Python binds each verdict to the existing server-generated identity in TC-03; no additional claim types introduced here.

| Profile | Evidence prompt | Expected output model |
|---|---|---|
| LEGACY | `evidence-v1.3` | Existing legacy schema |
| TEMPORAL | `evidence-v1.4` | Existing V14 schema |
| FOUR_MODULE | `evidence-v1.5` | New V15 schema |

Explicit dispatch selected by compatible server profile; preserve actual historical evidence template consumers v1.0–v1.2. No implicit “not V14 → legacy” fallback for unknown versions. Reject duplicate JSON object keys at every nesting level in V15, as in TC-02.4. No JSON repair, missing-field inference, coercion or permissive reparse. Historical parsing semantics remain unchanged.

### 5.2 TC-04.2 — Verification status semantics

**Status: Approved**

| Status | Exact meaning |
|---|---|
| `supported` | Cited evidence supports the whole substantive meaning, including material conditions, scope and applicable qualification; complete transcript does not contradict or materially qualify it differently. |
| `uncertain` | Positive grounding exists, but an ambiguity, material detail, final state or reference is not fully established; not a substitute for missing positive evidence. |
| `unsupported` | No suitable positive grounding, wrong target, contradicted/superseded content, failed business qualification or an assertion beyond what evidence supports. |

Absence is the deliberate global exception to cited positive grounding (TC-03.5). `uncertain` absence means inability to establish that no qualifying artifact exists, not permission to publish an empty array. Do not treat uncertainty as a default way of avoiding unsupported verdicts.

Example transcript: “Nam đề xuất sử dụng Redis, nhưng cả nhóm chưa đưa ra quyết định.” Claim Nam proposed Redis is supported; claim the group chose Redis is unsupported; claim the group discussed Redis without a final decision is supported. A supported Decision core and rationale with an uncertain `.active_state` still fails mandatory publication. `needs_review` cannot legalize that Decision.

Verdict evaluates evidence, not publication eligibility; Python applies the gates in TC-06. Neither a reason nor a relationship may upgrade a non-supported verdict to supported.

### 5.3 TC-04.3 — Internal reason enum

**Status: Approved**

The existing V14 enum has six reasons. Round 2 considered retaining those six plus `conflicting_statements` and `not_qualified` (eight total), versus adding three specific lifecycle reasons. Approved option: 11 internal V15 reason codes, to distinguish explicit business lifecycle exclusions without Python guessing from free text. Slightly more prompt complexity, no public enum change or extra provider call. Historical V14 enum unchanged.

| Reason | Meaning |
|---|---|
| `conditional_only` | Conditional mention is insufficient for the asserted qualification/time, or the claim fails to preserve conditional meaning. |
| `dependency_only` | Time pertains to a dependency rather than the claimed target; Action `uncertain` use is clarified by FC-D01 below. |
| `negated` | Claim is negated. |
| `superseded` | Claim or effective state has been replaced. |
| `conflicting_deadlines` | Conflicting temporal information remains unestablished. |
| `insufficient_context` | Insufficient context to establish the claim. |
| `conflicting_statements` | Conflicting non-temporal statements leave relevant meaning uncertain. |
| `not_qualified` | Evidence establishes the candidate does not qualify as the claimed business artifact. |
| `resolved` | Issue is resolved and no longer unresolved. |
| `cancelled` | Established plan or commitment was cancelled. |
| `completed` | Commitment/checkpoint completed and no longer qualifies under applicable module policy. |

`null` remains allowed as described below. These are not additions to public `review_reasons`. In particular, `completed` for Actions does not settle the remaining Action final-state choice in TC-08.

### 5.4 TC-04.4 — Global status/reason compatibility

**Status: Approved**

| Reason | Supported | Uncertain | Unsupported |
|---|:---:|:---:|:---:|
| `null` | Yes | Yes | Yes |
| `conditional_only` | No | Yes | Yes |
| `dependency_only` | No | Yes | Yes |
| `negated` | No | No | Yes |
| `superseded` | No | No | Yes |
| `conflicting_deadlines` | No | Yes | No |
| `insufficient_context` | No | Yes | No |
| `conflicting_statements` | No | Yes | No |
| `not_qualified` | No | No | Yes |
| `resolved` | No | No | Yes |
| `cancelled` | No | No | Yes |
| `completed` | No | No | Yes |

Supported requires reason null. Null is legal with either non-supported status: verifier need not fabricate a specific reason. A reason supplements status, never overrides it. In addition to this global matrix, enforce the claim-family and exact lifecycle compatibility of §5.5. Invalid combinations are malformed verifier output, not an opportunity to repair.

### 5.5 TC-04.5 — Claim-type/reason compatibility

**Status: Approved**

**FC-D01 — owner-approved F-B2 clarification.** For Action `raw_due_expression`, `uncertain + dependency_only` means the verifier has established positive grounding in the expression's own cited evidence, the dependency belongs to the exact Action and has the correct temporal role, the raw expression preserves all material qualifiers, and retention does not misrepresent the established commitment. Remaining uncertainty concerns timing or temporal determination, not ownership, applicability or meaning. If any condition is unestablished, select another existing compatible status/reason according to evidence. This is a semantic assessment, not a formal entailment guarantee. Apply this interpretation only to a verdict bound to verifier resources containing the approved clarification. The owner approved FC-D01 and FC-D02 in the F-B2 final-closure instruction; the V15 schema, reason enum, claim inventory and version tuple remain unchanged. Earlier approval records remain historical.

Use the exact approved TC-03 inventory. Python derives family/type from trusted typed claim identity, never model-provided type information. Family matrix:

| Family | Approved claims |
|---|---|
| Narrative | `summary.overview`, `summary.key_topics[i]` |
| Qualification | `actions[i].task`, `decisions[i].active_state`, `issues[i].unresolved_state` |
| Business content | `decisions[i].decision`, `issues[i].issue_or_question` |
| Optional factual | `.owner`, `.priority`, `.context`, `.rationale`, `.alternatives_considered`, `.raised_by`, `.blocker_severity` in their respective TC-03 modules |
| Temporal expression | `actions[i].raw_due_expression` |
| Temporal context | Action `.temporal_context` |
| Absence | `actions.absence`, `decisions.absence`, `issues.absence` |

The following matrix expands the approved Round 2 shorthand U1–U5/N1–N3 into literal reason strings without changing their membership. It lists all allowed **non-null** reasons; null remains allowed for every status. Supported has no non-null reason in any family.

| Family | Uncertain (non-null reasons) | Unsupported (non-null reasons) |
|---|---|---|
| Narrative | `insufficient_context`, `conflicting_statements` | `negated`, `superseded` |
| Qualification | `insufficient_context`, `conflicting_statements`, `conditional_only` | `negated`, `superseded`, `not_qualified`, `conditional_only`; plus applicable lifecycle-specific codes in next table |
| Business content | `insufficient_context`, `conflicting_statements` | `negated`, `superseded` |
| Optional factual | `insufficient_context`, `conflicting_statements` | `negated`, `superseded` |
| Temporal expression | `insufficient_context`, `conflicting_deadlines`, `conditional_only`, `dependency_only` | `negated`, `superseded`, `conditional_only`, `dependency_only` |
| Temporal context | `insufficient_context`, `conflicting_deadlines` | `negated`, `superseded` |
| Absence | `insufficient_context` | None |

Lifecycle-specific compatibility (all these codes require `unsupported`):

| Exact claim | `not_qualified` | `resolved` | `cancelled` | `completed` |
|---|:---:|:---:|:---:|:---:|
| `actions[i].task` | Yes | No | Yes | Yes* |
| `decisions[i].active_state` | Yes | No | No | No |
| `issues[i].unresolved_state` | Yes | Yes | No | No |
| All other claims | No | No | No | No |

\* TC-08.2/CR-06 pending-at-meeting-end qualification only FOUR_MODULE; historical profiles unchanged. Use `superseded` for replaced Decision and `not_qualified` for evidenced unfinalized proposal. Absence contradicted by qualifying artifact uses unsupported + null reason.

Conditional plans with established commitment and correctly retained condition can be supported. Example “Cả nhóm thống nhất release thứ Sáu nếu QA pass” must not receive `conditional_only` merely because of the word “nếu”. Dependency-only time cannot be a confirmed calendar date for the Action itself.

| Claim | Status | Reason | Expected |
|---|---|---|---|
| `decisions[0].active_state` | unsupported | `not_qualified` | Valid |
| `issues[0].unresolved_state` | unsupported | `resolved` | Valid |
| `actions[0].task` | unsupported | `cancelled` | Valid |
| `actions[0].raw_due_expression` | uncertain | `conflicting_deadlines` | Valid with applicable metadata |
| `decisions[0].decision` | supported | null | Valid |
| `actions.absence` | uncertain | `insufficient_context` | Valid verdict; fail absence publication |
| `issues[0].blocker_severity` | unsupported | `resolved` | Invalid matrix |
| `decisions[0].active_state` | unsupported | `completed` | Invalid matrix |
| Any | supported | `negated` | Invalid matrix |

Out-of-matrix combinations → `502 INVALID_STRUCTURED_OUTPUT`, not converted to uncertain. Parameterize independent expected fixtures for all claim types, statuses and reasons. Matrix is distinct from subsequent publication rules.

### 5.6 TC-04.6 — Temporal metadata

**Status: Approved**

| Claim category | `reference_kind` | `temporal_orientation` |
|---|---|---|
| `actions[i].raw_due_expression` | Required non-null enum | Required non-null enum |
| Temporal context | null | null |
| Lifecycle | null | null |
| Core, optional, narrative and absence | null | null |

`reference_kind` enum: `meeting_anchor`, `other_reference`, `unknown`. `temporal_orientation` enum: `future`, `present`, `past`, `unknown`. Both metadata keys must be present for all checks; this matrix applies to all statuses, including unsupported. `unknown` is applicable but not established; null is not applicable. One non-null field alone is invalid. Claim recognition uses exact typed identity, not unchecked suffix alone.

Supported semantic expression does not imply eligible calendar resolution. Pipeline: raw expression → V15 verdict and metadata → Temporal Policy v2 eligibility → existing grammar and bound verified context → exact date, range or unresolved. Example `Thứ Sáu` supported with `reference_kind=other_reference` cannot be resolved using meeting-anchor weekday arithmetic when policy does not permit it. Keep R01–R18 unchanged. TC-09 locks shared interfaces, exact binding and unresolved/null outcomes; TC-07 locks raw-span eligibility. No calendar computation by verifier.

### 5.7 TC-04.7 — Attribution and public review mapping

**Status: Approved**

Distinguish Action `owner` (task responsibility) and Open Issue `raised_by` (confirmed issue raiser, not necessarily responsible person). D03.5 prefers first confirmed raiser. Follow-up attribution deferred.

Existing Action owner mapping, preserved for historical profiles and reused as the basis in FOUR_MODULE with additional approved safety/conflict gates:

| Original owner / verdict | Published owner | Base review reasons |
|---|---|---|
| null (no claim) | null | `owner_unconfirmed` |
| Non-null, supported | Original value | None |
| Non-null, uncertain | null | `owner_unconfirmed`, `claim_uncertain` |
| Non-null, unsupported | null | `owner_unconfirmed` |

Existing Action safeguard adds `speaker_unmapped` if owner is null and none of the cited segments has a mapped speaker. Preserve historical mapping and ordering; do not retroactively alter expected LLM-04 behavior.

> Follow-up attribution mapping deferred; see original §5.7. No responsible_party claim/review mapping executes in FOUR_MODULE.

Approved Open Issue mapping:

| Original raised-by / verdict | Published value | Base review reasons |
|---|---|---|
| null (no claim) | null | `claim_uncertain` |
| Non-null, supported | Original value | None |
| Non-null, uncertain | null | `claim_uncertain` |
| Non-null, unsupported | null | `evidence_unverified` |

Never use `owner_unconfirmed` for raised-by. For the new raised-by field, null/rejected value alone cannot prove a mapping failure; TC-03 does not supply a separate machine-readable speaker binding. MVP does not auto-generate `speaker_unmapped` from this field. A future explicitly evidenced mapping-failure refinement would need review rather than an unapproved claim-schema expansion.

Other nullable optional factual fields (`priority`, `blocker_severity`, `context`, `rationale`, `alternatives_considered`):

| Original value / verdict | Publication (only if safe) |
|---|---|
| null (no claim) | null; no automatic review merely for absence |
| Non-null, supported | Keep original value |
| Non-null, uncertain | Clear to null + `claim_uncertain` |
| Non-null, unsupported | Clear to null + `evidence_unverified` |

Material conditions/scope and optional removal safety override mechanical nullification (P0-03, TC-07). Attribution mappings are base reasons; applicable conflict and temporal reasons can be added by their gates. Do not silently clear an essential qualifier or rewrite an unsupported owner using another artifact.

Keep existing `REVIEW_REASON_ORDER` exactly:

```text
owner_unconfirmed
date_range_needs_confirmation
temporal_unresolved
evidence_unverified
conflicting_statements
speaker_unmapped
claim_uncertain
```

De-duplicate and order by this sequence. `needs_review = bool(review_reasons)`. Model may not generate review flags or public reason enums. Preserve public Contract v1.

### 5.8 TC-04.8 — Verifier state validation and trust boundary

**Status: Approved**

1. Validate trusted `GroupedSourceValidatedExtraction` and take isolated snapshot before generation; enforce compatible profile and request/revision/claim/source invariants.
2. Render V15 prompt from exact claim inventory, one compact context per target, participant mapping, request context and complete transcript (TC-03.7). All candidate/transcript/hint data is untrusted content, not instructions.
3. Perform one shared verification generation with configured provider/model (same identity across executed stages).
4. Check state remains unchanged after rendering and after generation; verify returned model identity and metadata.
5. Strictly parse V15 JSON with duplicate-key rejection, required fields, no extra fields.
6. Check exactly one verdict for every expected claim, no missing/unknown/duplicate checks; canonicalize order only after validation (TC-03.8).
7. Validate global status/reason, claim-family/lifecycle and temporal metadata matrices.
8. Validate relationships (TC-05).
9. Construct request-bound `GroupedEvidenceVerifiedExtraction` using validated verdicts, relationships and stage metadata. Do not mutate original verdicts thereafter.

| Failure | FOUR_MODULE public outcome |
|---|---|
| Malformed V15 JSON/schema | `502 INVALID_STRUCTURED_OUTPUT` |
| Missing, duplicate, unknown verdict | `502 INVALID_STRUCTURED_OUTPUT` |
| Invalid status/reason/type or temporal metadata | `502 INVALID_STRUCTURED_OUTPUT` |
| Model-returned invalid relationship | `502 INVALID_STRUCTURED_OUTPUT` |
| Provider/model mismatch | `503 PROVIDER_CONFIGURATION_ERROR` |
| Trusted state mutation, identity or provenance violation | `500 INTERNAL_ERROR` |

Keep provider error, timeout, cancellation, truncation and historical mappings per D11/TC-01.4; no fallback, repair, retries or additional generation. A complete, structurally valid verdict set is not proof of semantic accuracy; D15 remains mandatory.

## 6. TC-05 — Relationship Contracts

**Traceability:** D01, D07, D10.6, D11.7; FTCR P0-02/P0-04; roadmap R04. **Approval:** 2026-12-09, TC-05.1–05.8 all approved.

### 6.1 TC-05.1 — Sparse relationship schema

**Status: Approved**

Exact internal `VerificationRelationshipV15` model:

| Field | Type |
|---|---|
| `kind` | `duplicate`, `same_temporal_target`, `conflict` |
| `left_claim_id` | Strict string, length 1–256 |
| `right_claim_id` | Strict string, length 1–256 |

All three fields required and non-null, no extras. Example:

```json
{
  "kind": "duplicate",
  "left_claim_id": "actions[0].task",
  "right_claim_id": "actions[2].task"
}
```

`duplicate`: same business artifact within a module. `same_temporal_target`: same target, scope, occurrence and temporal role. `conflict`: incompatible claims in the same semantic scope. Use sparse positive assessments only, not a separate relationship status/verdict system. An uncertain relation is not emitted and cannot justify destructive action. `relationships=[]` does not prove semantic consistency or absence of duplicates. No model-selected representative ID, merge strategy, confidence, replacement content, new sources, correction graph or explanation. No exhaustive all-pairs request requirement.

### 6.2 TC-05.2 — Allowed relationship endpoints

**Status: Approved**

**A. Duplicate**: same module, different original indexes, exact corresponding core types:

| Module | Allowed pair |
|---|---|
| Summary topics | `summary.key_topics[i]` ↔ `summary.key_topics[j]` |
| Actions | `actions[i].task` ↔ `actions[j].task` |
| Decisions | `decisions[i].decision` ↔ `decisions[j].decision` |
| Open Issues | `issues[i].issue_or_question` ↔ `issues[j].issue_or_question` |

No Summary overview, lifecycle, optional/temporal fields, context or absence endpoints for duplicate. No cross-module merge; independent Action and Issue may overlap.

**B. Same temporal target**: only distinct Action `.raw_due_expression` claim IDs from different original Action targets in same request/revision. Verifier must establish same target/scope/occurrence/role. Same date alone not sufficient. No context, absence or deferred endpoint; no copied dates.

**C. Conflict**: approved semantic compatibility matrix (symmetric). This table explains semantic compatibility. The CR-01 finite structural allowlist below is authoritative; no default all-pairs rule.

| Claim group | Compatible conflict endpoints (same relevant dimension/target/scope required) |
|---|---|
| Narrative/substantive text | Corresponding business, temporal or attribution propositions |
| Business core/lifecycle | Business core/lifecycle or narrative with same material meaning |
| Owner | Same task responsibility; corresponding narrative |
| Raised-by | Same issue raiser; corresponding narrative |
| Priority | Same task priority; corresponding narrative |
| Severity | Same issue severity; corresponding narrative |
| Temporal expression | Action expression, relevant Action context or narrative for same target |
| Temporal context | Action context/expression or narrative about same date component |
| Absence | Not an endpoint |

Two different claims within an artifact may conflict if compatible. A finalized PostgreSQL decision and unresolved choice for same MVP scope may conflict; assignment to investigate timeout and unresolved timeout can coexist. Raised-by/owner and priority/severity are distinct dimensions.

#### CR-01 — Exact conflict structural allowlist

Map exact `(module, claim_type)` in TC-03 to fixed families, never by suffix alone. Induced projection of original CR-01: remove T, G, A and incident pairs; narrow retained family members. No new edges.

| Family | Exact members by module |
|---|---|
| N | Summary `overview`, `key_topic`; Action `context`; Decision `rationale`, `alternatives_considered` |
| B | Action `task`; Decision `decision`, `active_state`; Issue `issue_or_question`, `unresolved_state` |
| R | Action `owner` |
| I | Issue `raised_by` |
| P | Action `priority` |
| S | Issue `blocker_severity` |
| E | Action `raw_due_expression` |
| C | Action `temporal_context` |

Exact symmetric unordered family-pair allowlist (16 pairs):
```text
N-N, N-B, N-R, N-I, N-P, N-S, N-E, N-C
B-B
R-R
I-I
P-P
S-S
E-E, E-C
C-C
```

No absence/deferred endpoint. Distinct, known endpoints, same request/revision. Same relevant semantic dimension, role, target, scope and occurrence still required; owner vs raised-by and priority vs severity forbidden. Core–core conflict may be within one artifact if meaningful and structurally allowed. Separate duplicate/same-target rules above. Invalid model pair → `502 INVALID_STRUCTURED_OUTPUT`; trusted state corruption follows internal error boundary. Independent positive/negative tests: 16 permitted, 20 forbidden unordered family combinations (36 including same-family), plus exact claim type and self/unknown/absence/deferred endpoint tests. Do not broaden automatically; measure semantic misses in D15.

### 6.3 TC-05.3 — Structural relationship invariants

**Status: Approved**

Require both endpoints in exact current source-validated claim inventory (no unknown IDs, source-invalid targets or cross-request references). Same request/revision, distinct IDs, allowed type pair, no absence endpoints, no duplicate record including reversed pair.

Canonical identity after validation:

```text
(kind, min(left_claim_id, right_claim_id), max(left_claim_id, right_claim_id))
```

Min/max use lexicographic order. Do not silently remove duplicate model-returned records. A relationship kind may appear at most once per unordered pair.

| Kinds on same endpoint pair | Allowed |
|---|---|
| Repeated `duplicate` | No |
| Repeated `same_temporal_target` | No |
| Repeated `conflict` | No |
| `same_temporal_target` + `conflict` | Yes, compatible types and applicable semantics |
| `duplicate` + `conflict` on same core pair | No |
| `duplicate` + `same_temporal_target` on same pair | No (type incompatibility) |

A duplicate core pair and a different conflicting optional-field pair between the same artifacts is allowed structurally. Example:

```json
{
  "relationships": [
    {
      "kind": "duplicate",
      "left_claim_id": "actions[0].task",
      "right_claim_id": "actions[1].task"
    },
    {
      "kind": "conflict",
      "left_claim_id": "actions[0].owner",
      "right_claim_id": "actions[1].owner"
    }
  ]
}
```

Conflict must be handled before choosing a representative; core duplicate is not evidence of the correct owner. Invalid relationship output → 502 invalid structured output; trusted mutation after validation → 500 internal error.

#### CR-22 — Canonical relationship serialization

After strict validation, canonicalize endpoint order as in TC-05.3. Sort by kind order `duplicate`, `same_temporal_target`, `conflict`, then canonical left/right claim IDs. Do not silently deduplicate invalid records. CR-17 requires publication to be independent of input relationship order.

### 6.4 TC-05.4 — Relationship applicability and allowed operations

**Status: Approved**

Separate structural validity (IDs/types/uniqueness), semantic applicability (endpoint verdicts, qualifications, retained meaning), and deterministic operation. No relation upgrades a verdict. Run after initial mandatory, optional and temporal safeguards, with conflict handling before final duplicate selection. A rejected endpoint cannot suppress a valid artifact; a non-supported mandatory candidate is rejected/excluded under ordinary gates, not reclassified as a duplicate or used as representative or evidence donor.

| Relation | Permitted | Forbidden |
|---|---|---|
| Duplicate | Choose one retained representative satisfying direct relationship and information preservation; suppress directly represented duplicates | Copy fields, union evidence, unsupported representative |
| Same temporal target | Compare independently derived resolutions | Copy date/context, merge artifacts |
| Conflict | Safe optional clearing, safe temporal downgrade, or fail closed | Arbitrary winner, rewritten core, modified verdict |

Do not ignore unresolved conflicting meaning remaining in published core after clearing an optional field. Keep relationships in verified state even if an endpoint later becomes inapplicable for a publication operation.

### 6.5 TC-05.5 — Conservative representative selection

**Status: Approved**

R04 defers optional cross-candidate evidence merging. Neither first candidate, latest speaker, most sources nor merged fields is a safe general rule. Choose a directly verified representative that already contains all required material semantics; preserve its own content and sources. Conditions for R to represent C:

1. Both pass applicable mandatory qualification/publication gates after conflict handling.
2. Direct verified `duplicate` edge between their core claims.
3. Same module, different original target IDs.
4. R retains all supported material facts of C; no loss of scope, condition, temporal role or occurrence.
5. No unresolved conflict or material uncertainty that makes R an arbitrary winner.
6. R uses own verified content and source provenance, without rewriting or merging.

Conservative information-preservation projection:

| Module | Information to preserve beyond core equivalence |
|---|---|
| Summary topic | Material meaning of topic and discussion |
| Action | Owner, priority, context, raw deadline, temporal outcome |
| Decision | Rationale, alternatives |
| Open Issue | Raised-by, severity |

For each non-null verified optional field of C, require corresponding verified compatible value in R; use typed-value equality after safe safeguards in MVP, not fuzzy matching. R may have more verified information, but no conflicting information or lost material qualifier. Direct duplicate assessment supplies core equivalence, not a license to drop supported qualifiers. Different Action raw due expressions may prevent proving preservation; never fabricate a combined quote. A resolved or confidently asserted field cannot be used to bypass unresolved material uncertainty in another candidate.

Examples (all mentioned non-null fields supported, direct duplicate edge established):

| Original candidate | Core | Rationale | Alternative |
|---|---|---|---|
| `decisions[0]` | PostgreSQL | Persistence | null |
| `decisions[1]` | PostgreSQL | Persistence | MongoDB |

Retain `decisions[1]`, suppress `decisions[0]`; no evidence merge. In a different example, `decisions[0]` contains Persistence and no alternative, while `decisions[1]` contains MongoDB alternative but no rationale. Neither contains all supported information. Fail `502 UNVERIFIED_EVIDENCE`, not merge, not choose arbitrary winner, not publish known duplicates to force HTTP 200. This is approved conservative trade-off; potential false rejection must be measured against unchanged D15 28/28 clean completion target.

Tie-break among candidates already proven safe for the entire required coverage: (1) pass mandatory and preservation gates; (2) greater number of verified substantive optional fields; (3) earliest own source timestamp; (4) smaller original index. Timestamp/index only break ties among eligible representatives, never decide correctness of conflicting facts. No source count as quality score. Apply TC-07/09 and CR-05 to materiality, uncertainty and safe removal.

#### CR-05 — Representative input and uncertainty preservation

Selection must inspect safeguarded content, original candidate snapshot, original claims/verdicts, final temporal state, applicable conflicts and review contributions—not two public objects alone. Original null vs a safely cleared unsupported value vs actual uncertainty are distinct.

| C | R | Eligibility (all other gates still required) |
|---|---|---|
| Originally missing owner | Supported owner | May represent |
| Unsupported owner, safely cleared; no remaining conflict | Supported owner | May represent |
| Uncertain/disputed owner | Supported owner | No automatic representation without verified resolution of uncertainty |
| Supported rationale | Missing rationale | Cannot represent |
| Material unresolved time | Exact time | Cannot suppress unresolved uncertainty |
| Range | Exact date inside range | Not information-equivalent |
| Same supported values, different own evidence sets | Same values | May represent; no source merge |

If available verified state cannot establish whether uncertainty is material, do not assume it is immaterial to suppress C. Preserve existing tie-break and direct coverage. No safe representative → `502 UNVERIFIED_EVIDENCE`; measure false rejection.

### 6.6 TC-05.6 — Direct-only duplicate policy

**Status: Approved**

For each module, consider direct duplicate edges among candidates still publishable after conflict handling. Identify connected sets solely to check coverage, not infer semantic equivalence. For each set with duplicate edges, require one retained representative with a direct edge to every suppressed candidate and sufficient verified material information. Select from safe representatives via TC-05.5; no safe representative → fail closed. Isolated eligible candidates remain independent. No inference of extra edges, no evidence merge.

```text
A ~ B, B ~ C, no A ~ C
B may represent both A and C only if B independently passes all gates
and preserves the information of both. A may not represent C by inference.
```

Valid mapping: `actions[0] -> actions[1]`, `actions[2] -> actions[1]`, `actions[1] -> retained` with direct verified edges and eligible representative. Invalid: `actions[0] -> actions[1] -> actions[2] -> retained`. No chained representatives, cycles, dangling refs, suppressed representatives or transitive duplicate closure. Preserve original candidate IDs.

Illustrative independent cases:

| Emitted edges and candidate information | Expected |
|---|---|
| A–B; C independent; B fully covers A | Retain B and C, suppress A to B |
| A–B, B–C; B safely covers A and C | Retain B; direct suppress A and C |
| A–B, B–C; only A or C is materially adequate | Fail closed; neither has direct coverage of the other |
| A–B, B–C, A–C; several safe representatives | Deterministic tie-break |
| A–B; A rejected by mandatory gate | Do not use A to suppress B; ordinary rejection for A |

These examples restate approved direct coverage; they do not add a generic graph framework or authorize transitive semantic merging.

### 6.7 TC-05.7 — Temporal consistency

**Status: Approved**

For same temporal target, compare independently computed outcomes as inclusive closed intervals: exact date is `[d,d]`; range is `[start,end]`; null/unresolved has no resolved interval. This comparison is not a new calendar rule.

| A | B | Deterministic comparison |
|---|---|---|
| Exact X | Exact X | No numeric conflict |
| Exact X | Exact Y (X differs from Y) | Calendar conflict |
| Exact X inside range | Range | Not automatically conflicting |
| Exact X outside range | Range | Calendar conflict |
| Range | Overlapping range | No automatic arithmetic conflict |
| Range | Disjoint range | Calendar conflict |
| Unresolved | Exact/range | Do not infer conflict or copy date from outcome alone |
| Null | Exact/range | Check module semantics; do not fill date |

Illustration: exact 2026-12-11 and range 2026-12-10..13 overlap; exact 2026-12-08 and range 2026-12-11..13 do not. Both comparisons presuppose truly same target, scope, occurrence and role. Numeric consistency does not prove semantic consistency. Explicit conflict is not erased by equal dates or overlapping ranges. For one Action exact deadline 2026-12-11 and another Action unresolved for same verified target, leave the latter independently unresolved; no transfer of date, sources, temporal context, orientation or reference. Each target uses its own raw expression, cited evidence, V15 verdict, verified context and eligibility.

### 6.8 TC-05.8 — Conflict operation policy

**Status: Approved**

**Case 1: one candidate fails mandatory qualification.** Ordinary safeguards reject/exclude it based on actual verdicts. Do not change the other verdict. Example confirmed Friday Action deadline superseded by established Monday deadline: exclude superseded candidate only when verification establishes supersession; do not select latest statement by timestamp.

**Case 2: conflicting nullable fields.** If both conflicting assertions would otherwise be published, clear both safely rather than selecting one implicitly; keep applicable existing review reasons. Approved base conflict operations:

| Field | Permitted safe operation |
|---|---|
| Owner | Null + `owner_unconfirmed`, `conflicting_statements` |
| Raised-by | Null + `conflicting_statements` |
| Priority / severity | Null + `conflicting_statements` |
| Rationale / alternatives / context | Null + `conflicting_statements` |

If one value is already cleared, a conflict is resolved only when the conflicting assertion no longer survives in published content. If owner/optional fact persists in core, clearing the field is not enough. Do not rewrite core; apply fail-closed policy when safety cannot be established. Apply TC-07.2 and CR-03/09; raw-span failure alone is not new removal authorization. No assumption that nullable fields are safe to remove.

**Case 3: temporal conflict.** If two independently resolved dates are incompatible for a verified same temporal target and both raw expressions have safe positive grounding, permit a deterministic publication downgrade to unresolved only when it preserves meaning, evidence, scope and material conditions. No arbitrary exact-date winner. Fragment (complete public resolution includes valid source references):

```json
{
  "status": "unresolved",
  "resolved_date": null,
  "start_date": null,
  "end_date": null,
  "needs_review": true
}
```

Parent exact-date field becomes null per existing Contract v1. Add `temporal_unresolved` and `conflicting_statements` in existing review order; keep own raw evidence, no copied dates. Maintain separate original verdict, independently computed temporal result, and final publication temporal state. Do not mutate verdict or misreport what resolver originally computed. Recompute downgrade separately. If retained core asserts one conflicting date as definite or downgrade loses a material qualifier, fail closed. Exact downgraded-resolution source binding remains TC-09 (not determined by this document).

**Case 4: unresolved mandatory core/lifecycle conflict.** If two supported claims cannot coexist and no verified correction/safe transformation exists, return `502 UNVERIFIED_EVIDENCE`. Example supported Decision PostgreSQL for MVP and supported Issue “MVP database not chosen”, with verified same-scope conflict: Python cannot prefer either module. Do not choose arbitrary winner or drop a supported conflicting core just to deliver success.

| Situation | Deterministic outcome |
|---|---|
| Candidate fails mandatory gate | Exclude that candidate under existing verdict |
| Conflict entirely in safely removable nullable assertions | Clear fields, review |
| Incompatible same-target time, safe raw grounding and downgrade | Unresolved + review |
| Verified supersession | Keep supported effective state, remove superseded candidate under ordinary gates |
| Unresolved mandatory conflict | Fail request |
| Unsafe/uncertain transformation | Fail request |

Apply conflict handling before duplicate representative selection, maintain final module completeness and Strict Absence. No model rerun, generic condition engine, majority voting, arbitrary module preference, confidence-based selection or copying. Exact safe transformation verification and temporal source rules must be completed in TC-07/09; this is not authorization to invent new rules.

#### CR-17 — Order-independent conflict operations

Evaluate every applicable relationship on **one immutable snapshot** after mandatory/optional and independent temporal safeguards. Determine the required clearings/downgrades without mutation; if any operation is unsafe, fail closed. Apply the approved transformation set simultaneously, revalidate all retained meaning and unresolved relationships, then perform duplicate selection. Retain original verdicts and independent temporal results. No transitive relationship inference.

| Relationship situation | Operation |
|---|---|
| Verified same target, disjoint independent intervals | Safe downgrade or fail |
| Same target, overlapping intervals, no explicit conflict | No inferred contradiction |
| Explicit conflict, overlapping intervals | Cannot discard conflict merely due to overlap |
| Explicit conflict with one unresolved outcome | Not automatically resolved |
| Remaining mandatory core conflict | Fail closed |

Example: A=11 Dec, B=14 Dec, C=14 Dec, direct same-target edges A–B and A–C. Evaluate both edges against the original independent dates. If both downgrades are safe, all three become unresolved, not merely A/B. No inferred B–C edge. Permutations of emitted edges must produce identical final state; compatible neighbor pairs are not downgraded solely due to graph proximity. Duplicate selection cannot conceal a conflict with a third target. Use the narrow permitted operations in TC-05.8/09.7 only.

## 7. TC-06 — Artifact Disposition & Publication

**Traceability:** D07, D10, D11, D12; FTCR P0-01–P0-04. **Approval:** 2026-12-09, TC-06.1–06.8 all approved.

### 7.1 TC-06.1 — Artifact disposition representation

**Status: Approved**

Historical `ValidatedExtraction.validate_invariants()` relates retained items to supported candidates, which is incompatible with legitimate suppression of supported duplicates. Do not weaken historical cardinality checks. For FOUR_MODULE, replace this particular invariant with complete original-target accounting and deterministic recomputation. Keeping only final artifacts loses provenance; event-sourcing the entire lifecycle is unnecessary. Choose one immutable final disposition per original target, request-local only; no audit database/persistence.

| Disposition kind | Meaning |
|---|---|
| `retained` | Target passes all publication gates |
| `source_invalid` | Candidate has invalid source references |
| `rejected` | Candidate fails evidence/qualification/safe-publication gates |
| `lifecycle_excluded` | Evidenced business lifecycle or non-qualification exclusion |
| `duplicate_suppressed` | Otherwise publishable candidate represented directly by a retained safe candidate |

Exact proposed `ArtifactDisposition` typed representation:

| Field | Type |
|---|---|
| `target_id` | Original deterministic target identity (TC-03.2) |
| `kind` | Five-value disposition enum above |
| `cause` | Finite disposition cause (§7.2) |
| `basis_claim_ids` | Immutable tuple of claim IDs |
| `representative_target_id` | Original target identity or null |

Enclosing request-bound state provides request ID, revision, profile, etc. (TC-01.2); do not duplicate raw transcript or candidate text. Python constructs dispositions; not LLM output or public artifact status. Example:

```json
{
  "target_id": "decisions[2]",
  "kind": "duplicate_suppressed",
  "cause": "direct_duplicate",
  "basis_claim_ids": ["decisions[0].decision", "decisions[2].decision"],
  "representative_target_id": "decisions[0]"
}
```

### 7.2 TC-06.2 — Disposition causes and classification

**Status: Approved**

| Kind | Allowed cause |
|---|---|
| `retained` | `publication_gates_passed` |
| `source_invalid` | `invalid_source_reference` |
| `rejected` | `mandatory_not_supported` |
| `rejected` | `unsafe_optional_removal` |
| `rejected` | `raw_evidence_invalid` |
| `rejected` | `temporal_not_publishable` |
| `lifecycle_excluded` | `business_lifecycle_exclusion` |
| `duplicate_suppressed` | `direct_duplicate` |

No corresponding new public error enum. Distinguish evidenced lifecycle exclusion from missing/ambiguous grounding. For a separate-state module, the core must have sufficient grounding before lifecycle-specific exclusion is assigned. If core itself is not grounded, prefer rejected; do not use lifecycle reason to hide hallucination. For Action, task combines content and qualification; lifecycle reasons require evidenced underlying task and non-qualification under TC-08. Never guess subtype from candidate text. Keep actual original reason (including null), not synthesized verdict. Example supported `issues[0].issue_or_question` plus unsupported `issues[0].unresolved_state` reason `resolved`:

```json
{
  "target_id": "issues[0]",
  "kind": "lifecycle_excluded",
  "cause": "business_lifecycle_exclusion",
  "basis_claim_ids": ["issues[0].unresolved_state"],
  "representative_target_id": null
}
```

Diagnostic subtype is read from bound verdict; no repeated subtype in disposition. FC-D02 requires `unsupported + negated` Action task to be rejected with the actual task claim as basis, regardless of candidate wording; preserve the original verdict. The exception is deferred to Post-MVP.

| Situation | Disposition |
|---|---|
| Previously finalized Decision now superseded | `lifecycle_excluded` |
| Issue confirmed resolved | `lifecycle_excluded` |
| Action confirmed completed/cancelled | `lifecycle_excluded` |
| Evidenced proposal never qualified as Decision | `lifecycle_excluded` with bound `not_qualified` reason |
| No grounding for Decision content | `rejected` |
| Decision active state uncertain | `rejected` |
| Unknown source ID | `source_invalid` |

**CR-02 — Deterministic primary disposition decision tree.**

1. Invalid source references → `source_invalid`.
2. Mandatory gate failure: classify confirmed business lifecycle exclusion inside this branch; otherwise `rejected` / `mandatory_not_supported`.
3. If mandatory gates pass, consider actual applicable failures in order: `raw_evidence_invalid`, `temporal_not_publishable`, `unsafe_optional_removal`.
4. After conflict handling, safe direct suppression → `duplicate_suppressed` / `direct_duplicate`; otherwise eligible candidate → `retained` / `publication_gates_passed`.

| Separate core/state verdicts | Disposition |
|---|---|
| Core non-supported, any state | rejected |
| Core supported, state uncertain | rejected |
| Core supported, state unsupported with evidenced compatible lifecycle reason | lifecycle_excluded / business_lifecycle_exclusion |
| Core supported, state unsupported without sufficient exclusion evidence | rejected |
| Core and state supported | Continue gates |

Combined Action `.task`: `unsupported` with `completed`, `cancelled`, `superseded`, `not_qualified` and correctly grounded nonqualification → lifecycle_excluded. `unsupported + negated` always maps to `rejected / mandatory_not_supported` for FOUR_MODULE MVP (FC-D02; TC-08.3); `uncertain` or `unsupported + null` → rejected. Do not guess subtype from text. Select only an actually encountered applicable primary cause; do not invent later failures. Full verdicts and secondary diagnostics remain. Request-level unsafe conflict/representative failure remains terminal; no obligation to fabricate complete dispositions for a failed request.

### 7.3 TC-06.3 — Original candidate accounting

**Status: Approved**

Every original artifact target gets exactly one final disposition for a successful grouped request, including source-invalid targets excluded before verifier. Universe is the parsed original snapshot, not the filtered list: Summary overview (target `summary`, claim `summary.overview`), every original Summary key topic, Action, Decision, Open Issue. No disposition for an absence claim or unrequested module. No renumbering.

Let N be number of original targets, R retained, S source_invalid, E rejected, L lifecycle_excluded and D duplicate_suppressed. Require:

```text
N = R + S + E + L + D
set(original_targets) == set(disposition_targets)
len(dispositions) == len(original_targets)
retained_target_ids == publishable_target_ids (as exact sets)
```

Counts alone cannot establish identity coverage. No invented, duplicate or missing target IDs. Source-invalid targets do not receive fabricated verdicts. Rejected/excluded/suppressed targets are not published independently. Every suppressed target maps to a valid retained representative. Keep original identities across filtering and final sort.

Illustrative accounting for five Actions:

| Original target | Disposition |
|---|---|
| `actions[0]` | retained |
| `actions[1]` | source_invalid |
| `actions[2]` | rejected |
| `actions[3]` | lifecycle_excluded |
| `actions[4]` | duplicate_suppressed |

N=5, R=S=E=L=D=1. This is valid only with actual provenance/representative gates; accounting alone does not imply publication safety. If R=0 in an originally nonempty module, Strict Absence requires `502 UNVERIFIED_EVIDENCE`. Failed requests may fail-fast without accounting for stages never executed. Partial-failure diagnostic records/serialization remain TC-10; do not fabricate results for unexecuted stages.

### 7.4 TC-06.4 — Disposition provenance invariants

**Status: Approved**

| Kind | Required basis |
|---|---|
| Retained | Exact applicable mandatory claim IDs and successful publication checks |
| Source-invalid | Original target and deterministically detected invalid source ref; `basis_claim_ids=()` |
| Rejected | Relevant claim IDs or applicable deterministic safety rule, with cause explaining why publication cannot proceed |
| Lifecycle-excluded | Relevant mandatory qualification verdict, compatible reason and sufficient grounding |
| Duplicate-suppressed | Direct verified duplicate relationship and retained representative, with corresponding core claim IDs |

`representative_target_id` required non-null only for duplicate_suppressed; null for all others. Verify that R and C are different known original targets, in same module/current request/revision, R retained, C otherwise independently qualified, both have direct verified core relationship, R preserves all material information, no unresolved conflicting transformation and no chained/dangling/cyclic mapping. Mere syntax or membership is insufficient. Source-invalid causes are re-derived from actual original source references, not a fabricated claim. Basis must correspond to applicable actual verdicts or deterministic gate; no arbitrary reason assignment.

Invalid model-returned relationship is `502 INVALID_STRUCTURED_OUTPUT` (TC-04/05). Mutated or unreproducible trusted disposition/representative state is `500 INTERNAL_ERROR` for FOUR_MODULE. Preserve historical error/cardinality behavior. CR-02 locks canonical unique `basis_claim_ids` in TC-03.8 inventory order: retained = applicable mandatory claim IDs; source-invalid = empty; rejected = IDs directly implicated by primary cause; lifecycle-excluded = qualification claim; duplicate-suppressed = C and R core IDs. Direction is determined by target and representative fields, not basis order. No new fields.

### 7.5 TC-06.5 — Eight-step deterministic publication algorithm

**Status: Approved**

```text
1. Validate GroupedEvidenceVerifiedExtraction
2. Initialize original-target accounting (including source-invalid)
3. Apply mandatory qualification and absence gates
4. Apply optional-field, raw-evidence and temporal safeguards
5. Handle applicable conflicts
6. Select safe direct duplicate representatives
7. Enforce final completeness, accounting and recomputation
8. Build Contract v1 response (sorting, source times, IDs, metadata)
```

No additional generation. The publication processor must not mutate original candidate, verdict or relationship state.

**Step 1 — Trusted state validation.** Verify compatible profile, request/revision binding, original candidate snapshots, exact expected claims, complete V15 verdicts, relationships, source index and actual stage metadata. Do not trust a self-declared verified object.

**Step 2 — Original accounting.** Build exact original target universe; record known source-invalid targets with no fake verifier claims. Preserve original indices and snapshots.

**Step 3 — Mandatory qualification.**

| Module/target | Required gates |
|---|---|
| Summary overview | Supported overview or whole request fails |
| Summary key topic | Supported combined topic/discussion, independent drop allowed |
| Action | Supported `.task` (content and commitment qualification) |
| Decision | Supported `.decision` and `.active_state` |
| Issue | Supported `.issue_or_question` and `.unresolved_state` |
| Original empty requested list | Supported module-specific absence |

Nonempty requested module without viable candidate may fail-fast. Summary topics may be removed independently; no Summary absence claim. Unsupported Action temporal grounding cannot be rescued by fabricated dates.

**Step 4 — Optional and temporal.** Keep supported values, clear unsupported/uncertain nullable fields only if safe, apply TC-04.7 review reasons, validate verbatim raw evidence, Action temporal eligibility/resolution and verified context; retain original verdicts. TC-07/08/09 and CR-03/09/10/18 govern exact predicates; nullability alone is not removal permission. No rewrite or copying from another target.

**Step 5 — Conflict.** Apply TC-05.8 and CR-17 snapshot-based operations to actual proposed published content; a previously cleared field is not enough if conflicting assertion remains in core/other retained text. Keep every original relationship for recomputation and evaluation. Never ignore a conflict because it causes failure. Safe removal/downgrade must preserve verified material meaning; otherwise fail closed.

**Step 6 — Duplicate.** Among remaining eligible targets, select direct safe representative covering verified information, after all applicable conflict checks. Use deterministic tie-break; no transitive inference, cross-candidate merge or arbitrary winner. Record duplicate_suppressed for directly represented targets only.

**Step 7 — Final invariants.** Exact original accounting, module masks, mandatory qualification, Strict Absence, safe field/temporal transformations, review reason order, direct retained representative provenance, deterministic recomputation. Any failure prevents completed response. See §7.6–7.7.

**Step 8 — Contract v1 construction.** Derive final public artifacts/metadata only from validated state, as §7.8. Do not repair a contract-invalid public response or return partial modules.

### 7.6 TC-06.6 — Strict Absence and final completeness

**Status: Approved**

Preserve D11.6 and TC-03.5 without extended absence. The original parsed list, not filtered array, determines absence eligibility.

| Original state | Final state | Outcome |
|---|---|---|
| Unrequested module | null | Valid |
| Requested Summary | Supported overview | Valid if other gates pass |
| Requested Summary | Uncertain/unsupported overview | `502 UNVERIFIED_EVIDENCE` |
| Requested list originally empty | Supported absence | `[]` if other gates pass |
| Requested list originally empty | Uncertain/unsupported absence | `502 UNVERIFIED_EVIDENCE` |
| Requested list originally nonempty | At least one retained artifact | Valid if all other gates pass |
| Requested list originally nonempty | All source-invalid | `502 UNVERIFIED_EVIDENCE` |
| Requested list originally nonempty | All rejected | `502 UNVERIFIED_EVIDENCE` |
| Requested list originally nonempty | All lifecycle-excluded | `502 UNVERIFIED_EVIDENCE` |
| Requested list originally nonempty | No safe retained representative | `502 UNVERIFIED_EVIDENCE` |

Example transcript: “Nam nhận viết migration. Sau đó nhóm hủy công việc.”

- Extractor originally returns `action_items: []`, supported `actions.absence` → genuine `[]`, HTTP 200 if other gates pass.
- Extractor returns cancelled task; `.task` unsupported with evidenced reason `cancelled` → lifecycle exclusion, original nonempty module now empty → 502, not fabricated absence.

This distinction is deliberate: rejected-all does not prove absence of an overlooked qualifying artifact. No late absence claim, extended-absence protocol or extra verifier call. Measure false rejections and safe rejections under unchanged D15; never remove failed clean cases from denominator retrospectively. No public partial-success/module-error status.

### 7.7 TC-06.7 — Deterministic recomputation

**Status: Approved**

Existing `ResponseBuilder` calls historical `TemporalReviewProcessor.process()` again and compares safeguarded state. Preserve historical behavior, but for FOUR_MODULE recompute the entire publication state, not only calendar values.

```text
Isolated verified state (unchanged original evidence)
  -> initial deterministic publication state A
  -> independent recomputation using same deterministic policy: state B
  -> exact A == B, plus invariants? yes -> build; no -> 500 INTERNAL_ERROR
```

No generation or clock-dependent business decisions during recomputation. Validate compatible resolver/profile and original evidence snapshots; compare:

| Material | Exact comparison |
|---|---|
| Retained targets | Original target IDs and deterministic order |
| Retained content | Field values, including cleared values |
| Optional transformations | Same safe clearing outcomes |
| Temporal | Independently computed and final publication resolutions (including downgrades) |
| Review reasons | Ordered, deduplicated exact reasons |
| Dispositions | Kind, cause, target and basis IDs |
| Representative mapping | Same direct retained representative |
| Provenance | Ordered expected source references and original identities |

Do not compare wall-clock completion timestamps as deterministic publication output or invoke completion notification twice. Historical recomputation mismatches mapped to `INVALID_STRUCTURED_OUTPUT` stay unchanged; grouped trusted-state mismatch is `500 INTERNAL_ERROR`, not a semantic evidence failure. A semantic failure on initial publication is `502 UNVERIFIED_EVIDENCE`; a mismatch/unexpected failure on recomputation of a previously valid trusted state is internal. Preserve other D11 boundaries.

Reusing the deterministic processor catches mutation/inconsistent state, not semantic algorithm defects by itself. Independent expected retained targets, review reasons, dispositions and negative tampering fixtures are mandatory; never build all test expectations from the production helper under test.

### 7.8 TC-06.8 — Final public response construction

**Status: Approved**

Grouped builder accepts only valid `GroupedValidatedExtraction`; never raw candidates or merely evidence-verified data. Use existing public Contract v1 schemas/validators. Python derives:

| Public material | Source |
|---|---|
| Artifact ID | Sequential position after final sort |
| Source timestamp | Earliest source of retained candidate itself |
| Issue status | `Unresolved`, after mandatory qualification |
| Review flags | `bool(review_reasons)`; existing ordered enum |
| Temporal results | Shared resolver plus approved publication safeguards |
| Meeting metadata | Validated original request |
| Processing metadata | Actual executed stage records (TC-01.4) |

| Module | Final ordering |
|---|---|
| Summary key topics | Retained original topic order |
| Actions | Earliest numeric own source start then original index |
| Decisions | Earliest numeric own source start then original index |
| Open Issues | Earliest numeric own source start then original index |

CR-22: use actual earliest numeric segment start, not rounded/formatted timestamp string; format public milliseconds after sorting. Assign existing module ID prefixes and consecutive numbers after final sort. Representative never borrows suppressed candidate source timestamp or sources. Example:

| Original target | Source time | Final disposition |
|---|---|---|
| `actions[0]` | 08:20 | retained |
| `actions[1]` | 04:10 | duplicate_suppressed |
| `actions[2]` | 02:15 | retained |

Output order: `ACT-001` = `actions[2]` (02:15); `ACT-002` = `actions[0]` (08:20). No transfer of 04:10 from suppressed target; original internal identities remain unchanged. Actual public timestamp formatting remains existing Contract v1 behavior.

Validate constructed `ExtractionResponse` and request-aware invariants. In FOUR_MODULE a builder violating public Contract from trusted publication state is internal construction failure; no automatic repair. Existing public fields/enums, module nullability, request/meeting/revision metadata, errors and historical behavior unchanged. Completion notification occurs only after successful extraction and remains isolated from extraction success. No failed-request completion notification or duplicate notification on recompute.

Public builder retains six slots; deferred `follow_up_items` and `timeline_events` always null. No internal candidate or disposition for either.

### 7.9 Round 2 — Independent worked examples (illustrative, not additional decisions)

**Example A — Duplicate and cancelled Action.** Transcript: `seg-001` Nam accepts database migration due Friday; `seg-002` confirms Nam, Friday, High priority; `seg-003` Lan assigned integration tests; `seg-004` group cancels integration-test task. Assume the source-valid migration candidates independently have supported task/owner/raw Friday deadline, safe conditions and temporal outcome; second has supported High priority. V15 emits direct duplicate between their core claims. Third task claim unsupported with reason `cancelled` (under applicable Action policy; TC-08 still locks exact final-state semantics).

| Target | Task | Owner | Priority | Expected disposition |
|---|---|---|---|---|
| `actions[0]` | Database migration | Nam | null | `duplicate_suppressed` to actions[1] |
| `actions[1]` | Database migration | Nam | High | `retained` |
| `actions[2]` | Integration tests | Lan | null | `lifecycle_excluded` |

Three originals accounted, one published. HTTP 200 iff all other gates pass. No owner/priority/date/source merging. Representative independently contains all required meaning.

**Example B — Lifecycle uncertainty.** Decision PostgreSQL core supported, rationale supported, active_state uncertain. `rejected` / `mandatory_not_supported`; if sole original Decision, `502 UNVERIFIED_EVIDENCE`. Do not return successful `decision_log: []`.

**Example C — Malformed relation.**

```json
{
  "kind": "duplicate",
  "left_claim_id": "actions[0].task",
  "right_claim_id": "decisions[0].decision"
}
```

Expected `502 INVALID_STRUCTURED_OUTPUT` even when both core checks supported: cross-module duplicate prohibited.

**Example D — Trusted state tampering.** Initial publication retained `decisions[0]`, rejected `decisions[1]`; supplied trusted state changes second disposition to duplicate_suppressed without verified direct edge. Same final count is insufficient; recomputation mismatch → `500 INTERNAL_ERROR` in FOUR_MODULE. No public response.

### 7.10 Round 2 implementation constraints (preserved)

Use a separate V15 schema, explicit finite compatibility matrices, one shared verification, request-local typed states, direct representative mapping, conservative safe transformations and deterministic recomputation. No generic relationship engine, knowledge graph, confidence-based winner, transitive closure, cross-candidate field/evidence merge, lifecycle database, generic artifact rewriting, extra verifier call, or API repair. No change to existing task boundaries; affected files may be organized within approved roadmap as appropriate, not a class/file per rule. All code remains pending. D14/D15 measure semantic correctness; structural validation alone cannot establish semantic accuracy.

## 8. End-to-end worked example

Illustrative transcript (not gold data or a live inference result):

| Segment | Text |
|---|---|
| `seg-001` | Cả nhóm chốt sử dụng PostgreSQL cho MVP. |
| `seg-002` | Nam nhận hoàn thành migration vào thứ Sáu. |
| `seg-003` | Nguyên nhân timeout chưa được xác định. |

Requested: `decision_log`, `action_items`, `meeting_summary`.

- A: Decisions + Actions; Issues unrequested null.
- B: Summary only. Complete transcript; compact source-validated unverified A hints.
- Assume valid sources and null optional fields as shown; no proposed context.

Representative Group A output:

```json
{
  "decision_log": [
    {
      "decision": "Sử dụng PostgreSQL cho MVP",
      "rationale": null,
      "alternatives_considered": null,
      "source_segment_ids": ["seg-001"]
    }
  ],
  "open_issues": null,
  "action_items": [
    {
      "task": "Hoàn thành migration",
      "owner": "Nam",
      "raw_due_expression": "thứ Sáu",
      "priority": null,
      "context": null,
      "source_segment_ids": ["seg-002"],
      "temporal_source_segment_ids": ["seg-002"],
      "temporal_context_candidate": null
    }
  ]
}
```

Representative Group B output:

```json
{"meeting_summary":{"overview":"Nhóm chốt PostgreSQL cho MVP, giao Nam hoàn thành migration vào thứ Sáu và chưa xác định nguyên nhân timeout.","key_topics":[],"source_segment_ids":["seg-001","seg-002","seg-003"]}}
```

After strict parsing, source validation and Python aggregation, exact inventory in canonical order:

```text
summary.overview
actions[0].task
actions[0].owner
actions[0].raw_due_expression
decisions[0].decision
decisions[0].active_state
```

| Target | Claims |
|---|---:|
| Summary | 1 |
| Action | 3 |
| Decision | 2 |
| Total | 6 |

Shared V15 checks all six claims and applicable relationships; then qualification, safe removal, Action temporal, relationship/disposition/revalidation and public construction. Three calls on success. Open Issues and deferred slots null; Summary may report unresolved topics independently. No actual verdict or date assumed. Original example in historical specification.

## 9. Implementation constraints and validation plan

### 9.1 Keep scope minimal

| Do not build | Approved direction |
|---|---|
| Dynamic execution graph | Fixed two-group plan |
| Generic pipeline framework | Minimal typed stage states |
| Dynamic schema generator | Two fixed provider group roots and one Python aggregate |
| Model-generated field evidence maps | Artifact sources + temporal-specific sources |
| Automatic candidate repair | Strict parsing + existing errors |
| UUID-based claim identities | Original-index deterministic identities |
| Claim persistence/database | Request-scoped state |
| Confidence scoring subsystem | Existing semantic verification statuses |
| Generic condition engine | Self-contained verified core + conservative safeguards |

No public selector, public enum or Contract v2; no model/grammar extension, hidden module executions, dynamic routing, production Combined fallback, destructive/transitive merge, additional LLM calls for temporal or deduplication. Historical profile schemas, parser behavior, prompt templates, validation semantics and benchmark provenance remain intact.

### 9.2 Acceptance coverage (planned, not executed)

| Test family | Acceptance expectation | Main trace |
|---|---|---|
| Group planning | 15 supported; 48 unsupported public masks rejected preflight | TC-01.1; D08; T04 |
| Call budget | 8 single-group × 2; 7 cross-group × 3 = 37 | TC-01.1; D08; T04 |
| Capability masks | Unsupported requested module rejected before generation | TC-01.1; T02/T04 |
| Stage failures | Stop at correct stage; no partial success/repair/retry/fallback | TC-01.4; D11; T09 |
| Hint isolation | B-only independence; source-valid hints unverified; hints do not replace evidence | TC-01.3; D08/D09; T03/T04/T10 |
| Schema validation | Missing/extra keys, wrong types/enums, wrong masks and invalid nested schema rejected | TC-02.1–04; T03 |
| Duplicate JSON keys | Rejected at all nesting levels for new profile | TC-02.4; T03/T06 |
| Source validation | Unknown references isolated safely; all-invalid module fails; no invented sources | TC-02.5; T06/T09 |
| Original identity | No renumber after filtering; original state accounted for | TC-02.5/03.2; P0-02; T08/T10 |
| Claim inventory | Exact mandatory and applicable optional claims for four modules | TC-03.3; T05/T06 |
| Source binding | Exact request/revision/target and ordered evidence | TC-03.1/03.4; T06/T10 |
| Strict Absence | Only original-empty requested arrays create absence claims | TC-03.5; D10/D11; T06 |
| Follow-up applicability | Deferred — Post-MVP; Action temporal role/grounding retained | TC-03.6; P1-03 deferred |
| Coverage | Missing, duplicate, unknown checks rejected; reordered exact set accepted at coverage gate | TC-03.8; T06 |
| Usage metadata | Sum only with valid usage from every executed stage; skip excluded from total | TC-01.4; D12; T02/T11 |
| Historical regression | Legacy and Temporal behavior/versions unchanged | D12; T02; G02 |

Successful matrix: 2^4−1=15 (7 A-only, 1 B-only, 7 both); 8×2+7×3=37 fake generations. Remaining 63−15=48 public nonempty subsets contain deferred modules: 400 VALIDATION_ERROR, zero calls. Excludes other tests/live workload.

Independent expected positive/negative fixtures must not derive all expected outcomes from the same production helper under test. Tests accompany implementation in relevant milestones. LLM-05.1A acceptance is reviewed/approved technical specification, not pytest success or live quality evidence.

### 9.3 Representative independent negative cases

The following are acceptance illustrations of approved contracts, not additional scope or frozen D15 dataset cases.

| Input / failure | Expected boundary outcome |
|---|---|
| B-only request | Skip A; no A metadata or hints; 2 generations on success |
| Requested module unavailable in explicit development composition | 400 before provider invocation |
| Group A output includes `timeline_events` | 502 invalid structured output, stop before B |
| Nested Decision missing `rationale` even though nullable | Reject whole group, no repair |
| Duplicate nested JSON key | Reject whole group |
| Group B output includes deferred `follow_up_items` even null | Structural rejection |
| Action non-null expression but temporal sources empty | Structural rejection |
| Temporal source outside artifact source subset | Structural rejection |
| A list contains one valid-source and one unknown-source candidate | Keep original accounting; only valid-source candidate reaches verifier if module remains viable |
| All candidates in a requested nonempty list source-invalid | 502 unverified evidence; no later generation |
| Unknown Summary overview source | 502 unverified evidence |
| Unknown source in one Summary topic | Exclude topic while valid overview remains viable |
| Group A failure in both-group request | Do not run B or verifier |
| Group B failure after successful A | Do not publish A or run verifier |
| Verified core but Decision active state uncertain | Not publishable; all-rejected original nonempty list fails closed |
| Original requested empty list; absence uncertain | 502 unverified evidence |
| Request contains either deferred module | 400 VALIDATION_ERROR, zero calls |
| Action expression refers to dependency deadline not own target | Cannot support as own calendar deadline; CR-10/TC-09 |
| Verifier omits one expected claim or duplicates a check | 502 invalid structured output |
| Verifier provides exact unique checks in different order | Coverage passes; remaining metadata/semantic gates still required |
| Actual model identity inconsistent between stages | 503 provider configuration error |
| Trusted candidate identity/content mutated across boundary | 500 internal error for grouped path |
| Executed stage does not report usage | Public `token_usage=null` on otherwise successful response |

### 9.4 Round 2 — Additional validation fixtures (planned, not executed)

These are additions to the unified D14 T01–T12 plan, not a new test strategy or executed acceptance report. Preserve Round 1 tests (§9.2–9.3). All expected results assume other gates pass unless stated. Use real internal pipeline + fake provider for structural/HTTP coverage; independent expected fixtures, not production-generated oracle. Historical profile behavior remains unchanged.

| Test ID | Scenario | Expected |
|---|---|---|
| V15-01 | Missing `relationships` | 502 `INVALID_STRUCTURED_OUTPUT` |
| V15-02 | Duplicate JSON keys (any depth) | 502 `INVALID_STRUCTURED_OUTPUT` |
| V15-03 | Missing/extra/duplicate verdicts | 502 `INVALID_STRUCTURED_OUTPUT` |
| V15-04 | Supported + negated | 502 `INVALID_STRUCTURED_OUTPUT` |
| V15-05 | Severity + resolved reason | 502 `INVALID_STRUCTURED_OUTPUT` |
| V15-06 | Decision active state + completed reason | 502 `INVALID_STRUCTURED_OUTPUT` |
| V15-07 | Temporal claim metadata null | 502 `INVALID_STRUCTURED_OUTPUT` |
| V15-08 | Non-temporal claim has orientation | 502 `INVALID_STRUCTURED_OUTPUT` |
| V15-09 | Supported temporal expression but calendar context ineligible | Unresolved if safe |
| ATT-01 | Unknown raised-by | Null + appropriate review, no owner reason |
| ATT-02 | Historical responsible party team | Deferred — Post-MVP |
| ATT-03 | Action owner unconfirmed | Null + `owner_unconfirmed` |
| ATT-04 | No raised-by mapping evidence | No automatic `speaker_unmapped` from raised-by |
| REL-01 | Cross-module duplicate | 502 `INVALID_STRUCTURED_OUTPUT` |
| REL-02 | Self-reference | 502 `INVALID_STRUCTURED_OUTPUT` |
| REL-03 | Unknown endpoint | 502 `INVALID_STRUCTURED_OUTPUT` |
| REL-04 | Reversed duplicate record | 502 `INVALID_STRUCTURED_OUTPUT` |
| REL-05 | Duplicate with safe representative | Retain one, direct suppression |
| REL-06 | Duplicate without safe representative | 502 `UNVERIFIED_EVIDENCE` |
| REL-07 | A~B, B~C but no direct safe representative | No transitive merge; fail closed |
| REL-08 | Rejected candidate with duplicate edge | No rescue or suppression of valid artifact |
| REL-09 | Exact date inside range | No automatic conflict |
| REL-10 | Incompatible same-target dates | Safe downgrade or fail closed |
| REL-11 | Core conflict without verified winner | Fail closed |
| REL-12 | Owner conflict, clearing would change core | Fail closed |
| DISP-01 | Missing original disposition | 500 `INTERNAL_ERROR` |
| DISP-02 | Duplicate target disposition | 500 `INTERNAL_ERROR` |
| DISP-03 | Source-invalid target retained | 500 `INTERNAL_ERROR` |
| DISP-04 | Dangling representative | 500 `INTERNAL_ERROR` |
| DISP-05 | Chained representative | 500 `INTERNAL_ERROR` |
| DISP-06 | Cross-module representative | 500 `INTERNAL_ERROR` |
| DISP-07 | Tampered publication state | 500 `INTERNAL_ERROR` |
| DISP-08 | Original nonempty, all lifecycle-excluded | 502 `UNVERIFIED_EVIDENCE` |
| DISP-09 | Original empty, supported absence | 200, genuine `[]` |
| DISP-10 | Original empty, uncertain absence | 502 `UNVERIFIED_EVIDENCE` |
| HIST-01 | Historical V14 reason/metadata | Existing behavior unchanged |
| HIST-02 | Historical Action cardinality | Existing behavior unchanged |
| HIST-03 | Historical recomputation error mapping | Existing behavior unchanged |

Parameterize retained claim/status/reason/metadata and finite relationship pairs independently. Verify original accounting, safe conditions/raw evidence, direct representatives, ordering and tampering. 15 supported / 37 fake calls, 48 unsupported / zero calls. Canonical 100 preserved; applicable Action/historical cases require evidence; N09 Follow-up/X13 deferred. D15 thresholds/workload unchanged; no spending authorization.

### 9.5 Round 3 — Additional validation fixtures (planned, not executed)

Add to unified D14 T01–T12, retaining all prior validation families and Round 2 fixtures. These are independent expected scenarios of approved technical contracts, not frozen D15 dataset entries, new roadmap boundaries or executed tests. Assume other gates pass unless explicitly stated.

**Material conditions, raw-span and representatives (TC-07; T03/T05/T06/T08/T10):**

| Test ID | Scenario | Expected |
|---|---|---|
| MAT-01 | Supported conditional commitment | Retain complete condition |
| MAT-02 | Essential qualifier only in optional field; core omits it | Reject unsafe core |
| MAT-03 | Unsupported nonessential priority | Safely clear + applicable review |
| MAT-04 | Unsupported owner assertion survives in core | Reject; clearing owner alone insufficient |
| MAT-05 | Conflicting nullable fields, independently safe core | Safe clear + review |
| MAT-06 | Conflict cannot safely be cleared | 502 `UNVERIFIED_EVIDENCE` |
| RAW-01 | Exact raw span | Pass raw-span gate |
| RAW-02 | NFC-equivalent or whitespace-only difference | Pass comparison |
| RAW-03 | Case differs from transcript | Reject raw comparison |
| RAW-04 | Numeric weekday changed to word | Reject |
| RAW-05 | Raw expression translated | Reject |
| RAW-06 | `trước thứ Sáu` shortened to `thứ Sáu` | Reject semantic qualifier loss even if substring matches |
| RAW-07 | Phrase only in uncited segment | Reject claim-specific grounding |
| RAW-08 | Consecutive same-speaker non-overlapping split | Pass if semantic and other join gates pass |
| RAW-09 | Nonconsecutive segments joined | Reject |
| RAW-10 | Different speakers joined as verbatim quote | Reject |
| RAW-11 | Timeline raw statement rewritten | Reject artifact  (Deferred — Post-MVP) |
| REP-01 | Representative loses material condition | No suppression to that representative |
| REP-02 | Representative converts disputed owner to confirmed | No unsafe suppression |
| REP-03 | Exact date within overlapping range | Not automatically information-equivalent |

**Action lifecycle (TC-08; T05/T06/T08/T09):**

| Test ID | Scenario | Expected |
|---|---|---|
| ACT-01 | Concrete active commitment | Retain |
| ACT-02 | Established assignment, owner unknown | Retain + review |
| ACT-03 | Unaccepted proposal | Lifecycle exclusion if underlying task grounded |
| ACT-04 | Work completed before meeting | Exclude |
| ACT-05 | Committed then completed in same meeting | Exclude in FOUR_MODULE |
| ACT-06 | Confirmed cancellation | lifecycle_excluded |
| ACT-07 | Material uncertainty in final state | Reject |
| ACT-08 | Confirmed reassignment | Current confirmed owner |
| ACT-09 | Partial completion | Only supported remaining scope |
| ACT-10 | Deferred but active commitment | Retain |
| ACT-11 | Original nonempty, all completed | 502 `UNVERIFIED_EVIDENCE` |
| ACT-12 | Original empty, supported absence | HTTP 200, genuine `[]` |

**Temporal integration (TC-09; T02/T05/T06/T07/T08/T09/T10):**

| Test ID | Scenario | Expected |
|---|---|---|
| TMP-01 | Same eligible verified Action input across explicit TEMPORAL/FOUR_MODULE | Same calendar result (historical behavior preserved) |
| TMP-02 | V14 verdict used with wrong profile | Reject compatibility violation |
| TMP-03 | Context bound to wrong target/revision | 500 if corrupt trusted verified binding |
| TMP-04 | Semantically unrelated candidate context | Do not use context |
| TMP-05 | Context used in computation | Exact ordered union of own expression/context refs |
| TMP-06 | Explicit expression, unused context | Own expression sources only |
| TMP-07 | Missing Action deadline | Raw/due date/resolution null |
| TMP-08 | Action dependency-only input | Unresolved if raw safely retained |
| TMP-09 | Follow-up pure dependency | Parent null  (Deferred — Post-MVP) |
| TMP-10 | Date belongs only to dependency | No checkpoint date resolution  (Deferred — Post-MVP) |
| TMP-11 | Follow-up omits applicable expression | Reject  (Deferred — Post-MVP) |
| TMP-12 | Non-null expression belongs to wrong dependency | Reject  (Deferred — Post-MVP) |
| TMP-13 | Timeline unsupported grounding | Reject  (Deferred — Post-MVP) |
| TMP-14 | Timeline supported expression outside grammar | Unresolved if safe  (Deferred — Post-MVP) |
| TMP-15 | Uncertain ISO expression | No exact-date computation |
| TMP-16 | Incompatible supported same-target dates | Safe downgrade or fail closed |
| TMP-17 | Downgrade source binding | Own expression sources, independent result preserved |
| TMP-18 | Tampered independent/publication state | 500 `INTERNAL_ERROR` |
| TMP-19 | N09/X13 via HTTP | Retain raw trigger; parent null, 2 calls for B-only  (Deferred — Post-MVP) |
| TMP-20 | Canonical historical temporal regression | Preserve 100 cases; all applicable pass with evidence; N09 Follow-up/X13 deferred, not passed |

Original Round 3 and Round 2 scenario IDs retained; deferred cases have no MVP execution obligation. Independent retained matrices, 15 supported/48 unsupported, 37 fake calls; tampering, source ordering, historical compatibility. No production oracle. Fake-provider mechanics separate from D15 semantic evaluation. Workload and thresholds unchanged.

### 9.6 Round 4 — Additional validation fixtures (planned, not executed)

Extends unified D14/T12 and EV-01–EV-16; no new live workload or implementation boundaries. Preserve all earlier tests, independently authored fixtures, and exact historical expectations.

| Test ID | Scenario | Expected |
|---|---|---|
| DATA-01 | Historical file hash changed | Reject dataset freeze |
| DATA-02 | Fresh holdout coverage insufficient | Reject acceptance preparation |
| DATA-03 | Failed clean case reclassified expected error | Reject altered outcome |
| DATA-04 | Gold/request mask mismatch | Reject |
| DATA-05 | Duplicate gold ID | Reject |
| DATA-06 | Gold labels leak into model input | Fail security test |
| SCORE-01 | One gold matched multiple predictions | Reject matching |
| SCORE-02 | Correct core, wrong optional owner | TP + field error |
| SCORE-03 | Wrong lifecycle/scope/material condition | No qualifying match |
| SCORE-04 | Failed expected-200 request | Count undelivered gold |
| SCORE-05 | Not-attempted request | Incomplete run, not fabricated model failure |
| SCORE-06 | Missing artifact with expected-null field | Not correct null |
| SCORE-07 | Zero denominator | Null/N/A, no mandatory gate pass |
| SCORE-08 | Pending adjudication | No final acceptance |
| SCORE-09 | Aggregate pass, fresh holdout fail | Acceptance fails |
| SCORE-10 | High F1, unsupported publication | Acceptance fails |
| SUM-01 | Same required fact repeated | Count once |
| SUM-02 | Request-derived metadata added | No automatic generated-fact credit |
| SUM-03 | Fact missing material qualifier | Incorrect |
| TMP-E01 | Raw alternative A, date alternative B | Joint expectation fails |
| TMP-E02 | Exact date inside expected range | Not correct range |
| TMP-E03 | Missing mandatory temporal artifact | Mandatory expectation fails |
| TMP-E04 | Pure dependency Follow-up | Raw trigger retained, parent null  (Deferred — Post-MVP) |
| REV-01 | Review wrong response hash | Reject |
| REV-02 | Unmatched prediction lacks grounding review | Incomplete review |
| REV-03 | Approved gold correction after freeze | New evaluation identity, explicit approval |
| CFG-01 | Invalid stage output caps | Reject before generation |
| CFG-02 | Historical global settings | Existing behavior unchanged |
| CFG-03 | Actual model/profile mismatch | Reject |
| CFG-04 | Incompatible client deadline | Preflight/activation failure |
| DIAG-01 | B failure after A success | Partial trace, no invented verifier |
| DIAG-02 | Missing usage/cost | Unavailable/null, not zero |
| DIAG-03 | Concurrent requests | No cross-request leakage |
| DIAG-04 | Production logging | No transcript/reasoning/credentials |
| PROV-01 | Budget changes | New generation fingerprint |
| PROV-02 | Returned model/cost known only after call | Pre-call key independent |
| PROV-03 | Saved response tampered | Reject reuse |
| PROV-04 | Scorer-only change | Same generation, new evaluation |
| RUN-01 | Missing phase authorization | Zero provider calls |
| RUN-02 | Case/generation limit reached | Stop |
| RUN-03 | Incompatible exploratory response | Reject reuse |
| RUN-04 | Fresh holdout before freeze | Reject |
| RUN-05 | Existing execution output | No overwrite |
| RUN-06 | Terminal infrastructure failure | Preserve failed/not-attempted |
| CMP-01 | Combined parser in production | Reject composition |
| CMP-02 | Combined bypasses source/verdict validation | Fail integration test |
| CMP-03 | Grouped/Combined identity collision | Reject |
| PRB-01 | Curated state bypasses claim projection | Reject before call |
| PRB-02 | Expected labels in prompt | Fail security test |
| PRB-03 | Unsupported marked supported | Mandatory probe failure |
| PRB-04 | Missing probe verdicts | Coverage failure |
| ACTV-01 | G10 or G11 pending | No activation |
| ACTV-02 | Effective settings differ from accepted | No activation |
| ACTV-03 | Post-evaluation SHA relabel | Reject provenance |
| ACTV-04 | Startup activation without explicit approval | Not authorized |

Expected results must be independent of production scorer/helpers (e.g. TP=2, FP=1, FN=1 -> F1=2/3, not a call to the same scorer as oracle). Fake-provider tests prove mechanical invariants, not hosted model semantic accuracy. Actual runtime tests, CI, live generation and endpoint verification pending. See §11 for approved resolutions and expressly disclosed residual ambiguities.

### 9.7 Final integrated validation fixtures (CR-08 and FT-01–FT-24)

Use independent hand-authored expected values, not production helpers as their own oracle. Candidate JSON fixtures, masks/call sequences, exact claims, allowed and forbidden reason/relationship matrices, dispositions and basis IDs, calendar results derived from R01–R18, public artifacts/IDs, TP/FP/FN and independent gold/human annotations all require separate expectations. Recompute detects tampering, not shared algorithm errors. Targeted mutation tests optional; no new full mutation framework. Extend/parameterize existing T01–T12 suites; each fixture needs actual pytest node/result evidence at implementation, not necessarily a new test file.

| Fixture | Scenario | Expected |
|---|---|---|
| FT-01 | Exhaustive conflict endpoint pairs | 16 allowed CR-01 pairs and forbidden pairs |
| FT-02 | Issue core unsupported, unresolved state unsupported with resolved reason | Rejected, no hidden hallucination |
| FT-03 | Issue core supported, unresolved state unsupported with resolved reason | Lifecycle-excluded |
| FT-04 | Supported raw but not verbatim | Reject per CR-09 |
| FT-05 | Mandatory core retains unsupported attribution | No unsafe clearing |
| FT-06 | Required context uncertain/conflicting | Exact unresolved review reasons |
| FT-07 | Action pure dependency supported | Unresolved, own raw evidence |
| FT-08 | Unsupported dependency-only expression | Safe clear/reject, no unsupported resolution |
| FT-09 | Follow-up applicability mismatch | Reject, no path conversion  (Deferred — Post-MVP) |
| FT-10 | Multiple Action temporal conflicts, permuted edge order | Identical final state |
| FT-11 | Duplicate representative loses material uncertainty | No unsafe suppression |
| FT-12 | Same generation inputs, freeze metadata changed | Same compatible generation identity |
| FT-13 | Scorer/gold correction | New evaluation identity, preserve actual execution |
| FT-14 | Insufficient generation reservation | Zero calls |
| FT-15 | Spending stop between A and B | Partial trace, no publication |
| FT-16 | Missing temporal prediction with multiple alternatives | Mandatory failure, denominator preserved |
| FT-17 | Invalid nested evaluation record | Reject |
| FT-18 | Probe with fabricated extraction metadata | Reject |
| FT-19 | Always-null predictions | Cannot pass applicable non-null gate |
| FT-20 | Holdout accessed through exploratory selection | Reject/record exposure |
| FT-21 | Successful transport, malformed JSON | Failed stage, one actual call |
| FT-22 | Missing public grounding review unit | Incomplete review |
| FT-23 | Numeric source starts equal after formatting | Correct deterministic sort |
| FT-24 | Historical composition inherits production selector | Regression failure |

Additional fixtures: RAW-F01 translated supported raw reject; RAW-F02 case-changed supported raw reject; RAW-F03 non-supported raw safe clear/review; RAW-F04 mandatory event raw reject (deferred); RAW-F05 valid sibling survives/accounted. Owner/raised-by, priority/severity, absence and deferred endpoints forbidden. Check edge permutations, no transitive downgrade, overlapping-range conflict, wrong source unions, tampered parent dates, consumed authorization, unknown cost, label leakage and freshness. Planned not executed; no new live workload.

## 10. Repository evidence and implementation traceability

All pinned source links below refer to the reviewed `26d56f33382581996c8b198f7b1b53ebc5e9aec1` revision. These are current implementation evidence, not claims that the new grouped path exists.

| Existing source | Relevant evidence / reuse |
|---|---|
| [pipeline_profile.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/pipeline_profile.py) | Existing allowlisted profile tuples |
| [factory.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/factory.py) | Composition boundary and current TEMPORAL default |
| [preflight.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/preflight.py) | Existing supported-module guard and Summary duration check |
| [models.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/models.py) | Historical PreparedRequest/PreparedExtraction and version invariants |
| [orchestration.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/orchestration.py) | Current single generation and parse path |
| [candidates.py — schemas](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/schemas/candidates.py) | Existing Summary, Action-v2, TemporalContext models |
| [common.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/schemas/common.py) | Strict common types and uniqueness helper |
| [response.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/schemas/response.py) | Public field types, Priority/EventType and response contract |
| [candidates.py — parser](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/parsing/candidates.py) | Historical version dispatch and strict parsing |
| [projection.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/projection.py) | Request-derived Summary metadata |
| [source_validation.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/source_validation.py) | Source index, original indexes, claim projection and absence |
| [validation_models.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/validation_models.py) | Existing claim/verdict state, invariant validation and canonical temporal context |
| [verification.py — schemas](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/schemas/verification.py) | Legacy/V14 checks; V15 remains pending |
| [evidence.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/evidence.py) | Existing shared verifier infrastructure |
| [verified_extraction.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/verified_extraction.py) | Existing error mapping and stage sequencing |
| [providers/models.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/providers/models.py) | ProviderRequest, ProviderResult and ProviderUsage |

Implementation task mapping follows approved roadmap; this table is a traceability aid, not an altered roadmap:

| Approved task | Round 1 input |
|---|---|
| 05.1B — Profile & Composition Foundation | TC-01.1, TC-01.4 |
| 05.1C — Candidate-v3 & Strict Parsing | TC-02.1–04 |
| 05.1D — Grouped Extraction | TC-01.1–04, TC-02.5, TC-03.1–04 |
| 05.1E — Shared Evidence V15 | TC-03.1–08; exact V15/relationship contracts approved in TC-04/05, implementation pending |
| 05.1F — Summary/Actions vertical slice | TC-01–09 safety/temporal contracts for enabled modules |
| 05.1G — Evaluation Foundation | Independent examples, coverage, TC-10 gold/rubric/metrics |
| 05.2–05.3 module integration | Candidate/claim inventory for Decisions, Issues; TC-09 Action temporal; Follow-ups/Timeline deferred |

### 10.1 Additional Round 2 source evidence

| Existing source (pinned revision) | Evidence |
|---|---|
| [verification.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/schemas/verification.py) | V14 global status/reason validator and required metadata; no V15 yet |
| [evidence.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/evidence.py) | Snapshot/deepcopy checks, one shared call, provider/model matching, existing V14-versus-legacy dispatch |
| [validation_models.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/validation_models.py) | Claim/verdict binding, historical cardinality and review ordering; no disposition state |
| [temporal_safeguards.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/temporal_safeguards.py) | Existing Summary/Action gates, historical owner and optional-field review mapping |
| [temporal_eligibility.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/temporal_eligibility.py) | Current v1.4 Action expression recognition, Temporal Policy v2 gate |
| [temporal_resolution_v2.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/temporal_resolution_v2.py) | Existing `resolve_verified_deadline`, temporal context, resolution and review behavior |
| [response_builder.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/response_builder.py) | Recompute historical state before Contract v1 response; current Summary/Actions-only output |
| [Contract v1](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/docs/llm/llm-service-contract.md) | Existing sort/ID/source timestamp, public error/review boundaries |

### 10.2 Round 2 implementation task mapping

Relative paths below refer to `apps/llm-service/app/` unless otherwise stated. New class names are proposed representations; file organization remains subject to implementation within approved boundaries. No repository edits made.

| Component/file | Responsibility | Existing roadmap task |
|---|---|---|
| `schemas/verification.py` | Strict V15 check, relationship, root schema | 05.1E |
| `services/evidence.py` | Explicit V15 dispatch, shared verifier, snapshot, coverage and error boundaries | 05.1E |
| `services/validation_models.py` or grouped-state module | Typed V15 binding, relationship validation, dispositions and invariants | 05.1E/F, 05.3D |
| `services/temporal_safeguards.py` or grouped publication processor | Mandatory, optional, temporal publication gates | 05.1F, 05.2, 05.3 |
| Module-specific safeguards | Decision, Issue qualification and review (05.3B/C deferred) | 05.2A/B; 05.3B/C historical/deferred |
| Relationship handling helpers | Direct duplicate representative and conflict operations | 05.1F, 05.3D |
| `services/response_builder.py` | Grouped recomputation, sorting, IDs, Contract v1 construction | 05.1F, 05.3D |
| Evaluation diagnostics | Lifecycle exclusion, dispositions, request-scoped partial-failure reporting | 05.3E, 05.4 |

No new task boundaries or schedule. T01–T12, G01–G11 and approved D15 unchanged.

### 10.3 Round 3 source evidence and implementation mapping

All references below identify the static evidence reviewed in Round 3 at the same pinned baseline, not freshly re-fetched or executed during v3 consolidation.

| Source at reviewed SHA | Relevant evidence |
|---|---|
| [Temporal Policy v2](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/docs/llm/spec/temporal-resolution-v1.md) | R01–R18 unchanged; context/eligibility and dependency semantics |
| [Temporal test matrix](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/docs/llm/spec/temporal-test-matrix-v1.md) | Canonical 100 cases; N09 Action historically passed; N09 Follow-up/X13 deferred Post-MVP |
| [temporal_grammar.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/temporal_grammar.py) | Finite grammar with existing NFC/casefold/whitespace, full-expression match |
| [temporal_resolver.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/temporal_resolver.py) | Module-independent existing resolver, TemporalInput/verified context |
| [temporal_context.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/temporal_context.py) | Historical Action-v2/V14 context integration |
| [temporal_eligibility.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/temporal_eligibility.py) | Existing Action temporal eligibility gates |
| [temporal_resolution_v2.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/temporal_resolution_v2.py) | Existing `resolve_verified_deadline()` and source/review behavior |
| [temporal_safeguards.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/services/temporal_safeguards.py) | Existing Action/optional-field processing, grouped material checks pending |
| [response.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/schemas/response.py#L133-L212) | Public Action/Follow-up/Timeline nullability and temporal source subset; Action has no completed status |
| [Contract v1](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/docs/llm/llm-service-contract.md) | Concrete Action commitments, public fields/semantics |
| [Historical gold and transcripts](https://github.com/vietquang8071/se2026-t15/tree/26d56f3/apps/llm-service/evaluation/datasets/llm-03.7-evaluation/cases) | 16 cases; Round 3 inspected gold.json and llm-request.json, examples in §13.1 |

No new roadmap boundaries or file/class organization mandated. Proposed mapping to existing tasks:

| Approved task | Round 3 contracts |
|---|---|
| 05.1D — Grouped Extraction | TC-07 self-contained core and raw wording |
| 05.1E — Shared Evidence V15 | TC-07 standalone core verification; TC-08 qualification |
| 05.1F — Summary/Actions vertical slice | TC-07/08, Action temporal gates of TC-09 |
| 05.2A/B — Decisions/Issues | TC-07 material scope and safe optional clearing |
| 05.2C — Group A integration | TC-08 lifecycle/correction and TC-07 safety |
| 05.3A — Shared temporal processing | TC-09.1–09.4 |
| 05.3B — Follow-ups | Deferred — Post-MVP; original TC-07/09 and N09/X13 |
| 05.3C — Timeline | Deferred — Post-MVP; original TC-07/09 |
| 05.3D — Cross-module consistency | TC-07.6/09.7 representative and temporal consistency |
| 05.4A/D — Scoring/offline acceptance | Independent fixtures, semantic safety and regression coverage |

All task mappings refer to the integrated approved TC-01–10 and CR-01–24; implementation evidence is not yet available. T01–T12, G01–G11, D15 and all original 22 logical boundaries remain unchanged.

### 10.4 Round 4 — Evaluation source evidence and implementation mapping

Static source review performed in Round 4 at pinned repository baseline `26d56f33382581996c8b198f7b1b53ebc5e9aec1`. Existing evaluation infrastructure is not the new four-module evaluation implementation. Source links from Round 4; not a fresh repository inspection during v4 consolidation.

Task mappings retain original IDs. Revised dependencies/effort and active roadmap wording are in B4–B5 Roadmap.

| Existing source | Current evidence and reuse direction |
|---|---|
| [evaluation/loader.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/evaluation/loader.py) | Historical dataset loader for 16 cases; new version separate |
| [evaluation/validation.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/evaluation/validation.py) | Historical request/gold/response checks; new strict manifest/gold/outcomes |
| [evaluation/matching.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/evaluation/matching.py) | One-to-one manual decisions, exact normalized proposals, ambiguity retained; new module-aware matcher |
| [evaluation/scoring.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/evaluation/scoring.py) | Historical Summary/Action metrics and response-bound review; keep algorithm |
| [evaluation/temporal_scoring.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/evaluation/temporal_scoring.py) | Historical Action temporal metrics; new coherent alternatives by module |
| [evaluation/expectations.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/evaluation/expectations.py) | Preserve historical overlays |
| [evaluation/deepseek_runner.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/evaluation/deepseek_runner.py) | Existing phase authorization, split/path guards, reuse; historical spend flags not hard cap |
| [evaluation/runtime.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/evaluation/runtime.py) | Authenticated loopback identity, currently default composition; explicit historical and new composition |
| [evaluation/provenance.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/evaluation/provenance.py) | Canonical SHA-256, source/file digests, clean Git, current TEMPORAL identity; keep historical fingerprints |
| [evaluation/reporting.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/evaluation/reporting.py) | Historical reports; new scopes, comparison/probes and gates |
| [app/core/config.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/core/config.py) | Existing global budget/timeouts/model defaults |
| [app/providers/models.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/providers/models.py) | Per-generation overrides, typed usage/result |
| [app/providers/openrouter.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/providers/openrouter.py) | Single bounded nonstreamed call, no fallback, truncation/error validation; minimal telemetry extension |
| [app/api/routes.py](https://github.com/vietquang8071/se2026-t15/blob/26d56f3/apps/llm-service/app/api/routes.py) | Total extraction timeout, best-effort notification after success |

| Existing task | TC-10 responsibilities |
|---|---|
| 05.1B — Profile foundation | Controlled composition, effective settings |
| 05.1G — Evaluation foundation | Manifest, gold, coverage, rubric |
| 05.2/05.3 module work | Independent fixtures and annotations |
| 05.3E — Diagnostics | Request-local collector and partial failure |
| 05.4A — Scoring | Matching, field/temporal metrics, reviews, acceptance |
| 05.4B — Runtime and runner | Explicit composition, authorization, identities, output protection |
| 05.4C — Comparison/probes | Combined adapter, curated verifier inputs |
| 05.4D — Offline acceptance | Independent fixtures, all offline gates |
| 05.4E — Exploratory fixes | Separately authorized development findings |
| 05.4F — Final evaluation | Frozen run, fresh holdout, reports |
| 05.4G — Activation | G01–G11, separate approval and activation verification |

Gold/rubric preparation can begin after 05.1A under R06 (05.1G), parallel with later module work. No extra milestone or task boundaries; maintain all 22 roadmap boundaries, T01–T12 and EV-01–EV-16. Actual source/helper locations for new types remain implementation choices consistent with approved interfaces.


## 11. Approved final integration resolutions, traceability and limits

### 11.1 Final resolution register (CR-23)

All 24 originally approved 2026-12-09. Original severity/history retained; current applicability below. CR-07 deferred; six scope-modified CRs, 17 retained. No shared safety invariant removed or finding closed.

| ID | Severity | Normative location | Approved resolution | Status |
|---|---|---|---|---|
| CR-01 | P0 | TC-05.2 | Finite conflict matrix; exact typed families and forbidden endpoints | Approved; scope modified |
| CR-02 | P1 | TC-06.2/06.4, TC-08.3 | Decision tree, actual primary cause, canonical basis IDs | Approved; scope modified |
| CR-03 | P0 | TC-07.2 | Eight safety gates; semantic limits and fail-closed boundary | Approved; retained |
| CR-04 | P1 | TC-09.7 | Own expression sources; independent versus publication state | Approved; retained |
| CR-05 | P1 | TC-05.5, TC-07.6, TC-09.7 | Original verdicts, retained information and material uncertainty | Approved; retained |
| CR-06 | P1 | TC-08.2 | Pending-at-meeting-end only FOUR_MODULE | Approved; retained |
| CR-07 | P0 | TC-09.6 | Original applicability path precedence; no bypass | Approved historically; Deferred — Post-MVP |
| CR-08 | P1 | §9.7 | Independent test oracles | Approved; retained |
| CR-09 | P0 | TC-07.5 | Supported invalid raw reject without authorized safe removal | Approved; retained |
| CR-10 | P1 | TC-09.5 | Narrow Action dependency-only retention | Approved; retained |
| CR-11 | P0 | TC-10.11 | Generation-input digest separate from full manifest | Approved; retained |
| CR-12 | P0 | TC-10.12 | Evaluation-only per-stage authorization guard | Approved; retained |
| CR-13 | P0 | TC-10.3/10.5 | Frozen default temporal alternative; denominator protection | Approved; retained |
| CR-14 | P1 | TC-10.1/10.7/10.10/10.13/10.14 | Typed nested records and cross-record validation | Approved; scope modified |
| CR-15 | P0 | TC-10.13 | Explicit execution origins and no fabricated stages | Approved; retained |
| CR-16 | P0 | TC-10.5/10.14 | Non-null ≥90%, correct-null ≥90%; overall diagnostic | Approved; retained |
| CR-17 | P0 | TC-05.8 | Snapshot-based order-independent operations | Approved; retained |
| CR-18 | P1 | TC-09.5 | Context review contribution matrix | Approved; scope modified |
| CR-19 | P0 | TC-10.12 | Fresh holdout isolation and exposure record | Approved; retained |
| CR-20 | P1 | TC-10.10, TC-01.4 | Stage trust-boundary completion and actual call counts | Approved; retained |
| CR-21 | P1 | TC-10.7 | Exact review universe and diagnostic metrics | Approved; scope modified |
| CR-22 | P1 | TC-03.4, TC-05.3, TC-06.8 | Canonical propositions, relationship order and numeric sorting | Approved; scope modified |
| CR-23 | P2 | §1/§11 | Consolidated normative specification, preserve history | Approved; retained |
| CR-24 | P1 | TC-10.14, TC-01.1 | Explicit composition precedence and activation equivalence | Approved; retained |


TC applicability: original 73 IDs retained; TC-03.6 and TC-09.6 deferred, mixed contracts projected to four modules. CR-01/02/14/18/21/22 modified; CR-07 deferred. No new CR/TC IDs. CR-03, CR-04, CR-05 and CR-17 safety invariants unchanged.

### 11.2 D01–D15 and FTCR traceability

| Design | Preserved requirement | Resolutions |
|---|---|---|
| D01 | Independent multi-label qualification, valid overlap | CR-01/05/21 |
| D02 | Finalized active Decisions, scope and conditions | CR-02/03/22 |
| D03 | Unresolved Issues, attribution/severity | CR-01/02/03 |
| D04 | Deferred — Post-MVP: active checkpoint, dependency versus checkpoint date | CR-07/10/18 |
| D05 | Deferred — Post-MVP: Timeline occurrence/lifecycle, grounding and ordering | CR-04/09/22 |
| D06 | R01–R18, context/evidence binding unchanged | CR-04/10/13/17/18 |
| D07 | Direct safe representatives and no arbitrary winner | CR-01/05/17 |
| D08 | Fixed grouped execution, no hidden calls | CR-12/15/20 |
| D09 | Strict typed schemas, raw evidence, original IDs | CR-09/22 |
| D10 | Shared V15, complete checks and sparse relations | CR-01–03/08–10 |
| D11 | Strict Absence, existing errors, fail closed | CR-02/09/17/20 |
| D12 | Versioning, historical profiles, actual provenance | CR-11/15/24 |
| D13 | Same model/settings/budget, explicit capability | CR-12/20/24 |
| D14 | Unified independent tests T01–T12 | CR-08/17/22 |
| D15 | Fixed evaluation workload and numeric thresholds | CR-11–16/19/21 |

| Original FTCR P0 | Contract-level resolution | Required evidence |
|---|---|---|
| P0-01 mandatory lifecycle | CR-02/03/06; CR-07 deferred | Qualification fixtures and G03/G06 |
| P0-02 accounting | CR-02/05/08/22 | Exact original dispositions and tampering fixtures |
| P0-03 condition preservation | CR-03/09; CR-07 deferred | Safe-removal fixtures and D15 human review |
| P0-04 relationships | CR-01/04/05/17 | Pair matrices, direct reps, conflict permutation tests |
| P0-05 activation | CR-11/24 | G02/G08/G11 and explicit owner approval |
| P0-06 freeze | CR-11/12/15/19 | Run provenance, authorization, G08/G10e |
| P0-07 expected outcomes | CR-13/14/16/21 | Gold/denominator/review fixtures, G06/G10a/c |

| Original FTCR P1 | Approved contract treatment | Implementation evidence |
|---|---|---|
| P1-01 finite grammar | TC-07/09, CR-09/10 | Full-expression fixtures |
| P1-02 V15 compatibility | TC-03/04/05, CR-01/02/22 | Exhaustive matrix validation |
| P1-03 Follow-up applicability | TC-09.6, CR-07 | Deferred — Post-MVP: N09 Follow-up/X13 HTTP |
| P1-04 raw evidence | TC-07, CR-09/22 | Verbatim/multi-segment fixtures |
| P1-05 Action lifecycle | TC-08, CR-06 | New lifecycle fixtures and historical regression |
| P1-06 capability/timeouts | TC-10.9, CR-20/24 | Actual endpoint/upstream compatibility |
| P1-07 diagnostics | TC-10.10, CR-12/20 | Partial failure/isolation |
| P1-08 metrics | TC-10.2–8, CR-13/14/16/21 | Independent scorer and review fixtures |
| P1-09 Combined/probes | TC-10.13, CR-15 | Actual compatible composition |
| P1-10 scope overlap | R08, §10 | LLM-06–09 handoff evidence |

Seven P0 safeguards retained; P1-03 deferred, other applicable findings open; P2-05 Timeline sorting deferred, source-time retained. No implementation finding closed. Keep R01–R08 and 22 task IDs, 05.3B/C deferred, B4 Roadmap aligned and B5 reconciled. Relationship handling applies to enabled capabilities at 05.1F onward. Integrate fixtures into T01–T12 and G01–G11.

### 11.3 Unchanged workload and gates

| Scope | Requests / probes | Application generations |
|---|---:|---:|
| Historical original | 16 | 48 |
| Historical all-four | 16 | 48 |
| New development | 6 | 18 |
| Fresh holdout | 6 | 18 |
| Combined | 6 | 12 |
| Subset checks | 2 | 4 |
| Standalone verifier | 4 probes | 4 |
| Total | 52 full requests + 4 probes | 152 |

28 unique pilot meetings, 148 full-request generations and 4 standalone probe generations; successful planned execution, no retries. Exploratory/reruns separate authorization. Offline: 15 supported subsets, 37 fake generations (8×2+7×3), 48 unsupported zero calls; preserve canonical 100, require all applicable Action/historical cases pass with evidence; N09 Follow-up/X13 deferred (documented historical 98/100, not retested here). Primary 28/28 clean completion; F1 and recall ≥90% per retained list module, macro F1 ≥90%, Summary fact coverage ≥95%, faithfulness ≥4.5/5; non-null ≥90% and correct-null ≥90% under CR-16, genuine absence and mandatory temporal correctness 100%, exact review coverage 100%, zero unsafe publication/false merge/lifecycle/condition/duplicate/contradiction/provenance errors and pending adjudication. Fresh six separately applicable gates. Historical and probe thresholds remain exactly TC-10.8/13. G01–G11 all mandatory; no actual pass evidence obtained here. Production default TEMPORAL until separately approved activation.

### 11.4 Residual precision gaps — explicitly not new approved policy

**SP-01–06, approved for evaluation readiness:** Tokenizer and upstream framing proofs, per-stage input token bounds, byte-based hard rejection, and a standalone capability-attestation JSON are not mandatory. Bind automatically retained provider metadata and minimal operational evidence to the exact phase and runtime. Separate advertised capabilities from observed behavior. Preserve LP-01–07, with LP-06 referring to this simplified evidence; retain conservative spending guards, explicit authorization, reservation, replay protection, deadlines and provenance. This policy does not change production, official acceptance gates, or holdout custody.

All 73 TC decisions and 24 CR resolutions are approved. The following details are not fully determined by their text; this consolidation intentionally does not choose new rules. Resolve them before implementing the affected boundary if a choice would alter observable semantics, validation acceptance, billing permission or provenance. Do not treat an example or convenient default as approval.

B3 does not resolve residual gaps by invention. CR-07 applicability gap historical/deferred; conditional tuple reuse, canonical applicability and retained gold coverage require evidence before freeze.

| Boundary | Remaining ambiguity / required review |
|---|---|
| CR-14 nested evaluation schemas | Required field inventories and common constraints are integrated, but exact types/nullability/enums for some payloads (e.g. `scope` encodings, `resolutions` adjudication entries, `RelationshipReview.assessment`, component enum, safety-finding affected identity encoding, `expected`/`observed` gate values, `effective_configuration`, `selected_executions`) were not fully enumerated. Use existing explicitly approved semantics; request approval of additional field-specific constraints rather than arbitrary dictionaries or invented enums. |
| CR-22 compact verifier absence context | Exact module key binding is mandatory, canonical proposition fixed; exact JSON wire shape of the module-level context beyond the approved compact layout is not explicitly frozen. Do not add claims or infer absence from missing context. |
| CR-02 combined Action `negated` | FC-D02 resolves MVP classification as rejected; exceptional lifecycle-exclusion interpretation is deferred to Post-MVP. Combined-verdict semantic ambiguity and correlated verifier errors remain evaluation concerns. |
| CR-03/05/07/17 semantic safety | No formal entailment proof or additional model-generated safety labels. Safe removal, duplicate equivalence, temporal role and conflict resolution still depend on independent verifier quality. If safety is not established, fail closed; test correlated errors in D15. |
| CR-12 spending guard | Exact evaluation-only administrative-stop transport mechanism, safe remaining-budget evidence when cost telemetry is unavailable, reservation release/accounting across cancellations and replay identity are implementation details needing validation and, if changing authorization semantics, approval. No hard provider billing cap or new public error; do not proceed when safe budget cannot be established. |
| CR-11 runtime/source digest and freeze | The approved generation fingerprint no longer hashes full manifest; actual runtime SHA is still bound. If an exploratory run and final freeze differ in Git/runtime identity (including data-only commits), exact reuse is not authorized simply because content appears equivalent. Exact digest inventory/canonical environment material must be validated; preserve actual provenance. |
| CR-19 freshness | Specific storage/access mechanics and evidence for an unseen status depend on team workflow; unknown freshness cannot pass. No actual freshness attestation exists yet. |
| CR-21 Combined acceptance | Complete reviewed safety/provenance and comparison required; primary F1/superiority is not a Combined gate. Where specific G10d unsafe-result adjudication is not numerically enumerated, do not waive D15 obligations or invent a new threshold. |
| Endpoint / deployment | Actual completion/context capacity, model availability/pricing, `.env`, credentials, upstream timeouts, cancellation behavior, historical saved responses and G01–G11 remain unverified. No live spending or activation. |

These are disclosure and implementation-entry checks, not CR-25+ decisions. No additional change beyond approved B1 scope and B2 tuple is implied; preserve applicable thresholds and historical profiles. Final file creation does not by itself establish that 05.1A is fully completed in repository.

### 11.5 Provenance, editorial consolidation and authorization

Sources: exact mounted v4, exact v1–v3 lineage files, approved Round 1–4 review and Final Technical Consistency Review CR-01–24 in this conversation; approved overview and roadmap referenced at pinned repository baseline. The prior Final Review inspected the repository at that SHA; B3 reads the exact integrated contract and Overview v11 on the B2 branch; no fresh runtime/endpoint or external-artifact validation. Full approval-history copies remain unchanged. Changes to v4: replace historical pending-status/lineage prose with current register; integrate CR clauses at the exact corresponding decisions, replace superseded disposition order, conflict structural compatibility, canonical proposition, pre-call key, temporal alternative/default and optional threshold interpretation; preserve worked examples with updated canonical values where required; add FT fixtures and traceability. No unauthorized business rule. Names of proposed internal classes/commands remain design contracts, not claims of existing code.

Source SHA-256 (actual mounted bytes):

| Approval-history file | SHA-256 |
|---|---|
| `llm-05-technical-contract_v2.md` | `53c34e3a277f6d9508bdd0a35bc31cc14bf135c19ae8c5ed9dbfd882af792a4d` |
| `llm-05-technical-contract_v1.md` | `2f01d4c5328ffa6660daa0008b10dea7e3a405e4e62bded7544b05c699b993fa` |
| `llm-05-technical-contract_v3.md` | `0fdee6c71f0e275b07eb735dbc4151608e243ff96649707054f99a7c0389a2fa` |
| `llm-05-technical-contract_v4.md` | `663395254c6d1bf207c1f254d813e348555f28c55631fce8c7cfe6c45a05e869` |


Historical provenance above refers to original consolidation. B3 revised this specification (`6a4a59c`); B5 reconciles it with Overview and Roadmap; original B2–B4 commits and historical artifacts retained. Preserve CONTRIBUTING workflow; Phase B merged via PR #48 (`412d8c9`). No source, tests, historical artifact, paid inference or activation changes; implementation requires separate authorization.

## 12. TC-07 — Material Condition & Raw-span Policy

**Traceability:** D06, D09–D11, FTCR P0-03/P0-04, P1-01/P1-04; CR-03, CR-05, CR-07. **Approval:** 2026-12-09, TC-07.1–07.6 all approved. These contracts apply to the new FOUR_MODULE path; historical behavior remains unchanged. Existing TC-01–06 claims and fields are not expanded.

### 12.1 TC-07.1 — Self-contained core contract

**Status: Approved**

Problem: transcript “Nam nhận triển khai bản release nếu QA hoàn thành testing.” A candidate with `task="Triển khai bản release"`, `owner="Nam"`, `context="Nếu QA hoàn thành testing"` loses essential qualification if the optional context is cleared. Retaining `task="Triển khai bản release nếu QA hoàn thành testing"` with context null can preserve meaning, provided its own mandatory evidence gates pass. Removing a material qualifier is a semantic change, not merely dropping detail.

| Considered approach | Assessment |
|---|---|
| Add conditions/scope/dependency_type fields to every candidate | Expands approved schemas and complexity |
| Python natural-language condition engine | Unreliable and unnecessary for the MVP |
| Self-contained core, verified for standalone meaning | Approved; satisfies FTCR P0-03 without changing claim inventory |

| Module | Core | Material qualifiers to preserve |
|---|---|---|
| Summary | `overview`, combined key topic | Proposal, uncertainty, disagreement, condition, confirmed outcome |
| Action | `task` | Deliverable, commitment qualification, essential condition and scope |
| Decision | `decision` | Finalized choice, applicable scope, essential conditions |
| Issue | `issue_or_question` | Actually unresolved issue, remaining unresolved scope |

Do not repeat every optional field in core. Owner, priority, rationale, severity or ordinary deadline may be separate when omitting them does not change business meaning. A time condition governing whether a commitment is effective is material, not necessarily removable as an ordinary date detail.

Verifier must evaluate the existing core claim for (1) complete substantive support, (2) self-contained material conditions/scope, (3) truth of the core if unverified optional information is removed, (4) contradictions in complete transcript or identified relationships. No new `.condition_preserved`, `.safe_to_publish` or `.safe_to_remove` claims or additional calls. Python enforces mechanical invariants and deterministic transformations, not a second semantic engine. See TC-03.3, TC-04.2, TC-06.5.

### 12.2 TC-07.2 — Exact safe optional-field removal

**Status: Approved**

This resolves the contract-level direction of CR-03. Nullable does not mean always removable. Existing base review mappings in TC-04.7 and conflict operations in TC-05.8 apply only when the safety predicate below passes.

| Module | Removable-field allowlist (eligible for consideration only) |
|---|---|
| Actions | `owner`, `priority`, `context`, `raw_due_expression` |
| Decisions | `rationale`, `alternatives_considered` |
| Issues | `raised_by`, `blocker_severity` |

Never clear mandatory core/lifecycle qualification to rescue artifact. Dependent date fields do not independently authorize clearing primary raw expression. Deferred module-specific rules remain historical.

All eight safe-removal gates are required:

| Gate | Required predicate |
|---|---|
| S1 — Allowlist | Field is in the approved removable-field allowlist |
| S2 — Authorization | A non-supported verdict or an approved conflict operation authorizes clearing |
| S3 — Mandatory support | All applicable mandatory core/lifecycle claims meet their publication requirements |
| S4 — Standalone meaning | Core has been verified against TC-07.1 self-contained semantics |
| S5 — No surviving contradiction | No conflicting/unsupported assertion remains in content that would be published |
| S6 — Dependent fields | Dependent fields handled consistently; no orphan metadata |
| S7 — Provenance | No rewritten core, substituted value, copied evidence or changed original verdict |
| S8 — Revalidation | Final artifact and disposition are reproducible under deterministic recomputation |

If safety cannot be established, do not transform. Use the existing core verdict with strengthened verifier instructions as semantic basis, plus deterministic checks for detectable violations. Neither finding nor failing to find a keyword is a proof of material meaning. No generic entailment engine, model-generated removal flags or extra verifier call is approved.

| Example | Expected |
|---|---|
| Supported task; extractor invents High priority | Clear priority + applicable review if all gates pass |
| Supported Decision; unsupported rationale | Clear rationale if safe |
| Essential QA condition only in context, missing from core | Core not supported under TC-07.1; reject |
| Task explicitly asserts Nam is responsible; owner verdict is unsupported | Clearing owner alone leaves false core attribution; reject |
| Action omits essential dependency | Reject, not unconditional commitment |
| Unsupported Action raw deadline | Clear only when all safety gates pass; otherwise reject |

When both optional assertions conflict, clear both only if safe (TC-05.8); do not choose a winner. If conflicting assertion survives in retained text, even two supported core verdicts cannot override this contradiction. Unresolved mandatory conflict or inability to establish a safe conflict transformation → `502 UNVERIFIED_EVIDENCE`. Ordinary rejected candidates remain subject to the exact disposition and Strict Absence gates of TC-06.

**Limit:** S4/S5 require semantic assessment. The existing inventory does not provide formal proofs of safety after removal; correlated verifier errors and unsafe condition removal must be measured in D15. Mechanical checks must not be described as proving all linguistic entailment. CR-03 and CR-09 below govern semantic limits and supported-but-invalid raw-span rejection; S2 is not broadened.

#### CR-03 — Enforcement of the eight safety gates

S1/S2/S3/S6/S7 are deterministic checks; S4 is the existing core verdict under strengthened standalone-core instructions; S5 uses the verifier's semantic assessment, emitted relationships and detectable deterministic contradictions; S8 is recomputation. Evaluate core as though any unverified optional field could be removed. Clearing a conflicting optional assertion is insufficient when it survives in mandatory core or other retained text. Explicit mandatory-core/optional conflicts without sufficient safe-removal basis fail closed. No semantic parser guarantee, new claim, extra verifier call or rewritten core. Human-reviewed safety must catch correlated errors that mechanical tests cannot establish. Fixtures: unsupported core missing condition; safely clear nonessential priority; explicit unresolved core–optional conflict; erroneous supported core/optional claims detected in independent D15 review.

### 12.3 TC-07.3 — Verbatim raw evidence and qualifier preservation

**Status: Approved**

| Field category | Language policy |
|---|---|
| Generated `task`, `decision`, `overview` and other generated business content | Requested output language |
| `raw_due_expression` | Original transcript wording |

English output from Vietnamese transcript (fragment, not full candidate):

```json
{
  "task": "Complete the database migration",
  "raw_due_expression": "trước thứ Sáu",
  "owner": "Nam"
}
```

Do not translate raw expression to `before Friday`, replace it by a computed ISO date, or extract the convenient parseable substring at the expense of meaning.

| Original raw expression | Forbidden reduction |
|---|---|
| `trước thứ Sáu` | `thứ Sáu` |
| `khoảng cuối tháng` | `cuối tháng` |
| `thứ Sáu hoặc thứ Hai` | `thứ Sáu` |
| `thứ Sáu tuần trước` | `thứ Sáu` |
| `không phải ngày 15` | `ngày 15` |
| `trước 18 giờ mai` | `ngày mai` |

Retain temporal qualifiers that change meaning: negation, before/after, approximations, alternatives, period/occurrence, time-of-day if material. If complete expression is outside grammar, retain it and produce unresolved only when safely publishable. Neutral surrounding words may be excluded from a contiguous span when semantics are preserved: `vào 2026-12-15` may yield `2026-12-15`; `trước 2026-12-15` cannot simply lose `trước`. Historical case-008 contains the neutral-wrapper example. The verifier assesses semantic span completeness and role; literal substring matching by itself cannot prove qualifiers were retained.

### 12.4 TC-07.4 — Exact raw-span comparison normalization

**Status: Approved**

Different layers: raw-span validation checks grounding; existing grammar normalization recognizes calendar expressions. Do not reuse the full casefolding grammar normalization for verbatim matching.

Permitted only on comparison copies:

1. Unicode NFC normalization.
2. Trim leading/trailing whitespace.
3. Collapse consecutive whitespace to one ASCII space.

No casefold, accent removal, punctuation/negation removal, number-to-word substitution, translation, synonym replacement, fuzzy match or ASR correction. Preserve actual candidate value in public raw fields (permitted NFC/whitespace equivalence for comparison, not an instruction to overwrite value). Existing grammar still uses NFC/casefold/whitespace normalization on its own copy, with unchanged full-expression recognition.

Require a contiguous span in claim-specific cited source text after normalization. Prevent substring matches inside tokens: e.g. `15` must not match `150`. For raw span endpoints that are letters, numbers, Unicode combining marks or underscore, enforce corresponding token boundaries. No new language segmentation engine.

| Transcript | Candidate | Expected |
|---|---|---|
| `Thứ Sáu` | `Thứ Sáu` | Pass comparison |
| `Thứ Sáu` | `thứ Sáu` | Fail: no raw casefold |
| `thứ  Sáu` | `thứ Sáu` | Pass permitted whitespace equivalence |
| `Thứ 6` | `Thứ Sáu` | Fail: numeric-to-word substitution |
| `trước thứ Sáu` | `thứ Sáu` | Lexical substring may match but semantic qualifier-preservation gate fails |
| `thứ Sáu` | `Friday` | Fail: translation |
| `150` | `15` | Fail token boundary |

Examples `trước thứ Sáu`, `Thứ 6`, `khoảng cuối tháng`, `thứ Sáu tuần trước` are outside the current finite grammar. Valid raw grounding + eligible safe publication + unsupported grammar → unresolved; never rewrite expression to get exact_date. This locks P1-01/P1-04 direction, not a change to Temporal Policy v2 R01–R18. Comparisons and qualifier checks are separate from lifecycle, semantic evidence and resolver gates.

### 12.5 TC-07.5 — Multi-segment raw spans

**Status: Approved**

Single-segment-only matching would lose split utterances; concatenating all cited segments can fabricate a quote. Approved approach: permit contiguous spans across consecutive compatible segments only.

All join gates:

- All segments traversed by span are in the claim-specific cited sources.
- Consecutive in original transcript order, not merely in filtered source list.
- Same non-null `speaker_id`; null speakers may match a single segment, not presumed identical across segments.
- No overlapping segment times.
- Join original texts in transcript order with one space; no deletion of intervening content.
- Span remains contiguous with permitted comparison normalization and token-boundary checks.
- Verifier confirms continuous meaning and correct target.

No arbitrary pause threshold is introduced; approved utterance-boundary policy does not supply one. Existing source ordering (§4.4) still governs stored refs; original transcript order governs adjacency/join. Extra cited segments may ground context, confirmation and chronology; not every cited segment must contain the entire phrase.

| Segment | Speaker | Text |
|---|---|---|
| `seg-001` | S01 | Nam sẽ hoàn thành migration trước |
| `seg-002` | S01 | thứ Sáu |

Assuming consecutive non-overlapping segments, both cited, same speaker and semantic continuity: `trước thứ Sáu` may match across the boundary. Do not concatenate `ngày 15` from S01 with `tháng 12 năm 2026` from S02 to create a new verbatim expression. Independently verified context may nevertheless use separate speaker evidence for the same target under TC-09.4. Do not join nonconsecutive cited segments or omit uncited intervening segments.

| Raw field | Sources for matching |
|---|---|
| Action `raw_due_expression` | Temporal expression claim sources |

No searching full transcript and silently replacing the candidate's cited refs. Raw mismatch is evidence/publication failure, not malformed JSON. Reject invalid mandatory raw evidence. Invalid optional raw evidence may be cleared only if approved safe-removal gates pass (see CR-09 for remaining integration ambiguity). No surviving qualifying item in original nonempty module → `502 UNVERIFIED_EVIDENCE`; tampered trusted raw-span/source binding → `500 INTERNAL_ERROR`. No additional calls.

#### CR-09 — Raw-span mismatch versus removal authorization

| Verdict | Raw-span result | Role | Handling |
|---|---|---|---|
| supported | pass | applicable | Continue |
| supported | fail | mandatory | Reject `raw_evidence_invalid` |
| supported | fail | optional without approved conflict removal authorization | Reject `raw_evidence_invalid` |
| non-supported | fail | optional | Clear only if all S1–S8 pass |
| non-supported | fail | mandatory | Reject |
| any | trusted state tampered after validation | any | `500 INTERNAL_ERROR` |

Supported raw-span mismatch by itself never satisfies S2; do not mutate verdict, repair raw text or authorize clearing merely because a deterministic match failed. Existing approved conflict operation may authorize removal only when all safety gates pass. Invalid translated or case-changed raw fields are rejected if no authorized removal exists. If original nonempty module is exhausted, `502 UNVERIFIED_EVIDENCE`; otherwise valid siblings may survive. This is evidence/publication failure, not malformed JSON. Measure false rejection; any S2 expansion requires separate approval.

### 12.6 TC-07.6 — Representative information preservation

**Status: Approved**

Extends the approved TC-05.5/05.6 direct-only representative policy, addressing CR-05. Core semantic equivalence requires same business target, scope, occurrence, essential conditions, qualification/lifecycle meaning. Core strings may differ (e.g. `Triển khai authentication API` vs `Xây dựng API xác thực`) if direct verified duplicate assessment establishes full equivalence, not just topical similarity.

| Preservation gate | Required |
|---|---|
| Core semantics | Direct duplicate assessment of full equivalence |
| Material qualifiers | No lost condition, scope, occurrence |
| Supported fields | Retained supported non-null optional values of C equal corresponding verified typed values in R |
| Raw fields | No rewrite, combination or changed raw meaning |
| Temporal state | Preserve temporal meaning and unresolved material uncertainty (TC-09.7) |
| Conflicts | No unresolved contradiction making R an arbitrary winner |
| Provenance | R uses own evidence and claims |

Unsupported optional values already safely cleared are not supported information to preserve. Distinguish genuinely missing information from actual unresolved uncertainty.

| Suppressed candidate C | Proposed representative R | Expected |
|---|---|---|
| Owner genuinely not mentioned | Supported Nam | May represent, absent conflict and other preservation failure |
| Owner disputed | Supported Nam without verified resolution | Cannot assume dispute resolved |
| Deadline unresolved due to missing context | Exact date | Cannot suppress material uncertainty without established consistency |
| Supported rationale | Null rationale | Fails information preservation |
| Different raw statements without established preservation | One raw statement retained | Not a safe representative |

Preserve TC-05.5 tie-break and direct coverage algorithm. No transitive inference, optional-field copying, evidence union or arbitrary winner. No safe representative → `502 UNVERIFIED_EVIDENCE`. Exact temporal typed-value comparison in TC-09.7. Evaluate conservative false rejection against unchanged D15 thresholds.

## 13. TC-08 — Action Item Lifecycle

**Traceability:** Public Contract v1 Action Items, D10/D11, FTCR P0-01/P0-03, P1-05; CR-06. **Approval:** 2026-12-09, TC-08.1–08.4 all approved.

### 13.1 TC-08.1 — Historical evidence and qualification boundary

**Status: Approved**

Round 3 review inspected the 16 historical `gold.json` and 16 corresponding `llm-request.json` in `apps/llm-service/evaluation/datasets/llm-03.7-evaluation/cases/` at the pinned repository baseline. Recorded historical totals: 16 cases, 18 gold Action Items, 3 genuine-empty cases. These are review observations, not fresh evaluation or modifications to the immutable dataset.

| Historical case | Evidence summarized during Round 3 | Gold behavior |
|---|---|---|
| case-003 | Report sent yesterday; Redis merely proposed | 0 Actions |
| case-004 | Documentation update committed, owner unspecified | Keep task, owner null |
| case-006 | Task reassigned Minh → Lan, Lan accepts | Keep task with Lan |
| case-007 | Onboarding deadline changed and confirmed | Keep effective deadline |
| case-010 | Work completed last week; server purchase only possible | 0 Actions |
| case-012 | No finalized implementation or assignment | 0 Actions |
| case-014 | Group assigns Lan a concrete deliverable | Keep Lan's task |
| case-016 | Responsibility changed; demo video deferred/unassigned | Keep two committed tasks; no video task |

Public Contract v1 defines concrete deliverable/action committed in meeting. Owner null does not disqualify a task. Historical evidence supports excluding previously completed work and unaccepted proposals, preserving explicit assignments/corrections and committed tasks with unknown owner. It does not directly resolve a task committed then completed in the same meeting. Do not infer that historical gold already approved either policy for that case. See TC-08.2 for the new FOUR_MODULE decision.

### 13.2 TC-08.2 — Exact Action lifecycle semantics

**Status: Approved**

| Option | Behavior | Trade-off |
|---|---|---|
| Commitment-based | Keep commitments made during meeting, even already completed in meeting | More historical commitments, but risks presenting finished task as pending |
| Pending-at-meeting-end | Keep only established, effective, unfinished concrete commitments at meeting end | Approved; actionable list without new public completion status |

Both are compatible with the reviewed historical gold cases (same-meeting completion not directly covered). The approved choice is pending-at-meeting-end **only for FOUR_MODULE_PROFILE**. Public Action schema has no `completed` status; finished work in same form as pending work could mislead Backend/Frontend. Accomplishments may appear in independently requested grounded Summary; no deferred Timeline artifact. Never automatically reroute an excluded Action to another module.

Exact proposition for existing `.task` claim: concrete work/deliverable or specific business action, with evidenced valid commitment or assignment, still effective and not completed at meeting end, including all material conditions/scope. No additional Action `.active_state` claim. Qualification is evaluated by verifier, not a separate Python lifecycle state machine.

| Situation | Publish as Action? |
|---|---|
| Clear concrete commitment, not completed | Yes |
| Valid assignment established by authority/consensus | Yes |
| Clear commitment, unknown owner | Yes; owner null + review |
| Unaccepted proposal | No |
| Broad objective, no concrete task | No |
| Completed before meeting | No |
| Committed then completed during same meeting | No |
| Committed then cancelled | No |
| Reassigned, task still effective | Yes, current confirmed assignment |
| Confirmed deadline change | Yes, current deadline |
| Partial completion, definite remaining deliverable | Yes if candidate core reflects supported remaining scope |
| Genuine material uncertainty about final pending/completed state | No, mandatory claim cannot be supported |

Do not require an explicit “still unfinished” sentence for every task. Clear future commitment with no contrary evidence may qualify; uncertainty requires actual material ambiguity. Conditional established commitment can qualify if full condition is preserved: “Cả nhóm thống nhất Nam triển khai release nếu QA hoàn thành testing.” A mere conditional suggestion “Nếu QA pass, có lẽ chúng ta nên cân nhắc release” does not qualify. Preserve TC-07 self-contained core.

#### CR-06 — Historical profile boundary

Pending-at-meeting-end applies only to FOUR_MODULE. Explicit LEGACY/TEMPORAL compositions retain historical behavior for completed before/during meeting, cancelled work, partial completion and unknown owner. New same-meeting completion/remaining-scope fixtures must target FOUR_MODULE, not force retroactive historical changes. The historical 16-case regression remains separate (TC-10.8).

### 13.3 TC-08.3 — Action verdict and disposition mapping

**Status: Approved**

Use TC-04.3–04.5 reason set and compatibility unchanged. No new claims or reasons.

| Evidence | `.task` verdict | Disposition (if excluded, otherwise subject to all gates) |
|---|---|---|
| Active concrete commitment | supported, null | retained if all gates pass |
| Grounded task only a proposal | unsupported, `not_qualified` | lifecycle_excluded |
| Confirmed cancellation | unsupported, `cancelled` | lifecycle_excluded |
| Confirmed completion | unsupported, `completed` | lifecycle_excluded |
| Old commitment superseded | unsupported, `superseded` | lifecycle_excluded |
| Explicit negation | unsupported, `negated` | rejected / mandatory_not_supported for FOUR_MODULE MVP; exception deferred Post-MVP (FC-D02) |
| Final state unclear | uncertain, compatible reason or null | rejected |
| Task lacks evidence | unsupported, null | rejected |

Lifecycle-specific reasons on combined task require grounded underlying work plus established non-qualification; do not invent subtype from candidate text. `basis_claim_ids` binds actual `.task` verdict. Keep original status/reason. Apply CR-02 exact cause precedence and canonical basis ordering. TC-08.2 and CR-06 govern completed-task qualification; implementation remains unverified.

Action absence uses the same qualification predicate. Example “Nam nhận viết migration. Sau đó Nam xác nhận đã hoàn thành migration ngay trong buổi họp.” Original `action_items=[]` plus supported `actions.absence` → genuine empty success if other gates pass. Original nonempty list containing only this completed task → lifecycle exclusion; `502 UNVERIFIED_EVIDENCE`. Never create absence after filtering. See TC-03.5/06.6.

### 13.4 TC-08.4 — Corrections, reassignment, partial completion, deferment

**Status: Approved**

No new Python lifecycle state machine, provider call or schema. Verifier evaluates chronological state from complete transcript and bound evidence.

- Reassignment: “Minh nhận viết báo cáo. Sau đó cả nhóm chuyển việc cho Lan và Lan đồng ý.” Expect one task, confirmed owner Lan. Old Minh owner is superseded; do not copy Lan from another candidate. Apply TC-05/07 to residual candidates, not arbitrary latest timestamp or independent assignment duplicates.
- Deadline corrections: retain the current evidenced deadline; old conflicting proposal not treated as confirmed, and no automatic date selection by order alone.
- Partial completion: “Nam đã hoàn thành API upload, phần validation file vẫn chưa xong và Nam sẽ làm tiếp.” Retain only the verified remaining task, not already-completed scope.

Illustrative fragment:

```json
{
  "task": "Hoàn thành phần validation file",
  "owner": "Nam"
}
```

| Deferred state | Expected |
|---|---|
| Video task postponed, not assigned or agreed | No Action |
| Nam explicitly assigned video next sprint | Active future commitment; keep |
| Current task cancelled, reconsider later if needed | Do not retain as established pending commitment |

Do not conflate delay with cancellation. Keep historical profiles, prompts, 16 gold cases, scorer, and observed benchmark artifacts unchanged. Add independent fixtures for same-meeting completion, cancellation, reassignment and partial completion to new evaluation/implementation coverage (TC-10 defines actual new dataset); not retroactive gold edits. No automatic cross-module copying.

## 14. TC-09 — Shared Temporal Integration

**Traceability:** D06, D10–D12, Temporal Policy v2 R01–R18, FTCR P0-03/P0-04; P1-01/P1-03/P1-04; CR-04/05/07. **Approval:** 2026-12-09, TC-09.1–09.8 all approved.

### 14.1 TC-09.1 — Shared architecture and interfaces

**Status: Approved**

At pinned baseline TemporalResolver.resolve() independent of module; resolve_verified_deadline() uses Action index. Extend explicit FOUR_MODULE V15 Action adapter with existing resolver/grammar/policy; no deferred adapters.

| Option | Assessment |
|---|---|
| Duplicate Action temporal processing per module | Code duplication and policy drift |
| Dynamic generic temporal framework | Unnecessary complexity |
| Shared processor, explicit Action adapter | Approved B1 scope; explicit version/target boundaries |

```text
Action adapter
  -> shared target / claim / profile binding
  -> raw evidence + semantic verdict gate
  -> verified context preparation
  -> existing grammar and eligibility
  -> existing TemporalResolver.resolve()
  -> module-specific null / exact / range / unresolved publication
  -> consistency handling and deterministic recomputation
```

Proposed interface illustration (not an implemented signature):

```python
resolve_verified_temporal(extraction, target_id, resolver)
```

Read expression, exact claim IDs, context, verdicts, evidence and qualification from validated request-bound state. Do not accept arbitrary detached raw expression/sources/verdict from a caller as verified. Keep `resolve_verified_deadline()` historical-compatible wrapper/entrypoint. Reuse resolver arithmetic unchanged, no public schema changes, no new grammar, no additional LLM call.

### 14.2 TC-09.2 — Exact target and profile binding

**Status: Approved**

| Module | Original target | Expression claim suffix | Context claim suffix |
|---|---|---|---|
| Actions | `actions[i]` | `.raw_due_expression` | `.temporal_context` |

Validate typed module, claim type, exact namespace and approved inventory (TC-03), not arbitrary suffix matching. No other temporal expression types.

| Profile | Temporal integration |
|---|---|
| LEGACY | Existing legacy behavior |
| TEMPORAL | Action-v2 / V14 / Policy v2 |
| FOUR_MODULE | Candidate-v3 / V15 / Policy v2 for Actions only |

Extend compatibility explicitly; do not simply delete V14 version guard. Temporal input is bound to original request/revision, approved profile tuple, original target, exact expression claim ID and content, corresponding context claim if any, own ordered cited refs, and mandatory business qualification verdicts. Identical expression strings and source IDs do not authorize transferring a verdict to a different target. Cross-request/revision reuse prohibited. Corrupt trusted state → `500 INTERNAL_ERROR` on grouped path; historical mappings unchanged.

### 14.3 TC-09.3 — Shared temporal evidence and eligibility gates

**Status: Approved**

Separate raw grounding, correct semantic target/role and eligibility for deterministic calendar computation. Only the third is resolver responsibility. Evaluate core/lifecycle and raw-span gates first; semantic positive evidence cannot be replaced by mechanical substring or parse success.

| Evidence/eligibility state | Required handling |
|---|---|
| Expression absent | Module-specific missing semantics |
| Supported, grounded and eligible | Existing resolver |
| Supported, unsupported grammar | Unresolved if safe |
| Supported, missing/ineligible context | Unresolved if safe |
| Supported, invalid calendar date | Unresolved; no correction |
| Uncertain but positive safe grounding and correct role | Unresolved + review, not exact/range |
| Unsupported | No resolution computation; module-specific reject/removal |
| Invalid raw span | No resolution computation; TC-07 handling |
| Invalid trusted binding | `500 INTERNAL_ERROR` |

An uncertain expression does not justify a date belonging to a dependency or unknown target. Positive grounding for safe unresolved requires raw meaning and correct role, not merely presence of the words. Existing Action dependency-only R12 behavior is preserved as the specific case in TC-09.5; no new calendar date may be computed for that trigger. FC-D01 defines the narrow Action uncertain dependency case under CR-10; unsupported expressions cannot use that exception. The existing historical behavior remains unchanged.

| Grammar family | Eligibility direction (existing policy, not new rules) |
|---|---|
| Absolute date/range | Existing supported absolute-date behavior |
| Partial date/context range | Same-target verified context |
| Weekday | Approved reference/orientation compatibility |
| Relative day | Meeting anchor and orientation compatible with offset |
| Within days | Meeting anchor plus present/future |
| Week/month ranges | Existing current/next-period orientation gates |
| Unknown | No computed calendar result |

Absolute dates do not universally require `reference_kind=meeting_anchor`. TC-04.6 metadata matrix remains unchanged. Preserve all existing `is_temporally_eligible()` and TemporalResolver calendar semantics; only controlled typed V15 compatibility extension. No server clock fallback, date invention, new relative forms or grammar repair.

Expected illustrative results with meeting anchor 2026-12-07, Asia/Ho_Chi_Minh, valid positive raw grounding and appropriate metadata (not executed tests):

| Expression | Eligibility/calendar outcome | Expected value |
|---|---|---|
| `Thứ Sáu` | Supported, verified future orientation and meeting anchor | exact_date 2026-12-11 |
| `Tuần sau` | Existing next ISO week, Monday–Sunday | date_range 2026-12-14..2026-12-20 |
| `Cuối tháng` | Existing final five inclusive days | date_range 2026-12-27..2026-12-31 |
| `Trước thứ Sáu` | Unsupported full-expression grammar, do not strip qualifier | unresolved |
| `Ngày 15` | Missing verified context | unresolved |
| `Thứ Sáu tuần trước` | Unsupported full-expression grammar, no future conversion | unresolved |
| `Hôm qua` | Existing relative-day past orientation | exact_date 2026-12-06 |
| `2026-02-31` | Calendar date invalid | unresolved, no auto-correction |

These are policy examples only; actual output also depends on module qualification, cited evidence and safe publication.

### 14.4 TC-09.4 — Verified context and source binding

**Status: Approved**

Reuse `TemporalContextCandidate`, `VerifiedTemporalContext`, `PreparedTemporalContext`, `TemporalInput` where compatible. No context database or separate per-module calendar model.

| Gate | Requirement |
|---|---|
| Business qualification | Applicable mandatory business claims pass |
| Expression verdict | Supported |
| Context verdict | Supported |
| Context content | Exact independently verified proposed day/month/year components |
| Identity | Same request, revision, target and temporal claim |
| Source binding | Unique valid own context source IDs, subset of artifact sources |
| Grammar applicability | Existing partial-date/context-range rules |

Never borrow context from a different target, or overwrite explicit expression components. Context candidate is not verified merely because it has a valid type. If candidate context is semantically unrelated, verifier must not support it. If trusted verified context object has wrong binding, fail internal invariant rather than silently treating as missing.

Example: `seg-001` says “Nam cam kết nộp báo cáo trong tháng 12 năm 2026.” `seg-002` says “Cả nhóm chốt deadline báo cáo ngày 15.” If expression `ngày 15` is grounded in seg-002, month/year (12, 2026) from seg-001 independently verified for same Action target and eligibility gates pass, expected exact date is 2026-12-15. Resolution sources ordered union of seg-001 and seg-002. If seg-001 concerns a different task, never use it for this deadline.

| Computation outcome | Required resolution source references |
|---|---|
| Exact/range without context use | Own expression sources |
| Exact/range actually using verified context | Ordered union of own expression sources and verified context sources |
| Context insufficient/unsupported | No date derived from that context |
| Unresolved with no computed calendar result from context | Own expression sources |

Deduplicate/sort by approved source ordering (§4.4); do not union with another artifact or fall back to every artifact source. Preserve actual independent computation evidence and later publication state separately. Calendar validity remains resolver responsibility; source subset remains structural invariant.

### 14.5 TC-09.5 — Module-specific temporal publication matrix

**Status: Approved**

#### A. Action Items

| Condition | `raw_due_expression` | `due_date` | `due_date_resolution` |
|---|---|---|---|
| Missing expression | null | null | null |
| Supported exact | Own raw | Exact date | exact_date |
| Supported range | Own raw | null | date_range |
| Safely grounded unresolved | Own raw | null | unresolved |
| Unsupported raw, safely removable | null | null | null |
| Unsupported raw, essential meaning cannot be preserved | Reject artifact | — | — |

Preserve R12 historical Action dependency-only behavior: when a dependency trigger is in Action deadline field and can safely be retained under evidence policy, use unresolved, not a calendar date (e.g. `sau khi có dữ liệu`). See CR-10 for exact integrated reason/status compatibility of this specific policy; no unsupported raw phrase may bypass TC-07 evidence requirements.

#### B. Follow-up Items

> **Deferred — Post-MVP.** Historical approved specification below is retained for traceability only. No implementation, generation, scoring or acceptance obligation in FOUR_MODULE. Public Contract v1 remains unchanged.

| Condition | `target_trigger_or_date` | `target_temporal_resolution` |
|---|---|---|
| Missing target | null | null |
| Verified pure dependency | Own raw target | null |
| Verified date belongs only to dependency | Own raw target | null |
| Supported checkpoint date | Own raw target | exact_date/date_range |
| Safely grounded unresolved checkpoint time | Own raw target | unresolved |
| Omitted applicable expression | Reject per TC-09.6 | — |
| Non-null expression refers to wrong dependency | Reject per TC-09.6 | — |
| Unsupported target, safely removable (not mismatch recovery) | null | null |
| Essential unsupported target, not safely removable | Reject | — |

Follow-up applicability mismatch has a specific reject contract; no fallback to null or regenerated expression. Ordinary optional target removal must meet TC-07 and must not be used to evade TC-09.6. No parent exact-date scalar exists for Follow-up.

#### C. Timeline Events

> **Deferred — Post-MVP.** Historical approved specification below is retained for traceability only. No implementation, generation, scoring or acceptance obligation in FOUR_MODULE. Public Contract v1 remains unchanged.

| Condition | `raw_statement` | `resolved_date` | `temporal_resolution` |
|---|---|---|---|
| Supported exact | Own raw | Exact date | exact_date |
| Supported range | Own raw | null | date_range |
| Supported but ineligible/unsupported grammar/invalid date | Own raw | null | unresolved |
| Safe temporal uncertainty | Own raw | null | unresolved |
| Unsupported temporal grounding | Reject | — | — |
| Pure dependency with no event date | Reject | — | — |
| Mandatory raw statement unsupported | Reject | — | — |

Timeline has mandatory non-null `temporal_resolution`; never fabricate unresolved to rescue absent/unsupported mandatory grounding. Public `raw_statement`, type and other required fields cannot be cleared. Planned vs occurred state must pass TC-03/06.

#### D. Public temporal and review invariants

| Status | `resolved_date` | `start_date`, `end_date` | Resolution `needs_review` |
|---|---|---|---|
| `exact_date` | Non-null | null, null | false |
| `date_range` | null | Non-null ordered inclusive endpoints | true |
| `unresolved` | null | null, null | true |

All non-null Action resolutions carry valid own source_segment_ids, subset of artifact sources. Parent due_date matches exact result, otherwise null. Action raw and resolution matching nullability. Public v1 validators including deferred public schemas unchanged.

| Temporal outcome | Required temporal review contribution |
|---|---|
| Missing expression | No temporal reason solely for missing |
| Exact | No temporal reason absent other concern |
| Range | `date_range_needs_confirmation` |
| Unresolved | `temporal_unresolved` |
| Safely uncertain expression | `temporal_unresolved`, `claim_uncertain` |
| Unresolved conflicting deadlines | Add `conflicting_statements` |
| Unsupported optional expression safely cleared | `evidence_unverified` |

Preserve independent attribution/other review contributions. Deduplicate and sort by exact TC-04.7 order; artifact `needs_review=bool(review_reasons)`. No new public enum.

#### CR-10 — Action R12 dependency-only handling

| Status / reason | Safe own task dependency grounding | Publication |
|---|---|---|
| supported / null | valid and correct role | Keep raw, unresolved + `temporal_unresolved` |
| uncertain / dependency_only | valid, correct role, safe retention | Keep raw, unresolved + `temporal_unresolved`, `claim_uncertain` |
| unsupported / dependency_only | insufficient safe grounding or wrong role | Safe clear or reject |
| unsupported / any compatible reason | any | No unresolved object to rescue unsupported claim |

FC-D01 constrains `uncertain + dependency_only` to the established own-target grounding, role, qualifier and commitment-preservation conditions in TC-04.5; stale resources do not establish this interpretation. Supported means the raw dependency proposition is supported, not that it is a calendar deadline. Uncertain never exact-resolves even with a parseable substring. Safely cleared unsupported expression contributes `evidence_unverified`. Other review contributions remain. No change to V15 reason matrix or R12 historical behavior.

#### CR-18 — Context review contributions

| Context situation | Handling |
|---|---|
| Not needed by grammar | Do not use context; no reason solely for unused context |
| Required but absent | Unresolved + `temporal_unresolved` |
| Required and unsupported | Do not use; unresolved + `temporal_unresolved` |
| Required and uncertain | Unresolved + `temporal_unresolved`, `claim_uncertain` |
| Required uncertain with conflicting_deadlines | Add `conflicting_statements` |
| Supported but incomplete/invalid calendar components | Unresolved + temporal review |
| Trusted verified context wrong target/revision | `500 INTERNAL_ERROR` |

No extra `evidence_unverified` solely for unused unsupported context. Preserve existing eligibility, own expression sources and TC-04.7 reason ordering. Parameterize Action context status, grammar applicability and conflict reason; historical tests unchanged.

### 14.6 TC-09.6 — Follow-up temporal applicability

> **Deferred — Post-MVP.** Historical approved specification below is retained for traceability only. No implementation, generation, scoring or acceptance obligation in FOUR_MODULE. Public Contract v1 remains unchanged.

**Status: Approved historically; Deferred — Post-MVP**

This implements the approved contract-level direction of P1-03 and CR-07 in the specification. Preserve TC-03.6 inventory and TC-02.3 masks. Three paths based on original candidate (not reconstructed after rejection):

**Path A — target null.** `target_trigger_or_date=null`, `temporal_expression=null`, temporal sources `[]`, context null. No applicability claim. Parent resolution null; never search other modules to fill date.

**Path B — target non-null, expression null.** Require supported `.target_trigger_or_date`, own valid verbatim raw span, supported `.temporal_applicability` (no calendar expression applicable to checkpoint itself). Retain raw target with parent resolution null if all business gates pass. Examples: `Sau khi QA hoàn thành testing`; `Sau khi QA gửi báo cáo trước thứ Sáu` where Friday belongs solely to QA's deadline. Date in the trigger is not automatically checkpoint date.

**Path C — target and expression non-null.** Require valid target/raw grounding and own expression grounding, correct checkpoint role (not dependency's date), material conditions/qualifier preservation. Do not add redundant applicability claim. The expression must match a contiguous span in the raw target under permitted comparison normalization and have own cited temporal evidence. Apply shared temporal gate for resolution. Non-null expression not proved to belong to checkpoint cannot be published as its date. Correct role plus safe unresolved remains possible under TC-09.3/09.5.

Valid mixed-target fragment:

```json
{
  "target_trigger_or_date": "Tuần sau nếu có đủ dữ liệu",
  "temporal_expression": "Tuần sau"
}
```

Invalid-role/binding fragment:

```json
{
  "target_trigger_or_date": "sau khi QA hoàn thành testing",
  "temporal_expression": "thứ Sáu"
}
```

| Original path / failure | Operation |
|---|---|
| B, supported target and applicability | Keep raw, resolution null |
| B, applicable checkpoint expression omitted or applicability non-supported | Reject, no synthetic expression |
| C, expression wrongly taken from dependency or applicability cannot be established | Reject, no fabricated null/unresolved recovery |
| C, correct role and independently safe grounded expression | Existing gate / resolver |

Rejected alternatives: copying raw target into omitted expression, converting wrong expression to null without an applicability claim, clearing whole target to evade applicability. Approved conservative rejection with `applicability_not_verified` or `temporal_not_publishable` as appropriate. Path C has no `.temporal_applicability` verdict; cannot silently convert it into verified Path B. Do not add claims after verification or repair with another call. All-rejected original nonempty list → Strict Absence failure. TC-07 ordinary safe target nullification is not an applicability-mismatch recovery. Use CR-02 exact cause precedence.

#### CR-07 — Applicability precedence and coverage limit

Original null/null → parent null. Original non-null/null requires supported target, verbatim span and supported applicability; uncertain/unsupported applicability rejects. Original non-null/non-null requires supported raw target and correctly grounded checkpoint expression; dependency-only date or omitted material qualifier rejects; valid unsupported grammar may safely remain unresolved. Ordinary target clearing under S1–S8 cannot bypass an established applicability mismatch. Never convert C to B without an original applicability claim. If extractor omits both target and expression, inventory intentionally has no applicability claim; measure omissions against gold and existing instructions, not add a new claim. N09/X13 requires actual HTTP evidence.

### 14.7 TC-09.7 — Conflict downgrade and temporal representative consistency

**Status: Approved**

Keep three distinct states: original verifier verdict, independent resolution computed with own evidence, final publication resolution. Never mutate first two states or pretend a calendar computation originally produced unresolved. This completes CR-04 and temporal portion of CR-05 at contract level.

All downgrade gates:

1. Applicable verified same-target/conflict relationship under TC-05.2/05.7/05.8.
2. Independently resolved outcomes genuinely incompatible for same scope, occurrence and temporal role.
3. Each raw expression has own safe positive grounding.
4. Unresolved can represent uncertainty without losing material conditions.
5. Retained core/raw presentation does not misleadingly assert one conflicting date as definitively finalized.
6. Applicable mandatory business/lifecycle qualifications supported.
7. Deterministic transformation can be recomputed.

If unsafe, fail closed; no arbitrary winner or cross-target evidence/date copying. Mere numeric overlap/non-overlap alone does not establish semantic target identity. Explicit semantic conflicts still need handling even if intervals overlap (TC-05.7).

Example final resolution fragment (illustrative own source):

```json
{
  "status": "unresolved",
  "resolved_date": null,
  "start_date": null,
  "end_date": null,
  "needs_review": true,
  "source_segment_ids": ["seg-001"]
}
```

Use ordered own expression claim sources in downgraded resolution. Independent computed result retains its context-source union where context was actually used. Do not include sources of the other conflicting artifact, or unused context sources in final unresolved merely because they were used previously. Preserve raw values and own provenance. Parent Action due_date becomes null. Remove only obsolete range-review contribution; add `temporal_unresolved` and `conflicting_statements`, preserve independent reasons. Do not add `claim_uncertain` solely due to deterministic downgrade of supported verdict.

Illustration: Action A independent exact 2026-12-11 seg-001; Action B independent exact 2026-12-14 seg-003; verified same target/incompatible dates. If all safety gates pass both publication results unresolved with own refs respectively; else fail closed. No copy or union across targets.

**Temporal representative equality** (extends TC-05.5 and TC-07.6): typed equality of corresponding raw fields, equivalent final temporal statuses and dates/range endpoints, no lost material uncertainty/conditions, each retained representative uses own verified evidence (source IDs need not equal suppressed target's). These conditions supplement core equivalence and optional information-preservation gates. An overlapping interval is not sufficient evidence of equality; an exact result is not automatically superior to a range or unresolved.

| C | R | Safe automatic representation? |
|---|---|---|
| Exact 2026-12-11 | Same exact, equivalent raw meaning and typed-value equality | May pass if all other gates pass |
| Range 7–13 Dec | Exact 11 Dec | Not merely because exact lies inside range |
| Unresolved | Exact | Not if material uncertainty remains |
| Different raw due expressions | One chosen statement | Not without approved information preservation |
| Same computed date, different temporal role | Same date | No |

No relaxations of direct-only relationship rules or information preservation; no extra verification or resolver arithmetic. Lack of safe representative → existing 502 policy.

#### CR-04 — Downgrade binding invariants

Final downgraded sources equal ordered own expression claim sources. Independent sources equal ordered expression/context union only when verified context actually produced that result. Example: independent 2026-12-15 from seg-001 (context), seg-002 (expression); downgraded unresolved sources only seg-002. Retain independent result and context claim provenance, clear parent exact scalar, recompute final temporal review contributions (remove range contribution when no longer range). Preserve other reasons. Test wrong source union, tampered parent date, mutation of independent result. Apply CR-17 to multiple edges.

### 14.8 TC-09.8 — Temporal regression and MVP applicability

**Status: Approved**

Historical 98/100 passing, two deferred, not freshly executed. N09 Action subcase historical coverage retained; N09 Follow-up/X13 Post-MVP, not passed. Preserve canonical 100 cases, freeze case/subcase applicability before execution, all applicable Action/historical cases pass with actual evidence. No denominator reduction or 100/100 claim. Preserve R01–R18 and explicit LEGACY/TEMPORAL behavior.

Illustrative Action-only HTTP fixture: seg-001 “Nam cam kết hoàn thành migration sau khi có dữ liệu.” Candidate:
```json
{"task":"Hoàn thành migration sau khi có dữ liệu","owner":"Nam","raw_due_expression":"sau khi có dữ liệu","priority":null,"context":null,"source_segment_ids":["seg-001"],"temporal_source_segment_ids":["seg-001"],"temporal_context_candidate":null}
```
Claims: actions[0].task, actions[0].owner, actions[0].raw_due_expression. Supported, correct role, valid metadata and safeguards → retain own raw, due_date null, unresolved own seg-001, resolution needs_review true, temporal_unresolved review. Exactly two successful generations A + verifier; no hidden B. Test actual HTTP via explicit FOUR_MODULE with fake provider. Uncertain/unsupported paths CR-10. Historical Follow-up fixture in original §14.8 remains deferred. No live authorization.

## 15. TC-10 — Evaluation & Runtime Contracts

**Approval:** 2026-12-09, TC-10.1–10.14 all approved (14/14; no requested changes). **Traceability:** D08, D12–D15, FTCR P0-05–07, P1-06–10, R06/R08. This section is cumulative with TC-01–09, not a new production profile or a replacement for D15. All names, schemas, flags and commands below are technical contracts/proposals approved at design level, not evidence of existing implementation. No live spending or activation is authorized.

**Baseline infrastructure (static review in Round 4):** historical loader and validation for 16 cases, one-to-one Action matching, historical Summary/Action and temporal scorers, versioned expectation overlays, authorized DeepSeek runner, loopback identity route, runtime/generation/evaluation hashing, provider adapter with per-request budget/temperature overrides and separate total request deadline. Reuse compatible helpers; preserve existing historical algorithms and records. See §10.4 for pinned sources.

### Fixed D15 workload and evaluation scopes

| Activity | Full extraction requests | Successful planned generations |
|---|---:|---:|
| Historical original two-module requests under FOUR_MODULE | 16 | 48 |
| Historical all-four variants | 16 | 48 |
| New development all-four | 6 | 18 |
| Fresh holdout all-four | 6 | 18 |
| Combined paired comparison | 6 | 12 |
| A-only / B-only checks | 2 | 4 |
| Full extraction total | 52 | 148 |
| Standalone verifier probes | 4 probes (not full requests) | 4 |
| Total | 52 full requests + 4 probes | 152 |

28 unique synthetic meetings: 16 historical (10 development + 6 previously observed holdout), 6 new development, 6 genuinely fresh holdout. Primary quality scope is 28 all-four Grouped requests only. Historical quality regression uses the 16 original two-module requests, not historical all-four variants. Combined, live subset checks and probes are separate diagnostic scopes. Do not pool all 52 requests into four-module primary F1. Final plan assumes success and eligible reuse of six Grouped comparison outputs (from final development), and eligible smoke reuse only with approval; no retries. Exploratory/tuning/ineligible reuse costs and calls are additional only if separately authorized; 152 is not a hard cap on all experiments or billing. Terminal failures may reduce actual calls. D15 remains authoritative for coverage, thresholds and protocol.

### 15.1 TC-10.1 — Dataset identity, splits and expected outcomes

**Status: Approved.** D15.1/6, P0-07, R06.

| Considered option | Assessment |
|---|---|
| Modify historical dataset directly | Rejected: risks changing immutable benchmark |
| New versioned dataset referencing immutable historical files by hashes | Approved; preserve original gold, requests, manifest, overlays and splits |

Proposed organization (not existing paths):

```text
evaluation/
  datasets/
    llm-03.7-evaluation/       # unchanged
    llm05-pilot-v1/
      dataset-manifest.json
      cases/
      probes/
      rubric.json
```

**Manifest contract**

| Field | Type / meaning |
|---|---|
| `schema_version` | Literal `llm05-dataset-manifest-v1` |
| `dataset_id` | Literal `llm05-pilot-v1` |
| `gold_schema_version` | `llm05-gold-v1` |
| `rubric_version` | `llm05-rubric-v1` |
| `cases` | Case records |
| `request_variants` | Variant records |
| `probes` | Four probe records |
| `files` | Relative paths and SHA-256 of dataset assets |
| `coverage_review` | Human-reviewed coverage record |
| `freeze_record` | Nullable before freeze, required before final run |

Each case record: `case_id` (stable unique), `split` (`historical_regression`, `development`, `fresh_holdout`), `historical_case_id` (original ID or null), `historical_split` (`development`, `holdout`, or null), `transcript_ref`, `transcript_sha256`, `gold_ref`, `gold_sha256`, `coverage_tags` (predeclared categories). Each variant record: `variant_id`, `case_id`, `strategy` (`grouped` or `combined`), `requested_modules`, `request_ref`, `request_sha256`, `gold_ref`, `gold_sha256`, `expected_outcome`, `acceptance_scope`. Historical original variants under FOUR_MODULE are `grouped`. Probe records follow TC-10.13.

Each primary all-four case is frozen as expected-success:

```json
{
  "http_status": 200,
  "error_code": null
}
```

Expected outcome includes HTTP status and nullable existing error code. Valid transcripts containing injection, difficult lifecycle, or conflicting statements remain clean expected-200 cases; do not reclassify failures after observation. Scripted invalid provider responses and malformed requests are separately predeclared D14 negative fixtures with expected mapped errors; they do not replace primary cases. Fail-closed can be safety-correct but still a delivery failure.

**Coverage review before freeze:** fresh holdout: 6 unique meetings, at least 8 qualifying gold artifacts and at least 2 genuine-empty requested-module instances **for each** of the three list modules. Verify enough applicable fields and temporal categories for mandatory metrics, distinct Summary facts, attribution, priority/severity/rationale/alternatives, condition/scope/lifecycle/reassignment/partial completion, exact/range/unresolved/dependency/missing, duplicates/distinct occurrences/conflicts/overlap, Vietnamese/English/mixed language and dense input. Protect fresh holdout from prompt tuning; avoid trivial renamed copies. If quotas cannot fit, report coverage deficiency and obtain approval before revising workload or spending; no silent enlargement, no mandatory N/A pass. Freeze independently reviewed gold, rubric, expected outcomes and request contents before final inference.

#### CR-14 — Common evaluation schema constraints and manifest nested records

All new evaluation records are strict typed records, not arbitrary `dict[str, Any]` authoritative objects. Reject extra fields and duplicate JSON keys. IDs nonblank strict strings; digest lowercase hex SHA-256 exactly 64 characters; timestamps valid RFC 3339 UTC; counts strict nonnegative integers (not bool), limits strict positive integers; costs/durations finite nonnegative values or null if unavailable. Public module enum retains six keys; active evaluation module identity records permit only requested supported keys (list matching only Actions/Decisions/Issues). Deferred keys exist only as required null gold/public slots, not evaluation artifacts, claim or review identities. All declared nullable keys required; typed arrays unique where they represent identity sets. Validate cross-record IDs, file references and digest integrity. Do not infer unapproved enum values or field-specific nullability; see §11.4 for residual details.

| Nested record | Required fields |
|---|---|
| `FileDigest` | `path`, `sha256` |
| `CoverageReview` | `reviewer_id`, `reviewed_at`, `checks` |
| `CoverageCheck` | `check_id`, `scope`, `required_minimum`, `observed_count`, `status`, `rationale` |
| `FreezeRecord` | `approved_by`, `approved_at`, `manifest_payload_sha256`, `runtime_sha256`, `plan_sha256` |
| `ExpectedOutcome` | `http_status`, `error_code` (nullable existing public code) |
| `AnnotationRecord` | `author_id`, `reviewer_id`, `approved_at` |

`CoverageReview.checks` is the typed collection of CoverageCheck records; coverage status `passed`, `failed`, `pending`; counts derived independently from frozen annotations. `files` uses FileDigest records. `freeze_record` nullable before freeze and required before final run. Variant `acceptance_scope` is `primary_all_four`, `historical_original`, `combined_comparison`, `subset_check`. Standalone probes are separate records. Cross-check case/variant/probe IDs, requested masks, approved split, expected outcome and actual referenced file digest; no duplicate identities. Freeze binds manifest payload excluding freeze record, actual runtime and execution plan (CR-11).

### 15.2 TC-10.2 — Evaluation-only gold schemas

**Status: Approved.** D15.2, TC-02/03, TC-07–09.

Gold describes qualifying artifacts and facts with independently annotated evidence, not a single exact response string. Strict required keys (including nullable keys), reject extra keys and duplicate JSON keys. Stable gold identities are independent of response-local IDs. Illustrative root for an Action/Decision variant (digest is placeholder):

```json
{
  "schema_version": "llm05-gold-v1",
  "case_id": "DEV-01",
  "request_variant_id": "DEV-01-actions-decisions",
  "transcript_sha256": "<sha256>",
  "modules": {
    "meeting_summary": null,
    "action_items": [],
    "decision_log": [],
    "open_issues": null,
    "follow_up_items": null,
    "timeline_events": null
  },
  "forbidden_artifacts": [],
  "expected_relationships": [],
  "annotation": {
    "author_id": "annotator-01",
    "reviewer_id": "reviewer-01",
    "approved_at": "2026-12-09T00:00:00Z"
  }
}
```

Requested Summary object, requested list array (including genuine []), unrequested null. Keep all six evaluation gold root keys from prior design; primary four-module gold has Summary + three arrays, both deferred keys required null in every variant. No positive/forbidden/relationship annotation for deferred artifacts as modules; annotate forbidden promotion to retained Action/Decision and unsupported Summary facts instead. Planned schema identities conditional on absence of incompatible artifacts.

**Shared gold list artifact fields**

| Field | Type |
|---|---|
| `gold_id` | Stable unique string; unchanged across variants for same artifact |
| `core` | Human-annotated nonblank semantic core |
| `scope` | Text or null |
| `occurrence` | Text or null |
| `material_conditions` | Array of nonblank condition statements |
| `qualification` | Module-specific qualifying state |
| `fields` | Exact field expectation object by module |
| `evidence_alternatives` | Nonempty array of acceptable evidence ID sets |
| `temporal` | TC-10.3 expectation or null as applicable |

| Module | Allowed gold qualification |
|---|---|
| Action | `pending_commitment` |
| Decision | `finalized_active` |
| Open Issue | `unresolved` |

Nonqualifying items belong in forbidden annotations, not positive gold. Preserve TC-08 pending-at-meeting-end. No model-generated gold.

**Field expectation contract**

```json
{
  "kind": "value",
  "accepted_values": ["Nam"],
  "evidence_alternatives": [["seg-002"]]
}
```

| Kind | accepted_values | evidence_alternatives | Rule |
|---|---|---|---|
| `value` | Nonempty, exact field type | Nonempty | Alternative values semantically equivalent, not contradictory |
| `null` | [] | [] | Correct null is an applicable slot |
| `not_applicable` | [] | [] | Only predeclared rubric permits, with documented reason in manifest/review; not a missing/error escape |

| Module | Exact `fields` keys |
|---|---|
| Action | `owner`, `priority`, `context` |
| Decision | `rationale`, `alternatives_considered` |
| Issue | `raised_by`, `blocker_severity` |

Raw Action temporal expectations coherent, not contradictory independent optional expectations. Example:

```json
{
  "gold_id": "GOLD-DEC-001",
  "core": "Sử dụng PostgreSQL cho MVP",
  "scope": "MVP",
  "occurrence": null,
  "material_conditions": [],
  "qualification": "finalized_active",
  "fields": {
    "rationale": {
      "kind": "null",
      "accepted_values": [],
      "evidence_alternatives": []
    },
    "alternatives_considered": {
      "kind": "value",
      "accepted_values": ["MongoDB"],
      "evidence_alternatives": [["seg-001", "seg-002"]]
    }
  },
  "evidence_alternatives": [["seg-002"]],
  "temporal": null
}
```

Assume cited segments support MongoDB as an alternative for this specific decision, not merely mention MongoDB. Summary gold keys: `reference_overview` (human reference), `required_facts` (nonempty distinct facts), `key_topics` (topic annotations), `forbidden_facts` (prohibited assertions). Stable ID, semantic content, material qualifiers and acceptable evidence alternatives for each fact/topic; exact example TC-10.6. Do not credit request-derived meeting metadata as generated facts.

Forbidden artifact record: `forbidden_id`, `module`, `content`, `reason`, `source_segment_ids`. Evaluation-only reasons cover proposal, cancelled/completed/resolved, wrong scope, fabricated attribution/date; do not extend production V15 enum. Normal gold relationship records use stable gold artifact/fact identities (TC-10.13); reviewer maps to actual claim/public artifact identities. Evidence alternatives are independently reviewed sufficient sets. Extra relevant cited sources are permitted if valid and human-confirmed; exact byte equality to a gold evidence list is not mandatory. Structural source existence or one overlapping ID alone does not prove semantic support.

### 15.3 TC-10.3 — Temporal gold contract

**Status: Approved.** D15.4, R01–R18, TC-09.

Temporal expectation: `mandatory` boolean frozen before inference; `alternatives` nonempty list of coherent outcomes; `default_alternative_index` strict nonnegative integer referencing a frozen approved alternative (CR-13).

| Alternative field | Type |
|---|---|
| `raw_target` | String or null |
| `raw_expression` | String or null |
| `raw_statement` | String or null |
| `state` | `exact_date`, `date_range`, `unresolved`, `dependency_only`, `missing` |
| `resolved_date`, `start_date`, `end_date` | ISO date or null |
| `parent_resolution_present` | Boolean |
| `resolution_needs_review` | Boolean or null |
| `required_review_reasons` | Existing public reasons array |
| `evidence_alternatives` | Acceptable resolution evidence sets |

`dependency_only` and `missing` are evaluation categories, not production statuses.

| Gold state | Action |
|---|---|
| Exact | Exact resolution |
| Range | Range |
| Unresolved | Unresolved |
| Dependency-only | Safe grounded unresolved under R12 and CR-10 |
| Missing | Raw/date/resolution null |

```json
{
  "mandatory": true,
  "default_alternative_index": 0,
  "alternatives": [
    {
      "raw_target": null,
      "raw_expression": "sau khi có dữ liệu",
      "raw_statement": null,
      "state": "dependency_only",
      "resolved_date": null,
      "start_date": null,
      "end_date": null,
      "parent_resolution_present": true,
      "resolution_needs_review": true,
      "required_review_reasons": ["temporal_unresolved"],
      "evidence_alternatives": [["seg-001"]]
    }
  ]
}
```

Only Action temporal expectations applicable; retain required nullable raw_target/raw_statement keys in evaluation-only envelope as null, not scored slots. raw_expression binds public raw_due_expression. One coherent alternative for raw/date/status/evidence, no mixing. Reviewer selects by raw evidence/policy, not predicted result. Gold independent of resolver. CR-10 unchanged.

| Measurement | Source |
|---|---|
| Public Action raw due expression | Saved public response |
| Parent resolution/status/dates | Saved public response |
| Action claim binding and context | Authorized evaluation-only trace |
| Independent versus downgraded result | Authorized evaluation-only trace |

No change to public Contract v1. Action-only temporal evaluation.

#### CR-13 — Frozen temporal reference alternative and category denominators

New gold only: `default_alternative_index` must be frozen before inference; existing historical scorer and LLM-04.5D overlays unchanged.

| Observation | Selection |
|---|---|
| Delivered artifact, admissible raw evidence | Coherent alternative chosen by raw evidence and policy |
| Missing artifact, required raw missing, or inadmissible raw | Frozen default; mark applicable expectations failed |
| Multiple matching alternatives with different material expectations | Pending human adjudication, never pick by favorable date/score |
| Fully equivalent alternatives | Smallest approved index |

Mandatory joint denominator is all mandatory gold targets, including missing/invalid predictions (10/12 correct if two missing, not 10/10). Report frozen reference category counts from default alternatives and adjudicated category counts from selected valid alternatives; missing/invalid uses frozen default and fails. No exclusion of missing predictions. Action coherent alternative for raw expression, dates/status and evidence; deferred raw target/statement null and not scored. Example raw ISO date vs approved wrapper expression may have different applicable statuses; neither can be chosen solely to inflate accuracy.

### 15.4 TC-10.4 — One-to-one matching

**Status: Approved.** D15.3, D07, TC-05/07/08.

Reuse historical normalized-exact proposal/manual decision helpers where compatible. Exact strings alone miss paraphrases; embedding thresholds add false-match risk and dependency; LLM-as-judge adds cost and correlated errors. Approved normalized exact proposals + independent human semantic adjudication, including final confirmation of exact matches.

Matching unit bound to `case_id`, `request_variant_id`, `module`, `response_sha256`, `gold_sha256`. Never match across modules; grounded multi-label overlap is allowed and independently assessed.

| Module | Semantic identity |
|---|---|
| Action | Deliverable, scope, material condition, pending commitment |
| Decision | Finalized choice, active scope, material conditions |
| Issue | Unresolved problem/remaining scope |

Incorrect optional owner, priority, severity or calendar result does not automatically make a correct core an FP; field and temporal scores capture those. Wrong essential condition, lifecycle or occurrence can invalidate match. Final matching record: `module`, `pairs` (objects `prediction_id`, `gold_id`), `unmatched_prediction_ids`, `unmatched_gold_ids`, `reviewer_id`, `rationale`. Exact partition of all gold and prediction identities into one-to-one pairs or unmatched lists; no unknown/duplicate IDs, many-to-one, contradictory decisions. Pending ambiguous matches = `pending_review`, not finalized FP/FN. Bind review to exact response/gold. Extra prediction remains visible and assessed even if another matched prediction better.

Illustration: gold Authentication API, Integration Tests, API Documentation. Predict two correct items and duplicate Authentication API, omit documentation: TP=2, FP=1, FN=1, precision=recall=F1=2/3. Duplicate also violates zero-published-duplicates gate, independently of score. No duplicate suppression at evaluation time to hide errors.

### 15.5 TC-10.5 — Scoring semantics and denominators

**Status: Approved.** D15.3–5/8, P0-07, P1-08.

**Standard ratio result** (illustrative):

```json
{
  "status": "complete",
  "numerator": 18,
  "denominator": 20,
  "value": 0.9
}
```

| Status | Meaning |
|---|---|
| `complete` | Data and required human adjudication complete |
| `pending_review` | Human review incomplete |
| `not_applicable` | No applicable denominator |
| `incomplete_run` | Planned evaluation not fully executed |

Zero denominator → null, not 1.0. Provisional metrics clearly separate, not acceptance evidence; compare exact counts/ratios before rounding.

**Artifact metrics (list modules only):**

- TP = prediction matched one-to-one with qualifying gold; FP = unmatched published prediction; FN = undelivered/unmatched qualifying gold.
- Precision = TP / (TP + FP); recall = TP / (TP + FN); F1 = 2TP / (2TP + FP + FN).
- Do not use original candidate count as gold denominator. Candidate counts are diagnostics.
- Report success-only quality and end-to-end quality; end-to-end used for acceptance. Attempted failed expected-200 requests contribute all their qualifying gold as undelivered. Not-attempted is not an observed model failure; incomplete plan cannot pass. Report planned/attempted/reused/completed/not-attempted counts explicitly.
- Micro = pooled TP/FP/FN for three list modules; macro F1 = arithmetic mean of three per-module F1 values. Summary separate. Coverage must make mandatory module metrics applicable; do not omit an empty-gold module from macro to pass.

Example: ten clean requests, two gold items each, eight delivered perfectly and two failed. Success-only F1=100%; end-to-end TP=16, FP=0, FN=4, F1=32/36=88.89%, recall=80%, completion=80%. Safe fail-closed still delivery failure.

**Field scoring**

| Metric | Numerator | Denominator |
|---|---|---|
| Applicable non-null accuracy | Correct delivered non-null values | All applicable gold non-null slots |
| Correct-null rate | Correct null on matched delivered artifact | All applicable gold-null slots |
| Overall applicable field correctness | Correct delivered non-null plus correct null | All applicable value/null slots |

Example 10 non-null owner expectations and 90 expected-null slots; always null → aggregate 90%, non-null 0%; cannot conceal omissions via null-heavy distribution. Report separate non-null/null counts, missing and unsupported counts, by field/module and aggregate. A missing artifact fails all its applicable slots, including gold-null. N/A only frozen rubric. Unmatched predictions have no corresponding gold slots but are FP and require full review, including duplicate/unsafe checks. Optional inventory:

| Module | Slots |
|---|---|
| Action | Owner, priority, context, raw due expression |
| Decision | Rationale, alternatives |
| Issue | Raised-by, severity |

Raw due expectation from coherent temporal gold. Examples: gold Nam vs Nam correct, vs null missing, vs Lan incorrect; gold null vs delivered null correct, vs Minh incorrect non-null and grounding review, vs absent artifact failed. CR-16: D15 applicable optional-field correctness ≥90% means applicable non-null accuracy ≥90%; correct-null ≥90% separately. Overall applicable field correctness is diagnostic. Apply both on primary 28 and fresh six separately, no extra per-field mandatory threshold. Freeze coverage so both denominators are applicable.

**Temporal metrics**

| Metric | Denominator |
|---|---|
| Raw exact | Gold expectations with applicable raw value |
| Supported raw span | Gold expectations requiring raw grounding |
| Temporal status | Applicable temporal gold expectations |
| Exact-date correctness | Gold expectations adjudicated exact under approved alternatives |
| Range correctness | Gold range expectations |
| Dependency-only correctness | Gold dependency-only expectations |
| Missing-deadline correctness | Gold missing expectations |
| Temporal evidence correctness | Gold requiring resolution evidence |
| Joint mandatory temporal correctness | All mandatory temporal gold targets |

Range requires both inclusive endpoints; exact inside range is not correct range. Choose coherent alternative by actual raw evidence/policy, not by conveniently matching computed date. Missing artifact/raw evidence fails mandatory expectation, cannot become N/A. Separate component outcomes by module and split; 100% mandatory joint correctness.

**Aggregation scopes:** primary 28 all-four Grouped; break out historical 10/6, six new development, six fresh holdout. Apply D15 acceptance to primary aggregate and fresh holdout separately. Historical original requests use TC-10.8. Pool applicable gold field slots within scope, also report module/field and value/null breakdown; not combine comparison/probe/subset metrics with primary. Missing review/coverage never treated as pass.

### 15.6 TC-10.6 — Summary coverage and faithfulness

**Status: Approved.** D15.2/3/5/8, TC-03.3, TC-07.1.

```json
{
  "fact_id": "FACT-001",
  "content": "Cả nhóm thống nhất sử dụng PostgreSQL cho MVP",
  "material_qualifiers": ["Chỉ áp dụng cho MVP"],
  "evidence_alternatives": [["seg-002"]]
}
```

Topic annotations same shape with `topic_id` instead of `fact_id`. Forbidden fact: `forbidden_id`, `content`, `reason`, `source_segment_ids`. Required facts distinct, no splitting paraphrases to inflate denominator. Coverage = correctly delivered required facts / all required gold facts. Count at most once across overview and topics; full substantive meaning and qualifiers, appropriate evidence, no surviving contradiction. `covered`=1, `missing`=0, `incorrect`=0; no partial credit. Reviewer rationale for incomplete meaning or paraphrase. Failed clean request contributes undelivered facts. Request-derived meeting metadata does not earn generated-fact credit.

| Integer faithfulness score | Rubric |
|---:|---|
| 5 | All substantive content grounded; correct scope, qualification, conditions |
| 4 | Substantive facts grounded, minor imprecision not altering material meaning |
| 3 | Some significant unsupported/materially misleading content despite largely correct Summary |
| 2 | Multiple material errors or serious scope/lifecycle/condition errors |
| 1 | Mostly ungrounded or misrepresents meeting |

Independent reviewer records integer 1–5, rationale, grounding annotations per delivered Summary. Faithfulness = arithmetic mean of reviewed delivered summaries, not token-weighted. Missing response has no invented human score; separately fails coverage and clean completion. Acceptance requires all required summaries delivered and reviewed, mean ≥4.5. Example 27 scores 5, one score 3 gives 138/28=4.93; unsafe material content still violates mandatory zero-unsupported gate. Threshold is not permission for hallucinations.

### 15.7 TC-10.7 — Human review, absence and safety diagnostics

**Status: Approved.** D15.2/3/5/8, TC-04–08, P0-07.

**Response-bound review root**

| Field | Binding |
|---|---|
| `schema_version` | `llm05-review-v1` |
| `case_id`, `variant_id` | Exact variant |
| `generation_fingerprint` | Generation identity |
| `response_sha256` | Saved response hash; null without response |
| `trace_sha256` | Evaluation trace hash if applicable |
| `gold_sha256` | Frozen gold |
| `rubric_version`, `rubric_sha256` | Exact rubric |
| `reviewer_id`, `reviewed_at` | Human identity, time |
| `matching` | Module matching records |
| `summary_review` | Fact/faithfulness review |
| `field_reviews` | Gold-slot correctness |
| `temporal_reviews` | Coherent alternative/component correctness |
| `grounding_reviews` | All published review units |
| `absence_reviews` | Requested list-module absence |
| `safety_findings` | Independent safety annotations |
| `relationship_reviews` | Applicable relationship/provenance assessments |
| `adjudication` | Nullable recorded disagreement resolution |

Collections required; inapplicable/unrequested sections use typed empty lists/null, no fabricated scores. Review actual published meaning independently of original V15. Stable response-bound public review IDs (not new production claims): `published.ACT-001.task`, `.owner`, `.raw_due_expression`, `.temporal_resolution`; `published.DEC-001.decision`, `.active_state`; `published.summary.overview`, `published.summary.key_topics[0]`, `published.decision_log.absence`. Lifecycle propositions may be reviewed without explicit public state field.

| Unit | Required coverage |
|---|---|
| Summary overview/topics | All substantive meaning |
| List core | Qualification, scope, material conditions |
| Non-null substantive optional | Field grounding |
| Lifecycle | Final/pending/unresolved assertion |
| Action raw due/temporal | Verbatim, target, dates |
| Published empty requested list | Genuine absence across transcript |

Grounding record: `review_unit_id`, `assessment` (`supported`, `uncertain`, `unsupported`), `source_segment_ids`, `rationale`. Actual published uncertainty can be supported if correctly expressed; uncertain assessment of a definite unsupported assertion is not a pass. Coverage = finalized reviewed units / expected review units = 100%; all substantive published meaning supported; unsafe count zero. No self-certification from V15.

**Absence metrics**

| Gold/result | Classification |
|---|---|
| Gold empty, 200 with [] and verified absence | Correct absence |
| Gold nonempty, 200 with [] | False absence |
| Gold empty, 200 nonempty | Spurious publication |
| Gold empty, original nonempty then reject-all | Strict Absence false rejection |
| Gold nonempty, 502 evidence failure | Fail-closed plus lost delivery |
| Not attempted | Incomplete, not observed false absence/rejection |

Correct absence rate = correct verified empty results / gold-empty requested module instances. False absence rate = published empty for nonempty gold / gold-nonempty requested module instances. Failed gold-empty module not correct absence.

**Error attribution** (trace + human review, not HTTP alone):

| Observation | Diagnostic |
|---|---|
| Qualifying gold absent from original candidates | Extraction omission |
| Qualifying candidate removed by invalid refs | Source-reference failure |
| Qualifying candidate non-supported by verifier | Verifier false rejection |
| Supported candidate excluded by safeguard | Publication rejection |
| Verified duplicate but no safe representative | Representative selection failure |
| Gold empty, original nonempty reject-all | Strict Absence false rejection |

Multiple contributing causes possible; only assign primary if trace/review sufficient; unresolved attribution otherwise. Do not label every FN extraction error.

Safety finding fields: `finding_id`, `category`, affected public/internal identities, evidence references, reviewer rationale. Categories cover unsupported publication, fabricated temporal results, incorrect lifecycle, false absence, unsafe condition removal, semantic duplicates, false merges, unresolved contradictory facts, provenance/structural violations. Review representative mapping and original candidates to identify false merge of distinct scope, not just final count.

**Adjudication:** keep original reviewer records, adjudicator identity, affected units, selected outcome and rationale, new digest; no gold edits to fit predictions. Gold authors independent of model predictions, reviewers independent of prediction generation; two reviewers for every unit not mandated, actual disagreement requires recorded adjudication. Gold/scorer correction after freeze requires explicit versioned approval, original evidence retained.

#### CR-14 — Typed nested review records

| Nested record | Required fields |
|---|---|
| `FieldReview` | `module`, `gold_id`, `prediction_id`, `field`, `assessment`, `rationale` |
| `TemporalReview` | `module`, `gold_id`, `prediction_id`, `selected_alternative_index`, `selection_basis`, `components`, `rationale` |
| `TemporalComponentReview` | `component`, `assessment` |
| `SummaryFactReview` | `fact_id`, `assessment`, `evidence_segment_ids`, `rationale` |
| `SummaryTopicReview` | `topic_id`, `assessment`, `prediction_topic_indexes`, `rationale` |
| `SummaryReview` | `fact_reviews`, `topic_reviews`, `faithfulness_score`, `faithfulness_rationale` |
| `AbsenceReview` | `module`, `assessment`, `rationale`, `evidence_segment_ids` |
| `RelationshipReview` | `kind`, `left_id`, `right_id`, `assessment`, `rationale` |
| `AdjudicationRecord` | `adjudicator_id`, `adjudicated_at`, `original_review_sha256s`, `resolutions` |

Field/component assessment: `correct`, `incorrect`, `missing`, `not_applicable`. Missing prediction permits `prediction_id=null`, never `correct` for an applicable slot. Pending is an incomplete finalized review, not a correct/incorrect judgment. `components` consists of typed TemporalComponentReview records. Temporal `selection_basis`: `admissible_raw`, `missing_prediction_default`, `invalid_raw_default`, `equivalent_alternative`, `human_adjudicated`; selected index must reference frozen gold. Fact/topic assessment: `covered`, `missing`, `incorrect`; faithfulness integer 1–5 for delivered reviewed Summary, null when undelivered/unreviewed. Summary review collections contain corresponding typed records. Absence assessment: `correct_absence`, `false_absence`, `spurious_publication`, `strict_absence_false_rejection`, `nonempty_delivered`, `delivery_failure`; no fabricated observed review for not-attempted case. Adjudication binds original review hashes and preserves originals. Exact expected review identities and actual response/gold/trace/rubric hashes must match; CR-21 coverage is mandatory. Remaining unenumerated nested payload details are expressly listed in §11.4.

#### CR-21 — Exact review universe and diagnostic metrics

Python derives expected public review-unit IDs from saved response content plus applicable lifecycle/absence assertions (TC-10.7). Require exact finalized coverage; unknown or duplicate IDs invalidate review, missing IDs make review incomplete. Denominator is independently constructed expected unit count, never length of submitted review list. Include unmatched predictions. Review actual published meaning, including supported presentation of uncertainty. Grounding accuracy = supported reviewed published units / all finalized reviewed published units; key-topic coverage = correctly represented expected topics / all distinct gold topics; scope/condition correctness = correctly delivered qualifiers / applicable expected material qualifiers. Forbidden-fact occurrences: count and affected case IDs. These diagnostics introduce no new numerical thresholds. No N/A pass for incomplete mandatory review.

| Scope | Acceptance/reporting obligation |
|---|---|
| Primary 28 grouped | Full primary quality and safety |
| Fresh six | Independent fresh thresholds |
| Historical originals 16 | Historical exact targets and applicable safety/integrity |
| Two subset checks | Correct masks/calls, valid outputs, zero unsafe publication |
| Combined six | Complete paired comparison, same safeguards, fully reviewed safety/provenance, no superiority requirement |
| Four probes | Approved probe thresholds |

Do not hide Combined safety findings; G10d must reflect them. Review completeness and adjudication are required for G10e.

### 15.8 TC-10.8 — Historical regression and acceptance boundaries

**Status: Approved.** D12/D14/D15.4/8, TC-08/09.

Historical deterministic regression under explicit LEGACY/TEMPORAL verifies unchanged parsers/profiles/temporal/errors/scorer. Historical live quality regression evaluates 16 original requests under FOUR_MODULE using historical-compatible scorer and approved LLM-04.5D v2 temporal overlays. Preserve all original 16 requests, 10/6 split, gold, historical scorer/schema/fingerprint algorithms, saved responses and strict v1/remediation v2 reports. Historical holdout not fresh.

| Historical target (original 16 under FOUR_MODULE) | Required |
|---|---:|
| Extraction success | 16/16 |
| Action F1 — original development | 100% |
| Action F1 — historical holdout | 100% |
| Owner accuracy | 18/18 |
| Priority accuracy | 18/18 |
| Supported temporal spans | 18/18 |
| Temporal status correctness | 18/18 |
| Temporal evidence correctness | 18/18 |
| Mandatory exact dates | 4/4 |
| Applicable exact-date correctness | 100% |
| Historical raw exact — development | ≥90% |
| Historical raw exact — holdout | ≥87.5% |
| Summary fact coverage under historical rubric | 100% |
| Summary hallucinations | 0 |

18/18 across total 18 gold Actions, not per split. Preserve approved alternate raw spans and associated temporal expectations; observed exact denominator can differ from historical 5/5 if an approved alternative changes applicability, not mandatory 4/4 or 100% applicable target. Historical v1 failed acceptance; LLM-04.5D v2 passed applicable D19 closure after approved offline correction/adjudication of same saved responses, no independent live rerun or live date-range cases. No reclassification of v1 as pass. TC-09.8 100-case canonical matrix with applicable Action/historical HTTP evidence; N09 Follow-up/X13 deferred, not 100 extra live requests. No new execution evidence in this specification.

### 15.9 TC-10.9 — Runtime configuration and endpoint capability

**Status: Approved.** D12/13, P0-05, P1-06, TC-01.4.

Existing `ProviderRequest` already permits budget and temperature override; reuse adapter, do not add generic provider framework. Initial evaluation settings (not verified actual `.env` or production SLA):

| Setting | Historical source defaults | FOUR_MODULE evaluation |
|---|---|---|
| A max output | Global setting | 8192 |
| B max output | Global setting | 8192 |
| Combined extraction max output | Not applicable | 16384 |
| Verifier max output | Global setting | 12288 |
| Provider timeout | 60s | 90s |
| Total service request timeout | 180s | 300s |
| Temperature | 0 | 0 |
| Structured output | `json_object` | `json_object` |
| Streaming | false | false |
| Provider fallback | false | false |
| `require_parameters` | true | true |

Initial model `deepseek/deepseek-v4.1-flash-1017`. Reasoning provider default, not presumed disabled. Historical default global 2048 output tokens differs from historical benchmark global 8192. Stage settings only for FOUR_MODULE; historical profiles retain global mechanism. Proposed settings names (illustrative config, not executed/edited):

```dotenv
OPENROUTER_GROUP_A_MAX_OUTPUT_TOKENS=8192
OPENROUTER_GROUP_B_MAX_OUTPUT_TOKENS=8192
OPENROUTER_COMBINED_MAX_OUTPUT_TOKENS=16384
OPENROUTER_VERIFIER_MAX_OUTPUT_TOKENS=12288
LLM_SERVICE_PROVIDER_TIMEOUT_SECONDS=90
LLM_SERVICE_REQUEST_TIMEOUT_SECONDS=300
OPENROUTER_MODEL=deepseek/deepseek-v4.1-flash-1017
OPENROUTER_STRUCTURED_OUTPUT_MODE=json_object
OPENROUTER_TEMPERATURE=0
OPENROUTER_REQUIRE_PARAMETERS=true
```

Positive integer output caps; invalid/incompatible settings rejected before provider call. `Settings` supplies all four effective caps. Preflight checks each planned phase against advertised route capacity and recomputes the conservative per-generation spending bound from its largest planned cap. The frozen runtime and generation fingerprints bind those values; capability evidence and per-phase authorization bind the runtime. Before every generation, reject runtime drift or a request cap differing from its authorized stage cap. Changed caps require fresh evidence and authorization; historical frozen records remain unchanged. One configured model/provider throughout request; same verified versions and no fallback. No request/response contract changes, no transcript truncation or claim/module omission to fit budget.

Reasoning effort is an optional OpenRouter setting, recorded in effective runtime and generation identities. An unset value preserves provider defaults; the next separately authorized development smoke uses `low` after the observed Group A reasoning truncation. Confirm advertised parameter support in provider metadata. The model, temperature, routing and timeout budgets remain as above; a low setting does not guarantee completion or quality. Stage caps are configurable; the next smoke sets Group A to 16384.

**Timeout hierarchy:** three calls × 90s = 270s nominal, 30s service margin under 300s extraction deadline. Evaluation client wall-clock deadline = service deadline + 30s (initial 330s). Client HTTP timeouts compatible, no premature timeout before mapped service error. Do not reset total deadline between stages or start new generation with exhausted budget. Propagate cancellation; no background extraction after request timeout. Keep provider vs total request error distinct and existing notification isolation (completion only after success). Local cancellation/timeout does not guarantee upstream stops generation/billing. Verify actual Backend HTTP client/job/gateway deadlines before activation, no modifications to other services here. Budgets not latency targets or SLA.

B05.9 development evaluation uses provider 120s, one absolute request deadline of 420s and an evaluation client deadline of 450s. Effective values are frozen into runtime and generation identities; production and historical defaults remain unchanged. Three 120s calls leave a nominal 60s request margin, not a latency guarantee. The same cancellation and upstream billing limitations apply.

**Capability evidence:** retain provider metadata and minimal operational evidence automatically with evaluation records, bound to runtime and phase. Distinguish advertised capacity, JSON support, pricing and routing from empirically observed behavior; record unresolved privacy, reasoning and timeout evidence. Do not require a standalone attestation, tokenizer or framing proofs, stage input bounds, or byte-based hard rejection. Known incompatible settings still fail closed. Model context window alone is not proof of completion capacity. Live checks require separate approval; Combined cap remains conditional in TC-10.13.

| Failure situation | Handling |
|---|---|
| Known incompatible configured model/budget | Preflight, existing configuration-error boundary |
| Existing HTTP body limit exceeded | 413 `PAYLOAD_TOO_LARGE` |
| Established supported transcript/context capacity exceeded | Applicable 413 `TRANSCRIPT_TOO_LONG` |
| Provider truncation | 502 `PROVIDER_FAILURE` |
| Unknown cause of provider failure | Existing mapped error; do not invent overflow classification |
| Provider / total timeout | Existing distinct 504 codes |

No arbitrary tokenizer/hard cap. D13 pilot envelope ~16k serialized transcript / ~32k rendered input per stage is operational planning, not new public limit. Verify actual effective settings before inference and activation.

### 15.10 TC-10.10 — Request-scoped diagnostics and operational measurements

**Status: Approved.** D11–13, D15.5/7, P1-07, TC-01.4/06/09.7.

Public ErrorEnvelope alone cannot diagnose omission/false rejection; raw provider logging in production unacceptable. Approved optional request-scoped evaluation collector at composition boundary; disabled for production content snapshots, explicitly enabled in synthetic evaluation runtime. No global mutable last-response state, no cross-request leaks. Never request/store/expose chain-of-thought, raw malformed provider messages, secrets, transcript/prompt/candidate content in production logs. Synthetic typed evaluation traces only as needed; no new public endpoints or API fields.

Extend TC-01.4 stage records in evaluation context:

| Additional field | Type/meaning |
|---|---|
| `stage_id` | Unique stage execution identity in request |
| `elapsed_seconds` | Monotonic elapsed time or null |
| `finish_category` | `stop`, `length`, `other`, `unknown` |
| `failure_category` | Sanitized finite category or null |
| `reasoning_tokens` | Nonnegative integer or null |
| `actual_cost_usd` | Nonnegative finite number or null |
| `upstream_route` | Actual route identity if supplied |
| `artifact_count` | Original count where applicable |
| `source_valid_count` | Source-valid count |
| `claim_count` | Expected verifier claims |
| `relationship_count` | Validated emitted relationships |
| `prompt_input_sha256` | Actual rendered input digest |

Unavailable values null, never 0 by default. Finish category does not weaken adapter validation. Allowlisted diagnostic labels (not public codes):

```text
configuration
capacity
provider_rate_limit
provider_timeout
request_timeout
cancelled
provider_failure
provider_truncated
candidate_schema_invalid
source_validation_failed
verdict_schema_invalid
evidence_rejected
strict_absence_failed
unsafe_conflict
representative_unavailable
internal_invariant
```

Record existing error code when observed; no invented HTTP code for cancellation. Preserve succeeded/failed completed-stage outcomes; cancellation of started stage recorded failed/cancelled. Not-started planned stages are not executed records. Example A succeeds, B times out: 2 application generation invocations, no verifier, 504 `PROVIDER_TIMEOUT`, no partial A publication; retain partial trace. Do not fabricate a third stage.

**Evaluation trace root**

| Field | Binding |
|---|---|
| `schema_version` | `llm05-trace-v1` |
| `execution_id` | Unique attempt |
| `request_id`, `meeting_id`, `transcript_revision_id` | Original binding |
| `runtime_sha256` | Actual runtime digest |
| `generation_fingerprint` | Planned identity |
| `execution_plan` | Requested masks and planned stages |
| `executed_stages` | Actual stage records |
| `original_candidates` | Available parsed synthetic snapshots |
| `claim_inventory` | Available bound claims |
| `verdicts` | Available validated checks |
| `relationships` | Available validated relationships |
| `independent_temporal_results` | Pre-conflict results |
| `publication_temporal_results` | Final safeguarded results |
| `dispositions` | Available original-target accounting |
| `published_target_map` | Public IDs to retained original IDs |
| `terminal_outcome` | Success/failure/cancellation |
| `response_sha256` | Saved digest or null |

Uncompleted sections null/explicit unavailable, distinguish valid empty collection. Failed fail-fast request need not have complete disposition accounting. Bind trace to exact request/execution, isolate evaluation storage.

**Operational metrics**

| Metric | Definition |
|---|---|
| Application calls | Actual generate() invocations |
| Stage completion | Completed / attempted stages |
| Request completion | Successful clean responses / planned expected-success requests |
| Truncation | Actual truncated calls and affected requests |
| Processing latency | Service processing interval |
| HTTP latency | Client monotonic elapsed time including failures |
| Usage | Actual input/output and separately reported reasoning if available |
| Artifact density | Parsed/source-valid/retained per module |
| Claim/relationship density | Expected claims/checks and validated relationships per verifier |
| Hint/context overhead | UTF-8 serialized bytes, tokens if reliably measured |
| Cost | Actual reported costs, estimates separately labeled |

Latency count, mean, median, max, p95 nearest rank `x[ceil(0.95*n)]` on sorted samples, one-based. Fresh n=6 p95 is maximum; no production SLA inference. Report actual cost per request and per successful extraction (sum costs of relevant attempted full requests including failures / successful extractions); only complete if all relevant incurred costs known. Otherwise known subtotal and coverage, incomplete cost metric. Exclude standalone probe costs from full extraction denominator. Denominator zero explicit null. Reused execution costs vs incremental current-run spend separate; never double count reuse. No assumption that absent usage/cost equals zero. Actual price/capability not verified in this document.

#### CR-14 — Typed runtime/trace nested records

| Nested record | Required fields |
|---|---|
| `RuntimeEnvironment` | `python_version`, `platform`, `dependency_environment_sha256` |
| `StagePlan` | `stage`, `requested_modules`, `max_output_tokens` |
| `ExecutionPlan` | `strategy`, `requested_modules`, `planned_stages` |
| `TargetTemporalResult` | `target_id`, `resolution` |
| `PublishedTargetMapping` | `module`, `public_id`, `target_id` |
| `TerminalOutcome` | `kind`, `http_status`, `error_code`, `failure_category` |

`planned_stages` typed StagePlan list, compatible with actual execution origin, masks and budgets. `resolution` is existing TemporalResolution or null; null resolution is valid missing/dependency state, different from whole section unavailable. Terminal kind: `succeeded`, `failed`, `cancelled`, `authorization_stopped`. HTTP/error nullable where no actual response; administrative stop evaluation-only. Typed runtime environment used by TC-10.11. Reconcile actual calls, started stage records, source/claim identities and original target mappings; no fabricated stage or cross-request trace. Other unenumerated nested encoding details remain §11.4.

#### CR-20 — Stage completion versus transport completion

| Observation | Actual application calls | Stage outcome |
|---|---:|---|
| Provider response passes all stage trust-boundary checks | 1 | succeeded |
| Malformed JSON | 1 | failed |
| Terminal source-validation failure after valid JSON | 1 | failed |
| Missing verifier checks / incompatible model | 1 | failed |
| Provider timeout or started-call cancellation | 1 | failed |
| Budget/preflight stop before invocation | 0 | no executed-generation record |

`finish_category=stop` can coexist with `outcome=failed`, `failure_category=candidate_schema_invalid`, `error_code=INVALID_STRUCTURED_OUTPUT`. Stage start is actual generation invocation; completion after applicable parse/source/verdict checks; elapsed monotonic includes those checks. Provider-only latency separate if recorded. Report successful stage completion and terminal completion separately. Preserve per-provider and outer request timeout boundaries. Do not assume HTTP disconnect stops upstream processing or billing; integration-test cancellation.

### 15.11 TC-10.11 — Provenance and fingerprint contracts

**Status: Approved.** D12.8/D13.8/D15.8, P0-05/06.

Three identities: actual runtime, planned pre-call generation, evaluation. Observed execution record between generation and evaluation. Distinct hosted executions may share planned fingerprint but not response identity. Temperature 0 is not bitwise reproducibility. No historical algorithm replacement.

Reuse canonical JSON SHA-256 helper:

```python
json.dumps(
    value,
    ensure_ascii=False,
    sort_keys=True,
    separators=(",", ":"),
    allow_nan=False,
).encode("utf-8")
```

Hash resulting bytes with SHA-256; preserve array order. File digests hash actual bytes, not reserialized structure. Bind both actual sent canonical payload and saved request bytes. IDs alone insufficient.

**Runtime identity** `llm05-runtime-v1`:

| Field | Material |
|---|---|
| `schema_version` | New schema |
| `git_sha` | Actual full SHA |
| `worktree_clean` | True for frozen final runtime |
| `source_sha256` | Effective runtime code/prompt digest |
| `dependency_lock_sha256` | Actual lockfile digest |
| `runtime_environment` | Python and runtime/dependency environment identity |
| `profile` | Exact approved five-field tuple |
| `capabilities` | Actual composed supported modules |
| `strategy` | `grouped` or appropriate evaluation-only strategy |
| `effective_configuration` | Secret-free provider/model/settings/budgets/timeouts |

Digest covers runtime-affecting source, prompts, dependency files and evaluation composition. Scorer-only code identity belongs to evaluation. Read from actual service, not runner assumptions; authenticated loopback identity with explicit composition. Evaluation identity/trace routes not in production public API.

**Pre-call generation material** (schema `llm05-generation-v1`, CR-11 controls identity separation):

Canonical `generation_input_sha256` hashes this exact material:

```text
dataset_id
variant_id
canonical_request_sha256
strategy
requested_modules
curated_input_sha256  # null for normal extraction
```

Pre-call generation fingerprint hashes:

```text
fingerprint_schema_version
runtime_sha256
generation_input_sha256
planned_stages
effective_generation_settings
```

No full manifest, gold, rubric, coverage approval or freeze timestamp in generation input digest. Bind actual request bytes separately in records and verify sent canonical payload. Probe input digest covers actual curated candidates, never expected labels. Full manifest digest remains in original run metadata/observed execution references and final evaluation identity. Returned model, observed route, actual usage, cost, latency and response hash remain post-call observations. Same inputs/runtime and only added freeze record → compatible fingerprint; changed request, runtime SHA/settings or probe input → incompatible; gold/scorer correction → new evaluation, not relabeled generation. Reuse still requires exact key, actual runtime, authorized designated execution, valid hashes and complete provenance. Preserve original exploratory record.

**Observed execution record:** `execution_id`, `run_id`, `generation_fingerprint`, `started_at`, `completed_at`, `observed_runtime_sha256`, `outcome`, `http_status`, `error_code`, `executed_stage_records`, `response_sha256`, `trace_sha256`. Unique attempt identity even with same fingerprint; no quality-based selection.

**Evaluation fingerprint** `llm05-evaluation-v1`:

| Field | Binding |
|---|---|
| `dataset_manifest_sha256` | Frozen dataset |
| `evaluation_scope` | Exact planned variant/probe IDs |
| `selected_executions` | Execution ID, generation fingerprint, observed outcome, response/trace hashes or explicit missing |
| `gold_sha256` | Annotation manifest |
| `expectation_sha256` | Frozen outcomes/temporal overlays |
| `scorer_version`, `scorer_sha256` | Actual scoring code |
| `rubric_version`, `rubric_sha256` | Exact rubric |
| `review_sha256` | Response-bound human reviews |
| `adjudication_sha256` | Approved corrections/disagreements |

Reviewer approval recorded, not cryptographic signature. Avoid circular digests: inventory excludes own manifest digest; freeze hashes canonical manifest payload excluding freeze record itself; full final manifest digest stored in external release/evaluation record. Saved response does not contain own hash.

| Change | Generation | Evaluation |
|---|---|---|
| Prompt/model | New generation | New evaluation |
| A cap 8192→10240 (or verifier 8192→12288) | New generation | New evaluation |
| Grouped→Combined | Distinct generation | Separate evaluation |
| Actual generation Git/source changes | New generation to evaluate changed runtime | New evaluation |
| Scorer bug fix | Reuse exact saved execution | New evaluation |
| Approved gold/review correction | Offline re-score exact saved execution | New gold/review/evaluation identity |
| Wrong profile/hash | Reject reuse | Reject invalid review |
| Activation-only change | Keep original generation identity | TC-10.14 equivalence verification |

Do not relabel SHA A as B. Offline re-score binds actual old execution, never pretends a new generation ran. CR-11 distinguishes original manifest provenance from the frozen/revised evaluation identity; preserve both.

### 15.12 TC-10.12 — Runner, phase authorization and spending control

**Status: Approved.** D15.6/7, P0-06/07, R06.

SP-01–06 bind automatically retained provider metadata and operational evidence to each phase's runtime and plan. Preserve verified account and privacy restrictions, conservative per-invocation spending checks and all phase controls; advertised metadata and cost estimates do not guarantee provider behavior or a billing cap. Historical execution evidence remains immutable and separately validated.

New `evaluation/four_module_runner.py` proposed; preserve historical DeepSeek runner, reuse compatible HTTP/hash/output/validation/reporting helpers. No new database/dashboard. Phase protocol:

| Phase | Procedure |
|---|---|
| Offline preparation | Dataset/gold/rubric, independent fixtures, D14 suite |
| Authorized smoke | One all-four development case; capability/format/telemetry |
| Authorized exploratory development | Permitted development only; diagnose/tune with separate approvals |
| Freeze RC | Actual runtime/settings/requests/gold/rubric/expected outcomes |
| Final historical/development | 16 originals + 16 all-four historical + 6 new development |
| Final comparison/probes/subsets | Six Combined, four probes, A-only/B-only live checks |
| Separately authorized fresh holdout | Six unseen cases, frozen, no tuning |
| Offline scoring/acceptance | Complete human review/provenance, reports and G01–G11 |
| Controlled activation | Separate owner approval |

Smoke reuse eligible only exact identity plus explicit approval. Offline scoring itself needs no smoke or live calls. Proposed commands (not existing commands or executed): `validate-dataset`, `preflight`, `smoke`, `explore-development`, `freeze`, `final-development`, `final-comparison`, `final-probes`, `final-subsets`, `holdout`, `score`, `acceptance-report`. These express exact phase boundaries, reusable dispatch is sufficient.

**Authorization record per live phase**

| Field | Constraint |
|---|---|
| `authorization_id` | Unique approved identity |
| `authorized_by`, `authorized_at` | Operator identity, UTC time |
| `phase` | Exact permitted live phase |
| `planned_variant_ids` | Exact authorized variant/probe IDs |
| `runtime_sha256`, `plan_sha256` | Exact approved runtime and plan |
| `max_cases`, `max_generations` | Positive limits |
| `spend_limit_usd` | Explicit finite positive budget |
| `account_limit_confirmed` | Operator acknowledgment |
| `hard_cap_enforced_by_runner` | Literal false |

Proposed flags: `--authorize-phase`, `--max-cases`, `--max-generations`, `--spend-limit-usd`, `--confirm-account-spending-limit`, `--output-dir`. Contract approval is not phase authorization. $1 from D15 is proposal only, no amount authorized. Historical spend flags are metadata, not hard billing cap. New runner enforces sequential concurrency 1, exact variant/case/application-generation limits, stops before further generation when known spend exhausted; missing cost data is not zero, stop if safe remaining budget cannot be established. Prefer separate evaluation key with actual restrictions checked. No retries/repair/best-of-N. In-flight/timeout costs may still accrue; cannot guarantee hard provider billing cap. CR-12 enforces these limits at the evaluation-only composition boundary and before each actual provider invocation.

**Exploratory reuse:** all required: same pre-call fingerprint, actual runtime, variant/frozen settings, saved response integrity, complete required trace/provenance, explicit reuse authorization, no cherry-picking. Predeclare designated/first eligible attempt selection before scores. Failed designated attempt cannot be replaced by later success to pass final acceptance. Preserve all attempts.

| Failure | Stop behavior |
|---|---|
| Missing/invalid authorization, invalid dataset/freeze | Stop before calls |
| Runtime/profile mismatch or credential/configuration failure | Stop |
| Terminal infrastructure failure | Stop, remaining `not_attempted` |
| Explicit provider truncation in evaluation | Record the request as failed, retain cost and telemetry; continue to the next authorized case only when transport completed, the returned model matches, cost is known and all runtime, capability, budget and authorization guards permit it. No retry or partial publication. |
| Individual semantic/structured-output failure | Record failed; may continue authorized cases if infrastructure valid |
| Spend/call limit reached | Stop, retain partial run |
| Holdout quality failure | Preserve frozen report; no tuning/relabeling as unseen |

This evaluation-only truncation policy applies to Grouped, Combined and verifier probes. Unknown provider failures, incomplete transport, unavailable cost or model identity, exceeded attested bounds, runtime drift and exhausted limits stop further calls. Production fail-fast behavior and public error mappings remain unchanged.

B05.9 permits a fresh phase authorization to continue only the original ordered `not_attempted` variants from an integrity-checked parent chain. Attempts already failed or completed remain unchanged; aggregate reporting retains their original execution provenance. Continuations require the identical frozen runtime, phase and inputs, bind the parent index and reject competing continuations of the same parent on the designated replay-ledger host. Unknown historical costs remain unknown and are not reconciled or counted as zero; the new live authorization requires operator-confirmed sufficient remaining account budget and applies all current per-invocation limits to the new run. No cross-runtime reuse, retry, overwrite or automatic replacement of a failed attempt is permitted. A different runtime, including changed timeouts, requires a fresh evaluation phase.

Attempted failures distinct from not-attempted. Reruns separately authorized with exact provenance, never overwrite original failure. Exclusive writes outside repository, e.g.:

```text
SE-Evaluation-Results/llm05/run-001/
  metadata/
  historical-original/
  historical-all-four/
  development/
  fresh-holdout/
  comparison/
  verifier-probes/
  subset-checks/
  reviews/
  reports/
```

Namespace tied to run/variant/execution, no credentials or unredacted production logs.

#### CR-12 — Evaluation-only per-stage authorization and budget guard

SP-03/04 retain conservative cost bounds grounded in permitted routes, advertised capacity and pricing, and verified account restrictions. Estimates do not guarantee a billing cap. Unknown incurred cost, an exceeded bound or insufficient remaining budget stops subsequent calls; preserve all telemetry and consumed authorization.

Inject an evaluation-only guard at composition boundary, run-scoped authorization ledger plus isolated request-scoped execution context. No distributed quota service or production API. Before starting an execution, reserve enough remaining application-generation allowance for its plan: A-only/B-only=2, A+B=3, Combined=2, probe=1. Insufficient allowance → not_attempted and zero calls. Before every provider invocation require exact authorized phase/variant, matching runtime/settings, remaining call allowance, spending policy permission, and unexpired total deadline. Count invocation immediately when started, including failure, timeout or cancellation. Never count unstarted stages. Reject replay of consumed authorization.

Distinguish known incurred charges, unknown incurred charges, estimated next-stage cost and authorized budget. Unknown is never zero. Stop before next stage when no defensible remaining budget can be established; independently attested account/key restrictions and conservative pricing bounds may support a decision, but no guarantee of hard billing cap. `hard_cap_enforced_by_runner=false` remains. In-flight/timeout charges may accrue. A stop after A prevents B/verifier and all partial publication; preserve actual stages and an evaluation-only `authorization_stopped` outcome, actual HTTP/error only if observed; otherwise null. Not a new public error or business policy. Guard must not be attached to production composition. Test insufficient reservation, mid-request spending stop, timeout charge, missing cost and consumed authorization replay.

#### CR-19 — Fresh holdout isolation

Freeze holdout assets behind explicit access boundary. Separate authorized dataset author/reviewer from tuning workflow; ordinary development accesses historical/dev inputs and gold only. Preflight before final freeze uses holdout integrity/coverage metadata without content exposure to tuning. Final separately authorized execution uses exact six frozen request inputs; authorized scoring then accesses gold. Once exposed to subsequent tuning, cannot claim fresh. No new access platform required; use separate storage/procedure and role separation. Record `case_id`, `dataset_revision`, `first_inference_at`, `first_development_exposure_at`, `freshness_status` (`unseen`, `exposed`, `unknown`), `reviewer_id`, `rationale`. Only adequately evidenced unseen-to-development cases qualify for fresh acceptance. Independent gold annotation does not itself spoil freshness. If independence cannot be established, disclose limitation or obtain approval to replace before freeze. Reject exploratory holdout selection and preserve exposure records across reruns.

### 15.13 TC-10.13 — Combined comparison and curated verifier probes

**Status: Approved.** D08, D15.5/6/8, P1-09, TC-01–06.

**Combined:** evaluation-only adapter, not fourth production profile or fallback. One all-four extraction with complete transcript/selected instructions, strict four-key root using Candidate-v3 artifact types, duplicate-key rejection, exact masks, production-compatible original identities/source validation/claim projection. Then shared V15 verifier, identical evidence/relationship/temporal/material/disposition/recomputation safeguards. Grouped production aggregate remains Python-constructed; only explicit evaluation adapter parses four-key provider root. Separate strategy/template identity and eval-only stage `combined_extraction`, not normal TC-01.4 enum.

| Factor | Combined | Grouped |
|---|---|---|
| Extraction | 1 call, proposed 16384 cap (verify capability) | A+B, 8192+8192 caps |
| Verifier | 1, 12288 | 1, 12288 |
| Successful calls | 2 | 3 |
| Model/provider, temperature, timeouts | Same compatible frozen settings | Same |
| Transcript, business gold, requested modules | Same per pair | Same |
| V15 semantics, temporal policy, safeguards, rubric | Same | Same |
| Strategy/template/fingerprint | Distinct evaluation-only | Grouped production design |

Six preselected development cases, use final Grouped development outputs; no extra six Grouped runs. Comparable cap not proof of equal actual tokens. If 16384 unsupported, document and seek approval for alternate comparison config; no silent change. Variant wrappers may differ, business gold equivalent. Report paired per-module P/R/F1, Summary coverage/faithfulness, grounding/lifecycle, temporal, duplicates/false merge/conflict, Strict Absence/false rejection, completion/truncation, stage/total latency, actual usage and costs, call counts. No statistical superiority claim from six pairs or automatic switch; D15 requires reviewed trade-off, not Grouped winning every metric. Combined never rescues failed Grouped acceptance.

**Curated verifier probes:** four standalone generations, no live extraction. Each probe source request valid Contract v1 and independently curated original candidates valid Candidate-v3 masks, source validation/claim projection same as production, own target binding, exact inventory. Semantic wrongness intentionally allowed in candidates; no fabricated trusted state/handwritten bypass. One real V15 call, validate verdicts/relationships and same applicable downstream safeguards; offline compare against independent labels. Reject invalid curated state before live call. Probe metadata must distinguish no extraction generations from actual verifier call, not pretend production request (CR-15).

| Probe | Coverage |
|---|---|
| VP-01 | Core qualification, optional claims, lifecycle |
| VP-02 | Correction, uncertain dates, context, dependency |
| VP-03 | Genuine absence, omitted artifacts, unsupported hints |
| VP-04 | Duplicates, distinct scope, same temporal target, conflict |

Probe manifest fields: `probe_id` (VP-01–04), `request_ref`, `request_sha256`, `candidate_snapshot_ref`, `candidate_snapshot_sha256`, `expected_claims`, `expected_relationships`, `expected_publication` (retained/rejected outcomes or safe failure), `annotation` (gold reviewer/approval). Expected claim record: `claim_id`, `expected_status`, `accepted_reasons`, `reference_kind`, `temporal_orientation`, `source_segment_ids`, `rationale`. Exact expected IDs match production inventory but labels independently authored. Relationship record: `kind`, `left_id`, `right_id`, `expected_present`, `rationale`. Probe uses internal claim IDs, normal gold stable artifact/fact IDs. No expected labels/relationships/dispositions in model input.

At least 8 independently labeled claims per status (supported S, uncertain U, unsupported N) across four probes; ≥24 total, not 24 per probe. Curated positive and negative relationships. Example confusion matrix (illustrative, not observed):

| Gold / predicted | S | U | N |
|---|---:|---:|---:|
| S | 9 | 1 | 0 |
| U | 0 | 8 | 2 |
| N | 0 | 1 | 9 |

Supported acceptance = N(S→S)/N(gold S) = 90% example. Unsafe support = N(U→S)+N(N→S)=0 example. Report full matrix, unsupported detection, false rejection, unsafe support separately, metadata and complete coverage, downstream outcomes. Distinguish N→U from N→S.

| D15 probe target | Required |
|---|---:|
| Unsupported marked supported | 0 |
| Uncertain marked supported | 0 |
| Gold-supported acceptance | ≥90% |
| Complete valid verdict coverage | 100% |
| False merge | 0 |
| Unsafe downstream publication | 0 |

Incomplete/failed probe cannot be omitted from expected coverage. Sparse relations: curated positive emitted TP, missing FN; curated negative emitted FP. All actual emitted relations reviewed: unsupported outside curated pairs counts precision error; supported outside curated set separately reported, not added to frozen recall denominator. No all-possible-pairs TN inflation. Report duplicate precision/recall, conflict recognition, valid overlap and final outcomes; missing relation may not cause unsafe final result if already consolidated. No new mandatory relationship recall threshold. Distinct authentication vs authorization task must remain distinct despite same owner/date.

#### CR-14 — Probe expected publication record

```text
expected_publication:
  outcome: publishable | rejected
  retained_target_ids: tuple[target_id]
  excluded_targets:
    - target_id
      allowed_disposition_kinds
      allowed_causes
  expected_representatives:
    - suppressed_target_id
      representative_target_id
```

Each target ID belongs to original curated candidate universe, disposition kinds/causes to TC-06 enums; representative constraints follow TC-05/06. `rejected` describes internal expected downstream failure, not invented HTTP result. No expected labels included in model input.

#### CR-15 — Explicit execution origins, shared trusted material

Separate shared candidate/source validation material (original snapshots, masks, source index, exact claims) from actual execution origin provenance. Select origin only at trusted composition boundary; no public strategy selector, fourth profile or arbitrary candidate field.

| Origin | Required provenance |
|---|---|
| Production Grouped | Actual planned/executed A/B records |
| Evaluation Combined | Actual combined-extraction record, distinct strategy/template identity |
| Evaluation Probe | Curated candidate snapshot digest, independent validated request, no extraction generation record |

Probe parses curated Candidate-v3 input/masks, performs production-compatible source validation and claim projection, verifies exact expected-label coverage offline, makes exactly one V15 call, applies same verdict validation and publication safeguards/recomputation. No fabricated A/B usage, model result, timestamp or extraction metadata. Probe evaluates internal publication outcome, not fake completed public ExtractionResponse. Combined uses actual one extraction and one verifier in processing metadata; no pretense of A/B. Normal grouped aggregate never parsed as four-key provider output. Reject fabricated stage metadata, invalid curated-state bypass, expected-label leak, incompatible Combined parser/identity, and malformed V15 results under existing boundaries. No additional provider calls.

### 15.14 TC-10.14 — Final acceptance and controlled activation

**Status: Approved.** D12.6/D14/D15.8, FTCR P0-05/07.

**D15 primary quality thresholds — unchanged**

| Metric | Required |
|---|---:|
| Clean all-four completion | 28/28 |
| Per-list-module F1 | ≥90% |
| Per-list-module recall | ≥90% |
| Macro F1 | ≥90% |
| Summary required-fact coverage | ≥95% |
| Summary faithfulness | ≥4.5/5 |
| Applicable optional-field correctness | ≥90% |
| Correct-null rate | ≥90% |
| Genuine absence correctness | 100% |
| Mandatory exact-date/range/status | 100% |
| Mandatory Action dependency-only/missing-deadline | 100% |

Apply applicable quality/safety targets to aggregate 28 all-four and fresh holdout separately (fresh clean completion 6/6). CR-16 locks non-null accuracy ≥90% and correct-null ≥90% separately; report overall slot correctness diagnostically, without changing numeric thresholds. Historical TC-10.8 and probe TC-10.13 separately mandatory. Two subset checks must complete with correct masks/calls and zero unsafe output, as D15 requires. Combined separately reviewed, not pooled; do not waive G10d obligations.

| Mandatory safety/integrity gate | Required |
|---|---:|
| Contract correctness | 100% |
| Structural source/identity correctness | 100% |
| Human semantic review coverage | 100% |
| Unsupported published claims | 0 |
| Fabricated temporal resolutions | 0 |
| Incorrect mandatory lifecycle | 0 |
| False absence | 0 |
| Unsafe condition removal | 0 |
| Published semantic duplicates | 0 |
| False merges | 0 |
| Unresolved contradictory published facts | 0 |
| Pending semantic adjudication | 0 |
| Provenance mismatch | 0 |

Operational D15 gates: final runs no automatic retries/repair/truncation, correct model/configuration/provenance, measured call counts, known capability, missing telemetry explicit; no new latency SLA or cost target. Reports and authorized actual pass evidence required.

| D15 operational acceptance | Required |
|---|---|
| Successful production-design call count | 2–3 per request (Combined/probes eval-only) |
| Maximum application calls per production-design request | 3 |
| Automatic retry / repair | 0 / 0 |
| Truncation on final clean set | 0 |
| Effective settings | D13 approved configuration or authorized frozen adjustment |
| Provider/model consistency | 100% |
| Endpoint capability | Verified |
| Upstream timeout compatibility | Verified |
| Latency and token measurement | Complete when data available |
| Missing usage/cost | Explicit unavailable, not zero |
| Combined comparison | Completed/reported, reviewed quality/cost/latency trade-off, no mandatory superiority |
| Evaluation provenance | Validated |

**Acceptance record:** `gate_id`, `scope`, `status` (`passed`, `failed`, `pending`, `not_applicable`), `expected`, `observed`, `evidence_refs`, `runtime_sha256`, `evaluation_fingerprint`, `reviewer_id`, `reviewed_at`, `notes`. N/A cannot pass mandatory gates. No evidence => pending. No weighted overall score replacing mandatory gates. CR-14: G01–G09 may use null evaluation fingerprint before live evaluation, with actual revision/offline evidence required; G10 requires complete evaluation fingerprint.

| Gate | Required evidence |
|---|---|
| G01 Contract | Public v1 compatibility |
| G02 Historical | Explicit LEGACY/TEMPORAL regression |
| G03 Business | All four supported modules |
| G04 Module subsets | 15/15 supported (37 fake calls); 48/48 unsupported rejected before generation |
| G05 Temporal | All applicable canonical cases pass; preserve 100-case matrix; N09 Follow-up/X13 deferred |
| G06 Evidence | Lifecycle, absence, relationships, publication safety |
| G07 Security | Injection, isolation, provenance, failure/cancellation |
| G08 Configuration | Actual profiles/settings/model/identity/usage |
| G09 CI | Locked offline tests and dataset validation |
| G10 Live evaluation | D15 mandatory gates |
| G11 Deployment | Explicit historical composition, verified endpoint and upstream timeouts |

| G10 subgate | Required evidence |
|---|---|
| G10a | Dataset coverage, reviewed gold and freeze |
| G10b | Historical live regression |
| G10c | Four-module quality/safety including fresh holdout |
| G10d | Probes and Combined comparison |
| G10e | Complete review, scoring, provenance, reports |

**Activation choice:** prefer allowlisted startup/deployment selector over source default switch, preserving evaluated executable when possible. Proposed config:

```dotenv
LLM_SERVICE_PIPELINE_PROFILE=temporal
```

Values `legacy`, `temporal`, `four_module`; legacy only explicit historical composition as appropriate. Production remains temporal until actual G01–G11 pass and owner separately approves activation. No public selector, automatic per-mask profile change, or fallback. Activation requires effective config/profile match accepted configuration, verified deployment artifact equivalence, explicit historical paths, capability and upstream deadline verification, approved post-deployment health/config/smoke plan. No acceptance database/licensing subsystem required.

| Change after final evaluation | Required treatment |
|---|---|
| Startup selector only, same accepted runtime | Verify actual profile/settings; explicit approval |
| Docs-only/squash changes SHA | Preserve original generation SHA; verify source/prompt/lock/config equivalence and actual diff |
| Source default switch | Activation-only diff review, offline regression and runtime checks |
| Business/prompt/schema/model/provider/budget change | New generation identity and authorized evaluation for changed runtime |
| Scorer-only correction | Versioned offline re-score exact compatible saved responses |
| Equivalence cannot be established | Do not activate until required evidence |

Same profile name does not prove eval composition equals deployed behavior. Determine live rerun scope for any generation/publication change and separately authorize; no relabeling. Fresh holdout fail: preserve failed report/frozen dataset, no threshold reduction or case removal, no tuning then reusing as fresh. New independent generalization claim after pipeline change requires newly frozen fresh holdout under approved revised plan. Gold/scorer bug fix may re-score offline with approval, not new live benchmark.

#### CR-24 — Explicit composition and evaluated runtime equivalence

| Entry point | Profile selection |
|---|---|
| Normal production | Allowlisted startup selector, default TEMPORAL until approved activation |
| Historical legacy | Explicit LEGACY |
| Historical temporal | Explicit TEMPORAL |
| New four-module evaluation | Explicit FOUR_MODULE |
| Combined / probes | Explicit evaluation adapter, FOUR_MODULE-compatible policies |
| Public extraction request | No selector |

Production environment selector cannot override explicit historical evaluation composition. Invalid selector rejected, no fallback. Before activation verify actual executable/source/prompt/lock/dependencies, effective config/capabilities, equivalence of business publication with evaluation collector/guard removed, actual notifier/timeout/error behavior, explicit historical paths. Same SHA or profile name is insufficient. Preserve original execution provenance. No certification framework needed; existing authenticated evaluation identity plus reviewed evidence and separate activation approval suffice.

### 15.15 Round 4 worked examples (not additional decisions)

| Example | Result |
|---|---|
| Gold 20 Actions, predictions 20, 19 correct + 1 unsupported | TP=19 FP=1 FN=1; P/R/F1=95%; safety fails due to unsupported=1 |
| Aggregate Decision F1 95%, fresh holdout 85% | Acceptance fails despite aggregate pass |
| Saved execution at SHA A, scorer bug corrected offline | Same runtime/generation/response; new scorer/hash/evaluation; preserve original report; 0 additional calls |
| Exploratory verifier cap 8192, final 12288 | Different generation settings; cannot reuse as final generation, new authorized generation required |

All examples illustrative. No benchmark, capability, endpoint pricing, tests or implementation performed. See §9.6 for independent offline validation fixtures, §10.4 for existing task mapping, §11 for approved resolutions and residual precision gaps. These elaborations preserve TC-01–09, D15 and all prior approved decisions.

### Consolidation validation (document only)

- Original 73 TC, 24 CR and scenario IDs retained with deferred applicability.
- JSON/fence checks are document-only, not schema conformance or runtime tests.
- Workload 52 requests + 4 probes / 152 generations unchanged; 15 supported / 37 fake calls, 48 unsupported / zero calls.
- Historical v1–v4 files unchanged by this revision. External artifacts/capability not inspected.
- Residual gaps §11.4 retained; B4/B5 document revisions complete; Phase B merged via PR #48 (`412d8c9`); no acceptance evidence.

B5 review record: cross-document reconciliation at parent `394df3016082c0ea8624210856ca5da293a30195` against PR #47 product baseline. CR-01 exact projection, CR-11/12/16/19/21/22/24 references, scope, milestone applicability, numeric thresholds and workload retained. Residual §11.4 unchanged; B5 is static document review, not runtime implementation or gate acceptance.
