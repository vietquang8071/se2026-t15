# LLM-06 — Simplified Extraction & Human Review

> **Golden Rule:** LLMs extract information. Python performs lightweight deterministic postprocessing. Humans review and finalize the meeting minutes. Reject requests only when technical failures prevent the construction of a valid response. Do not introduce additional semantic verification mechanisms.

| Metadata | Value |
| --- | --- |
| Project | SE2026-T15 — Meeting Minutes Assistant |
| Repository | `vietquang8071/se2026-t15` |
| Working branch | `feature/llm-05-evaluation-framework` |
| Milestone | LLM-06 — Final LLM Service MVP milestone |
| Status | Design decisions agreed; runtime implementation and acceptance pending |
| Public API | Contract v1 (`1.0`), controlled revision |
| Historical baseline | `llm-05-experimental-baseline` |
| Baseline commit | `706a20962722c93841605118fc149d724872817f` |
| Repository reference reviewed | `8ccde44f5971c6a19a61fc1393fa601168f2ba3b` (remote feature branch) |
| Intended repository location | `docs/llm-06/llm-06-overview.md` |

Tài liệu này ghi lại các quyết định D01–D07 đã thống nhất và đặc tả mục tiêu cho LLM-06. Nó là cơ sở cho batch cập nhật tài liệu LLM-06.1 và các task tiếp theo. Những hành vi mô tả dưới đây là **target behavior**, không phải tuyên bố rằng LLM-06 đã được triển khai hoặc nghiệm thu.

## 1. Context & objective

LLM-05 xây dựng grouped extraction, dedicated semantic verifier, field/lifecycle/absence claims, relationship processing và publication safeguards. Kiến trúc này giúp kiểm tra output tự động nhưng tăng số LLM calls, chi phí, latency, độ phức tạp và nguy cơ từ chối toàn bộ biên bản khi một phần kết quả có vấn đề.

LLM-06 chuyển sang **AI-generated meeting draft + Human Review**. Mục tiêu là giảm complexity mà không bỏ source traceability, temporal correctness, strict public interface hoặc việc đánh giá chất lượng. Không đặt mục tiêu chứng minh mọi thông tin đúng về ngữ nghĩa trước khi hiển thị.

- LLM chịu trách nhiệm hiểu ngữ nghĩa và trích xuất nội dung.
- Python chỉ thực hiện xử lý xác định, làm sạch dữ liệu và xây dựng response hợp lệ.
- Human là người kiểm chứng, chỉnh sửa và hoàn thiện biên bản.
- Runtime publication policy và offline/live acceptance criteria là hai boundary khác nhau: lỗi ngữ nghĩa phải được đo trong evaluation nhưng không được dùng để tái lập semantic denial gate trong runtime.

## 2. Decision register

| ID | Decision | Approved direction |
| --- | --- | --- |
| D01 | Product Scope | Four-module AI-generated draft; Contract v1 controlled revision |
| D02 | Extraction Architecture | Grouped 1+3: Actions riêng; Summary, Decisions, Issues chung |
| D03 | Responsibility Boundaries | LLM semantics; Python deterministic processing; Human final review |
| D04 | Publication & Failure Policy | Salvage technically valid artifacts; review rather than semantic rejection |
| D05 | Human Review & Integration | Level 2 cho MVP; Application sở hữu editing và export |
| D06 | Evaluation & Acceptance | Reuse evaluation framework; retain core quality targets and technical safety |
| D07 | Code Retention & Roadmap | One runtime strategy; retain useful code; preserve historical baseline; three tasks |

Ba clarification của D04 cũng đã được thống nhất: tolerant internal candidate validation, conservative calendar-only TemporalResolver, và hai review hints `uncertain`/`conflict`. Các lựa chọn implementation còn mở được liệt kê ở cuối tài liệu; chúng không tạo thêm một design phase.

## 3. D01 — Product Scope

| Capability | Scope |
| --- | --- |
| Meeting Summary (`meeting_summary`) | MVP |
| Action Items (`action_items`) | MVP |
| Decision Log (`decision_log`) | MVP |
| Open Issues (`open_issues`) | MVP |
| Follow-up Items (`follow_up_items`) | Post-MVP |
| Timeline Events (`timeline_events`) | Post-MVP |
| Human Review Level 2 | Product MVP, Application-owned |
| Public Contract | Keep v1 and six module slots |

### 3.1 Business definitions

Giữ định nghĩa nghiệp vụ, ngôn ngữ và source requirements hiện có trong product description, feature overview và contract. Việc bỏ verifier không thay đổi ý nghĩa của module:

- Summary: tổng hợp nội dung và key topics dựa trên transcript; không bổ sung facts ngoài nguồn.
- Action Items: công việc cụ thể được cam kết và còn cần thực hiện; giữ owner, priority, context, deadline nếu có căn cứ. Không chuyển đề xuất, dependency-only statement hoặc việc đã hoàn thành/hủy thành pending action. Giữ material conditions của cam kết có điều kiện; không biến chúng thành cam kết vô điều kiện.
- Decision Log: quyết định đã được thống nhất, còn hiệu lực; không coi proposal hoặc quyết định bị thay thế là quyết định hiện hành.
- Open Issues: câu hỏi, vấn đề hoặc blocker chưa được giải quyết tại cuối cuộc họp; không đưa vấn đề đã giải quyết vào danh sách unresolved.

Các quy tắc trên được thực hiện trong extraction prompts và đo bằng evaluation, không bằng một semantic verifier mới trong Python. Giữ các giới hạn audio, transcript, privacy và các boundary FC1/FC2 hiện có. Không mở rộng sang live meeting capture hoặc các tính năng ngoài phạm vi đã duyệt.

## 4. D02 — Extraction Architecture

### 4.1 Target pipeline

```mermaid
flowchart TD
    R[ExtractionRequest v1] --> V[Request validation and preflight]
    V --> A[Group A: Action Items]
    V --> B[Group B: Summary, Decisions, Open Issues]
    A --> P[Candidate parsing and aggregation]
    B --> P
    P --> C[Lightweight Python postprocessing]
    C --> T[TemporalResolver for Actions]
    T --> O[Response builder and final validation]
    O --> D[ExtractionResponse v1: AI-generated draft]
    D --> H[Application: review, edit, save, export]
```

Các nhánh biểu diễn sự độc lập về dữ liệu, không bắt buộc scheduling song song.

| Aspect | Target |
| --- | --- |
| Group A | `action_items` only |
| Group B | Requested subset of `meeting_summary`, `decision_log`, `open_issues` |
| Input | Full transcript and meeting context for each executed group |
| Group dependency | None; no intermediate hints |
| Calls | 2 for a successful request requiring both groups; 1 for a successful single-group request; 0 for preflight rejection |
| Requested subsets | All 15 nonempty subsets of four supported modules |
| Deferred modules | Reject unsupported masks before generation; do not silently omit requested modules |
| Runtime strategies | Exactly one target strategy, Grouped 1+3 |
| Dedicated verifier / LLM synthesis | None |
| Automatic repair / fallback / in-service generation retry | None |
| App Backend job retry | Retain existing policy and retry ownership |

Tách Action Items riêng vì đây là module có temporal extraction và nhiều thông tin nghiệp vụ cần xử lý. Group B không phải mang các quy tắc temporal dành riêng cho Actions. Lợi ích về chất lượng, token usage và latency là giả thuyết cần đo, chưa phải benchmark result.

### 4.2 Execution & provider boundary

Reuse OpenRouter adapter, prompt registry/renderer, strict typed output parsing, configuration và provider failure mapping. Version prompts/candidate schemas/runtime identity đúng với hành vi mới; không tái sử dụng version cũ để mô tả một pipeline khác.

Hai groups độc lập, ưu tiên parallel nếu phù hợp với provider concurrency, rate limits, cancellation và total request deadline; scheduling cuối cùng thuộc LLM-06.2. Không xây dựng scheduler hoặc runtime selector mới chỉ để hỗ trợ nhiều chiến lược. Nếu một required group thất bại, không trả partial success; hủy hoặc kết thúc work còn lại an toàn theo cơ chế thực thi hiện có.

Giữ full transcript trong phạm vi hỗ trợ. Nếu vượt capability hoặc budget, fail rõ ràng; không silent truncation, không tự động windowing, không tự tăng budget và gọi lại model trong cùng request. Giữ per-stage timeout, overall deadline, bounded execution, auth, cancellation, sanitized errors và notification isolation.

## 5. D03 — Responsibility Boundaries

| Responsibility | LLM | Python | Human |
| --- | :---: | :---: | :---: |
| Understand transcript, summarize, classify business artifacts | ✓ | | |
| Identify commitment, lifecycle, material conditions | ✓ | | |
| Identify ambiguity and conflicts | ✓ | | ✓ |
| Extract owner, priority, deadline expression and temporal reference/context | ✓ | | |
| Select supporting source segment IDs | ✓ | | |
| Validate request, candidate and response structure | | ✓ | |
| Filter invalid sources and exact duplicates | | ✓ | |
| Compute calendar dates/ranges from eligible inputs | | ✓ | |
| Generate artifact IDs, timestamps and processing metadata | | ✓ | |
| Map review hints and deterministic problems to review reasons | | ✓ | |
| Construct final `ExtractionResponse` | | ✓ | |
| Verify whether content is semantically correct | | | ✓ |
| Edit, add, delete, save and finalize meeting minutes | | | ✓ |

Python không tự suy luận lại commitment, lifecycle, semantic equivalence, contradiction hoặc factual support; không tự viết lại nội dung. Không dùng embedding, fuzzy matching, confidence engine, claim graph hoặc heuristic semantic verifier thay thế verifier cũ.

Source ID validity chỉ xác nhận nguồn tồn tại trong đúng transcript revision, không chứng minh rằng nguồn hỗ trợ ý nghĩa của artifact. `needs_review=false` cũng không xác nhận nội dung đúng.

Final Response do Python xây dựng từ candidates và trusted request/provider metadata. Không có LLM call thứ ba để tổng hợp, format hoặc tạo JSON response cuối cùng.

## 6. D04 — Publication & Failure Policy

### 6.1 Candidate validation: tolerant input, strict output

Internal candidate schema vẫn kiểm tra JSON structure, required fields, types, enums, module shape và requested mask. Chỉ nới các ràng buộc có thể phục hồi bằng deterministic cleanup. Public request/response validation vẫn nghiêm ngặt (ngoại trừ revision có chủ đích ở mục 7).

| Input condition | Internal processing | Final publication |
| --- | --- | --- |
| Repeated source IDs | Accept and deduplicate | Unique source list |
| Unknown source IDs | Remove invalid IDs | Retain artifact if valid source remains; review |
| Empty source list / all sources invalid | Accept for cleanup | Drop individual artifact; no fabricated source |
| Blank required content of a list artifact or key topic | Accept for cleanup | Drop individual artifact |
| Exact duplicate artifact | Deduplicate within its module | Keep one record |
| Missing owner (`null`) | Accept | Keep task and mark review |
| Invalid JSON, wrong type, invalid enum, missing required field, unexpected structure | Reject malformed candidate/group | Existing error envelope |
| Invalid requested Summary overview or no valid Summary-level source | Cannot build required Summary | Existing error envelope |

Không mở rộng parser thành recovery engine. Không coercion tùy tiện, không repair JSON bị cắt, không đoán mandatory values. Nới selective constraints như source uniqueness/minimum length và nonblank ở những vị trí có cleanup policy; giữ final public invariants. Optional blank values chỉ được chuẩn hóa thành `null` nếu field cho phép và không làm thay đổi nghĩa; nếu không đáp ứng cấu trúc đã định nghĩa, xử lý theo schema policy.

### 6.2 Lightweight postcheck

- Index transcript segments theo ID trong đúng request/revision.
- Filter invalid sources, deduplicate source IDs, giữ thứ tự theo timestamp và transcript order khi bằng nhau.
- Loại riêng artifact hoặc key topic không còn source hợp lệ hoặc required content usable. Không đổi source sang một segment không được LLM dẫn.
- Deduplicate **exact duplicates only**: cùng module, cùng nội dung và tất cả dữ liệu candidate liên quan (bao gồm source IDs, temporal context, metadata/review hints) sau normalization đã duyệt, trước khi sinh public IDs. Khác source, owner, deadline hoặc nội dung thì giữ nguyên; không gộp theo semantic similarity.
- Giữ dữ liệu không chắc chắn nếu đủ điều kiện nghiệp vụ và kỹ thuật; xử lý nullable fields và review flags. Không bịa người phụ trách hoặc bổ sung facts.
- Compute IDs, timestamp từ nguồn hợp lệ còn lại và metadata từ request. Giữ thứ tự, định dạng, uniqueness và temporal consistency của Public Contract.

Không vì một list artifact bị loại mà từ chối toàn bộ biên bản. Không tái tạo complex publication safeguards, lifecycle gates, relationship engine, strict absence verifier hoặc cross-module semantic conflict resolver. Nếu LLM cung cấp artifact sai về ngữ nghĩa nhưng hợp lệ về cấu trúc, hệ thống không có cơ chế đảm bảo phát hiện; human review và evaluation chịu trách nhiệm phát hiện/đánh giá.

### 6.3 Review policy

Candidate bổ sung internal field `review_hints` với tập giá trị hữu hạn:

```json
{
  "review_hints": ["uncertain", "conflict"]
}
```

`[]` nghĩa là model không báo tín hiệu bất định. Field này được sinh trong chính extraction call, không cần call riêng, không có confidence score hoặc field-level claim tracking. Áp dụng cho reviewable candidates (bao gồm Summary/key topics khi phù hợp). Python tạo public flags từ hints và deterministic findings, loại trùng reasons và giữ ordering nhất quán.

| Public `review_reason` | Trigger / responsibility |
| --- | --- |
| `owner_unconfirmed` | Python: Action owner chưa xác định hoặc không thể xác nhận mapping cần thiết |
| `date_range_needs_confirmation` | Python: temporal resolution là date range |
| `temporal_unresolved` | Python: có deadline expression nhưng không đủ điều kiện resolve, hoặc deadline bị loại do evidence không hợp lệ |
| `evidence_unverified` | Python: phát hiện source/evidence defect, ví dụ loại một unknown source nhưng còn nguồn hợp lệ; không khẳng định đã semantic-verify khi reason này vắng mặt |
| `conflicting_statements` | LLM hint `conflict`, mapped by Python |
| `speaker_unmapped` | Python: speaker mapping cần thiết nhưng không có; không đoán identity |
| `claim_uncertain` | LLM hint `uncertain`, mapped by Python |

```python
# Illustrative invariant, not implementation.
needs_review = bool(review_reasons)
```

Giữ bảy reason enums hiện có. `needs_review=true` là cảnh báo, không phải publication gate. `needs_review=false` chỉ nghĩa là không có cảnh báo cụ thể được phát hiện, không phải human approval hoặc chứng nhận sự thật. Tất cả artifacts vẫn thuộc AI-generated draft.

### 6.4 Temporal policy: preserve calendar logic, not verification dependency

LLM trích xuất raw deadline expression, temporal source IDs, context/reference/orientation cần thiết và uncertainty. Python không tự suy luận xem một câu nói có phải deadline của task hay không; việc đó thuộc extraction prompt. Không tạo `VerificationVerdict` hoặc `VerifiedTemporalContext` giả để vượt qua code cũ.

Giữ calendar arithmetic và finite grammar, raw-span validation, date/range/unresolved schema và canonical temporal regression. Thay eligibility boundary phụ thuộc verifier bằng điều kiện đầu vào đơn giản, thận trọng:

1. Raw expression phải xuất hiện trong cited transcript text theo raw-span policy; temporal sources phải là valid subset của artifact sources và cùng revision.
2. Absolute dates/ranges cần đủ thành phần và hợp lệ theo grammar/calendar. Relative expressions cần reference phù hợp (ví dụ meeting anchor), orientation rõ và trusted meeting anchor/timezone; không dùng ngày chạy request thay cho ngày họp.
3. Context-dependent expressions chỉ resolve khi context có dữ liệu và nguồn trực tiếp đủ rõ; không tự điền tháng/năm hoặc coi context do model sinh là đã xác minh. Nếu không đủ căn cứ, giữ unresolved.
4. Nếu có bất định/mâu thuẫn liên quan đến deadline hoặc không thể phân biệt nó với bất định khác một cách an toàn, ưu tiên unresolved; giữ task. Không cố giải quyết semantic conflict bằng Python.

| Condition | Result |
| --- | --- |
| No deadline mentioned | `raw_due_expression=null`, `due_date=null`, `due_date_resolution=null`; không gắn unresolved chỉ vì missing |
| Clear supported expression with sufficient inputs | `exact_date` or `date_range` via calendar rules |
| Ambiguous reference, missing context, unsupported grammar, unresolved conflict | Keep grounded raw expression; `unresolved` and review |
| Dependency-only deadline (e.g. after customer response) on a valid action | Keep grounded expression; unresolved, never fabricate a date |
| Raw expression not found in cited text, or no valid temporal source remains | Remove unsupported deadline fields, retain valid task; review |
| Date range | Keep both endpoints; `due_date=null`; review, no arbitrary chosen day |

Ví dụ minh họa với meeting anchor `2026-12-17`, khi reference là ngày họp và expression có đủ căn cứ:

| Raw expression | Resolution |
| --- | --- |
| `ngày mai` | `2026-12-18` |
| `thứ Sáu tuần sau` | `2026-12-25` |
| `tuần sau` | `2026-12-21`–`2026-12-27` |
| `cuối tháng` | `2026-12-27`–`2026-12-31` (existing calendar policy) |
| `ngày 25` without sufficient month/year | `unresolved` |
| `sau khi khách hàng phản hồi` | `unresolved` |

Calendar correctness không tương đương semantic correctness. Review flags và evaluation vẫn cần thiết để phát hiện trường hợp model chọn nhầm một expression có thật trong transcript. Exact temporal input schema là implementation detail của 06.2; chỉ bổ sung metadata tối thiểu cần thiết, không xây temporal semantic engine.

### 6.5 Publication and request failure

| Situation | Target behavior |
| --- | --- |
| Uncertain business content / unmapped owner / unresolved deadline | Preserve usable artifact and flag review |
| A list artifact or key topic fails recoverable postcheck | Drop only that artifact/topic |
| A requested list starts empty or becomes empty after cleanup | Return `[]` |
| A requested Summary cannot be constructed with required valid content and sources | Fail request |
| Invalid request, unsupported module mask, identity mismatch | Fail request; no provider call when detected at preflight |
| Provider timeout, transport failure, truncation, malformed group output | Fail request via existing error mapping |
| Required extraction group fails | Fail request; no partial-group success |
| Final response violates public schema/invariants or internal processing fails | Fail request |

`[]` chỉ nghĩa là không có artifact được trích xuất và giữ lại; **không phải verified absence**. Không dùng `[]` để che giấu group execution failure, provider error hoặc malformed group output. Không trả success khi một requested group chưa hoàn thành hợp lệ. Không semantic-deny một biên bản chỉ vì uncertainty, conflicts hoặc suspect meaning.

## 7. Controlled Public Contract v1 Revision

Giữ `contract_version: "1.0"`, endpoint `POST /v1/extractions`, request schema, authentication, error envelope và six module slots. Đây là **controlled semantic revision và một thay đổi nullability**, không phải tuyên bố backward compatibility tuyệt đối với consumer cũ. Đồng bộ producer và consumer trước khi sử dụng pipeline mới.

| Contract aspect | LLM-05 semantics | LLM-06 target |
| --- | --- | --- |
| HTTP 200 / `status="completed"` | Verified extraction completed | AI-generated draft successfully constructed |
| Requested Summary | Non-null object | Non-null valid object |
| Requested list `[]` | Verified genuine absence only | No extracted and retained artifacts; may include postcheck removals |
| `null` module | Not requested | Unchanged; no requested module null on success |
| Deferred slots | Null when not requested | Unchanged; reject requests for deferred modules |
| `needs_review` / reasons | Review within verified pipeline | Specific warnings within an unverified AI draft |
| `processing.evidence_prompt_version` | Required nonblank string | Required key, nullable; `null` when no verifier ran |
| Partial success | Unsupported | Unsupported |
| Error envelope | Existing | Existing; no new error family required |

### 7.1 Invariants preserved

- Request/meeting/transcript revision identity and ordered requested module mask match request.
- Six module keys always present; only requested modules non-null on success.
- Artifact IDs unique within module; source IDs valid and unique, ordered according to contract; source timestamps derived from valid evidence rather than LLM-generated times.
- Meeting title/date/duration/participants come from trusted request metadata according to contract.
- Temporal state and `due_date` consistent; raw/source relationships valid; `needs_review` matches nonempty `review_reasons`.
- Processing timestamps remain UTC and ordered; provider/model/prompt metadata describe actual execution. Token usage aggregates only executed calls; missing usage on any executed stage means public `token_usage=null`, not zero. Never invent a verifier version or token usage.

### 7.2 Synchronization targets (LLM-06.1 docs, LLM-06.2 code)

Update `docs/llm/llm-service-contract.md` and `docs/llm/llm-service-architecture.md` so current target semantics above supersede LLM-05 mandatory verification/strict absence language. Retain historical examples as clearly labeled historical references, not conflicting current requirements.

LLM-06.2 synchronizes Pydantic models, JSON Schema artifacts, Backend AJV schema/type/semantic validators, fixtures, handoff validation and tests. No new API version, public review fields or partial status. `review_hints` and temporal eligibility metadata are internal only.

## 8. D05 — Human Review & Integration

### 8.1 Product MVP: Human Review Level 2

| Capability | Scope |
| --- | --- |
| Display four modules and explicit AI-generated draft label | MVP |
| Show artifact sources, timestamps, temporal states and review warnings | MVP |
| Navigate to source transcript and seek audio | MVP |
| Edit content and add/delete artifacts | MVP |
| Save user-edited minutes and export current edited content | MVP |
| Multi-level approval workflow, reviewer management, full version history/audit trail | Post-MVP |

Human review is the final semantic check, not an additional model call. User can edit any artifact, including those with no warnings. Empty lists must not be labeled as proof that a meeting contained no actions/decisions/issues.

Preserve original AI output logically; save human edits separately so original extraction provenance is not destroyed. Human-added content must not be assigned fabricated AI evidence; edited content must not falsely imply original sources verify newly added claims. Database/API design for editing belongs to Application work; do not change persistence schema prematurely or force user-authored minutes into the LLM-only response contract.

### 8.2 Application integration boundary

Reviewed APP-08 baseline already has extraction worker, contract validation, immutable transcript revision binding, persisted response JSON, minutes/transcript/media endpoints. Backend default request is Summary + Actions; four-module configuration exists but is not the default. `APP_LLM_TIMEOUT_MS` defaults to `190000` (190 seconds); actual deployment settings not verified. UI editing and full review workspace are not established as implemented in the reviewed branch.

LLM-06 owns:

- AI draft generation, source references, review flags, temporal fields and response construction.
- Coordinated Contract v1 schema/validator changes, four-module request compatibility, error/retry/deadline alignment and integration fixtures.
- Backend handoff with clear required configuration and acceptance evidence. Preserve existing job persistence, identity/fencing, cancellation, retryability, notification isolation and ownership checks.

Application owns display, source navigation, editing, saving and exporting. LLM-06 does not implement the complete Human Review UI or approval workflow. Four-module activation must be coordinated with Backend and require separate approval after acceptance. Product MVP cannot be declared complete until required Application features and end-to-end checks are delivered.

## 9. D06 — Evaluation & Acceptance

Reuse existing datasets, loaders, matching, gold annotations, scoring, reporting, provenance and runner. Simplify only verifier-dependent evaluation pieces. Do not introduce another framework or keep multiple runtime strategies merely for comparisons.

### 9.1 Technical hard gates

| Metric | Target |
| --- | ---: |
| Contract compliance, requested mask and identity correctness | 100% |
| Source ID validity, source timestamps, artifact ID uniqueness | 100% |
| Applicable deterministic temporal regression | 100% |
| Fabricated/unsupported temporal resolutions | 0 |
| Invalid successful responses | 0 |
| Successful full four-module call count | 2 |
| Successful single-group call count | 1 |
| Preflight-rejected requests | 0 generation calls |
| Timeout/cancellation/error/privacy/notification regression | Pass |

Preserve applicable canonical temporal cases and independent expected dates. Deferred Follow-up/Timeline applicability (including historical N09 Follow-up and X13) must remain deferred, not reported as passed. N09 Action coverage remains applicable. No weakening of technical safeguards to improve latency.

### 9.2 Semantic quality gates

| Metric | Target |
| --- | ---: |
| Action Items F1 | ≥ 90% |
| Decision Log F1 | ≥ 90% |
| Open Issues F1 | ≥ 90% |
| Recall per list module | ≥ 90% |
| Macro F1 (three list modules, Summary separate) | ≥ 90% |
| Summary required-fact coverage | ≥ 95% |
| Summary faithfulness | ≥ 4.5/5 |
| Applicable non-null optional-field correctness | ≥ 90% |
| Correct-null rate (separate denominator) | ≥ 90% |
| Mandatory applicable temporal date/range/status/dependency/missing expectations | 100% |
| Fabricated temporal resolutions and serious hallucinations | 0 |
| Clean acceptance-set completion | 100% |

Keep core LLM-05 thresholds. Serious hallucinations include fabricated business-critical decisions/actions or concrete deadlines; freeze exact rubric and severity categories before final runs. Unsupported claims remain measured with target zero. Track incorrect lifecycle, omissions/false absence, semantic duplicates, false merges, contradictions and review-flag correctness as extraction errors/diagnostics under revised rubric. Verifier verdict accuracy, mandatory claim coverage and relationship-probe gates no longer apply to the new runtime. Do not silently drop historical regression evidence or relabel prior failed runs as passes.

**Acceptance is not runtime publication.** A technically valid draft with a wrong owner may be published but receives an evaluation error; `needs_review=true` does not excuse incorrect output. Failed clean requests count against completion and undelivered gold artifacts against end-to-end recall/F1. Use one-to-one matching, separate non-null and correct-null denominators, and independent human adjudication; pending/unavailable scores are not passes. Freeze expected outcomes and rubric before inference; no tuning on final holdout or retroactive exclusions.

Historical LLM-04/05 evaluation thresholds and records remain historical, not automatically erased. Reuse applicable regression expectations and exact-compatible results; specify any revised historical acceptance applicability explicitly in the final evaluation protocol rather than silently substituting generic four-module thresholds.

### 9.3 Dataset and stages

| Dataset | Purpose |
| --- | --- |
| V4 historical 16 meetings | Regression and comparison; not fresh holdout |
| V4 development 6 meetings | Prompt/configuration tuning and targeted comparisons |
| V4 fresh holdout 6 meetings | Independent final acceptance if still unexposed and available |
| Verifier-only probes | Historical baseline only; no rerun for verifier-free runtime |

Use existing V4 dataset and gold; intended all-four clean acceptance workload is 28 meetings (16 + 6 + 6), with 28/28 completion and fresh 6/6 when that split is valid. Verify actual dataset/holdout custody and freeze before use. If holdout was exposed, replace with fresh cases before claiming independent acceptance, or explicitly report regression-only evaluation and obtain approval for any revised acceptance scope. Never edit gold to match predictions. Do not automatically rerun all historical pipelines: reuse saved results only with compatible provenance, scope and rubric. Record limitations of comparisons across changed strategies or settings.

Three stages only:

1. **Offline validation:** targeted tests with fake/scripted providers during implementation, contract and temporal regression, deterministic postcheck, module masks, failure/cancellation, integration and evaluator tests. No provider network calls. Preserve offline CI isolation.
2. **Development evaluation:** separately authorized representative cases; same baseline model first; tune prompts, output budgets and reasoning settings as needed. No holdout tuning. Compare paired cases where compatible results exist.
3. **Final acceptance:** freeze runtime/config/model/dataset/gold/rubric and expected outcomes; authorized live runs, independent human review and scoring, operational report, full offline regression and Backend integration handoff. No post-hoc threshold weakening or cherry-picking. Report failed gates honestly; activation requires separate approval.

### 9.4 Operational measurements and configuration

| Item | Direction |
| --- | --- |
| Provider | OpenRouter |
| Initial model | Same actual model/config identity as chosen LLM-05 comparison baseline; verify endpoint capability |
| Temperature | 0 initial setting |
| Output budget | Configurable per group |
| Reasoning | Configurable where supported; record explicit/default effective settings |
| Truncation | 0 on acceptance dataset |
| Latency | Measure per-group and end-to-end mean/median/p95/max with sample counts |
| Cost | Measure total and per successful meeting including failed attempts when known |
| Tokens | Input, output, reasoning where available; distinguish missing from zero |
| Capacity | Confirm full transcript handling within supported MVP bounds and explicit rejection outside limits |

Aim to reduce latency and cost versus comparable LLM-05 baseline; two calls instead of three does not prove either improvement. Small synthetic sample p95 is not production SLA. Choose final per-group token/timeout/latency/cost limits using development evidence and confirm Backend/gateway/job deadlines. No new load/observability platform in MVP. Preserve privacy, sanitized logs, provenance, bounded usage and explicit authorization/spend controls; unknown charges must not be treated as zero or as proof of a hard billing cap.

## 10. D07 — Code Retention & Roadmap

### 10.1 Keep, simplify, remove

Paths below are relative to `apps/llm-service/` unless otherwise specified; examples identify areas, not an exhaustive deletion manifest.

| Area | Direction |
| --- | --- |
| OpenRouter adapter, provider interface, auth/configuration | KEEP; adjust only for effective group settings |
| `app/schemas/request.py`, public response/temporal/error schemas | KEEP; response controlled revision |
| `app/schemas/candidates.py` | SIMPLIFY; reuse module types, adapt grouping, selective validation and minimal hints/temporal inputs |
| Prompt registry/renderer and module prompts | REUSE; revise to 1+3 and preserve business rules |
| `grouped_planning`, `grouped_orchestration`, aggregation | SIMPLIFY; independent groups, no cross-group hints |
| `grouped_source_validation`, response builders | SIMPLIFY; normalize/filter, construct from cleaned candidates and trusted metadata |
| `temporal_resolver.py`, `temporal_grammar.py`, `raw_span_validation.py` | KEEP calendar/grammar/raw-span functionality; adjust trust boundary |
| `temporal_eligibility`, grouped temporal/safeguards | SIMPLIFY/REMOVE verifier-dependent parts; no fake verified state |
| Error mapping, timeout/cancellation, notification isolation | KEEP |
| Evidence verifier, verdict schemas and claim construction | REMOVE from target runtime |
| Semantic relationship/conflict/dedup engines, strict absence, complex publication models | REMOVE or replace with lightweight postcheck |
| Legacy/Temporal/old Grouped/Combined/Hybrid runtime paths and selectors | REMOVE obsolete implementations after replacement is validated; keep one target strategy |
| Evaluation datasets/gold, matching, scoring, provenance/reporting | KEEP; adapt runner/scorer where tied to verifier |
| Verifier-only probes and obsolete strategy-specific tests | Historical baseline; remove from current execution when no longer applicable |

Avoid creating parallel `legacy/` copies, dead compatibility layers or duplicate postprocessing abstractions. Reuse useful functions rather than retaining complex verified-state machinery merely to reuse a file. Cleanup must follow dependencies, not names: ensure evaluator, imports, settings, prompts, tests, fixtures, CI and docs still work. Validate the replacement offline before removing old execution paths, and complete cleanup before final runtime freeze; do not activate until acceptance.

### 10.2 Testing retention

Keep contract, provider, request validation, temporal, privacy, error/retry/cancellation, notification and integration safeguards. Update candidate/postcheck/response/grouping tests for new behavior and all supported subsets; reject unsupported masks before calls. Cover recoverable artifact defects, empty list semantics, required Summary failure, conflict/uncertainty hints, temporal downgrade, group failure and final schema checks. Keep evaluator tests relevant to retained scoring. Remove tests exclusively asserting deleted verifier/relationship/profile machinery after transferring remaining business requirements into appropriate evaluation/tests. Do not delete tests to hide regressions.

Run targeted affected tests in 06.2 and full regression at 06.3 final acceptance. Avoid redundant focused + full runs on the same scope; keep CI checks for locked dependencies, offline dataset validation and App contract handoff. No paid provider calls in CI.

### 10.3 Preserve LLM-05 experimental baseline

The annotated tag `llm-05-experimental-baseline` points to commit `706a20962722c93841605118fc149d724872817f` based on previously supplied local/remote peeled-tag output. Keep tag and history intact; no force-push, tag overwrite, branch reset or historical report rewrite. Historical documentation remains under `docs/llm-05/` and earlier report directories. Mark superseded requirements as historical via new docs/cross-references rather than retroactively changing evidence.

```bash
git show llm-05-experimental-baseline:<file-path>
```

Git tag only preserves committed material. Preserve local/external evaluation responses, reports, configuration fingerprints and independent review evidence separately with appropriate privacy/spending controls. Verify any newer historical work not covered by the tag is preserved in branch history before cleanup. LLM-05 is an experimental baseline, not a production acceptance claim.

Continue on `feature/llm-05-evaluation-framework`; do not create another branch or merge LLM-05 separately into `develop`. After LLM-06 acceptance, consider integration PR following `CONTRIBUTING.md`; no automatic merge/push/activation.

## 11. Implementation roadmap

| Task | Objective | Scope / deliverable |
| --- | --- | --- |
| LLM-06.1 — Architecture & Contract Revision | Record approved D01–D07 and reconcile active docs | One docs-only batch: overview, controlled contract revision, architecture, product/feature scope, roadmap and handoff references |
| LLM-06.2 — Simplified Pipeline Implementation | Implement target Grouped 1+3 runtime | Minimal candidate/prompt/grouping changes, postcheck, temporal boundary, response builder, Backend contract compatibility, evaluator adaptation, cleanup and targeted offline tests |
| LLM-06.3 — Evaluation & Final Acceptance | Demonstrate quality, reliability and compatibility | Development and final evaluation, baseline comparison, full regression, integration handoff, acceptance report; separately authorized live calls/activation |

### 11.1 LLM-06.1 — single documentation batch

Update existing documents consistently; this overview is the consolidated design source, not a replacement for the public API contract.

| Document | Required reconciliation |
| --- | --- |
| `docs/llm-06/llm-06-overview.md` | This approved design direction and clarifications |
| `docs/product-description.md` | AI-generated draft, human review, four-module MVP; retain FC1/FC2 boundaries |
| `docs/feature-overview.md` | FC3 simplified extraction, FC4 review/edit/save/export responsibilities |
| `docs/llm/llm-service-architecture.md` | Target pipeline, temporal boundary, reliability, single strategy, revised milestone roadmap |
| `docs/llm/llm-service-contract.md` | Controlled v1 revision, empty/null semantics, review policy, nullable verifier metadata, technical failures only; consistent examples |
| `docs/llm-06/llm-06-implementation-roadmap.md` | Three tasks, acceptance, dependencies and affected components; may reference this overview rather than repeat it |
| `docs/app-08-handoff.md` and active integration/backlog references, where affected | Target four-module integration, contract change, Human Review boundary and activation status |
| Historical LLM-05 docs and reports | Preserve; link to superseding LLM-06 decisions, do not rewrite historical evidence |

Definition of done: D01–D07 and the three clarifications documented consistently; no active text claims a mandatory semantic verifier for the target runtime; distinguish implemented vs planned; no conflicting contract definitions; no source/test/config/database edits; no live calls. Review doc diff and links; no redundant runtime regression required for docs-only changes.

### 11.2 LLM-06.2 — one implementation batch

Implement the target runtime and coordinated interface changes as one logical batch, without another general planning phase. Let the coding agent determine minimal changes within approved requirements. Validate affected boundaries offline, then remove obsolete paths only after replacement works. Report actual changed files, test results, and unresolved blockers. Do not activate production or run paid evaluation.

### 11.3 LLM-06.3 — final acceptance

Follow section 9. Report technical and semantic gates independently, actual operational metrics, exact model/config/dataset identities and comparison limitations. A failed gate blocks acceptance/activation, not ordinary runtime publication of an otherwise valid draft. Confirm essential Backend integration and operational boundaries before handoff. Full product MVP still depends on Application Human Review delivery and end-to-end verification.

### 11.4 Post-MVP roadmap

| Previous milestone | Revised scope |
| --- | --- |
| LLM-07 | Advanced token budgeting, long-transcript windowing and cross-window aggregation — Post-MVP |
| LLM-08 | Advanced reliability, capacity and observability platform — Post-MVP |
| LLM-09 | Extended real/gold benchmark and broader evaluation — Post-MVP |

Essential release requirements are not deferred: complete input handling within supported limits or explicit rejection, bounded deadlines/capacity, privacy/security, safe cancellation/error handling, contract integration, representative end-to-end checks and acceptance evidence. No unsupported production-scale/SLA claims.

## 12. Remaining implementation/evaluation details (non-blocking for 06.1)

| Detail | Resolve at |
| --- | --- |
| Parallel vs sequential scheduling and exact cancellation behavior | 06.2; choose simple compatible execution |
| Exact internal candidate and temporal input field definitions, normalization boundaries | 06.2; preserve approved policy without fake verification metadata |
| Concrete file deletions, version identifiers, dependency and CI changes | 06.2 |
| Actual model capability, per-group output budget, reasoning, operational limits | Development evaluation in 06.3, with authorization |
| Fresh holdout availability, exact frozen rubric/severity and historical regression applicability | Before final evaluation |
| Application editing persistence schema/UI details | Application tasks; do not expand LLM-06 scope |

These are not approval to introduce new architectures or lower quality gates. Material changes to approved requirements, live spending, production activation, or repository actions beyond authorized scope require separate approval.

## 13. References & evidence boundary

Repository references are pinned here to the reviewed remote revision for traceability; active relative links should be reconciled when this file is placed in the repository.

- [Product description](https://github.com/vietquang8071/se2026-t15/blob/8ccde44f5971c6a19a61fc1393fa601168f2ba3b/docs/product-description.md) and [feature overview](https://github.com/vietquang8071/se2026-t15/blob/8ccde44f5971c6a19a61fc1393fa601168f2ba3b/docs/feature-overview.md)
- [LLM Service architecture](https://github.com/vietquang8071/se2026-t15/blob/8ccde44f5971c6a19a61fc1393fa601168f2ba3b/docs/llm/llm-service-architecture.md) and [Public Contract v1](https://github.com/vietquang8071/se2026-t15/blob/8ccde44f5971c6a19a61fc1393fa601168f2ba3b/docs/llm/llm-service-contract.md)
- [LLM-05 overview](https://github.com/vietquang8071/se2026-t15/blob/8ccde44f5971c6a19a61fc1393fa601168f2ba3b/docs/llm-05/llm-05-overview.md), [technical contracts](https://github.com/vietquang8071/se2026-t15/blob/8ccde44f5971c6a19a61fc1393fa601168f2ba3b/docs/llm-05/llm-05-technical-contracts.md) and [implementation roadmap](https://github.com/vietquang8071/se2026-t15/blob/8ccde44f5971c6a19a61fc1393fa601168f2ba3b/docs/llm-05/llm-05-implementation-roadmap.md)
- [APP-08 handoff](https://github.com/vietquang8071/se2026-t15/blob/8ccde44f5971c6a19a61fc1393fa601168f2ba3b/docs/app-08-handoff.md) and [CONTRIBUTING](https://github.com/vietquang8071/se2026-t15/blob/8ccde44f5971c6a19a61fc1393fa601168f2ba3b/CONTRIBUTING.md)
- Relevant code boundaries: `apps/llm-service/app/schemas/{candidates,response,temporal}.py`, `app/services/{factory,pipeline_profile,grouped_source_validation,grouped_response_builder,temporal_resolver,temporal_eligibility,raw_span_validation}.py` (under LLM Service), `evaluation/four_module_{runner,scoring}.py`, `apps/api/src/extraction/{extraction-request,llm-client,llm-response}.ts`, `.github/workflows/ci.yml`.

Local-only commits, actual latest evaluation results, provider deployment settings and fresh holdout custody have not been independently verified in this document. No runtime implementation, test execution, live inference or repository modification was performed to prepare this standalone overview. The roadmap and contract amendments are target specifications; companion documents still need the authorized 06.1 batch.
