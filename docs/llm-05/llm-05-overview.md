# LLM-05 — Six-Module Extraction: Decision, Open Issues, Follow-ups & Timeline

**Project:** SE2026-T15 — Meeting Minutes Assistant  
**Component:** LLM Service  
**Task ID:** LLM-05  
**Priority / Complexity:** P1 / L (approved in roadmap R08; previous estimate P1/M)\
**Roadmap Mapping:** P07-01, P07-03, P07-04  
**Dependencies:** LLM-01, LLM-02, LLM-03, LLM-04 (shared temporal integration)  
**Document revision:** v10  
**Status:** Design and Roadmap Approved — Merged via PR #44; Technical Contracts and Implementation Pending\
**Design baseline:** `develop` @ `4e605d53da66b6dce8effdeee885fe377e308c21`  
**Final review repository snapshot:** `develop` @ `844894e7c48fb900fc271f41a9af4678a7fbe81e` (HEAD tại lần Final Consistency Review, không phải xác nhận HEAD mới nhất tại lần cập nhật tài liệu)  
**Decision record date:** 2026-12-09

R01–R08 were approved on December 9, 2026. PR #44 merged this design and the [approved implementation roadmap](llm-05-implementation-roadmap.md) into `develop`. The roadmap supersedes the earlier milestone and effort proposals in §§5.2 and 5.7. R04 adopts the P2-03 direction to defer optional cross-candidate evidence merging for LLM-05. The finding register remains a record of the original review.

> Đây là bản đặc tả thiết kế tổng hợp toàn bộ D01–D15 đã được chủ dự án phê duyệt trong cuộc trò chuyện (15/15 decisions, 120 rules/sub-decisions). Không phải báo cáo implementation hoặc nghiệm thu LLM-05. Bản v10 bổ sung Final Technical Clarification Register (FTCR, 7/7 P0 resolutions đã duyệt) tại §5.5; D01–D15 và 120 approved rules/sub-decisions được giữ nguyên văn. FTCR làm rõ precedence và technical invariants, không tạo D16 hoặc thay đổi public Contract. 10 P1 findings và 8 P2 findings được ghi nhận tại §5.6, chưa triển khai; roadmap ghi nhận hướng R04 cho P2-03 và giữ các P1 mở. Roadmap đã duyệt xác định phạm vi và milestone; các internal schema/interface details còn mở tại 05.1A. Việc duyệt thiết kế không đồng nghĩa cấp quyền sửa repository hoặc chạy live evaluation/chi tiêu API.

---

## 1. Overview

### 1.1. Background

LLM Service chuyển normalized transcript thành structured meeting artifacts. LLM-01 đã định nghĩa public Contract v1 cho sáu business modules; LLM-02 cung cấp FastAPI runtime; LLM-03 triển khai provider adapter, extraction và verification cho Meeting Summary và Action Items; LLM-04 bổ sung temporal resolution dựa trên evidence và calendar rules.

Chủ dự án xác nhận đã hoàn thành LLM-04. Tại revision được review, pipeline vẫn chỉ hỗ trợ runtime extraction cho `meeting_summary` và `action_items`. Public response schemas cho bốn module còn lại đã tồn tại, nhưng chưa được nối hoàn chỉnh vào extraction pipeline; `preflight.py` giới hạn supported modules và `response_builder.py` vẫn gán bốn module này bằng `None`.

LLM-05 mở rộng khả năng extraction từ hai module thành đầy đủ sáu module, đồng thời bảo toàn Contract v1 và các temporal policies đã duyệt của LLM-04.

### 1.2. Objective

- Bổ sung Decision Log, Open Issues, Follow-up Items và Timeline Events.
- Đảm bảo mỗi artifact đáp ứng định nghĩa nghiệp vụ riêng, có evidence và không tự suy diễn thông tin.
- Cho phép giao nhau hợp lệ giữa các module nhưng không tạo duplicate trong cùng module.
- Xử lý đúng trạng thái cuối cuộc họp, phạm vi, điều kiện và correction của từng artifact.
- Tái sử dụng TemporalResolver cho Action Items, Follow-up Items và Timeline Events; không thay đổi calendar grammar đã duyệt.
- Giữ nguyên public Contract v1 và tránh regression đối với hai module hiện có.
- Sử dụng Dependency-aware Grouped Extraction (3+3) theo D08: tối đa hai extraction stages và một shared verification pass; chỉ thực thi nhóm có requested modules.
- Chuẩn hóa modular prompts, group-specific candidates, compact hints và strict deterministic aggregation theo D09; mở rộng field-level/lifecycle/absence/temporal/relationship verification theo D10.
- Áp dụng failure policy D11: fail closed tại phạm vi nhỏ nhất an toàn, strict absence, fail-fast giữa các extraction stages, giữ ErrorEnvelope và không partial module success.
- D12: thêm immutable `SIX_MODULE_PROFILE` với versions đã duyệt, giữ temporal v2 và historical profiles; chỉ kích hoạt production default sau LLM-05.4 acceptance, bảo toàn evaluation provenance.
- D13: giữ DeepSeek V4.1 Flash 1017 qua OpenRouter, fixed configurable output budgets 8,192/8,192/12,288, temperature 0 và initial evaluation timeouts 90s/300s; đo per-stage usage/latency/cost và giữ complete transcript, historical settings, generation fingerprints. Các thông số khởi điểm cần xác nhận capability và acceptance trước production activation.

- D14: requirement-driven testing bằng pytest, real internal pipeline + fake provider, exhaustive 63 module subsets, historical temporal/profile regression, evidence/failure/security coverage và locked offline CI; mục tiêu 100/100 canonical temporal cases, chỉ activate sau D14/D15 acceptance.

- D15: six-module pilot gồm 16 historical regression + 6 new development + 6 fresh holdout scenarios; independent gold/review, per-module và end-to-end metrics, temporal/historical regression, four verifier probes, paired architecture comparison, 52 full requests / 152 planned generations và mandatory safety/quality/provenance gates. Live evaluation cần authorization riêng, chỉ activate sau D14/D15 acceptance.

- FTCR: mandatory lifecycle, original candidate accountability, self-contained core semantics, conservative relationships, controlled activation, frozen evaluation và expected outcomes được áp dụng xuyên suốt theo §5.5. Approval của resolution không phải evidence đã triển khai hoặc đã pass tests.

### 1.3. Expected Outcome

| Business module | Runtime tại baseline | Mục tiêu LLM-05 |
|---|---|---|
| `meeting_summary` | Supported | Retain / regression-safe |
| `action_items` | Supported | Retain / regression-safe |
| `decision_log` | Chưa hỗ trợ | Supported |
| `open_issues` | Chưa hỗ trợ | Supported |
| `follow_up_items` | Chưa hỗ trợ | Supported |
| `timeline_events` | Chưa hỗ trợ | Supported |

Request hợp lệ có thể yêu cầu từng module độc lập hoặc kết hợp nhiều module. Response giữ đủ sáu keys; module không được yêu cầu là `null`, list module thực sự không có artifact là `[]` theo Contract v1. Không công bố output thành công giả khi evidence không đạt yêu cầu.

## 2. Scope & Design Constraints

### 2.1. In Scope

- Business rules, extraction, evidence validation, safeguards và response building cho bốn module mới.
- Module boundaries, controlled multi-label classification, within-module deduplication và conflict handling.
- Áp dụng temporal policy hiện có cho Follow-up và Timeline, gồm dependency trigger, mixed target, orientation, correction và sorting.
- Shared temporal interface và evidence gate theo D06; hybrid deduplication và conflict safeguards theo D07, bảo toàn historical profiles và original claim identity.
- Grouped extraction theo D08, source-validated candidate hints giữa stages, hợp nhất candidates trong cùng request, một shared evidence verification và call-budget/timeout validation.
- Shared system prompt, group/module templates, typed group/aggregate schemas và stage-aware parsing theo D09.
- Một shared verifier với complete field/lifecycle/absence checks, temporal applicability, sparse relationships, exact verdict binding và deterministic safeguards theo D10.
- Failure isolation, lifecycle exclusion, strict module completeness/absence, cross-module conflict handling và error/timeout/retry/notification invariants theo D11.
- Profile/version compatibility, explicit factory/evaluation composition, stage provenance và historical reproducibility theo D12.
- Configurable stage-specific output budgets, bounded pilot evaluation envelope, effective generation settings, timeout compatibility và minimal per-stage telemetry theo D13; không thay đổi public metadata.
- D14: shared test harness, parameterized business/evidence/temporal/failure matrices, exhaustive module masks, independent expected values, compatibility/security tests và unified acceptance gates; live semantic evaluation tách khỏi CI.
- D15: versioned six-module pilot dataset/annotations, generalized scoring và historical-compatible regression, independent evidence review, fresh holdout, minimal evaluation-only diagnostics, Combined comparison, operational metrics và authorized acceptance protocol; giữ historical dataset/runner/scorer identities.
- Regression coverage cho Summary, Action Items và Temporal Resolution của LLM-04.
- Hoàn thiện hai acceptance subcases N09 (Follow-up trigger) và X13 còn defer từ LLM-04.4.

- Áp dụng 7 approved FTCR resolutions (§5.5) vào technical contracts, T01–T12 và G01–G11/EV-01–EV-16 hiện có. Không thêm framework riêng hoặc thay đổi các ngưỡng D14/D15.

### 2.2. Out of Scope

Theo architecture roadmap, không đưa các nội dung sau vào LLM-05: audio transcription/diarization, database persistence, Web Backend orchestration và UI; bounded schema repair và các phần hoàn thiện verifier tổng quát thuộc LLM-06; long-transcript windowing/aggregation thuộc LLM-07; reliability/cost/concurrency mở rộng thuộc LLM-08; gold benchmark tổng thể thuộc LLM-09.

Không cần xây dựng decision versioning, issue tracking system, scheduler, dependency execution engine hoặc calendar integration để đáp ứng D01–D15. Không bổ sung dynamic dependency graph, multi-agent orchestration, model routing, automatic fallback hoặc hard dependency giữa business modules. Không bổ sung Temporal Engine, Temporal Registry, embedding-based deduplication hoặc provider call riêng cho xử lý thời gian và duplicate. Không xây dựng dynamic Prompt Engine, dynamic candidate schema generation, exhaustive relationship graph hoặc LLM-based candidate rewriting. Không bổ sung partial module success, automatic retry, recovery agent, checkpoint persistence giữa groups, synthetic absence hoặc public error schema mới. Extended module-wide absence chưa được duyệt. Không thêm dynamic version registry, public profile selector/version negotiation, automatic profile downgrade hoặc production pipeline riêng cho Combined benchmark. Không bổ sung dynamic token allocation engine, adaptive reasoning controller, custom tokenizer subsystem, distributed caching engine hoặc cost analytics database ở D13; windowing thuộc LLM-07, cost/capacity management mở rộng thuộc LLM-08. D14 không thêm test framework, custom pytest plugin, full Cartesian product mọi factors, arbitrary coverage-percentage gate hoặc paid inference trong automated CI; full-scale load/capacity testing thuộc LLM-08. D15 không xây dựng full LLM-09 real-world benchmark, embedding matcher, paid LLM-as-judge, evaluation results database hoặc production raw logging; Combined chỉ là evaluation-only experiment, không production profile. LLM Service trích xuất thông tin được phát biểu, không thực thi công việc hoặc xác minh độc lập rằng sự kiện thực tế đã xảy ra.

### 2.3. Contract & Temporal Invariants

- Endpoint hiện có: `POST /v1/extractions`; public Contract v1 giữ nguyên.
- Artifact IDs là response-local, do service gán; source timestamp được dẫn xuất từ evidence hợp lệ theo quy tắc hiện có.
- Không tự bịa danh tính, trách nhiệm, ngày, rationale, alternatives, severity hoặc sự kiện.
- Temporal computation chỉ dùng `meeting.anchor_date` và `meeting.timezone`; không dùng server clock.
- Temporal evidence phải thuộc đúng target, request và transcript revision; temporal source IDs là subset của artifact source IDs.
- `exact_date` có ngày cụ thể; `date_range` có hai endpoint inclusive, `resolved_date=null`; `unresolved` có mọi date field bằng null. Range và unresolved yêu cầu temporal review.
- Không tạo resolution object khi không có temporal expression theo module-specific rules của D06: Follow-up pure dependency/missing target có parent resolution null; historical Action dependency-only raw due có thể giữ unresolved theo R12/N09 (không đồng nhất với missing raw due). Timeline chỉ nhận event có thông tin thời gian vì resolution của Timeline là bắt buộc. Đây là đồng bộ invariant với D06, không đổi grammar hoặc policy v2; P1-01 vẫn cần validation khi triển khai.
- Deduplication chỉ loại artifact khi có đủ căn cứ, không đổi original claim IDs hoặc tạo claim chưa verify; public IDs được sinh sau deduplication và sorting.
- Chỉ extract requested modules; mỗi nhóm không rỗng có một extraction call, sau đó đúng một shared verification call nếu pipeline tiếp tục thành công. Tối đa ba application-level provider calls trong mỗi request LLM-05; không có retry/repair call tự động trong phạm vi này.
- Group A candidates chỉ là unverified contextual hints sau source validation, không phải ground truth; Group B và verifier phải dựa trên transcript evidence.
- D09: strict group-local module masks, required nullable fields, deterministic six-module aggregation, giữ raw expression và original candidate identities; không tự sửa output.
- D10: exact verdict coverage cho mọi claim, strict relationship references, lifecycle gates, cited positive grounding; absence chỉ được xác nhận bằng supported absence check, không dựa vào filtered empty list.
- D11: fail closed tại phạm vi nhỏ nhất an toàn; chỉ nullify optional fields khi giữ đúng core semantics. Không partial module success. Chỉ original empty list với supported absence được trả `[]`; original nonempty list bị loại hết phải trả `502 UNVERIFIED_EVIDENCE`. Terminal failure dừng các stages còn lại; giữ public ErrorEnvelope, retryability, timeout, cancellation và notification isolation. Review flag không hợp thức hóa claim không có căn cứ.

- D12: chỉ dùng approved profile tuples; `SIX_MODULE_PROFILE` = (`extract-v1.2`, `candidate-v3`, `evidence-v1.5`, `v1.5`, `v2`). Giữ explicit stage-aware parser/verdict dispatch, historical bundles/semantics, same-provider/model invariant và public metadata v1; không fallback. Production default chỉ đổi sau acceptance; evaluation chọn profile explicit, bind actual runtime/generation/evaluation identity, không reuse responses sai provenance.
- D13: cùng configured model/provider trên mọi executed stage, `json_object` + strict parsing, fixed stage output budgets và temperature 0; giữ reasoning behavior tương thích baseline, không tự routing/retry/repair. Giữ complete transcript và exact claim coverage; fail closed khi vượt capacity hoặc truncated output. Initial evaluation settings phải được bind vào generation fingerprints; missing usage/cost không phải zero; không coi authorization budget là hard spending cap.

- D14: giữ historical expected behavior và explicit profiles, test public Contract v1 và effective settings tại đúng boundaries, tất cả mandatory offline gates phải pass; không coi fake-provider tests là bằng chứng semantic accuracy hoặc miễn nhiễm prompt injection.

- D15: freeze reviewed gold/rubric/configuration trước holdout; không gửi gold vào model, không coi pending/N/A là pass, không che undelivered artifacts do failed requests. Preserve historical evaluations; independent review và zero-unsafe-publication gates cùng per-module quality thresholds bắt buộc trước activation. Evaluation-only probes không thay đổi D08 call budget của production requests; không cấp quyền live inference từ approval thiết kế.

**FTCR precedence (approved; details at §5.5):**

- P0-01/P0-03: Mandatory core và applicable mandatory lifecycle phải supported; core tự chứa material conditions/scope. Không publish uncertain active state hoặc xóa essential qualifier bằng review flag/nullification.
- P0-02/P0-04: SIX_MODULE phải account cho mọi original candidate bằng minimal immutable disposition và direct verified representative mapping; không transitive/destructive merge, không chọn winner tùy ý. Giữ historical cardinality/error semantics. Recompute và validate trước public ID assignment.
- P0-05/P0-06/P0-07: Explicit historical composition; frozen release candidate + effective settings; tách exploratory/final runs và pre-call fingerprint/observed metadata; freeze expected outcomes, giữ 28/28 clean completion, chỉ activate sau G01–G11 và project approval. Không re-label safe rejection thành clean success.

---

## 3. Approved Design Decisions

### D01 — Controlled Multi-label Classification

**Status: Approved** · **Priority: P0**

**Problem:** Exclusive classification làm mất thông tin ở các module khác; unrestricted multi-label dễ tạo artifact không tồn tại. Controlled multi-label cân bằng completeness và precision bằng cách đánh giá độc lập ý nghĩa nghiệp vụ của từng artifact.

**Approved rules:**

1. Cho phép một phát biểu tạo artifact trong nhiều business modules.
2. Mỗi artifact phải độc lập đáp ứng định nghĩa nghiệp vụ của module.
3. Không tự động sao chép artifact sang module khác.
4. Không tạo duplicate của cùng một artifact trong cùng module.
5. Cho phép các module sử dụng chung source evidence.
6. Đảm bảo tính nhất quán temporal giữa các module khi cùng đề cập một mốc thời gian.
7. Mỗi module có thể được yêu cầu và thực thi độc lập.
8. Không thay đổi public Contract v1.

| Module | Ý nghĩa nghiệp vụ |
|---|---|
| Meeting Summary | Tổng hợp nội dung thảo luận quan trọng |
| Action Items | Công việc được giao hoặc cam kết |
| Decision Log | Lựa chọn đã chốt |
| Open Issues | Vấn đề chưa được giải quyết |
| Follow-up Items | Bước theo dõi, điều phối hoặc xem xét lại |
| Timeline Events | Sự kiện và mốc thời gian của dự án |

**Example:** “Thứ Sáu Nam sẽ hoàn thành API spec.” có thể tạo Action Item (trách nhiệm của Nam) và Timeline Event (deadline API spec). Không tự tạo Decision hoặc Follow-up nếu transcript không xác lập chúng. Nếu phát biểu lặp lại ba lần, chỉ tạo một artifact tương ứng trong mỗi module.

**Acceptance:** Module subset độc lập; overlap đúng nghiệp vụ; source sharing hợp lệ; không duplicate trong cùng module; không xung đột ngày của cùng một mốc thời gian.

### D02 — Decision Log

**Status: Approved** · **Target module:** `decision_log` · **ID prefix:** `DEC-`

**Objective:** Ghi nhận lựa chọn đã được thống nhất hoặc được quyết định bởi người có thẩm quyền có căn cứ, còn hiệu lực tại cuối cuộc họp.

**Public schema (existing):** `id`, `decision`, `rationale`, `alternatives_considered`, `source_timestamp`, `source_segment_ids`, `needs_review`, `review_reasons`. Hai field rationale/alternatives là nullable; không thêm status, version hoặc authority vào public schema.

| ID | Decision | Approved rule |
|---|---|---|
| D02.1 | Decision Qualification | Semantic classification dựa trên evidence về lựa chọn đã chốt. |
| D02.2 | Decision Authority | Consensus hoặc authority được xác lập trong transcript; không suy đoán quyền hạn. |
| D02.3 | Decision Lifecycle | Chỉ giữ quyết định còn hiệu lực tại cuối cuộc họp; không dùng last-statement-wins. |
| D02.4 | Conditional & Temporary Decisions | Cho phép quyết định có điều kiện và tạm thời; giữ nguyên condition và scope. |
| D02.5 | Conflict Resolution | Phân biệt correction, khác phạm vi và mâu thuẫn chưa giải quyết. |
| D02.6 | Rationale & Alternatives | Chỉ trích xuất thông tin được evidence hỗ trợ; nullable nếu không có. |
| D02.7 | Evidence & Timestamp | Field-level verification; giữ timestamp derivation hiện có. |
| D02.8 | Deduplication | Một artifact cho mỗi quyết định nghiệp vụ còn hiệu lực trong cùng phạm vi. |

**Business rules & rationale:** Participant metadata hiện có `id`, `display_name`, `speaker_ids`, không có authority field. Vì vậy không mặc định người nói cuối cùng hoặc người chủ trì có quyền quyết định. Proposal, ý kiến cá nhân, giả định và tranh luận chưa kết luận không phải Decision. Một quyết định phủ định, tạm thời hoặc có điều kiện vẫn hợp lệ nếu đã được chốt; giữ đủ qualifier trong `decision`.

Chỉ thay quyết định cũ khi evidence chứng minh correction/supersession cùng phạm vi. Hai quyết định cho local development và production có thể cùng tồn tại. Nếu trạng thái còn hiệu lực mâu thuẫn, mandatory active-state claim phải supported trước publication. Theo P0-01 (§5.5), core supported không đủ để giữ một Decision có active state uncertain/unsupported; loại artifact và áp dụng Strict Absence nếu cần. Review chỉ dùng cho uncertainty an toàn sau khi mandatory gates pass; Summary (nếu requested) có thể phản ánh bất đồng được evidence hỗ trợ. Rationale và alternatives phải liên quan đúng quyết định, không bổ sung từ kiến thức model. Thiếu chúng không tự động buộc review.

| Transcript | Expected result |
|---|---|
| “Tôi đề xuất dùng Redis.” | Không phải Decision |
| “Cả nhóm thống nhất dùng Redis cho MVP.” | Decision, giữ scope MVP |
| “Backend team giao Quang quyền chọn framework. Quang quyết định dùng NestJS.” | Decision có authority evidence |
| “Chốt MongoDB. Sau đó cả nhóm thống nhất chuyển sang PostgreSQL.” | Chỉ giữ PostgreSQL |
| “Chốt PostgreSQL. Nam nói vẫn thích MongoDB.” | Giữ PostgreSQL |
| “Nếu vượt ngân sách thì chuyển model miễn phí” — đã thống nhất | Giữ đầy đủ điều kiện |
| “Chốt PostgreSQL”, không nêu lý do hay phương án khác | `rationale=null`, `alternatives_considered=null` |

**Validation:** Verify decision, rationale và alternatives độc lập; evidence phải chứng minh trạng thái đã chốt, không chỉ proposal. Timestamp dẫn xuất theo quy tắc hiện có. Không dùng review flag để hợp thức hóa quyết định không tồn tại.

### D03 — Open Issues / Unresolved Questions

**Status: Approved** · **Target module:** `open_issues` · **ID prefix:** `ISS-`

**Objective:** Ghi nhận câu hỏi, blocker, uncertainty hoặc bất đồng có ý nghĩa nghiệp vụ và còn tồn đọng tại cuối cuộc họp.

**Public schema (existing):** `id`, `issue_or_question`, `raised_by`, `blocker_severity`, `status`, `source_timestamp`, `source_segment_ids`, `needs_review`, `review_reasons`. `raised_by` nullable; severity là `High | Medium | Low | null`; status luôn `Unresolved`.

| ID | Decision | Approved rule |
|---|---|---|
| D03.1 | Issue Qualification | Semantic classification dựa trên evidence về câu hỏi, blocker, uncertainty hoặc bất đồng thực sự còn unresolved. |
| D03.2 | Issue Lifecycle | Chỉ giữ vấn đề còn tồn đọng tại cuối cuộc họp; public status luôn là Unresolved. |
| D03.3 | Resolution Criteria | Phân biệt có phương án, có người xử lý và đã giải quyết; đánh giá theo bản chất từng issue. |
| D03.4 | Partial, Reopened & Deferred Issues | Giữ phần unresolved, nhận diện vấn đề mở lại hoặc trì hoãn, bảo toàn scope và không dùng last-statement-wins. |
| D03.5 | Raised-by Attribution | Dựa trên participant mapping hoặc transcript; ưu tiên người đầu tiên được xác nhận nêu vấn đề; null và review nếu chưa rõ. |
| D03.6 | Blocker Severity | Chỉ gán High/Medium/Low khi có evidence rõ ràng; không tự suy luận severity, chưa xây dựng rubric. |
| D03.7 | Evidence & Review Policy | Field-level verification, kiểm chứng unresolved state trên toàn transcript, giữ timestamp derivation và fail-closed policy. |
| D03.8 | Deduplication & Module Overlap | Một artifact cho mỗi vấn đề còn tồn đọng trong cùng phạm vi; controlled multi-label theo D01. |

**Business rules & rationale:** Một câu hỏi lựa chọn công nghệ có thể được giải quyết khi nhóm đã thống nhất lựa chọn; một lỗi vận hành không mặc nhiên được giải quyết chỉ vì nhóm đã chọn giải pháp. Không đồng nhất người nêu vấn đề với người được giao xử lý. Không đồng nhất severity với urgency hoặc priority. Không tự suy ra severity High chỉ vì có từ blocker. Thiếu severity trả null, không bắt buộc review chỉ vì thiếu severity.

| Transcript | Expected result |
|---|---|
| “API timeout, chưa biết nguyên nhân. Nam sẽ điều tra.” | Open Issue + Action Item; issue vẫn unresolved |
| “Chọn PostgreSQL hay MongoDB? Cả nhóm chốt PostgreSQL.” | Không còn issue lựa chọn database; có Decision |
| “Đã chọn Redis để xử lý timeout.” | Issue timeout vẫn có thể tồn tại nếu chưa được xác nhận khắc phục |
| “Đã sửa MP3; WAV vẫn lỗi.” | Chỉ giữ issue WAV |
| “Đã sửa timeout, nhưng load test cho thấy lỗi xuất hiện lại.” | Giữ reopened issue |
| “Chưa chốt PDF export, sprint sau xem lại.” | Open Issue + Follow-up; Decision trì hoãn nếu có evidence đã thống nhất |
| Nam nêu lỗi, Minh được giao xử lý | `raised_by=Nam`, không phải Minh |
| “Đây là blocker”, không xác định mức độ | `blocker_severity=null` |

**Validation:** Verify core issue, unresolved state và các optional claims (raised_by/severity). Đọc toàn transcript để xác định resolution hoặc reopening. Danh tính chưa xác định giữ null và review phù hợp; optional claim không được phép làm sai core issue. Không tự mở issue từ kiến thức kỹ thuật bên ngoài transcript.

**FTCR clarification (approved; §5.5):** P0-01/P0-03: unresolved state là mandatory gate; core phải giữ scope còn unresolved sau partial resolution. Không publish issue với state uncertain.

### D04 — Follow-up Items

**Status: Approved** · **Target module:** `follow_up_items` · **ID prefix:** `FLW-`

**Objective:** Ghi nhận hoạt động theo dõi, review, coordination, checkpoint hoặc nội dung cần quay lại xử lý đã được xác lập và còn hiệu lực.

**Public schema (existing):** `id`, `item`, `responsible_party`, `target_trigger_or_date`, `target_temporal_resolution`, `source_timestamp`, `source_segment_ids`, `needs_review`, `review_reasons`. Responsible party, raw target và temporal resolution đều nullable theo Contract v1.

| ID | Decision | Approved rule |
|---|---|---|
| D04.1 | Follow-up Qualification | Semantic classification dựa trên hoạt động theo dõi, review, điều phối hoặc dependency đã được xác lập. |
| D04.2 | Module Boundaries | Phân biệt Follow-up với Action Item và Open Issue theo mục đích nghiệp vụ; controlled multi-label theo D01. |
| D04.3 | Responsible Party | Cho phép cá nhân, nhóm hoặc vai trò có evidence; không mặc định người nói là người phụ trách; null và review nếu chưa rõ. |
| D04.4 | Temporal vs Dependency Trigger | Phân biệt exact date, range, unresolved, pure dependency trigger và missing target; tuân thủ R12 và R15. |
| D04.5 | Conditional & Mixed Targets | Giữ nguyên condition và trigger; tách temporal expression nội bộ, chỉ resolve ngày thực sự thuộc Follow-up sau evidence gate. |
| D04.6 | Follow-up Lifecycle | Chỉ giữ Follow-up còn hiệu lực và chưa hoàn thành tại cuối cuộc họp; xử lý correction, cancellation và rescheduling có evidence. |
| D04.7 | Evidence & Review Policy | Field-level verification, kiểm chứng active state, responsible party, condition và temporal claims; giữ fail-closed policy. |
| D04.8 | Deduplication & Consistency | Một artifact cho mỗi checkpoint nghiệp vụ; dùng chung TemporalResolver và đảm bảo temporal consistency giữa các module. |

**Business rules & rationale:** Action Item hướng tới công việc/deliverable; Follow-up hướng tới checkpoint và coordination; Open Issue mô tả vấn đề hiện tại. Không phân loại chỉ vì có từ review, owner hay deadline. Không tự tạo Follow-up từ một issue, decision hoặc action. Responsible party có thể là cá nhân, nhóm hoặc vai trò đã được xác nhận; dependency provider không mặc nhiên là người phụ trách. Không đóng Follow-up chỉ vì dependency đã xảy ra hoặc ngày đã qua theo server clock.

**Temporal behavior** (anchor `2026-12-07`, timezone `Asia/Ho_Chi_Minh`; giả định claim đủ điều kiện verification):

| Target spoken in transcript | `target_trigger_or_date` | `target_temporal_resolution` |
|---|---|---|
| “Thứ Sáu” | Raw phrase | exact_date: 2026-12-11 |
| “Tuần sau” | Raw phrase | date_range: 2026-12-14..2026-12-20 |
| “Sau khi có dữ liệu” | Raw trigger | null |
| Không nêu target | null | null |
| “Ngày 15”, không có tháng/năm/context | Raw phrase | unresolved |
| “Tuần sau, sau khi có dữ liệu” | Giữ cả ngày và trigger | date_range nếu phần ngày thực sự thuộc Follow-up |
| “Nếu QA gửi dữ liệu trước 2026-12-15” | Giữ condition | null nếu ngày chỉ thuộc dependency, không phải ngày Follow-up |
| “Review vào 2026-12-15 nếu có đủ dữ liệu” | Giữ ngày và condition | exact_date chỉ khi temporal claim supported; không xác nhận condition đã xảy ra |

Missing target và pure dependency trigger không phải temporal failure. Uncertain temporal claim không được exact-resolve. Không bỏ điều kiện nếu việc đó làm thay đổi ý nghĩa core plan. Không chạy resolver trên toàn bộ raw mixed target hoặc quét một ISO substring tùy ý.

**Lifecycle examples:** Lịch review đã chốt bị đổi sang thứ Hai thì chỉ giữ lịch mới; đề xuất đổi lịch chưa được chấp nhận không làm mất lịch cũ; Follow-up bị hủy hoặc đã hoàn thành không xuất. Dependency hoàn thành nhưng review chưa diễn ra thì Follow-up vẫn pending.

**Validation:** Verify item, active state, responsibility, target/condition và temporal context. Giữ raw target hợp lệ; không tự sửa ngày hoặc owner bằng phỏng đoán. Hoàn thiện N09 Follow-up subcase và X13 bằng output integration tests, không chỉ resolver unit tests.

**FTCR clarification (approved; §5.5):** P0-01/P0-03: active pending state phải supported; core giữ material condition/scope, không xóa raw target nếu làm mất qualifier; drop nếu không thể nullify an toàn.

### D05 — Timeline Events

**Status: Approved** · **Target module:** `timeline_events` · **ID prefix:** `EVT-`

**Objective:** Trích xuất sự kiện, milestone, deadline và checkpoint dự án có thông tin thời gian, sắp xếp theo ngày sự kiện thay vì audio playback timestamp.

**Public schema (existing):** `id`, `event`, `event_type`, `resolved_date`, `raw_statement`, `temporal_resolution`, `source_timestamp`, `source_segment_ids`, `needs_review`, `review_reasons`. `resolved_date` nullable; `raw_statement` và `temporal_resolution` bắt buộc. `resolved_date` phải bằng ngày exact trong resolution hoặc null nếu range/unresolved.

| ID | Decision | Approved rule |
|---|---|---|
| D05.1 | Event Qualification | Semantic classification dựa trên sự kiện dự án có ý nghĩa, có evidence và thông tin thời gian; không tự tạo Meeting Anchor. |
| D05.2 | Timeline Scope & Overlap | Bao gồm các deadline, milestone và checkpoint dự án hợp lệ; controlled multi-label theo D01; module hoạt động độc lập. |
| D05.3 | Temporal Orientation | Cho phép sự kiện quá khứ, hiện tại và tương lai có evidence; giữ nguyên temporal orientation và grammar policy của LLM-04. |
| D05.4 | Event Type Classification | Một event có một event_type phù hợp nhất; ưu tiên ngữ nghĩa cụ thể, không mở rộng public enum hoặc tạo duplicate. |
| D05.5 | Temporal & Conditional Events | Chỉ nhận event có thông tin thời gian; phân biệt missing, unresolved, range, exact date và dependency; bảo toàn condition. |
| D05.6 | Event Lifecycle | Giữ sự kiện đã xảy ra hoặc lịch còn hiệu lực; xử lý cancellation, rescheduling và correction có evidence; không dùng last-statement-wins. |
| D05.7 | Evidence & Review Policy | Field-level verification cho event, event type, raw statement, temporal context và condition; giữ fail-closed policy. |
| D05.8 | Sorting, Deduplication & Consistency | Sort theo exact date hoặc range start, unresolved cuối; ID sau sorting; không duplicate và dùng chung TemporalResolver. |

**Business rules & rationale:** Không tự tạo Meeting Anchor từ metadata; không thu thập mọi ngày được nhắc đến ngoài phạm vi dự án. Đưa các deadline dự án hợp lệ vào Timeline, không áp dụng ngưỡng quan trọng tự suy luận. Một sự kiện đã thực sự diễn ra có thể xuất hiện dù Follow-up tương ứng đã hoàn thành. Kế hoạch bị hủy hoặc lịch cũ đã bị thay thế không xuất. Không gộp các lần diễn ra khác nhau chỉ vì giống tên hoặc trùng ngày.

| `event_type` | Meaning | Example |
|---|---|---|
| `milestone` | Mốc tiến độ | Hoàn thành tích hợp Backend |
| `deadline` | Hạn cuối | Hạn nộp báo cáo |
| `demo` | Trình diễn | Demo MVP |
| `release` | Phát hành | Release v1.0 |
| `review` | Đánh giá | Architecture review |
| `other` | Event dự án hợp lệ ngoài các loại trên | Kick-off meeting |

Một buổi demo được gọi là milestone vẫn chỉ có một event loại `demo`. “Release ngày X” khác “hạn cuối phải release ngày X”: chọn type theo ngữ nghĩa, không theo keyword. `other` không phải fallback để hợp thức hóa event không có evidence.

| Transcript (anchor 2026-12-07) | Expected result |
|---|---|
| “Hôm qua hoàn thành Backend.” | milestone, exact_date 2026-12-06 |
| “Hôm nay bắt đầu integration.” | milestone, exact_date 2026-12-07 |
| “Thứ Sáu demo MVP.” | demo, exact_date 2026-12-11 nếu là lịch đã xác lập |
| “Tuần sau deploy.” | date_range 2026-12-14..2026-12-20; parent resolved_date null |
| “Thứ Sáu tuần trước đã demo.” | unresolved theo grammar hiện hành, không tự đổi thành ngày tương lai |
| “Ngày 15 demo”, không có context tháng/năm | unresolved nếu event có evidence |
| “Sau khi QA hoàn thành testing sẽ release.” | Không tạo Timeline Event cho release vì chỉ có dependency |
| “Chốt release thứ Sáu nếu QA hoàn thành testing.” | Giữ condition; resolve chỉ khi evidence gate xác nhận đúng event date |
| “Có lẽ thứ Sáu nên demo”, chưa chốt | Không tạo event đã xác lập |

**Raw evidence:** `raw_statement` phải là phát biểu nguyên văn có evidence. Internal temporal expression là phần thời gian của event, không phải toàn bộ `raw_statement`. Verify event existence/state, type, raw statement, condition và temporal claims. Nếu không còn evidence thời gian hợp lệ, không tạo resolution giả để đáp ứng required schema.

**Sorting:** Sort theo ngày exact hoặc ngày bắt đầu range tăng dần; tie-break bằng source timestamp, unresolved đứng sau tất cả events có ngày. Service gán ID sau sorting và deduplication. Cùng target và cùng mốc thời gian giữa Timeline/Action/Follow-up phải nhất quán; deadline của một task và ngày review task không mặc nhiên là cùng mốc.

**FTCR clarification (approved; §5.5):** P0-01/P0-03/P0-04: event qualification/state và core phải supported; giữ điều kiện/scope, không dùng relationship để suy diễn ngày hoặc chọn winner.

### D06 — Shared Temporal Resolution

**Status: Approved** · **Scope:** Shared foundation and integration for `action_items`, `follow_up_items`, `timeline_events` · **Temporal policy:** v2 (LLM-04)

**Objective:** Tổng quát hóa temporal integration hiện tại để ba module dùng chung evidence gate, context preparation và TemporalResolver, không viết lại calendar arithmetic và không thay đổi Contract v1.

| ID | Decision | Approved rule |
|---|---|---|
| D06.1 | Preserve TemporalResolver & Policy | Tái sử dụng TemporalResolver, temporal grammar, public TemporalResolution và toàn bộ R01–R18; không thiết kế lại calendar arithmetic. |
| D06.2 | Shared Temporal Interface | Tổng quát hóa temporal processing bằng shared function và adapter mỏng cho từng module; giữ tương thích Action Items. |
| D06.3 | Temporal Input Normalization | Tách raw statement, temporal expression và dependency trigger; không tự tính ngày trong LLM; áp dụng module-specific null/unresolved semantics. |
| D06.4 | Verified Temporal Context | Tái sử dụng context models hiện tại; chỉ dùng context được xác minh, bind đúng request, revision, target và claim. |
| D06.5 | Shared Temporal Evidence Gate | Chỉ resolve temporal claim supported và eligible; bảo toàn orientation, reference, modality, correction, negation và fail-closed policy. |
| D06.6 | Cross-module Consistency | Dùng chung resolver và policy; đảm bảo nhất quán cho cùng mốc thời gian; không sao chép context hoặc ghi đè ngày giữa các module. |
| D06.7 | Invariants & Backward Compatibility | Bảo toàn provenance, recomputation, strict validation và hành vi các pipeline profiles của LLM-03/04. |
| D06.8 | Testing & Acceptance | Tái sử dụng temporal regression suite, bổ sung parameterized integration tests và hoàn thành N09, X13 từ LLM-04.4. |

**Current state:** `TemporalResolver` và `TemporalInput` đã độc lập với business module. Điểm phụ thuộc Action Items nằm trong `resolve_verified_deadline()`, `prepare_temporal_context()`, temporal claim recognition trong `temporal_eligibility.py` và `validation_models.py`, cùng evidence renderer, safeguards và profile checks. `ResponseBuilder` hiện kiểm tra resolver identity, validated invariants và recompute state bằng cùng processor. Không được bỏ những kiểm tra này khi mở rộng pipeline.

**Approved architecture direction:** Giữ resolver, grammar và public temporal models. Mỗi module có adapter mỏng để lấy temporal claim, target và context từ source-validated/evidence-verified state. Shared function thực hiện evidence gate, context preparation, eligibility và calendar resolution. Module-specific safeguards quyết định cách giữ raw field, condition, resolution và review flags trong output.

```text
Extraction → Source validation → Semantic evidence verification
    |
    +-- Action adapter
    +-- Follow-up adapter
    +-- Timeline adapter
              |
              v
      Shared temporal processing
      - Claim identity / provenance
      - Verdict and semantic eligibility
      - VerifiedTemporalContext (if required)
      - Existing TemporalInput / TemporalResolver
              |
              v
      Module-specific safeguards
              |
              v
      Invariant validation / deterministic recomputation
              |
              v
      ResponseBuilder → Contract v1
```

Tên hàm shared, kiểu reference và cách tổ chức adapter là chi tiết implementation chưa khóa. Có thể giữ `resolve_verified_deadline()` làm wrapper tương thích. Không tạo resolver subclass riêng cho từng module, temporal registry hoặc context database. Decision Log và Open Issues không cần calendar resolver.

**Temporal rules retained:** R01–R18 là policy chuẩn, bao gồm ISO và natural dates, weekday, week/month ranges, partial dates, invalid dates, ambiguity/conflicts, dependency/conditions, negation, correction, missing expressions, civil-date/timezone, relative offsets và explicit ranges. Không thêm grammar mới chỉ để một expression chưa hỗ trợ có thể resolve. Ví dụ "thứ Sáu tuần trước" chưa được grammar hiện tại hỗ trợ đầy đủ nên vẫn unresolved.

**Input and output semantics:**

| Module | Public raw field | Internal expression / public resolution |
|---|---|---|
| Action Items | `raw_due_expression` | Expression deadline có evidence; `due_date_resolution` |
| Follow-up Items | `target_trigger_or_date` | Tách calendar expression khỏi condition/trigger; `target_temporal_resolution` |
| Timeline Events | `raw_statement` | Trích phần thời gian thuộc event từ raw statement; `temporal_resolution` bắt buộc |

| Situation | Expected behavior |
|---|---|
| Không có temporal expression | Action/Follow-up resolution null; Timeline không đủ điều kiện tạo event |
| Pure dependency trigger | Follow-up giữ trigger, resolution null; Timeline không tạo event chỉ từ trigger |
| Trigger bị đưa vào Action deadline | Giữ safeguard R12 của LLM-04 theo verdict, không biến trigger thành ngày |
| Mixed date + dependency | Giữ condition; chỉ resolve expression thực sự thuộc target |
| Supported + eligible + valid date | `exact_date` |
| Supported + eligible + valid range | `date_range`; giữ đủ endpoints và review |
| Supported nhưng thiếu context, grammar không hỗ trợ hoặc ngày invalid | `unresolved`; không tự sửa |
| Uncertain temporal claim có thể giữ an toàn | `unresolved` và review; không exact-resolve |
| Unsupported temporal claim | Loại claim và xử lý theo module; không tự tìm ngày thay thế |
| Sai provenance hoặc thiếu metadata bắt buộc | Fail closed theo validation policy hiện có |

**Verified context:** Tái sử dụng `TemporalContextCandidate`, `VerifiedTemporalContext` và `PreparedTemporalContext` khi phù hợp. Candidate context chưa phải verified context; chỉ sử dụng khi core claim, temporal expression và context có đủ evidence và verdict thích hợp. Context bind với `request_id`, `transcript_revision_id`, `target_id`, `temporal_claim_id`, `context_claim_id`. Context thiếu hoặc mâu thuẫn không đủ điều kiện bổ sung ngày. Metadata mang nhãn verified nhưng sai identity phải bị từ chối. Nếu dùng context, temporal sources là union của expression/context evidence, unique, đúng thứ tự transcript và subset của artifact sources; không fallback toàn bộ artifact evidence.

| Transcript / situation (anchor 2026-12-07) | Expected result |
|---|---|
| "Thứ Sáu" cho deadline, review hoặc demo đã xác lập | 2026-12-11 với future orientation và evidence hợp lệ |
| "Tuần sau" | 2026-12-14..2026-12-20 |
| "Cuối tháng" | 2026-12-27..2026-12-31 |
| "Hôm qua đã hoàn thành Backend" | 2026-12-06 với past orientation |
| "Ngày 15 demo", không có tháng/năm đã verify | unresolved |
| "Demo trong tháng 12 năm 2026"; sau đó "chốt ngày 15" cho cùng demo | 2026-12-15 nếu context cùng target được xác minh |
| Tháng/năm thuộc deadline báo cáo, không thuộc demo | Không dùng context đó cho demo |
| "Nếu QA xong trước 2026-12-15 thì release" | Không gán ngày release là 2026-12-15 |
| Lịch demo ngày 15 đã bị bác bỏ | Không resolve ngày bị bác bỏ |

**Consistency & compatibility:** Cùng verified expression, reference, orientation, context, anchor, timezone và policy phải cho cùng kết quả. Cùng resolver không đủ để tự động đảm bảo LLM trích đúng cùng mốc; cần kiểm chứng scope, temporal role và correction. Không copy resolution hay verified context từ module khác; mỗi target có binding riêng dù chia sẻ source evidence. Nếu có conflict thực sự, áp dụng D07 và failure policy D11 (approved). Giữ nguyên hành vi `LEGACY_PROFILE` và `TEMPORAL_PROFILE`; D10 đã chốt extended verdict architecture và explicit temporal claim types; D12 đã chốt `SIX_MODULE_PROFILE` với `candidate-v3`, `evidence-v1.5`, verdict `v1.5` và temporal policy `v2`. Mở rộng claim type recognition có kiểm soát, không đơn giản bỏ version/identity checks.

**Acceptance:** Tái sử dụng toàn bộ temporal regression suite; parameterize exact/range/unresolved, missing target, dependency, mixed target, orientation, partial dates và correction cho ba module. Test context sai target/revision, unsupported/uncertain verdicts, evidence subset, tampered state, recomputation và cross-module consistency. Theo report LLM-04.4, 98/100 matrix cases đã Passed, 2 Deferred (N09 Follow-up subcase; X13). N09 due-date subcase đã pass; chỉ đóng hai deferred cases sau khi Follow-up API integration chứng minh raw dependency được giữ và parent temporal resolution bằng null. Không cần sửa resolver để trả null cho non-date trigger.

**FTCR clarification (approved; §5.5):** P0-03/P0-04: shared temporal adapters chỉ xử lý claim đủ gate, không tước bỏ material qualifier hoặc copy date; conflict chỉ có safe transformation đã verify hoặc fail closed.

### D07 — Deduplication & Conflict Resolution

**Status: Approved** · **Scope:** Within-request processing across six business modules · **Contract:** v1 unchanged

**Objective:** Giảm duplicate mà không làm mất artifacts khác biệt, xử lý correction và conflict dựa trên evidence, bảo toàn original claim identities và provenance. Không thêm embedding model, provider call hoặc deduplication engine riêng.

| ID | Decision | Approved rule |
|---|---|---|
| D07.1 | Business Artifact Identity | Xác định identity theo đối tượng, nội dung, mục đích, phạm vi và lần thực hiện; không dùng text similarity, owner hoặc ngày làm tiêu chí duy nhất. |
| D07.2 | Relationship Classification | Phân biệt duplicate, overlap, correction, conflict và distinct artifacts; bảo toàn controlled multi-label theo D01. |
| D07.3 | Hybrid Deduplication | Kết hợp extraction prompt, shared evidence verification và deterministic safeguards; không thêm provider call hoặc embedding model. |
| D07.4 | Evidence-preserving Consolidation | Ưu tiên tổng hợp trước verification; sau verification chỉ chọn đại diện hoặc hợp nhất evidence an toàn, không tạo claim mới hay làm sai lệch provenance. |
| D07.5 | Intra-module Conflict Resolution | Giải quyết mâu thuẫn dựa trên evidence và module semantics; không dùng last-statement-wins, majority voting hoặc confidence để tự quyết định. |
| D07.6 | Cross-module Conflict Resolution | Kiểm tra nhất quán khi cùng target, scope và temporal role; không ưu tiên tùy ý module nào, không sao chép hoặc ghi đè ngày. |
| D07.7 | Pipeline Placement & Scope | Deduplicate trước sorting và public ID assignment; bảo toàn original claim identities, invariants và historical profiles; cross-window aggregation thuộc LLM-07. |
| D07.8 | Testing & Acceptance | Kiểm thử duplicate, false merge, correction, conflict, evidence binding và regression; không destructive merge khi chưa đủ căn cứ. |

**Current state:** `source_validation.py` và `validation_models.py` đã kiểm tra duplicate source IDs/claim IDs, request/revision binding, source order và candidate-to-claim correspondence. Đây là structural uniqueness, không phải semantic artifact deduplication. Evidence prompt v1.4 cho phép dùng toàn transcript để xét chronology, corrections, contradictions và qualifications nhưng uncited segments không được thay thế positive grounding trong cited evidence. `ValidatedExtraction` hiện yêu cầu retained Actions tương ứng với supported candidates; mở rộng deduplication cần giải thích và kiểm chứng mọi candidate được loại, không bỏ cardinality/invariant checks.

**Business identity criteria** (semantic criteria, không phải global primary keys):

| Module | Identity criteria |
|---|---|
| Meeting Summary | Key topic và phạm vi thảo luận |
| Action Items | Công việc, đối tượng, phạm vi, lần thực hiện |
| Decision Log | Lựa chọn, đối tượng và phạm vi áp dụng |
| Open Issues | Vấn đề, đối tượng và nội dung chưa được giải quyết |
| Follow-up Items | Đối tượng theo dõi, mục đích và checkpoint |
| Timeline Events | Sự kiện, đối tượng, phạm vi, lần diễn ra và temporal role |

Owner, date, type và text similarity không đủ để kết luận hai artifacts giống hoặc khác nhau. Owner/date có thể thay đổi trên cùng một target; hai tasks có cùng owner/date vẫn có thể khác nhau.

| Relationship | Example | Expected behavior |
|---|---|---|
| Duplicate | "Triển khai API xác thực" / "Xây dựng authentication API" cho cùng task | Một artifact |
| Overlap | Action nộp báo cáo / Timeline deadline báo cáo | Giữ cả hai nếu độc lập đáp ứng module semantics |
| Correction | Demo thứ Sáu / đã chốt chuyển sang thứ Hai | Chỉ giữ lịch còn hiệu lực |
| Conflict | Hai ngày demo khác nhau, chưa xác nhận | Không tự chọn ngày; unresolved/review nếu core hợp lệ |
| Distinct | Authentication API / Authorization API | Giữ riêng |

**Hybrid deduplication:** Extraction prompt consolidate những lần nhắc lại cùng business artifact trước verification. Shared verifier kiểm chứng core, fields, lifecycle và relationship/correction cần thiết trong cùng pass. Deterministic safeguards chỉ loại duplicate có căn cứ chắc chắn, không tự suy ra semantic equivalence từ fuzzy text matching. Nếu chưa đủ căn cứ, không destructive merge. Không nhân rộng thành mọi cặp artifact cần một LLM call hoặc xây dựng semantic similarity threshold.

**Evidence-preserving consolidation:** Trước verification, model có thể tổng hợp các phát biểu liên quan thành một candidate có đủ evidence, sau đó verify từng field. Sau verification, ưu tiên chọn một representative đã được xác minh, nullify unsupported optional fields theo policy và chỉ hợp nhất source evidence khi không làm thay đổi claim binding hoặc tạo nội dung chưa được kiểm chứng. Không nối text để tạo claim mới, không lấy rationale/owner/date/context của artifact khác để tự hoàn thiện representative. Không union source IDs mù quáng.

Ví dụ: hai candidates cùng quyết định PostgreSQL, một có rationale và một có alternative. Ưu tiên extraction tạo candidate chứa cả hai fields trước verification. Nếu đã qua verification riêng, không tự ghép hai fields thành một artifact mới chưa có provenance tương ứng. Chọn representative có core supported, giữ đúng scope/condition/state và nhiều thông tin được verify hơn; nếu tương đương có thể tie-break theo source timestamp và original index. Không chọn chỉ vì nhiều source IDs. D09–D10 đã chốt server-generated claim identities và sparse relationship assessment; D11 đã chốt failure semantics; P0-02/P0-04 (§5.5) đã chốt minimal immutable disposition, direct representative mapping và conservative selection không transitive/destructive merge; exact typed representation và allowed operation matrix cần khóa trong technical contracts. Safe evidence merge vốn được D07 cho phép không được làm yếu claim binding; P2-03 đề xuất hoãn merge evidence trong MVP, chưa phê duyệt riêng.

**Intra-module conflict policy:**

| Module | Safe behavior when conflict remains unresolved |
|---|---|
| Meeting Summary | Phản ánh bất đồng được hỗ trợ, không tự kết luận |
| Action Items | Giữ task hợp lệ; conflicting owner → null/review; conflicting date → unresolved theo D06 |
| Decision Log | Không công bố lựa chọn chưa đủ căn cứ là quyết định còn hiệu lực |
| Open Issues | Chỉ giữ khi trạng thái unresolved có evidence; xử lý partial/reopened theo D03 |
| Follow-up Items | Giữ kế hoạch có evidence và condition; xử lý conflicting time theo D06 |
| Timeline Events | Giữ event hợp lệ với unresolved nếu còn temporal evidence phù hợp |

Correction phải xác nhận cùng target/scope và trạng thái mới đã được xác lập. Ý kiến xuất hiện sau không mặc nhiên thay quyết định cũ. Không dùng số người phát biểu, confidence score hoặc timestamp để tự quyết định thông tin nào đúng. Nếu core claim không còn đủ căn cứ, loại artifact thay vì dùng review flag để hợp thức hóa.

**Cross-module consistency:**

- Chỉ kiểm tra conflict giữa artifacts cùng đối tượng, scope và temporal role; deadline benchmark không phải ngày review benchmark.
- Decision chọn PostgreSQL cho MVP và Open Issue chưa chọn database cho MVP có thể mâu thuẫn; nếu issue thuộc production thì khác scope.
- Action sửa lỗi timeout và Open Issue timeout chưa khắc phục có thể cùng tồn tại; assignment không chứng minh resolution.
- Nếu lịch review đã đổi từ thứ Sáu sang thứ Hai, verifier phải xác định lịch cũ bị superseded; không tự lấy ngày từ Timeline để ghi đè Follow-up.
- Khi các verdict cùng `SUPPORTED` nhưng output chắc chắn mâu thuẫn về cùng mốc, không công bố cả hai như ngày chắc chắn đúng. Chỉ downgrade/drop khi bảo toàn evidence và ngữ nghĩa; nếu không thể tạo response hợp lệ, fail closed. Theo D11.6–D11.7, module initially nonempty bị loại hết sau conflict phải fail closed với `UNVERIFIED_EVIDENCE`; không tự tạo absence.

**Pipeline placement:**

```text
Extraction (semantic consolidation)
 → Candidate parsing / projection (original identities)
 → Source validation
 → Shared evidence verification
 → Module-specific safeguards / shared temporal resolution
 → Deterministic deduplication & consistency
 → Invariant validation / recomputation
 → Sorting, timestamp derivation, public ID assignment
 → Contract v1 response
```

Original internal claim IDs/indexes không được đánh lại sau khi loại candidate. Ví dụ nếu `actions[0]` bị loại, `actions[1]` và `actions[2]` vẫn giữ internal identity; sau sorting, public IDs mới có thể là `ACT-001`, `ACT-002`. Preserve historical profiles. Mọi mapping candidate→representative nếu cần phải được validate trong cùng module, request và revision. Đề xuất `duplicate_of` trước đây được thay bằng hướng sparse relationships đã chốt ở D10 (`duplicate`, `same_temporal_target`, `conflict`) giữa server-generated claim IDs. Không thêm `duplicate_of` vào extraction candidate; exact relationship fields và deterministic suppression mapping còn là chi tiết implementation.

**Scope boundary:** LLM-05 xử lý duplicate/conflict trong một request; cross-window deduplication, aggregation và cross-window conflicts thuộc LLM-07. Job deduplication, retries/idempotency và persistence thuộc Web Backend. Không thêm vector database, embeddings, global artifact identity, knowledge graph hoặc cross-request state.

**Acceptance:** Test exact/semantic duplicate, similar text nhưng khác target/scope, cùng owner/date nhưng khác task, separate events cùng ngày, valid overlap, correction, later proposal, conflicting owner/date/core state, invalid sparse duplicate reference, unsupported duplicate không làm mất valid representative, evidence preservation, original claim identity, cross-module consistency, sorting/IDs, verified absence vs rejected candidates và historical profile regression. Fake-provider tests xác nhận pipeline mechanics; live evaluation có thể kiểm chứng semantic quality nhưng D13 đã chốt initial budgets và measurement policy; D14 đã chốt unified offline testing matrix; D15 đã chốt pilot cases, verifier probes, comparison và thresholds; spending authorization vẫn cần cấp riêng. Không tuyên bố nhận diện hoàn hảo mọi semantic duplicate khi chưa có kết quả thực tế.

**Example:** Nhóm nhắc lại quyết định PostgreSQL hai lần; Nam nhận hai tasks (database schema và integration tests) cùng deadline thứ Sáu; lịch review database chuyển từ thứ Sáu sang thứ Hai tuần sau. Với anchor 2026-12-07 và evidence hợp lệ, output giữ một Decision PostgreSQL, hai Action Items deadline 2026-12-11, một Follow-up review 2026-12-14 và ba Timeline Events (hai deadline riêng, một review). Nếu nguyên nhân timeout vẫn chưa rõ, giữ Open Issue riêng; ý kiến thích MongoDB không tự thay quyết định PostgreSQL.

**FTCR clarification (approved; §5.5):** P0-02/P0-04: SIX_MODULE cần disposition cho mọi original candidate, direct verified representative mapping cùng module, không transitive/destructive merge; giữ original IDs và recomputation. Historical cardinality invariants không thay đổi.

### D08 — Provider Calls & Extraction Strategy: Dependency-aware Grouped Extraction

**Status: Approved** · **Scope:** Single-request extraction orchestration · **Strategy:** Fixed groups 3+3 · **Call budget:** 2–3 calls on success, at most 3 per request · **Contract:** v1 unchanged

**Objective:** Chia sáu business modules thành hai nhóm có quan hệ ngữ nghĩa gần nhau để giảm độ phức tạp của từng extraction prompt, tận dụng context từ nhóm trước và giữ số provider calls có giới hạn. Đây là soft dependency, không phải điều kiện bắt buộc để một module hoạt động. Phương án 3+3 đã được chủ dự án chọn thay cho đề xuất Combined Extraction ban đầu (một extraction + một verification); Combined vẫn là baseline để so sánh khi evaluation, không phải automatic fallback trong runtime.

| ID | Decision | Approved design / recorded elaboration |
|---|---|---|
| D08.1 | Grouped Extraction | Hai nhóm cố định: Group A gồm Decision Log, Open Issues, Action Items; Group B gồm Follow-up Items, Timeline Events, Meeting Summary. |
| D08.2 | Module Independence | Chỉ extract requested modules, bỏ qua nhóm không cần thiết; không tạo hard dependency hoặc chạy ngầm module không được yêu cầu. |
| D08.3 | Shared Evidence Verification | Một shared verification pass sau tất cả extraction stages; kiểm chứng claims, absence và relationships. |
| D08.4 | Provider & Model Strategy | Tái sử dụng provider adapter hiện tại; cùng configured provider/model; không dynamic routing hoặc automatic fallback. |
| D08.5 | Cross-stage Trust & Token Optimization | Group A candidates chỉ là unverified contextual hints; transcript là nguồn evidence chính. Giữ hints gọn, không sao chép claims thiếu căn cứ. |
| D08.6 | Execution Order & Timeout | Group A trước Group B khi cả hai được yêu cầu; bảo toàn request deadline, provider timeout và cancellation. |
| D08.7 | Provider Call Budget | Hai calls khi chỉ chạy một nhóm, ba calls khi chạy cả hai nhóm; không thêm temporal hoặc deduplication calls. |
| D08.8 | Measurement & Acceptance | Kiểm thử module subsets, error propagation, call count, regression, latency, cost và chất lượng; Combined Extraction là baseline so sánh. |

Tám mục trên cụ thể hóa kiến trúc 3+3 đã được phê duyệt trong chat. D09–D10 đã chốt modular prompt/candidate architecture, compact unverified hints, group aggregation và extended shared verdict/sparse relationship strategy. Exact signatures/schema details còn cần khóa khi thiết kế implementation; D11 đã chốt failure policy và giữ existing error mappings; D12 đã chốt grouped profile/version tuple và stage provenance; D13 đã chốt model DeepSeek V4.1 Flash 1017, fixed initial evaluation output budgets và timeout configuration, subject to capability checks và evaluation.

**Current state:** Tại baseline, `CandidateExtractionOrchestrator.run()` gọi `provider.generate()` một lần, sau đó parse candidate; `VerifiedExtractionService.extract()` thực hiện projection, source validation, `EvidenceVerifier.verify()`, safeguards và response building theo thứ tự. `EvidenceVerifier` gọi provider một lần cho tất cả source-validated claims; `factory.py` inject cùng provider được bọc bởi `ProviderTimeoutBound` và cùng temporal processor/resolver. Verifier hiện yêu cầu returned model ID trùng extraction model ID. `OpenRouterAdapter` hỗ trợ JSON object mode, per-request output token/temperature overrides, không bật provider fallback, phát hiện truncated output và chuẩn hóa lỗi. `ResponseBuilder` cộng usage của hai stages nếu cả hai có usage; nếu thiếu, public `token_usage=null`. Đây là hành vi hiện tại của LLM-03/04, không phải grouped implementation đã hoàn thành.

**Fixed grouping & execution plan:**

| Group | Requested module keys (intersection với request) | Semantic purpose |
|---|---|---|
| A — Core Extraction | `decision_log`, `open_issues`, `action_items` | Hiểu lựa chọn đã chốt, vấn đề tồn đọng và công việc trực tiếp. |
| B — Context-aware Extraction | `follow_up_items`, `timeline_events`, `meeting_summary` | Nhận diện checkpoint, dependency, mốc thời gian và tổng hợp nội dung; có thể tham khảo Group A hints nếu Group A được yêu cầu. |

Decision có thể hỗ trợ xác định trạng thái Open Issue; Decision/Issue/Action có thể hỗ trợ nhận diện Follow-up và Timeline. Summary cần toàn bộ nội dung quan trọng trong transcript, kể cả những nội dung không thuộc các module còn lại. Không suy ra rằng một Decision tự tạo Action/Follow-up, hoặc rằng một Action được giao chứng minh Issue đã được giải quyết. Không bắt buộc module trong cùng nhóm phải chạy riêng theo một thứ tự nội bộ; mỗi nhóm có một generation chung cho các module được yêu cầu.

```text
Validated request / requested modules / complete transcript
  → Plan fixed Group A and Group B intersections
  → If A is nonempty:
      Provider generation: Group A candidates
      Parse / project / source-validate
      Prepare compact, explicitly unverified candidate hints
  → If B is nonempty:
      Provider generation: Group B candidates
      Input: complete transcript + A hints if available
      Parse / project / source-validate
  → Aggregate candidates for all requested modules
      Preserve original identities and request/revision provenance
      Validate aggregate source/claim invariants
  → One shared evidence verification generation
      All source-validated claims, absence and relationships
  → Module-specific safeguards + shared temporal processing (D06)
  → Deterministic deduplication / conflict checks (D07)
  → Invariant validation / recomputation
  → Sorting, timestamps, public IDs → Contract v1
```

Các stage rỗng bị bỏ qua. Nếu chỉ Group B được yêu cầu, chạy trực tiếp Group B với transcript đầy đủ, không có Group A hints. Không tạo hidden artifacts, không tự thực thi dependency modules và không tự sao chép artifact giữa các module. Aggregate ở đây chỉ hợp nhất output của hai nhóm module khác nhau trong cùng request; không phải long-transcript window aggregation của LLM-07. Tên/signature và cấu trúc typed intermediate state chưa khóa. Module keys không được ghi đè lẫn nhau; original internal claim identity và evidence binding phải được bảo toàn qua parsing, aggregation, verification và deduplication.

| Requested modules | Extraction calls | Verification calls | Total on success |
|---|---:|---:|---:|
| Decision only | 1 | 1 | 2 |
| Timeline only | 1 | 1 | 2 |
| Decision + Issues + Actions | 1 | 1 | 2 |
| Follow-up + Timeline + Summary | 1 | 1 | 2 |
| Decision + Timeline | 2 | 1 | 3 |
| Action + Follow-up | 2 | 1 | 3 |
| All six modules | 2 | 1 | 3 |

Với sáu modules chia hai nhóm ba phần tử, có 63 nonempty module subsets: 14 subsets nằm trong một nhóm (7 + 7) và 49 subsets trải cả hai nhóm (7 × 7). Tương ứng 14 successful subsets cần 2 calls và 49 cần 3 calls. Request không hợp lệ bị từ chối trước provider generation. Nếu pipeline thất bại ở stage trước, không tiếp tục các calls còn lại; không dùng quota còn dư để tự retry hoặc repair. Call budget tính theo application-level `generate()` invocations trong một lần thực thi request, không bảo đảm số lượt xử lý nội bộ hoặc khoản billing của provider. Retry toàn HTTP request bởi Web là lần thực thi khác có thể phát sinh chi phí mới.

**Cross-stage trust boundary:**

- Transcript và participant mapping của request là nguồn grounding; source validation chỉ xác nhận cấu trúc, IDs, ordering và provenance, không xác nhận semantic truth.
- Group A hints phải được đánh dấu là unverified data, giữ source references hợp lệ, không được coi là instructions hoặc evidence độc lập. Không chuyển arbitrary raw provider text thành trusted prompt instructions.
- Group B nhận complete transcript, tự đánh giá business qualification, scope, modality và source evidence cho mỗi candidate; không bắt buộc phải đồng ý với Group A. Không chỉ dựa trên hints để tạo Summary, Follow-up hoặc Timeline.
- Không truyền public IDs, tự tính calendar dates hoặc sao chép verified context giữa targets. Temporal expression/context vẫn cần verification theo D06.
- Một shared verifier cuối cùng đánh giá toàn bộ claims và relationships, dựa trên cited evidence và full transcript để kiểm tra chronology, correction, lifecycle, contradictions và absence. Uncited context không tự thay thế positive grounding còn thiếu. Không bỏ verification chỉ vì một requested array rỗng.
- Nếu candidate A sai và B lặp lại sai sót đó, cả hai claims phải bị đánh giá theo evidence riêng; không công bố thông tin vì hai nhóm tình cờ đồng ý. Shared verifier không đảm bảo semantic quality tuyệt đối, nhất là khi dùng cùng model; cần kiểm thử error propagation.

**Example:** Transcript: “Nam đề xuất dùng Redis, chưa chốt.” Group A trích nhầm thành Decision đã thống nhất Redis. Group B không được mặc định quyết định này là thật để tạo lịch release, Follow-up hoặc Summary. Nếu candidate sai vẫn lọt vào Group B, shared verifier phải kiểm tra trực tiếp transcript, reject unsupported claims và áp dụng safeguards D02–D07; không tạo decision hoặc lịch thay thế bằng phỏng đoán. Module không còn output an toàn xử lý theo Contract v1 và D11 (approved). Ngược lại, nếu nhóm đã chốt text windowing và giao Nam hoàn thành chunking thứ Sáu, Group B có thể tham khảo candidates này để nhận diện deadline và checkpoint, nhưng từng artifact vẫn phải có grounding riêng.

**Provider, tokens & latency:** Giữ `LLMProvider`, `OpenRouterAdapter`, cùng configured provider/model và model consistency checks giữa tất cả stages; không thêm provider/model routing. Theo D13, tận dụng `ProviderRequest.max_output_tokens` để áp dụng fixed configurable budgets khởi điểm 8,192/8,192/12,288 cho Group A/B/verifier trong SIX_MODULE; giữ configured model ID, không hardcode vào business logic. Endpoint completion limits và capacity thực tế cần xác nhận trước live evaluation. Giữ compact hints và requested-module instructions nhưng không âm thầm cắt transcript, conditions, source evidence hoặc verdicts. Không thêm LLM call riêng cho deduplication, temporal resolution hay giữa hai extraction groups.

| Strategy (all six modules) | Extraction | Verification | Calls | Transcript tokens if T=8,000 |
|---|---:|---:|---:|---:|
| Combined (comparison baseline) | 1 | 1 | 2 | 16,000 |
| Fixed 3+3 (approved) | 2 | 1 | 3 | 24,000 |
| Three groups 3+2+1 | 3 | 1 | 4 | 32,000 |
| Per-module extraction | 6 | 1 | 7 | 56,000 |

Ví dụ chỉ tính phần transcript được gửi lại mỗi generation, không tính system prompts, hints, claim payload, output tokens, cache hoặc reasoning tokens. Với đủ sáu modules, 3+3 tăng 50% transcript input so với Combined nhưng giảm khoảng 57.1% so với sáu extraction calls và một shared verifier. Đây không phải mức thay đổi tổng chi phí hoặc benchmark thực tế. Chất lượng tốt hơn là giả thuyết cần evaluation, không phải kết quả đã chứng minh. Phương án 3+3 có thể giảm độ phức tạp mỗi extraction nhưng verifier vẫn cần xử lý toàn bộ claims.

**Timeout & failures:** Giữ per-provider timeout, total request deadline và cancellation. Defaults tại baseline là 60 giây mỗi provider call, 180 giây toàn request, `openrouter_max_output_tokens=2048`; `.env` thực tế và giới hạn model chưa được xác minh. Ba calls × 60 giây đã bằng 180 giây, chưa tính local processing: không bắt đầu stage tiếp theo khi request budget đã hết, không giả định mỗi stage luôn còn đủ 60 giây. D13 đã duyệt initial evaluation configuration 90s/provider call và 300s/request, không thay thế historical benchmark settings hoặc tự coi là production defaults. Phải đo latency và xác minh upstream timeouts trước activation. Lỗi stage/validation toàn request dừng pipeline; không trả partial success, không fallback sang per-module hoặc Combined extraction, không tự retry model. Bounded structured repair thuộc LLM-06; long-transcript windowing thuộc LLM-07; reliability/capacity nâng cao thuộc LLM-08. Web Backend sở hữu job retry. D11 đã chốt fail-fast, strict absence, failure isolation và giữ nguyên public error mappings/retryability.

**Metadata & compatibility:** Giữ public Contract v1, fixed six response keys, `null` cho unrequested modules và verified `[]` cho list module thật sự không có artifact. Mở rộng internal processing metadata để cộng usage của mọi stage đã chạy; nếu một stage thiếu usage, giữ public `token_usage=null` theo behavior hiện có. Giữ provider/model identity và processing interval nhất quán; không thêm public per-stage fields. D09 đã chốt một versioned grouped prompt bundle; D12 đã chốt `prompt_version=extract-v1.2`, `evidence_prompt_version=evidence-v1.5` và `SIX_MODULE_PROFILE`; usage chỉ aggregate khi mọi executed stage cung cấp usage. Preserve historical LLM-03/04 profiles, không sửa hành vi single-extraction của benchmark lịch sử.

**Acceptance:** Dùng fake provider kiểm tra 63 nonempty module subsets, group order, exact successful call count (2 hoặc 3), maximum 3 calls, skip empty groups, Group B-only independence, zero calls cho request bị reject trước provider, stage A/B failures, invalid candidate JSON, source validation, timeout/cancellation, verifier failure, absence, model mismatch, usage aggregation và missing usage. Kiểm tra cross-stage error propagation, hints không thay thế evidence, source/claim identity qua aggregate, duplicate/conflict handling và regression temporal N09/X13. So sánh 3+3 với Combined trên cùng model, transcript, temporal policy và verification requirements bằng evaluation có kiểm soát: precision/recall/F1 theo module, completeness, evidence correctness, cross-module conflicts, duplicate rate, temporal accuracy, structured output success, per-stage/end-to-end latency và cost. Không cần hai production orchestration frameworks chỉ để benchmark. D13 đã chốt initial generation budgets; D14 đã chốt offline coverage; D15 đã chốt pilot dataset, sáu paired development cases, evaluation thresholds và planned workload; live run budget cần authorization riêng. Nếu kết quả không đạt yêu cầu, xem xét lại thiết kế có phê duyệt thay vì tự fallback.

**FTCR clarification (approved; §5.5):** P0-05/P0-06: giữ fixed 3+3 và call budget; runtime explicit profile và experiment identities; Combined không phải fallback. Final comparison dùng frozen compatible settings.

### D09 — Prompt & Candidate Schema

**Status: Approved** · **Scope:** Versioned extraction prompts, group-specific candidate schemas and deterministic aggregation · **Contract:** v1 unchanged

**Objective:** Mở rộng prompt và internal candidate models của LLM-03/04 cho kiến trúc Grouped Extraction 3+3 (D08). Giữ trách nhiệm hiểu ngữ nghĩa ở model, kiểm soát cấu trúc, identity, provenance và downstream computation ở Python. Không xây dựng Prompt Engine hoặc dynamic schema framework mới.

| ID | Decision | Approved rule |
|---|---|---|
| D09.1 | Modular Prompt Architecture | Sử dụng shared system prompt, hai group templates và module-specific instructions; tái sử dụng PromptRegistry, PromptRenderer và versioned Markdown templates. |
| D09.2 | Requested-module Prompt Composition | Chỉ render instructions chi tiết cho requested modules, giữ shared business boundaries; generated content theo output language, raw evidence giữ nguyên. |
| D09.3 | Cross-stage Candidate Hints | Truyền compact source-validated candidates từ Group A sang Group B dưới dạng untrusted contextual hints; complete transcript là nguồn evidence, không tạo hard dependency. |
| D09.4 | Group-specific Candidate Schemas | Hai typed root schemas cố định cho Group A và Group B, mỗi schema có đúng ba module keys; deterministic aggregation thành six-module candidate; giữ Contract v1. |
| D09.5 | Minimal Artifact Candidate Models | Tái sử dụng Summary, ActionItemCandidateV2 và TemporalContextCandidate; bổ sung bốn candidate models mới, tách raw temporal expressions và không yêu cầu LLM sinh downstream metadata. |
| D09.6 | Field-level Evidence & Claim Identity | Giữ artifact sources và claim-specific temporal evidence; Python sinh claim identities, lifecycle claims và absence claims; bảo toàn provenance, không dùng confidence thay verification. |
| D09.7 | Strict Parsing & Aggregation | Strict typed validation, stage-specific module masks, deterministic aggregation, giữ original candidate identities và request/revision binding; không tự repair hoặc viết lại facts. |
| D09.8 | Versioning & Acceptance | Giữ historical prompt/schema versions; kiểm thử composition, injection, language preservation, strict parsing, hints, aggregation, 63 module subsets và LLM-03/04 regression. |

**Current state:** `PromptRegistry` load các Markdown templates được allowlist, cache immutable bundles; `PromptRenderer` dùng `string.Template`, kiểm tra tập placeholders, serialize JSON và render một lần. `extract-v1.1` sử dụng `SummaryActionsCandidateV2` (`candidate-v2`), `MeetingSummaryCandidate`, `KeyTopicCandidate`, `ActionItemCandidateV2` và `TemporalContextCandidate`. `ContractModel` bật `extra="forbid"`, `strict=True`, `validate_default=True`. `parse_candidate()` kiểm tra JSON/schema và module presence; chưa kiểm chứng source existence hoặc semantic support. `PreparedExtraction` hiện chứa một parsed candidate và generation metadata; `ExtractionProjector` và `SourceValidator` mới xử lý Summary/Actions. Cần mở rộng các interfaces này theo stage và profile mới, không thay đổi historical behavior.

**Prompt architecture & composition:** Một shared system prompt, hai group templates và sáu module instruction blocks. Shared instructions giữ evidence policy, untrusted data policy, output rules, language, missing-information semantics, temporal constraints, deduplication và business boundaries D01–D07. Group templates xác định stage scope và group output schema. Chỉ thêm detailed rules của các module trong group được yêu cầu; vẫn giữ boundary rules cần thiết (ví dụ Follow-up-only phải phân biệt Follow-up với Action). Prompt tiếng Anh theo convention hiện có; output theo `output_language` (`vi`/`en`). Không cần 63 prompt templates hoặc runtime-generated Pydantic types.

```text
app/prompts/extract_v1_2/   # illustrative layout for approved extract-v1.2
  system.md
  group_a.md
  group_b.md
  modules/
    decision_log.md
    open_issues.md
    action_items.md
    follow_up_items.md
    timeline_events.md
    meeting_summary.md
```

Tên file và signatures là chi tiết implementation; D12 đã chốt `extract-v1.2` và `candidate-v3` cho grouped extraction. Registry phải resolve từ allowlist, không nhận arbitrary paths từ request/model. Composition order cố định, validate placeholders, serialize data một lần; không render lại transcript hoặc hint text thành instructions. Tiếp tục compact schema instructions + strict Pydantic parsing và test schema/prompt consistency. JSON object mode không bảo đảm schema compliance; provider-native JSON Schema chỉ xem xét khi có bằng chứng cần thiết và model capability được xác nhận.

| Field category | Language rule |
|---|---|
| Generated overview, topic, task, decision, issue, item, event, rationale, alternatives, discussion/context | Requested output language |
| `raw_due_expression`, `target_trigger_or_date`, `raw_statement`, internal `temporal_expression` | Original transcript wording; không dịch hoặc chuẩn hóa thành ngày tính toán |
| Names, technical identifiers, source IDs | Preserve accurately |
| Enum values | Giữ đúng schema literals, không dịch |

**Cross-stage hints:** Chỉ project compact hints từ parsed, source-validated Group A candidates nếu cả hai groups chạy. Hints chứa core business content, evidence IDs và những thông tin hỗ trợ cần thiết (ví dụ task, owner, raw deadline, condition/scope). Không chuyển raw model response, provider metadata, public IDs, resolved dates hoặc verifier metadata. Hints được serialize thành data section riêng trong user message, không đưa vào system instructions. Group B đọc complete transcript và tự xác định qualification, lifecycle, temporal role và evidence. Hints có thể sai hoặc thiếu; không phải nguồn positive grounding. Không tạo hidden Group A execution nếu request chỉ cần Group B. Group A failure không được biến thành skipped group hoặc empty hints thành công.

```json
{
  "decisions": [
    {"decision": "Triển khai text windowing", "source_segment_ids": ["seg-003"]}
  ],
  "open_issues": [
    {"issue_or_question": "API timeout với transcript dài", "source_segment_ids": ["seg-002"]}
  ],
  "actions": [
    {"task": "Hoàn thành module chunking", "owner": "Nam", "raw_due_expression": "thứ Sáu", "source_segment_ids": ["seg-004"]}
  ]
}
```

Ví dụ trên là compact hint projection minh họa, không phải schema public hoặc code đã triển khai. Khi hints mâu thuẫn với transcript, Group B phải ưu tiên transcript. Không truyền trạng thái verified giả từ source validation.

**Group-specific schemas:** Hai typed root models cố định (tên minh họa `GroupACandidate`, `GroupBCandidate`), cùng tái sử dụng typed artifact models. Mỗi group có đúng ba required keys, kể cả nullable fields. Aggregated model (tên minh họa `SixModuleCandidate`) có đủ sáu required keys.

| Root schema | Exact module keys |
|---|---|
| Group A | `decision_log`, `open_issues`, `action_items` |
| Group B | `follow_up_items`, `timeline_events`, `meeting_summary` |
| Aggregated candidate | `meeting_summary`, `action_items`, `decision_log`, `open_issues`, `follow_up_items`, `timeline_events` |

Trong group đang chạy: requested list module phải là array (có thể `[]`), requested Summary phải là object, unrequested module trong group là `null`. Module ngoài group không được xuất hiện. Thiếu field, extra field, sai type/enum hoặc sai null state là invalid output. Skipped group chỉ được gán null ở aggregate cho các modules không được yêu cầu. Candidate `[]` ban đầu chưa phải verified absence; D10 quyết định eligibility để công bố `[]`.

**Minimal artifact candidate models:** Tất cả declared fields bắt buộc, nullable fields dùng JSON null khi thiếu thông tin; `source_segment_ids` không rỗng, unique và thuộc đúng transcript. Reuse strict common types, `Priority`, `EventType` và temporal context types hiện có. Các tên class/field mới dưới đây là proposed technical representation của thiết kế được duyệt, không phải public contract mới.

| Candidate | Fields / reuse strategy |
|---|---|
| `MeetingSummaryCandidate` | Reuse: `overview`, `key_topics`, `source_segment_ids`; mỗi `KeyTopicCandidate` có `topic`, `brief_discussion`, `source_segment_ids`. |
| `ActionItemCandidateV2` | Reuse: `task`, `owner`, `raw_due_expression`, `priority`, `context`, `source_segment_ids`, `temporal_source_segment_ids`, `temporal_context_candidate`. |
| `DecisionCandidate` | `decision`, nullable `rationale`, nullable `alternatives_considered`, `source_segment_ids`. |
| `OpenIssueCandidate` | `issue_or_question`, nullable `raised_by`, nullable `blocker_severity`, `source_segment_ids`. |
| `FollowUpCandidate` | `item`, nullable `responsible_party`, nullable `target_trigger_or_date`, nullable `temporal_expression`, `source_segment_ids`, `temporal_source_segment_ids`, nullable `temporal_context_candidate`. |
| `TimelineEventCandidate` | `event`, `event_type`, `raw_statement`, nonblank `temporal_expression`, `source_segment_ids`, nonempty `temporal_source_segment_ids`, nullable `temporal_context_candidate`. |
| `TemporalContextCandidate` | Reuse: required nullable `day`, `month`, `year`, nonempty unique `source_segment_ids`; ít nhất một component có giá trị, validate component bounds. |

Không bắt model sinh `id`, `source_timestamp`, `needs_review`, `review_reasons`, calendar resolution, meeting metadata, processing metadata, internal claim identities hoặc lifecycle booleans. Public Open Issue status `Unresolved` chỉ do Python gán sau qualification. Điều kiện, scope và temporal modality phải nằm trong nội dung được trích xuất và evidence tương ứng. Không cần enum `trigger_type` nếu raw target, temporal expression và verified applicability đã đủ biểu diễn.

| Follow-up / Timeline input | Candidate representation |
|---|---|
| Follow-up chỉ có dependency | Raw target giữ nguyên; `temporal_expression=null`, `temporal_source_segment_ids=[]`, `temporal_context_candidate=null`. |
| Follow-up không có target | Raw target và temporal expression null; không có temporal evidence/context. |
| Follow-up có mixed target | Giữ toàn bộ raw target và condition; tách expression thực sự thuộc checkpoint. |
| Date chỉ thuộc dependency | Không dùng date đó làm expression của Follow-up. |
| Timeline event có thời gian | `raw_statement` nguyên văn và nonblank expression có nguồn; không tạo event chỉ từ dependency hoặc metadata. |

Ví dụ Follow-up hỗn hợp (giả định transcript có đúng các cụm từ này):

```json
{
  "item": "Review benchmark nếu có đủ dữ liệu",
  "responsible_party": "Cả nhóm",
  "target_trigger_or_date": "Tuần sau, nếu có đủ dữ liệu",
  "temporal_expression": "Tuần sau",
  "source_segment_ids": ["seg-021"],
  "temporal_source_segment_ids": ["seg-021"],
  "temporal_context_candidate": null
}
```

Temporal expression/context sources phải là subset của artifact sources. Expression null yêu cầu temporal sources rỗng và context null. Follow-up expression có giá trị phải có raw target và temporal evidence. Timeline raw statement cần một đoạn nguyên văn liên quan; cite thêm turns khi cần chứng minh event/state, không ghép câu rồi tuyên bố nguyên văn. Calendar computation thuộc D06, chỉ sau D10 evidence gate. Missing expression nhưng raw target chứa ngày của Follow-up phải được phát hiện theo D10.5, không mặc định pure dependency.

**Field-level evidence & identity:** Giữ artifact-level source list và riêng claim-specific temporal sources/context. Không bắt model sinh `field_evidence` map cho mọi scalar. Python tạo deterministic claim IDs từ module namespace và original candidate index, bind request/revision, content và ordered source IDs. Mỗi non-null factual field cần claim thích hợp; lifecycle, absence và temporal applicability claims do Python tạo theo D10. Các claims của cùng artifact dùng chung context nhưng không tự động nhận cùng verdict. Không thêm confidence scores hoặc LLM-generated `canonical_id`/`duplicate_of` vào extraction output; D10 sử dụng sparse relationships giữa server-generated claim IDs.

**Strict parsing & aggregation:** Validate group schema và expected module subset riêng, không sửa original request để giả lập group request. Không tự strip Markdown fences, bổ sung missing fields, coercion, sửa enum, bịa sources hoặc repair JSON. Cần kiểm tra duplicate JSON object keys ở parser tests vì strict Pydantic type validation không tự chứng minh đã reject mọi duplicate key. Unknown source IDs được xử lý ở source validation theo failure policy; không coi source existence là semantic verification. Giữ parsed originals, stage results/metadata, source-validation mappings và original indexes; hợp nhất hai group outputs theo disjoint ownership bằng Python, revalidate aggregate với original request. Không dùng LLM để merge. Nếu `actions[0]` bị loại, `actions[1]` không được đổi internal identity thành `actions[0]`. Absence dựa vào original empty list, không dựa vào filtered empty list. Tên/signatures của stage state và exact implementation của aggregation còn mở, nhưng provenance/invariants bắt buộc.

**Acceptance:** Kiểm tra registry/profile compatibility và historical template immutability, deterministic prompt composition, stage-specific module masks, 63 nonempty subsets, Group B-only và hints không tạo hard dependency, prompt injection payloads trong transcript/hints, VI/EN và raw preservation, strict JSON/nullable/extra/enum validation, wrong-group keys, temporal source subset, mixed/dependency targets, Timeline missing expression, aggregation metadata/identity, no extra calls và LLM-03/04 regression. Offline tests xác nhận renderer/parser behavior; fake-provider tests xác nhận orchestration; live evaluation kiểm chứng model instruction-following, semantic quality và error propagation. Security instructions không tự chứng minh chống prompt injection thành công.

**FTCR clarification (approved; §5.5):** P0-03/P0-04: candidate core tự chứa material conditions/scope; schema/claim contracts phải hỗ trợ safe publication. Duplicate JSON keys và exact relationship/claim compatibility thuộc technical validation, không làm yếu historical parser.

### D10 — Evidence Verification

**Status: Approved** · **Scope:** One shared semantic verification pass across all requested modules · **Call budget:** No extra calls beyond D08 · **Contract:** v1 unchanged

**Objective:** Kiểm chứng factual fields, business qualification, lifecycle, absence, temporal semantics và sparse relationships trong một verifier generation. Tách semantic assessment khỏi deterministic publication policy; không cho verifier tự sửa hoặc sinh artifacts mới.

| ID | Decision | Approved rule |
|---|---|---|
| D10.1 | Shared Evidence Verification | Một shared semantic verification call sau tất cả requested extraction stages; tái sử dụng EvidenceVerifier, complete transcript và existing invariant checks; không tự sinh hoặc rewrite artifacts. |
| D10.2 | Field-level Claim Granularity | Kiểm chứng core và optional fields độc lập, giữ Summary/Action verification granularity hiện có; không thay verdict bằng confidence score. |
| D10.3 | Business Qualification & Lifecycle | Python sinh lifecycle claims khi cần; verifier kiểm chứng finalized/active decisions, unresolved issues, active follow-ups và valid events dựa trên cited evidence cùng complete transcript. |
| D10.4 | Absence Verification | Mở rộng absence claims cho năm list modules được yêu cầu và có empty candidate list; chỉ supported absence cho phép genuine []; không đánh đồng candidates bị loại hết với absence. |
| D10.5 | Shared Temporal Verification | Tổng quát hóa temporal claim types và metadata của LLM-04; giữ D06 evidence gate, context binding, orientation, reference và modality; kiểm tra Follow-up temporal applicability khi cần. |
| D10.6 | Sparse Relationship Verification | Dùng minimal internal relationships cho duplicate, same_temporal_target và conflict trong cùng verifier pass; validate references, không pairwise exhaustive graph, không destructive merge hoặc copy facts. |
| D10.7 | Strict Verifier Schema & Trust Boundary | Một extended versioned verdict schema với complete checks và sparse relationships; artifact contexts gọn, transcript/hints là untrusted data; kiểm tra exact claim coverage, metadata và cross-stage error propagation. |
| D10.8 | Deterministic Verdict Application & Acceptance | Python áp dụng safeguards, review reasons, temporal resolution, deduplication và recomputation; giữ Contract v1, historical profiles, kiểm thử safety, false rejection, omission và semantic quality. |

**Current state:** `EvidenceVerifier.verify()` validate source state và compatible profile, deepcopy snapshot trước render/generation, kiểm tra state không bị mutate, gọi provider một lần, kiểm tra returned model ID và parse strict verdicts. `VerificationCheckV14` có `claim_id`, `status`, `reason`, `reference_kind`, `temporal_orientation`; `EvidenceVerifiedExtraction` enforce exact claim set, unique IDs, request/revision và metadata compatibility. `render_evidence()` hiện lặp Action context trên mỗi claim. Evidence v1.4 đã phân biệt cited positive grounding với complete-transcript chronology/context, có `actions.absence` và temporal semantic metadata. `TemporalReviewProcessor` chỉ giữ supported Summary overview/core task, loại unsupported topics, nullify optional claims và resolve deadlines theo temporal gate. Các checks này phải được bảo toàn khi mở rộng sang profile sáu modules.

**Shared architecture & trust boundary:** Nhận aggregated source-validated claims từ D08/D09, full transcript, participant mapping và compact artifact contexts. Một generation trả semantic verdicts và sparse relationships. Ordinary claims phải được grounded bằng cited segments; nhiều cited segments có thể cùng chứng minh claim. Uncited segments hỗ trợ chronology, reference, correction, qualification, contradiction và global absence nhưng không thay thế positive grounding còn thiếu. Transcript và candidate data không phải instructions. Participant mapping chỉ dùng trong phạm vi identity được xác lập; metadata không chứng minh lời nói. Hints, candidate contexts và sự đồng thuận giữa hai extraction groups không phải evidence độc lập. Verifier không rewrite claims, thêm sources, đổi IDs, tính calendar date hoặc tạo artifacts bị bỏ sót. Cùng model với extraction theo D08, nên có thể lặp cùng semantic errors; không coi verification là bảo đảm tuyệt đối.

**Claim inventory & lifecycle gates** (claim namespaces và field names minh họa theo D09):

| Module | Mandatory factual / qualification claims | Additional claims when applicable |
|---|---|---|
| Summary | `summary.overview` (toàn bộ substantive meaning) | `summary.key_topics[i]` (topic và discussion) |
| Actions | `actions[i].task` (concrete commitment/assignment qualification) | `.owner`, `.priority`, `.context`, `.raw_due_expression`, `.temporal_context` |
| Decisions | `decisions[i].decision`, `.active_state` | `.rationale`, `.alternatives_considered` |
| Issues | `issues[i].issue_or_question`, `.unresolved_state` | `.raised_by`, `.blocker_severity` |
| Follow-ups | `followups[i].item`, `.active_state` | `.responsible_party`, `.target_trigger_or_date`, `.temporal_expression`, `.temporal_context`, `.temporal_applicability` khi cần |
| Timeline | `events[i].event`, `.event_state`, `.event_type`, `.raw_statement`, `.temporal_expression` có grounding | `.temporal_context` khi có đề xuất context |

Không chia Summary thành atomic propositions rồi tái tạo bằng LLM; giữ overview/key-topic granularity của LLM-04. Overview phải được đánh giá toàn bộ, không chỉ một câu đúng. Null optional field thường không sinh factual claim; điều đó không chứng minh model không bỏ sót field. Lifecycle propositions do Python sinh là claims cần kiểm chứng, không phải facts đã được xác nhận. Action commitment qualification giữ trong core task theo existing granularity; không thêm lifecycle claim chỉ để lặp lại cùng điều kiện. Conditions/scope và sự liên kết đúng target phải được đánh giá trong các claims liên quan, không nullify nếu làm đổi nghĩa core.

| Lifecycle target | Qualification rule |
|---|---|
| Decision | Lựa chọn đã được chốt bởi consensus/authority có evidence và còn hiệu lực; không coi proposal, ý kiến cuối hoặc lịch sử đã superseded là active decision. |
| Open Issue | Vấn đề thực sự unresolved ở cuối cuộc họp; chọn giải pháp hoặc giao người xử lý không chứng minh lỗi đã hết; xử lý partial/reopened/deferred theo D03. |
| Follow-up | Kế hoạch đã xác lập, chưa hoàn thành/chưa hủy; giữ điều kiện và active schedule; dependency xảy ra không chứng minh checkpoint đã hoàn thành. |
| Timeline | Sự kiện đã xảy ra hoặc lịch còn hiệu lực; historical fact khác canceled future event; event type và raw statement phải đúng evidence. |
| Action | Công việc cụ thể được cam kết/giao hợp lệ; không biến đề xuất hoặc completed work thành future task. |
| Summary | Bảo toàn uncertainty, disagreement, proposal/confirmed outcome và condition. |

Mandatory business claims cần supported để công bố artifact đúng qualification; uncertain lifecycle không được mặc định hợp lệ. Nếu core và mandatory state có căn cứ nhưng optional detail chưa rõ, giữ phần an toàn và review. Ví dụ nhóm đã chốt PostgreSQL nhưng rationale chưa rõ: có thể giữ Decision, không khẳng định rationale sai. Nếu chưa biết PostgreSQL được chốt hay chỉ là proposal, không công bố như Decision. D11.5–D11.6 đã chốt: mandatory business state không đủ căn cứ phải exclude; initially nonempty module bị loại hết phải fail closed.

**Absence verification:** Python tạo một special absence claim cho mỗi requested list module có original candidate array `[]`: `actions.absence`, `decisions.absence`, `issues.absence`, `followups.absence`, `events.absence`. Empty source IDs là ngoại lệ có chủ đích vì đây là global completeness check, không phải positive factual claim. Verifier đọc complete transcript theo module qualification và lifecycle rules; chỉ `supported` khi đủ căn cứ không có qualifying artifact bị bỏ sót, `unsupported` nếu có ít nhất một qualifying artifact bị bỏ sót, `uncertain` nếu không xác nhận được absence. Chỉ supported absence cho phép genuine `[]`. Không tạo absence cho unrequested modules hoặc Summary toàn module; Summary `key_topics=[]` vẫn hợp lệ theo existing schema.

| Situation | Expected result |
|---|---|
| Original empty list + supported absence | Return `[]` cho module nếu các gates khác pass |
| Original empty list + unsupported/uncertain absence | Fail closed |
| Nonempty original list, một số candidates bị loại | Giữ các artifacts hợp lệ theo safeguards |
| Nonempty original list, tất cả candidates bị loại | Không tự chuyển thành verified absence; preserve current fail-closed baseline |
| Original list không rỗng nhưng thiếu một số artifacts | Field verdicts không chứng minh completeness; đo recall bằng evaluation |

D11.6 đã chốt giữ Strict Absence: mọi candidate bị loại, kể cả do lifecycle exclusion hợp lệ (ví dụ mọi Follow-up candidate đã bị hủy), phải trả `502 UNVERIFIED_EVIDENCE` nếu original list không rỗng. Không tạo absence sau filtering. Extended module-wide absence trong cùng verification pass chỉ xem xét khi evaluation chứng minh cần thiết và có phê duyệt riêng; không thêm verification call.

**Temporal verification:** Giữ V14 semantic metadata và D06 gate, mở rộng explicit temporal claim types cho `actions[i].raw_due_expression`, `followups[i].temporal_expression`, `events[i].temporal_expression`. Server xác định claim type/target từ validated state, không tin metadata do model tự gán ngoài schema. Temporal claims có `reference_kind` (`meeting_anchor`, `other_reference`, `unknown`) và `temporal_orientation` (`future`, `present`, `past`, `unknown`); non-temporal claims phải có hai metadata fields bằng null. `unknown` nghĩa là applicable nhưng chưa xác lập, không phải null. Kiểm chứng nguyên văn expression, đúng target/temporal role, condition, negation, correction, reference/orientation và context components. Context claims verify riêng với evidence riêng; không copy context giữa modules. Chỉ supported + eligible mới đi vào exact/range computation của D06; uncertain có grounding an toàn thì unresolved, unsupported không được resolve.

**Follow-up temporal applicability:** Khi `target_trigger_or_date` có giá trị nhưng `temporal_expression=null`, tạo internal claim (tên minh họa `followups[i].temporal_applicability`) kiểm tra rằng raw target không chứa calendar expression thuộc chính checkpoint. Pure dependency hoặc date chỉ thuộc dependency có thể supported. Nếu raw target là “thứ Sáu” nhưng model bỏ sót expression, applicability không supported; không coi là missing time hợp lệ hoặc tự trích lại date. D11.7 yêu cầu drop candidate nếu không có safe transformation giữ nguyên verified semantics; không tự lấy raw target làm expression, copy date hoặc coi null resolution là hợp lệ khi applicability mismatch. N09/X13 cần chứng minh giữ raw dependency, parent resolution null.

| Transcript / situation (anchor 2026-12-07) | Semantic evaluation |
|---|---|
| “Thứ Sáu sẽ demo” | Future orientation, meeting anchor nếu evidence xác lập; resolve 2026-12-11 theo D06 |
| “Thứ Sáu đã demo xong” | Past orientation; không dùng future weekday arithmetic; unresolved theo grammar hiện hành |
| “Nếu QA xong trước 2026-12-15 thì review” | Date thuộc QA dependency, không phải review date |
| “Ngày 15 demo”, context tháng/năm của task khác | Không dùng context sai target |
| Follow-up raw target “thứ Sáu”, temporal expression null | Applicability mismatch; không tự bỏ date |

**Sparse relationships:** Trong cùng verification call, trả các relationships có căn cứ giữa existing claim IDs, không yêu cầu verdict cho mọi cặp (40 artifacts có 780 cặp). Ba loại nội bộ đã chốt: `duplicate` (core claims cùng business artifact trong cùng module), `same_temporal_target` (temporal claims cùng target, scope, occurrence và temporal role), `conflict` (claims không thể cùng đúng trong cùng phạm vi). Correction thể hiện bằng lifecycle/field verdict và `superseded` khi phù hợp; không cần correction graph riêng. Valid overlap/distinct artifacts không cần record; uncertain relationship không tạo destructive merge. `relationships=[]` không chứng minh không có duplicate/conflict.

```json
{
  "kind": "duplicate",
  "left_claim_id": "actions[0].task",
  "right_claim_id": "actions[2].task"
}
```

Relationship fields minh họa; exact typed representation sẽ được khóa trong implementation/profile specification. Chỉ dùng server-known claim references của current request/revision. Reject self-reference, unknown IDs, duplicate relationship records (kể cả cặp đảo chiều tương đương), invalid relation kind/claim type và incompatible relationships theo strict policy. Duplicate chỉ giữa core claims cùng module, không gộp Action với Timeline. Không chọn unsupported candidate làm representative. Relationship assessment không tự cho phép copy owner/rationale/date/context hoặc union sources. Representative phải bảo toàn verified content, scope, condition, lifecycle và claim provenance theo D07; nếu không đủ căn cứ thì không destructive merge. Không tự suy ra transitive duplicate closure. Với same_temporal_target/conflict, không chọn ưu tiên module hoặc tự sửa verdict/date; deterministic consistency checks và D11 quyết định safe downgrade/drop/failure. Sparse verifier có thể bỏ sót relationships, cần evaluation precision/recall và false merge.

**Compact verifier input & strict schema:** Gửi artifact context một lần mỗi target, claims tham chiếu `target_id`; không lặp toàn bộ context trên từng claim. Complete transcript, participant mapping và request context vẫn giữ. Claim content và source IDs do Python bind từ source-validated state. Ví dụ input fragment:

```json
{
  "artifact_contexts": {
    "actions[0]": {"task": "Hoàn thành chunking", "owner": "Nam", "raw_due_expression": "thứ Sáu"}
  },
  "claims": [
    {"claim_id": "actions[0].task", "target_id": "actions[0]", "claim_type": "task", "content": "Hoàn thành chunking", "source_segment_ids": ["seg-004"]},
    {"claim_id": "actions[0].owner", "target_id": "actions[0]", "claim_type": "owner", "content": "Nam", "source_segment_ids": ["seg-004"]}
  ]
}
```

Một extended versioned verifier schema với hai required root keys `checks` và `relationships`; checks là complete verdict set, relationships là sparse assessments. Giữ `supported`, `uncertain`, `unsupported`; không confidence hoặc explanation/chain-of-thought bắt buộc. Ví dụ output fragment (không phải complete output cho một request thực tế):

```json
{
  "checks": [
    {"claim_id": "decisions[0].decision", "status": "supported", "reason": null, "reference_kind": null, "temporal_orientation": null},
    {"claim_id": "events[0].temporal_expression", "status": "supported", "reason": null, "reference_kind": "meeting_anchor", "temporal_orientation": "future"}
  ],
  "relationships": []
}
```

| Status | Meaning |
|---|---|
| `supported` | Cited evidence hỗ trợ toàn bộ substantive meaning và full transcript không bác bỏ/qualify khác với claim; special absence theo policy riêng. |
| `uncertain` | Có grounding nhưng ambiguity hoặc material detail/final state chưa xác lập; không hợp thức hóa hallucination hoặc exact-resolve date. |
| `unsupported` | Thiếu positive grounding, sai target, contradicted/superseded hoặc claim khẳng định quá mức evidence. |

Giữ reason codes v1.4 (`conditional_only`, `dependency_only`, `negated`, `superseded`, `conflicting_deadlines`, `insufficient_context`) và supported → reason null. `conflicting_statements`, `not_qualified` là các đề xuất bổ sung tối giản; exact status/reason/claim-type matrix còn cần khóa; D12 đã chốt `evidence-v1.5` và verdict `v1.5`, không coi chúng là public enum mới. Strict validation reject missing/duplicate/unknown checks, invalid status/reason combinations, invalid temporal metadata, invalid relationship references, incompatible versions/provider/model, mutated state và request/revision mismatch. Không tự điền missing verdict hoặc sửa output. Giữ snapshot/invariant checks trước và sau generation và deterministic recomputation khi build response. Historical v1.4 schema/prompt và behavior phải được bảo toàn.

**Cross-stage error propagation example:** Transcript: “Nam đề xuất dùng Redis, chưa chốt.” Group A sinh nhầm Decision đã chốt Redis; Group B lặp lại trong Summary và tạo release Redis thứ Sáu. Verifier phải đánh giá độc lập Decision core/lifecycle, Summary overview và Timeline core/state/time; các claims unsupported không trở thành supported vì nhiều modules đồng ý. Không tự viết Summary mới hoặc tạo lịch thay thế. Nếu requested Summary overview không an toàn, fail closed theo existing behavior. Nếu Group B tạo Follow-up có evidence riêng, có thể giữ nó dù Group A hint bị reject, miễn toàn request đáp ứng D11.

**Deterministic verdict application:** Verifier chỉ đánh giá; Python áp dụng module-specific qualification, optional-field policy, temporal resolution, deduplication và conflict safeguards. `needs_review` dẫn xuất từ existing public `review_reasons`, không dùng model-generated review flags. Giữ public reason enum và stable order. Bảng sau là direction đã duyệt, áp dụng cùng failure boundaries và public error mappings đã chốt tại D11.

| Claim category | Supported | Uncertain | Unsupported |
|---|---|---|---|
| Summary overview | Keep | Fail nếu không đủ căn cứ publish (giữ current strict baseline) | Fail |
| Key topic | Keep | Drop | Drop |
| Mandatory core / lifecycle | Keep nếu tất cả mandatory gates pass | Drop artifact (P0-01) | Drop artifact (P0-01) |
| Nullable optional field | Keep | Null + appropriate review nếu an toàn | Null + appropriate review nếu an toàn |
| Temporal expression | Apply D06 gate | Unresolved nếu raw có grounding an toàn | Loại claim; apply module-specific requirements |
| Temporal context | Use only if eligible/bound | Không bổ sung context | Không sử dụng |
| Absence | Genuine `[]` nếu original empty list | Fail | Fail |
| Sparse duplicate | Safe representative selection | Không destructive merge | Không merge |

Theo P0-03 (§5.5), core phải self-contained về material conditions/scope và verifier phải kiểm tra ngữ nghĩa sẽ publish. Không nullify condition nếu làm biến conditional plan thành unconditional commitment; nếu không chứng minh được safe nullification thì drop artifact. Không tự chọn event type `other` khi type không supported, không tạo fake resolution để thỏa Timeline schema. Missing optional fields như rationale/severity không tự động buộc review nếu thực sự không được nêu. Unsupported owner không được sửa thành tên khác từ transcript sau verifier; giữ null/review hoặc chọn representative đã verify đúng field. Nếu không còn mandatory evidence hợp lệ, loại artifact hoặc fail toàn request theo D11. Giữ recomputation và binding invariants sau mọi filtering, nullification, temporal computation và representative selection.

**Acceptance:** Test exact verdict coverage, duplicate/unknown/missing IDs, state mutation, profile/model/revision mismatch, supported/uncertain/unsupported core và optional claims, lifecycle corrections/cancellations/reopening, absence cho cả năm list modules, rejected-all không biến thành verified absence, applicability mismatch, dependency-only và mixed targets, N09/X13, temporal orientation/context binding, sparse duplicate/false merge, same-target conflict, invalid/self/duplicate relationships, error propagation từ hints, injection payloads, unchanged claim content, recomputation và historical regression. Fake-provider tests chứng minh structural behavior, không chứng minh semantic quality. Live evaluation cần đo unsupported claim detection, false rejection, lifecycle/absence accuracy, duplicate precision/recall, conflict detection, temporal accuracy, leakage giữa groups, extraction omission/recall và verifier token usage. D13 đã chốt initial generation budgets; D14 đã chốt offline coverage; D15 đã chốt pilot dataset, independent review, four verifier probes, thresholds và workload; live spending cần authorization riêng. Một shared verifier có thể bị giới hạn bởi số claims/output tokens; không được cắt verdicts âm thầm hoặc thêm calls ngoài D08 để che lỗi.

**FTCR clarification (approved; §5.5):** P0-01–P0-04: mandatory supported gates, self-contained core, disposition/recompute và explicit allowed relationship endpoint/action matrix. Sparse missing relationship không chứng minh consistency; semantic completeness đo tại D15.

### D11 — Failure Policy

**Status: Approved** · **Scope:** Field, artifact, module, stage and request failure boundaries · **Principle:** Fail Closed at the Smallest Safe Boundary · **Contract:** v1 and ErrorEnvelope unchanged

**Objective:** Giữ tối đa thông tin hợp lệ mà không công bố unsupported claims, sai business state, fake absence hoặc contradictory facts. Tái sử dụng typed errors, strict parsing, source/evidence validation, deterministic safeguards, timeout và notification isolation của LLM-03/04; không tạo failure-management framework mới.

| ID | Decision | Approved rule |
|---|---|---|
| D11.1 | Failure Classification & Isolation | Fail closed tại phạm vi nhỏ nhất an toàn; ưu tiên field/artifact-level safeguards nhưng không partial module success hoặc vi phạm Contract v1. |
| D11.2 | Grouped Extraction Failure | Dừng pipeline khi required stage hoặc module gặp terminal failure; phân biệt skipped group với failed group; không tiếp tục generation không cần thiết hoặc fallback. |
| D11.3 | Structural & Source Validation Failure | Giữ strict group-level schema parsing; cô lập artifact-level source failures khi an toàn, bảo toàn original identities; không tự repair schema hoặc source references. |
| D11.4 | Field-level Rejection & Review | Nullify unsupported/uncertain optional fields nếu không làm sai core semantics; giữ existing review reasons; không dùng review flag để hợp thức hóa hallucination hoặc bỏ mất condition. |
| D11.5 | Business Lifecycle Exclusion | Loại obsolete, resolved, cancelled, completed hoặc non-qualifying artifacts theo evidence; mandatory business state phải đủ căn cứ; phân biệt lifecycle exclusion với hallucination trong diagnostics. |
| D11.6 | Strict Absence & Module Completeness | Giữ D10.4: chỉ initially empty list với supported absence được trả []; initially nonempty nhưng tất cả candidates bị loại phải fail closed; extended module-wide absence chỉ xem xét khi có evaluation và phê duyệt riêng. |
| D11.7 | Temporal & Cross-module Conflict Failure | Áp dụng D06/D07/D10 evidence-driven safeguards; chỉ nullify, unresolved hoặc drop khi có căn cứ và revalidation hợp lệ; không copy facts, arbitrary module priority hoặc publish contradictory claims. |
| D11.8 | Error Contract & Recovery Boundary | Giữ public ErrorEnvelope, HTTP mappings, retryability, timeout, cancellation và sanitized errors; không tự retry/repair, bảo toàn notification isolation; recovery mở rộng thuộc LLM-06/08 và Web Backend. |

**Current state:** `VerifiedExtractionService` thực hiện candidate orchestration, projection, source validation, evidence verification, safeguards và response building; map typed provider/validation errors qua `ExtractionServiceError`. `SourceValidator` có thể bỏ invalid key topics hoặc Action candidates có invalid sources, giữ original claim indexes; nếu overview sources sai hoặc tất cả original Action candidates bị loại thì fail. `TemporalReviewProcessor` yêu cầu supported overview và task, bỏ non-supported topics/tasks, clear optional fields theo verdict và xử lý temporal evidence theo LLM-04; chỉ original empty Action list với supported `actions.absence` được trả `[]`. `ValidatedExtraction` và `ResponseBuilder` kiểm tra invariants và deterministic recomputation. `schemas/errors.py`, `core/errors.py` và `core/middleware.py` giữ typed HTTP mappings và sanitized error envelope. `api/routes.py` có total use-case timeout và best-effort completion notification sau extraction; `ProviderTimeoutBound` giữ per-call timeout và cancellation propagation. `test_verified_extraction_service.py` có coverage cho evidence/schema failures, absence, timeout, cancellation, provider mapping và historical profiles. Đây là behavior tại baseline, không phải grouped pipeline đã triển khai.

**Failure isolation hierarchy:** Xử lý ở cấp field nếu có thể giữ nguyên verified core, cấp artifact nếu mandatory claims hoặc source references không hợp lệ, cấp module nếu không còn usable output hoặc verified absence, cấp stage nếu provider/schema/verdict failure, và cấp request nếu bất kỳ mandatory stage/module/invariant nào không thể hoàn thành. Successful safeguarded response có thể bỏ một số candidates hoặc nullify optional fields; đây không phải partial module success. HTTP 200 chỉ hợp lệ nếu mọi requested module còn đáp ứng Contract v1, kể cả khi có review flags. Không thêm public module failure statuses, không đổi failed requested module thành `null` hoặc `[]`.

**Grouped extraction fail-fast:** Chỉ chạy group có requested modules theo D08–D09. Skipped group không phải failed group. Nếu required Group A gặp terminal generation, parsing, source hoặc module failure, không chạy Group B/verification. Nếu required Group B gặp terminal failure, không verify hoặc publish Group A một mình. Một candidate bị loại riêng lẻ không phải terminal failure nếu module vẫn có thể đạt completeness gate. Không dùng phần call budget chưa tiêu để retry/fallback; không persist intermediate candidates để resume lần request khác.

| Situation (both groups requested) | Application-level calls already invoked | Outcome |
|---|---:|---|
| Invalid request / failed preflight before generation | 0 | Stop, mapped error |
| Group A generation/parsing failure hoặc terminal source/module failure | 1 | Stop, không chạy B/verifier |
| Group B generation/parsing failure hoặc terminal source/module failure | 2 | Stop, không chạy verifier |
| Shared verifier generation/output failure | 3 | Stop, không publish unverified candidates |
| Safeguards/module completeness/recomputation failure sau verification | 3 | Stop, mapped error |
| All gates pass | 3 | Contract v1 completed response |

Call counts giả định lỗi xảy ra sau generation invocation tương ứng; prompt preparation/deadline có thể dừng trước invocation. Single-group requests vẫn cần hai calls khi thành công. Không suy ra số lần billing từ call count. Giữ one shared verifier; không thêm per-field/per-module recovery calls.

**Structural vs source vs semantic validation:** Strict group-level parsing reject malformed JSON, missing/extra fields, wrong type/enum, sai group keys/null mask hoặc typed model invariant failure, kể cả một nested candidate sai schema. Không parse salvage từng item, coercion, tự điền fields hoặc sửa JSON. Sau typed parsing, artifact-level source reference failure có thể cô lập nếu các artifacts còn lại độc lập hợp lệ; không tự thay source IDs hoặc renumber claims. Ví dụ hai Decisions đúng schema, PostgreSQL cite `seg-001` hợp lệ, Redis cite `seg-999` không tồn tại: loại Redis, verify PostgreSQL. Nếu chỉ có Redis thì module terminal failure. Summary overview source failure là request failure; invalid key topic có thể drop theo current granularity. Invariants đã được schema bắt (ví dụ invalid temporal subset, duplicate IDs nếu schema enforce) thuộc structured-output failure; provenance bị hỏng trong trusted internal state thuộc internal failure, không coi là một candidate thông thường để bỏ qua.

| Failure class | Handling |
|---|---|
| Invalid candidate/verifier structure, missing/duplicate/unknown verdict, invalid model-returned relationship metadata | `502 INVALID_STRUCTURED_OUTPUT` |
| Source/semantic evidence insufficient for a requested module | `502 UNVERIFIED_EVIDENCE` |
| Internal identity/state mutation or recomputation mismatch | `500 INTERNAL_ERROR` theo typed failure policy của SIX_MODULE; giữ historical mappings theo D12/D14. |
| Provider/model consistency or configuration failure | Existing provider mapping; model mismatch → `503 PROVIDER_CONFIGURATION_ERROR` |

**Field-level rejection and review:** Mandatory core/qualification claims phải đủ evidence; chỉ nullify non-supported nullable optional fields nếu phần còn lại giữ đúng verified meaning. Optional field có thể là essential qualifier về mặt nghiệp vụ dù nullable ở schema. Không xóa điều kiện để biến conditional plan thành unconditional commitment, không clear raw temporal field nếu làm mất essential qualifier, không tự sửa sai owner/date xuất hiện ngay trong core text. Không tự rewrite core, tìm source thay thế, sinh corrected value hoặc lấy từ artifact khác.

| Module | Mandatory content/state | Safe optional handling |
|---|---|---|
| Summary | Supported overview | Drop invalid/non-supported key topics; không rewrite overview |
| Actions | Supported task/commitment | Existing owner/priority/context/deadline safeguards của LLM-04 |
| Decisions | Supported decision, finalized/active qualification | Clear rationale/alternatives nếu không đổi core |
| Issues | Supported issue, unresolved state | Clear raised_by/severity nếu an toàn |
| Follow-ups | Supported item, active state, essential condition/trigger | Clear responsibility/optional target chỉ khi giữ đúng nghĩa và D06/D10 applicability |
| Timeline | Supported event/state/type/raw statement và temporal grounding | Không dùng `other` hay fake resolution làm fallback; bỏ optional temporal context không đủ evidence theo D06 |

Giữ existing review reason enum: `owner_unconfirmed`, `speaker_unmapped`, `evidence_unverified`, `claim_uncertain`, `conflicting_statements`, `temporal_unresolved`, `date_range_needs_confirmation`. Python sinh reasons theo module policy, de-duplicate và derive `needs_review` từ reasons. Bảo toàn mapping cụ thể của LLM-04 (ví dụ owner unsupported → null và `owner_unconfirmed`, không tự thêm mọi reason). Optional rationale/alternatives/severity không được đề cập có thể null không review; extracted nhưng unsupported → clear và appropriate review. Uncertain temporal raw chỉ giữ khi grounding an toàn và unresolved theo D06; không giữ unsupported content chỉ vì có review flag.

**Example:** Transcript “Cả nhóm thống nhất dùng PostgreSQL.” Candidate bổ sung rationale “hiệu năng cao hơn MongoDB” và alternative “MongoDB” không có evidence. Giữ Decision PostgreSQL nếu core/active state supported; rationale và alternatives null, `needs_review=true` với `evidence_unverified` phù hợp. Nếu core thực chất chỉ là proposal, loại Decision. Không tự viết rationale mới.

**Business lifecycle exclusion:** Phân biệt obsolete/superseded, resolved, cancelled, completed, non-qualifying và unsupported/hallucinated artifacts trong internal diagnostics; không thêm public lifecycle enum hoặc persistence. Mandatory state phải supported (D02–D05, D10.3). Nếu core supported nhưng state uncertain/unsupported thì không publish artifact dưới trạng thái chưa xác lập; review chỉ giữ uncertainty ở phần không làm mất mandatory qualification. Supported lifecycle không cứu unsupported core. Correction cần evidence cùng target/scope, không last-statement-wins. Historical Timeline event đã xảy ra vẫn có thể hợp lệ dù Follow-up tương ứng completed. Assignment hoặc chọn giải pháp không đồng nghĩa issue resolved. Không tạo replacement artifact nếu extractor bỏ sót quyết định mới. Exclusion metadata, nếu cần, phải bind original candidate identity và đủ để kiểm tra invariants; exact internal types/reason matrix còn là chi tiết implementation.

**Strict Absence & module completeness (approved, not extended):** D11.6 khóa lựa chọn Strict Absence, bảo toàn D10.4 và baseline. Chỉ requested list module có original empty array mới sinh absence claim; absence phải supported độc lập trên complete transcript. Không dùng filtered array hoặc lifecycle exclusion làm bằng chứng về module-wide absence. Summary là object với supported overview, không có whole-module absence.

| Original requested module state | After validation / verification / safeguards | Result |
|---|---|---|
| Unrequested | `null` | Valid module state |
| List initially empty | Supported absence | `[]` |
| List initially empty | Uncertain / unsupported absence | `502 UNVERIFIED_EVIDENCE` |
| List initially nonempty | At least one usable artifact | Retained list, nếu all other gates pass |
| List initially nonempty | All source-invalid / unsupported / unsafe | `502 UNVERIFIED_EVIDENCE` |
| List initially nonempty | All excluded by lifecycle or conflict | `502 UNVERIFIED_EVIDENCE` |
| Summary requested | Overview unsupported/uncertain hoặc invalid sources | `502 UNVERIFIED_EVIDENCE` |

Ví dụ: `seg-001` chốt demo thứ Sáu, `seg-002` hủy demo, `seg-003` chốt release MVP tuần sau. Nếu extractor chỉ sinh demo cũ, việc verifier xác nhận cancellation không chứng minh absence vì release đã bị bỏ sót. Ngay cả khi không có `seg-003` và thực sự không còn event, original nonempty list bị loại hết vẫn phải fail closed theo policy đã chốt. Nếu extractor đúng từ đầu và trả `[]`, supported absence cho phép success. Trade-off là có thể false reject genuine absence khi extractor sinh obsolete candidates. Không thêm module-wide absence claim cho nonempty list trong LLM-05; Extended Absence chỉ xem xét sau evaluation về false rejection/lifecycle exclusion và phê duyệt riêng, không tự thêm verification call.

**Temporal & cross-module failure:** Giữ D06 null/range/unresolved semantics, orientation, context binding và recomputation. Missing deadline/target hoặc pure dependency không phải failure. Supported nhưng grammar/context không đủ để resolve → unresolved + review; uncertain raw chỉ giữ khi có grounding; unsupported deadline bị loại theo module semantics. Timeline thiếu temporal grounding bắt buộc phải drop. Follow-up applicability mismatch (raw target “thứ Sáu” nhưng expression null) không được giải quyết bằng tự trích expression, copy Timeline date hoặc publish null resolution như pure dependency; drop candidate nếu không có safe verified transformation. Internal verified context sai request/revision/target là invariant violation.

| Relationship / conflict | Approved handling |
|---|---|
| Deadline task vs review task khác ngày | Khác temporal role, không mặc định conflict |
| Exact date nằm trong supported range của cùng target | Không mặc định conflict chỉ vì độ chính xác khác nhau; xét scope, role và evidence |
| Explicit correction cùng target/scope | Loại superseded claim/artifact theo verdict, không lấy ngày từ module khác |
| Same target/scope/occurrence/role, incompatible supported dates | Chỉ downgrade/drop khi policy, verdict và deterministic revalidation cho phép; nếu không thể an toàn thì fail closed |
| Duplicate với owner/condition/time khác nhau | Xử lý conflict trước khi chọn representative; không destructive merge hoặc copy facts |

Không ưu tiên Action hơn Timeline, không chọn latest statement, majority vote, confidence hoặc nhiều source IDs hơn. Không tự sửa verifier verdict hoặc calendar result. Nếu semantic inconsistency không có safe transformation, trả `UNVERIFIED_EVIDENCE`; nếu internal state/invariants bị hỏng, `INTERNAL_ERROR` theo SIX_MODULE policy. D14.6 yêu cầu bảo toàn historical error behavior, gồm các recomputation failures hiện được map thành `INVALID_STRUCTURED_OUTPUT`; không đổi expected historical tests để khớp policy mới. Invalid relationship output do model trả thuộc structured-output error. Sau mọi exclusion/downgrade/deduplication phải chạy module completeness gate theo D11.6; không biến all-rejected list thành genuine absence. Sparse relationship output không đảm bảo phát hiện toàn bộ conflicts; cần evaluation.

**Public errors, retry and recovery:** Giữ existing `ErrorEnvelope` fields (`statusCode`, `code`, `message`, `request_id`, `retryable`, `retry_after_seconds`, `errors`) và `HTTP_STATUS_BY_ERROR`; không thêm public stage/module-specific error codes. Các mapping dưới đây phản ánh schema/implementation baseline, không khẳng định mọi capacity/context feature đã triển khai.

| HTTP | Error code | Retry policy |
|---:|---|---|
| 400 | `VALIDATION_ERROR`, `UNSUPPORTED_CONTRACT_VERSION` | No automatic retry |
| 401 | `AUTHENTICATION_REQUIRED` | Fix service credentials |
| 403 | `SERVICE_FORBIDDEN` | No |
| 413 | `PAYLOAD_TOO_LARGE`, `TRANSCRIPT_TOO_LONG` | Fix input / workflow |
| 422 | `EMPTY_TRANSCRIPT` | Fix transcript |
| 429 | `CAPACITY_LIMIT` | According to Web job policy |
| 502 | `PROVIDER_FAILURE` | Default false; only classified transient failures may be retryable |
| 502 | `INVALID_STRUCTURED_OUTPUT`, `UNVERIFIED_EVIDENCE` | No automatic retry; non-retryable envelope |
| 503 | `PROVIDER_RATE_LIMIT` | Retryable under Web job policy |
| 503 | `PROVIDER_CONFIGURATION_ERROR` | Fix configuration first |
| 504 | `PROVIDER_TIMEOUT`, `REQUEST_TIMEOUT` | Retryable under bounded Web job policy |
| 500 | `INTERNAL_ERROR` | Default false |

Provider HTTP 429 → public 503; provider HTTP 401/403 → public 503 configuration error, khác service authentication 401. Baseline `ProviderTruncatedResponseError` kế thừa `ProviderFailureError`, nên truncated output → `502 PROVIDER_FAILURE`; invalid candidate/verifier JSON/schema → `502 INVALID_STRUCTURED_OUTPUT`. Giữ mapping này; không silently repair truncated content. `retry_after_seconds` chỉ khi retryable, positive finite delay; service mapping hiện chấp nhận tối đa 86,400 giây. `retryable=true` không có nghĩa service đã retry. LLM-05 không automatic retry/fallback/repair; Web Backend sở hữu job retry/persistence/idempotency. Một retry toàn HTTP request là execution khác và có thể phát sinh chi phí lặp. Bounded structured repair thuộc LLM-06; windowing/aggregation thuộc LLM-07; reliability/capacity/cost/observability mở rộng thuộc LLM-08. Không đưa những features này vào phạm vi D11.

**Timeout, cancellation and notifications:** Preserve per-generation `ProviderTimeoutBound` và total extraction use-case timeout tại `api/routes.py`. Defaults baseline 60s/call, 180s/use case; không xác nhận `.env` thực tế. D13 đã duyệt initial evaluation 90s/call, 300s/request cho LLM-05, giữ historical settings và xác nhận upstream compatibility trước pilot activation. Không reset total deadline giữa groups, không bắt đầu call khi hết budget, không swallow cancellation hoặc tiếp tục background extraction sau timeout. Provider timeout và total request timeout giữ code riêng; cancellation local không bảo đảm provider ngừng billing. Giữ best-effort completion notification (VT-058): chỉ schedule `extraction.completed` sau service thành công; notification scheduling/dispatch failure hoặc timeout không làm hỏng extraction result; extraction failed không schedule completion. Không thay đổi public response vì notification side effect.

**Diagnostics & recomputation:** Tận dụng typed sanitized errors và safe middleware; internal diagnostics nếu cần chỉ giữ allowlisted stage/module, failure category và call count, phân biệt lifecycle exclusions với unsupported claims. Không expose API key, transcript, candidate text, raw provider body, internal prompts hoặc sensitive exception/traceback. Giữ exact verdict coverage, original identities, request/revision binding, representative provenance, strict module completeness và deterministic recomputation trước public ID/timestamp assignment. Không thêm recovery manager, checkpoint database hoặc public ErrorEnvelope v2.

**Acceptance:** Tái sử dụng LLM-03/04 integration tests và fake provider; parameterize fail-fast tại preflight/A/B/verifier, single-group independence, 0/1/2/3 call paths, malformed nested schema/wrong group mask, individual/all invalid sources, unsupported/uncertain overview/topics/core/optional fields, condition-preserving rejection, lifecycle supersession/resolution/reopening/cancellation/completion, original empty supported/unsupported/uncertain absence cho năm list modules, all-rejected và all-lifecycle-excluded strict failures, pure dependency/missing/unsupported grammar, invalid mandatory Timeline temporal evidence, Follow-up applicability mismatch, cross-module conflicts vs valid overlap, invalid verdict/relationship metadata, provider error mapping (including truncation), retryability, per-call/total timeout, cancellation, tampered state/recomputation, no completion notification on failed extraction và notification failure isolation on success. Preserve historical profiles và Contract v1 shape. Live evaluation đo false rejection, lifecycle exclusion và all-rejected rates bên cạnh precision/recall và evidence safety; D15 đã chốt thresholds và false-rejection diagnostics; chưa chạy tests/model. Extended Absence là trade-off cần đánh giá, không phải phần đã duyệt.

**FTCR clarification (approved; §5.5):** P0-01–P0-04/P0-07: drop khi mandatory state không supported hoặc không giữ được essential condition; mọi exclusion có căn cứ. Strict Absence không đổi; safe rejection vẫn là delivery failure nếu expected 200.

### D12 — Pipeline Versioning

**Status: Approved** · **Scope:** Immutable pipeline profiles, grouped prompt/schema/verdict compatibility, activation and evaluation provenance · **Contract:** v1 unchanged · **Temporal policy:** v2 unchanged

**Objective:** Mở rộng cơ chế `PipelineProfile` hiện có để hỗ trợ grouped extraction 3+3, không phá historical LLM-03/04 profiles, temporal semantics hoặc khả năng tái lập evaluation. Version hóa các thành phần thực sự thay đổi; không xây dựng dynamic version management framework hoặc sao chép toàn bộ pipeline.

| ID | Decision | Approved rule |
|---|---|---|
| D12.1 | Approved Pipeline Profile | Bổ sung SIX_MODULE_PROFILE với tuple (extract-v1.2, candidate-v3, evidence-v1.5, v1.5, v2); giữ immutable allowlisted PipelineProfile và hai historical profiles, không tạo dynamic version framework. |
| D12.2 | Extraction Prompt Versioning | Một extraction bundle version extract-v1.2 cho shared system, Group A/B và sáu module instructions; giữ frozen historical bundles, không version riêng từng module hoặc stage. |
| D12.3 | Candidate Schema Versioning | Sử dụng candidate-v3 cho group-specific schemas và six-module aggregate; explicit stage-aware parser mapping, tái sử dụng existing artifact types, reject incompatible versions và không tự fallback. |
| D12.4 | Evidence & Verdict Versioning | Sử dụng evidence-v1.5 và verdict v1.5 cho complete checks, sparse relationships và generalized temporal metadata; explicit schema dispatch, bảo toàn legacy/V14 validators và strict compatibility. |
| D12.5 | Temporal Policy Compatibility | Giữ temporal policy v2, TemporalResolver, grammar và R01–R18; mở rộng profile-aware temporal eligibility/context adapters mà không làm yếu evidence binding hoặc thay đổi historical semantics. |
| D12.6 | Activation & Backward Compatibility | Chọn profile tại factory/composition boundary; chỉ đổi production default sang SIX_MODULE_PROFILE sau acceptance LLM-05.4; historical profiles chọn explicit cho regression/evaluation, không public selector hoặc automatic fallback. |
| D12.7 | Processing Metadata & Stage Provenance | Giữ public Contract v1; public prompt_version là grouped bundle version, evidence_prompt_version là shared verifier version; kiểm tra cùng provider/model, giữ internal stage provenance và tổng hợp usage chỉ khi mọi stage đã chạy đều có usage. |
| D12.8 | Evaluation Reproducibility & Acceptance | Giữ historical runner, dataset, expectations, scorer và fingerprints; explicit evaluation profile, reuse provenance helpers, phân biệt runtime/generation/evaluation identity; version mới khi cần, không reuse response sai provenance; kiểm thử compatibility và historical regression. |

**Current state:** Tại revision baseline, `PipelineProfile` là frozen dataclass với năm fields (`extraction`, `candidate`, `evidence`, `verdict`, `temporal_policy`), kiểm tra allowed combinations. Factory mặc định dùng `TEMPORAL_PROFILE`, inject cùng provider và processor/resolver vào service. Registry/parser chỉ hỗ trợ extraction/candidate versions hiện có. `EvidenceVerifier` chọn V14 hoặc legacy output model; `validation_models.py` kiểm tra tương thích evidence/candidate/verdict. `temporal_eligibility.py` và `temporal_context.py` có checks gắn với v1.4, candidate-v2 và Action raw due expression. `ResponseBuilder` hiện tổng hợp metadata hai generations. `evaluation/runtime.py` tạo app theo production default, trong khi `evaluation/provenance.py` và `evaluation/deepseek_runner.py` yêu cầu temporal profile/versions cụ thể. Không thể chỉ thêm một profile constant hoặc đổi factory default mà bỏ qua các boundaries này.

**Approved profile matrix:**

| Component | LEGACY_PROFILE (LLM-03) | TEMPORAL_PROFILE (LLM-04) | SIX_MODULE_PROFILE (LLM-05 target) |
|---|---|---|---|
| Extraction | `extract-v1.0` | `extract-v1.1` | `extract-v1.2` |
| Candidate | `candidate-v1` | `candidate-v2` | `candidate-v3` |
| Evidence | `evidence-v1.3` | `evidence-v1.4` | `evidence-v1.5` |
| Verdict | `legacy` | `v1.4` | `v1.5` |
| Temporal policy | `legacy` | `v2` | `v2` |
| Supported modules when complete | Summary, Actions | Summary, Actions | All six |
| Extraction strategy | Single | Single | Fixed Group A/B (3+3) |
| Calls on success | 2 | 2 | 2–3 |
| Public contract | 1.0 | 1.0 | 1.0 |

Chỉ cho phép các tuple tương thích đã duyệt. Giữ năm fields của `PipelineProfile`; orchestration, lifecycle, deduplication, failure semantics và relationship implementation được bind bởi profile và runtime revision, không cần version field riêng cho từng feature. Capability và extraction strategy phụ thuộc selected profile, không tự đổi profile theo requested module count. Ví dụ Action-only dưới SIX_MODULE vẫn chạy Group A và verifier v1.5, không chuyển về TEMPORAL. Incompatible configuration phải reject trước provider generation; không tự sửa hoặc fallback. Các profile lịch sử và behavior của chúng vẫn được bảo toàn khi chọn explicit.

**Extraction prompt bundle:** `extract-v1.2` bao gồm shared system, Group A/B templates, sáu module instruction blocks và deterministic composition theo D09. Cả hai extraction stages dùng cùng bundle version; stage identity là internal metadata riêng. Không version từng module/stage. Historical Markdown bundles giữ nguyên; có thể đặt bundle mới tại `app/prompts/extract_v1_2/` để tránh nhầm với thư mục `v1_2/` đang dùng cho evidence (tên thư mục minh họa, chưa khóa). Khi bundle đã freeze cho evaluation, substantive changes đối với instructions/composition cần version mới tương thích và provenance mới; không âm thầm ghi đè historical bundle. Trước freeze có thể hoàn thiện trên feature branch; Git revision thay đổi không tự động bắt buộc bump prompt version nếu không đổi prompt semantics. Freeze revision/bundle trước benchmark.

**Candidate schema family:** `candidate-v3` bao gồm hai typed group roots và six-module aggregate theo D09.4; reuse `MeetingSummaryCandidate`, `KeyTopicCandidate`, `ActionItemCandidateV2`, `TemporalContextCandidate` và thêm bốn artifact types theo D09.5. Không đổi mọi artifact class thành hậu tố V3 chỉ vì root family đổi version.

| Candidate version | Server-selected stage | Expected typed model (new class names illustrative) |
|---|---|---|
| `candidate-v1` | Single | `SummaryActionsCandidate` |
| `candidate-v2` | Single | `SummaryActionsCandidateV2` |
| `candidate-v3` | Group A | `GroupACandidate` |
| `candidate-v3` | Group B | `GroupBCandidate` |
| `candidate-v3` | Aggregate | `SixModuleCandidate` (constructed/validated in Python, not a provider stage output) |

Parser dispatch dùng expected schema version và trusted stage identity từ server; không suy đoán từ model output, không thử lại bằng schema dễ chấp nhận hơn. Stage-specific requested module mask và strict typed parsing giữ theo D09/D11. Ví dụ Group A trả thêm `timeline_events` phải reject `INVALID_STRUCTURED_OUTPUT` dù Timeline là một key hợp lệ ở public Contract v1. Aggregate giữ original candidate identities, per-stage provenance và request/revision binding. Không đổi schema lịch sử hoặc làm yếu validations.

**Evidence and verdict compatibility:** `evidence-v1.5` ↔ verdict `v1.5` hỗ trợ D10 complete `checks` + sparse `relationships`, generalized temporal metadata, lifecycle/absence/applicability claims. Giữ ba statuses và historical legacy/V14 models, prompts, validators. Dùng explicit schema dispatch theo approved profile: `legacy` → legacy output, `v1.4` → V14 output, `v1.5` → extended V15 output (tên model minh họa). Không dùng nhánh mặc định “không phải V14 thì legacy” cho unknown version. Các historical evidence templates v1.0–v1.2 vẫn được giữ theo existing tests/consumers, không tạo thêm production profiles. Exact V15 field/reason compatibility matrix là implementation detail theo D10–D11; không tạo public enum mới. Validate cả tuple, expected parser, verdict set, relationship references, provider/model và state invariants, không chỉ kiểm tra mỗi version tồn tại trong registry.

**Temporal compatibility:** Giữ `temporal_policy="v2"`, TemporalResolver, calendar arithmetic, grammar, public TemporalResolution và R01–R18 theo D06. Thay đổi evidence schema hoặc thêm module adapter không đồng nghĩa đổi calendar semantics. Mở rộng explicit compatibility/claim recognition tại `temporal_eligibility.py`, `temporal_context.py`, `validation_models.py` và shared processing; không xóa checks về version, claim type, target, request, revision, source subset, reference/orientation hoặc verified context. TEMPORAL chỉ nhận Action raw due expression dưới candidate-v2/verdict v1.4; SIX_MODULE nhận Action raw due expression, Follow-up temporal expression và Timeline temporal expression dưới candidate-v3/verdict v1.5, qua cùng policy v2. Legacy behavior giữ nguyên. Cùng verified input phải cho cùng deterministic result; không tuyên bố prompt mới luôn extract expression/verdict giống prompt cũ. Chỉ đổi temporal policy version nếu calendar/temporal semantics thực sự thay đổi.

| Expression (anchor 2026-12-07; giả định reference/orientation phù hợp, evidence hợp lệ) | LLM-04 v2 | LLM-05 v2 |
|---|---|---|
| “ngày mai” | 2026-12-08 | 2026-12-08 |
| “thứ Sáu” | 2026-12-11 | 2026-12-11 |
| “tuần sau” | 2026-12-14..2026-12-20 | 2026-12-14..2026-12-20 |
| “ngày 15”, thiếu verified context | unresolved | unresolved |
| “thứ Sáu tuần trước”, grammar chưa hỗ trợ | unresolved | unresolved |

**Activation and backward compatibility:** Factory/composition root chọn một approved profile cho service. Không public selector/version negotiation, không runtime model-driven selection hoặc automatic downgrade/fallback. Production mặc định giữ `TEMPORAL_PROFILE` trong quá trình phát triển; incomplete SIX_MODULE không được quảng bá là đã hỗ trợ sáu modules. Explicit test/evaluation composition dùng profile mới và kiểm tra capabilities thực tế khi triển khai từng phần. Sau acceptance LLM-05.4, mới chuyển production default sang `SIX_MODULE_PROFILE`. Historical profiles vẫn inject explicit; public request/response/ErrorEnvelope v1 không thay đổi. Regression của historical profile khác với yêu cầu output text mới giống từng chữ của profile cũ.

| Milestone (planning proposal; activation gate approved) | Production default | Target activity |
|---|---|---|
| LLM-05.1 | TEMPORAL | Register profile and shared versioned contracts; prepare explicit composition |
| LLM-05.2 | TEMPORAL | Integrate Group A under explicit tests |
| LLM-05.3 | TEMPORAL | Integrate Group B and shared temporal processing |
| LLM-05.4 | TEMPORAL until acceptance, then SIX_MODULE | Six-module integration, regression, evaluation provenance and activation |

Activation yêu cầu sáu modules đáp ứng Contract v1, 63 nonempty module subsets, profile/version compatibility, historical regression, temporal v2 và N09/X13, D11 failure policy, historical evaluation runtime tách khỏi production default và capability/configuration checks theo D13 và mandatory offline gates theo D14 (approved), live acceptance theo D15 (approved, chưa thực thi). Không tự activate chỉ vì profile registration hoàn thành.

**FTCR activation protocol (P0-05):** Explicitly compose historical evaluation services before changing production default. Freeze evaluated release-candidate code and actual effective settings, including profile/model/budgets/timeouts. Prefer controlled startup/deployment selection at the composition boundary (no public or per-request selector). If source default changes in a separate commit, preserve original generation provenance; require activation-only verification of exact diff, full offline regression and actual effective composition/configuration, plus a documented decision on whether live regression is required. Do not claim a response from an earlier revision was generated by the activation revision. Exact activation mechanism and rerun criteria remain implementation details to lock; D12.6 gate unchanged.

**Processing metadata and stage provenance:** Public `processing.prompt_version="extract-v1.2"`, `evidence_prompt_version="evidence-v1.5"` cho mọi successful SIX_MODULE request, dù một hay hai groups chạy. Không thêm public per-stage fields, profile selector hoặc candidate/verdict version keys. Internal stage records giữ identity, approved versions, requested module subset, provider/model, started/completed timestamps, usage và effective generation settings cần thiết cho evaluation. Model ID thực tế phải nhất quán qua mọi executed stages; provider/model mismatch xử lý theo D11 (`PROVIDER_CONFIGURATION_ERROR` khi model mismatch), không lấy model ID stage cuối che lỗi. D13 đã duyệt initial model/configuration và stage-specific budgets; ghi effective settings thay vì chỉ global defaults, kể cả reasoning ở trạng thái provider default. Public usage là tổng input/output tokens của tất cả executed generations khi mọi stage đều cung cấp usage hợp lệ; một stage thiếu usage → `token_usage=null`, không coi missing là zero. Skipped groups không tính là missing usage.

| Stage (illustrative, not measured) | Input tokens | Output tokens |
|---|---:|---:|
| Group A | 9,000 | 1,200 |
| Group B | 9,500 | 1,500 |
| Shared verification | 10,000 | 1,800 |
| Public total if all usage present | 28,500 | 4,500 |

Giữ UTC RFC3339 processing interval: `started_at` từ generation đầu tiên đã thực thi; `completed_at` khi hoàn thiện response sau mandatory stages, không nhỏ hơn start hoặc recorded completion. Không dùng tổng stage durations giả làm wall-clock interval. Stage-level metrics chỉ là internal/evaluation provenance, không cần database hoặc public metadata v2. Không tính billing từ số calls/tokens khi dữ liệu giá/usage không đầy đủ.

**Evaluation reproducibility:** Tái sử dụng `evaluation/provenance.py`, `evaluation/runtime.py`, runner/reporting helpers và historical datasets, expectations, scorer, reviews/fingerprints. Giữ ba lớp identity độc lập:

| Identity | Meaning / required binding |
|---|---|
| Runtime identity | Actual service Git SHA, clean worktree, source/build hash, approved profile và runtime configuration (secret-free). |
| Generation fingerprint | Pre-call: dataset/content identity, request hash, actual runtime identity, requested model/configuration, effective stage settings, extraction strategy/profile (P0-06). |
| Observed execution metadata | Post-call: returned model, actual upstream route if available, usage, latency, cost, outcome and response hash; bind to the planned generation/run, not a prerequisite for pre-call fingerprint. |
| Evaluation fingerprint | Exact saved response hashes (hoặc missing status), scorer version, expectation overlay, rubric và review identity. |

Tại baseline, `evaluation/runtime.py` gọi `create_app(settings=...)` rồi `build_runtime_identity(...)`; `evaluation/provenance.py` yêu cầu `TEMPORAL_PROFILE`, `deepseek_runner.py` cũng kiểm tra historical prompt versions. Nếu chỉ đổi production default, historical evaluation runtime sẽ bị từ chối vì serve sai profile. Trước activation cần explicit historical TEMPORAL composition và verify actual service identity; giữ authenticated loopback evaluation runtime và historical entrypoint behavior. LLM-05 evaluation chọn SIX_MODULE explicit và dùng compatible identity/runner configuration riêng, reuse helpers thay vì copy toàn subsystem. D15 đã chốt evaluation strategy, thresholds và provenance requirements; exact new evaluation entrypoint và fingerprint schema identifiers vẫn là implementation details; thay đổi không tương thích về identity/fingerprint material phải có version mới, không tính lại historical fingerprints bằng logic mới dưới identifier cũ. Stage-specific limits đã duyệt tại D13 phải bind effective settings, không chỉ global defaults; ghi nhận configuration changes trong generation fingerprint. Không ghi secrets vào provenance.

| Evaluation purpose | Required approach |
|---|---|
| Re-score saved LLM-04 responses | Historical-compatible offline scorer, exact response/review/expectation identities; không gọi provider |
| Regression historical profile trên codebase mới | Explicit TEMPORAL/LEGACY profile, ghi revision/source hash mới |
| Tái lập runtime benchmark lịch sử | Pin historical Git SHA, dependency lock và runtime settings tương ứng; không coi profile tuple giống nhau là đủ |
| New LLM-05 run | Explicit SIX_MODULE, actual runtime identity, new generation provenance, response-bound reviews |

Không reuse prediction của TEMPORAL như output đã sinh bởi SIX_MODULE; vẫn dùng historical outputs làm comparison baseline có label/provenance đúng. Không mix artifact directories hoặc approval records giữa runtime/configuration khác nhau. Preserve historical LLM-04.5 generation identity khi re-score bằng approved expectation/scorer versions mới; chỉ evaluation fingerprint thay đổi khi evaluation inputs đổi. Reproducible scoring và reproducible runtime configuration không đồng nghĩa hosted model sinh output giống từng byte, kể cả temperature=0.

**Combined comparison:** Theo D08, Combined Extraction là experimental baseline, không phải production profile hoặc fallback. Nếu cần, evaluation adapter tối giản với strategy/experiment identity riêng, cùng model, transcript, temporal policy v2 và verification requirements tương đương; không gắn output Combined với generation identity của Grouped 3+3. Không thêm full duplicate production framework. D15 đã chốt paired comparison trên sáu development cases, comparable settings, distinct experiment identities và acceptance report; không bắt buộc Grouped vượt Combined mọi metric.

**Acceptance:** Reuse `tests/unit/services/test_pipeline_profile_b3.py`, registry/parser tests, existing temporal/factory tests và `tests/evaluation/test_runtime_identity.py`. Test three approved tuples, incompatible extraction/candidate/evidence/verdict/temporal combinations, unknown versions, injected dependency mismatches, group-aware dispatch, historical schema and prompt compatibility, V14/V15 mismatch, shared temporal parity/context binding, same-provider/model invariant, one-/two-group metadata and token aggregation (including missing usage), actual runtime identity mismatch, explicit historical runtime selection after production default changes, distinct revision/source hashes, cross-profile response reuse rejection, separate generation/evaluation fingerprints and historical offline scoring without provider calls. Run full historical regression plus D08–D11 acceptance before default activation. These are required coverage items, not executed results. D13 specifies initial model/settings and measurement policy; D14 defines the approved testing strategy and offline gates; D15 defines the approved live evaluation protocol, workload and final acceptance thresholds; actual case/spending authorization remains separate.

**FTCR clarification (approved; §5.5):** P0-05/P0-06: explicit historical composition trước activation; freeze release candidate/effective settings, activation-only verification khi đổi source default; pre-call fingerprint tách observed metadata.

### D13 — Model & Token Budget

**Status: Approved** · **Scope:** Model selection, provider configuration, stage budgets, context capacity, temperature/reasoning, timeout, cost and generation provenance · **Profile:** `SIX_MODULE_PROFILE` · **Contract:** v1 unchanged

**Objective:** Đảm bảo grouped extraction 3+3 và shared verifier có đủ capacity để xử lý sáu modules với chất lượng, chi phí và latency hợp lý. Giữ model baseline để hạn chế biến nhiễu trong evaluation, tận dụng existing provider overrides, dùng fixed configurable budgets thay vì dynamic allocation. Không hy sinh evidence, condition hoặc completeness để tiết kiệm tokens.

| ID | Decision | Approved rule |
|---|---|---|
| D13.1 | Model Selection | Tiếp tục sử dụng deepseek/deepseek-v4.1-flash-1017 làm model chính cho LLM-05; giữ configurable model ID, không dùng moving latest alias hoặc tự chuyển model; xác nhận capability trước live evaluation. |
| D13.2 | Provider & Structured Output | Tái sử dụng OpenRouterAdapter, cùng configured provider/model cho mọi stage, json_object và strict validation; giữ require_parameters=true, allow_fallbacks=false, không thêm application-level routing. |
| D13.3 | Stage-specific Output Budget | Sử dụng fixed configurable budgets khởi điểm Group A=8192, Group B=8192, Verifier=12288; áp dụng qua existing ProviderRequest overrides cho SIX_MODULE_PROFILE, giữ historical profile behavior; xác nhận endpoint limits và điều chỉnh bằng evaluation. |
| D13.4 | Context Window & Input Budget | Phân biệt context capacity, output limit, request bytes và operational budget; giữ complete transcript, dùng bounded pilot evaluation envelope và đo usage; không silently truncate hoặc triển khai windowing engine trước LLM-07. |
| D13.5 | Temperature & Reasoning | Giữ temperature=0 cho cả ba stages, reasoning behavior tương thích baseline; không thêm dynamic reasoning hoặc thay đổi explicit reasoning settings khi chưa có controlled evaluation. |
| D13.6 | Timeout & Deadline Budget | Đề xuất initial LLM-05 evaluation configuration 90s/provider call và 300s/request; giữ total deadline, cancellation, fail-fast, không retry; xác nhận upstream timeout compatibility trước pilot activation và giữ historical benchmark settings. |
| D13.7 | Token Optimization & Cost | Ưu tiên selected module instructions, compact hints, shared artifact contexts, sparse relationships và deterministic processing; ước lượng cost bằng actual usage và route pricing, ghi cost nếu khả dụng; không coi missing cost là zero hoặc spend authorization là hard cap. |
| D13.8 | Truncation, Measurement & Reproducibility | Giữ D11 fail-closed khi truncated/incomplete output, không silent repair hoặc extra calls; đo per-stage tokens, latency, artifact/claim count và cost; bind effective configuration vào generation fingerprints, kiểm thử regression và điều chỉnh budgets dựa trên authorized evaluation. |

**Current state:** Tại baseline, `app/core/config.py` và `.env.example` có default model free, `OPENROUTER_MAX_OUTPUT_TOKENS=2048`, temperature 0, provider timeout 60s, request timeout 180s, request body limit 10 MiB. `ProviderRequest` đã hỗ trợ `max_output_tokens`, `temperature`, `structured_output_mode`; `OpenRouterAdapter` dùng override nếu có, gửi `stream=false`, JSON object response format khi configured, `require_parameters=true` theo default, `allow_fallbacks=false`, và reject `finish_reason=length`/non-stop output. `ProviderTimeoutBound` và adapter đều có timeout handling. `ProviderResult` hiện giữ model, finish reason, content và optional usage; không mặc định đã lưu actual billed cost, reasoning tokens hoặc upstream route. Renderer hiện set verifier temperature 0. Existing response builder chỉ aggregate usage khi mọi generation có usage. Không cần redesign provider interface để đặt fixed output limits; telemetry bổ sung nếu cần là minimal internal/evaluation data.

**Historical evaluation evidence:** Theo các báo cáo LLM-03.7.2, LLM-04.5 và LLM-04.5D đã đối chiếu trong phân tích D13, baseline benchmark dùng `deepseek/deepseek-v4.1-flash-1017`, 8,192 max output tokens/call, temperature 0, JSON object mode, 60s/provider và 180s/request. Đây là reported benchmark settings, không phải `.env` hiện tại được xác minh. LLM-04.5 so sánh cùng 16 synthetic cases:

| Metric (reported) | LLM-03 | LLM-04 |
|---|---:|---:|
| Successful extraction | 16/16 | 16/16 |
| Action Item F1 | 97.30% | 100% |
| Total input tokens | 114,802 | 128,392 |
| Total output tokens | 45,880 | 70,692 |
| Total tokens | 160,682 | 199,084 |
| Mean processing latency | 16.997s | 30.664s |
| Median processing latency | 14.844s | 26.510s |
| Maximum processing latency | 41.578s | 80.309s |

LLM-04.5 strict v1 acceptance chưa đạt; v2 đạt các tiêu chí D19 áp dụng sau approved offline adjudication, không phải live rerun. Dataset nhỏ và synthetic, chỉ đánh giá hai modules, chưa chứng minh six-module quality hoặc long-meeting capacity. Output tokens tăng khoảng 54.1% và mean latency tăng khoảng 80.4% từ LLM-03 sang LLM-04, nhưng báo cáo cấp request không đủ để quy nguyên nhân cho extraction hay verifier. D13 yêu cầu stage-level measurement thay vì suy đoán.

**Model & provider selection:** Giữ model snapshot `deepseek/deepseek-v4.1-flash-1017` qua existing OpenRouter adapter, cấu hình model ID từ settings, không hardcode vào business logic hoặc dùng moving `latest` alias. Giữ same configured provider/model và returned-model consistency qua mọi executed stages theo D08/D12. `allow_fallbacks=false` không tự đảm bảo pin một upstream endpoint; ghi nhận route/provider nếu provider cung cấp thông tin, không thêm dynamic routing hoặc fallback. Trước live evaluation xác nhận model availability, endpoint max completion tokens, effective context, JSON object capability, supported parameters, pricing và data-handling/privacy requirements. Không giả định zero data retention cho mọi upstream endpoint. Context window khoảng 1,048,576 tokens đã được nêu trong phân tích model listing ngày 2026-12-09; endpoint completion limit chính xác chưa xác minh được. Context capacity không đồng nghĩa maximum completion capacity. Nếu endpoint không hỗ trợ initial configuration, dừng và xem xét cấu hình có authorization; không tự downgrade model hoặc fallback.

**Initial evaluation configuration (approved starting point, not production acceptance):**

| Parameter | Historical LLM-04 benchmark | SIX_MODULE initial evaluation |
|---|---|---|
| Provider / model | OpenRouter / `deepseek/deepseek-v4.1-flash-1017` | Same |
| Extraction output limit | 8,192 for single extraction | Group A: 8,192; Group B: 8,192 |
| Shared verifier output limit | 8,192 | 12,288 |
| Temperature | 0 | 0 for all stages |
| Reasoning | Provider behavior at baseline, not explicitly configured | Preserve baseline-compatible behavior; no dynamic changes |
| Structured output | `json_object` | `json_object` + strict schema/claim validation |
| Streaming | false | false |
| `require_parameters` / `allow_fallbacks` | true / false | true / false |
| Per-generation timeout | 60s | 90s |
| Total request timeout | 180s | 300s |
| Calls on success | 2 | 2–3 (maximum 3 application-level calls) |
| Automatic retries / repair calls | 0 / 0 | 0 / 0 |
| Temporal policy / public Contract | v2 / v1 | v2 / v1 |

Stage-specific output limits chỉ áp dụng cho SIX_MODULE; historical profiles giữ global budget behavior và benchmark settings. Suggested configuration keys (tên chưa khóa): `OPENROUTER_GROUP_A_MAX_OUTPUT_TOKENS=8192`, `OPENROUTER_GROUP_B_MAX_OUTPUT_TOKENS=8192`, `OPENROUTER_VERIFIER_MAX_OUTPUT_TOKENS=12288`. Validate positive strict values và compatibility; inject effective limits bằng existing `ProviderRequest.max_output_tokens`, không thêm allocation class hierarchy. Timeout settings tái sử dụng existing per-call/request mechanisms, không mặc định thay đổi production defaults. Các giá trị đã được duyệt để bắt đầu evaluation, có thể điều chỉnh dựa trên authorized measurement và provenance; chưa xác nhận 12,288 completion tokens được endpoint thực tế hỗ trợ.

**Stage budget rationale:** Group A cần capacity cho Decisions, Issues và Actions (including raw due/context); Group B cần capacity cho Summary, Follow-ups, Timeline raw statements/context. Hints làm tăng input của Group B, không trực tiếp là output limit. Verifier xử lý toàn bộ claims, lifecycle, absence, applicability, temporal metadata và sparse relationships nên có limit lớn hơn. Một request chạy một group có tổng configured output limits 20,480; cả hai groups có 28,672. Đây là tổng giới hạn qua các calls, không phải số tokens bắt buộc sinh hay context capacity của một call.

| Module (illustrative workload) | Artifacts | Estimated claims |
|---|---:|---:|
| Summary | 1 overview + 4 topics | 5 |
| Actions | 8 | 40 |
| Decisions | 4 | 12 |
| Open Issues | 3 | 9 |
| Follow-ups | 5 | 20 |
| Timeline | 7 | 35 |
| Total | | 121 |

Nếu giả định mỗi serialized check khoảng 45 tokens, 121 checks cần khoảng 5,445 output tokens, 200 checks khoảng 9,000, chưa tính relationships, JSON overhead hoặc reasoning. Đây là estimation minh họa, không phải tokenizer measurement hoặc claim-count cap. Không bỏ mandatory claims, fields, relationships có căn cứ hoặc conditions để ép vừa budget. Max output limit không phải actual usage; tăng limit chỉ mở thêm capacity, không tự làm mọi request tăng chi phí theo cùng tỷ lệ.

**Context window & input budget:** Phân biệt HTTP payload bytes, effective model/endpoint context, rendered input tokens, output cap và operational envelope. Với stage s cần đảm bảo `input_s + output_limit_s + safety_margin_s <= effective_context_s`, tính cả system/module instructions, request context, participant/segment metadata, transcript, hints, claims và framing; không chỉ đếm raw transcript characters. Không dùng quy tắc ký tự chia 4 làm hard cap, đặc biệt với tiếng Việt và JSON. Giữ complete transcript cho mọi requested extraction stage và shared verifier; không chỉ verify trích đoạn hoặc thay transcript bằng hints. D13.4 duyệt bounded evaluation envelope và measurement; phạm vi khởi điểm minh họa là serialized transcript khoảng tối đa 16,000 tokens, rendered input mỗi stage mục tiêu không quá 32,768 tokens. Các giá trị input này chưa phải public limits/hard caps đã được nghiệm thu; không reject chỉ dựa trên estimation không đáng tin. Nếu xác định context thực sự không đủ, áp dụng existing failure contract, không silently truncate. Model-aware budgeting/windowing/long-transcript aggregation thuộc LLM-07.

**Temperature & reasoning:** Temperature 0 cho Group A, Group B và verifier. Không thêm per-stage temperature knobs khi không có nhu cầu. Existing renderer đã set verifier temperature=0; giữ behavior tương thích historical profile. Adapter baseline chưa cấu hình reasoning tường minh, nên không khẳng định reasoning đã bật/tắt trong benchmark. Reasoning có thể tiêu tốn completion budget: ví dụ 7,000 reasoning tokens trong budget 8,192 chỉ còn 1,192 cho JSON nếu cùng được tính vào cap. Đây là minh họa, phụ thuộc endpoint accounting. Nếu reasoning gây truncation/latency, thử controlled experiment được authorize trên development cases, chỉ dùng explicit settings khi capability được kiểm chứng; không adaptive reasoning theo claim count. Temperature=0 không bảo đảm hosted inference bit-identical.

**Timeout & deadline budget:** D13 duyệt 90s/provider và 300s/request cho initial LLM-05 evaluation. Ba calls tối đa danh nghĩa 270s, còn 30s margin cho local processing/orchestration; không bảo đảm actual local processing luôn vừa margin. Timeout là giới hạn dừng, không phải latency target. Giữ common provider timeout thay vì thêm per-stage deadline system; adapter timeout và wrapper phải tương thích, total use-case deadline không reset giữa groups. Ví dụ 25s A + 35s B + 50s verifier + 2s local = 112s (illustrative). Không bắt đầu stage khi hết deadline, không swallow cancellation, không retry/repair/fallback. Giữ existing 504 mappings, notification isolation và fail-fast D11. Xác minh Web Backend HTTP client/job deadline, gateway/reverse proxy và evaluation runner timeout đủ tương thích trước pilot activation; không đổi các service khác khi chưa có authorization. Local cancellation không chứng minh upstream ngừng xử lý/billing. Historical benchmark giữ 60s/180s.

**Token optimization & cost:** Render detailed rules cho requested modules, skip empty groups, compact hints, shared artifact contexts một lần mỗi target, sparse relationships, minimal candidate models và deterministic temporal/dedup/response building theo D06–D10. Ví dụ artifact context 100 tokens lặp sáu claims = 600 tokens; shared context 100 + sáu references 10 = 160 tokens (73.3% giảm riêng phần context minh họa, không phải toàn prompt). Không cần caching engine, output compression hoặc dynamic allocator để bắt đầu. Complete transcript và positive grounding vẫn bắt buộc.

| Stage (illustrative all-six request) | Input tokens | Output tokens |
|---|---:|---:|
| Group A | 10,500 | 2,000 |
| Group B | 12,000 | 2,500 |
| Shared verifier | 12,500 | 3,500 |
| Total | 35,000 | 8,000 |

Với mỗi stage, estimated cost USD = `(actual_input_tokens * input_price_per_million + actual_output_tokens * output_price_per_million) / 1,000,000`; tổng request là sum của executed stages. Sử dụng actual route pricing khi có; cache discounts, reasoning accounting, failed generations và phụ phí có thể làm khác phép tính đơn giản. Các kịch bản giá dưới đây được lấy từ phân tích D13 ngày 2026-12-09, chỉ là reference scenarios, không phải giá cố định hay actual billed cost đã xác minh:

| Reference price input / output (USD per 1M tokens) | Estimated USD/request (35k input, 8k output) | Estimated USD/1,000 requests |
|---|---:|---:|
| $0.020 / $0.20 | $0.00230 | $2.30 |
| $0.036 / $0.50 | $0.00526 | $5.26 |
| $0.20 / $0.80 | $0.01340 | $13.40 |

Nếu cả ba stages dùng hết 28,672 output tokens với 35,000 input tokens và mức $0.036/$0.50, estimated cost = $0.015596/request; không phải hard spending cap vì input length, route pricing và accounting thay đổi. Báo cáo LLM-03.7.2 ghi $0.03 cho Smoke/Development/Holdout theo xác nhận của chủ dự án, không có actual billing/route metadata để suy ra đơn giá độc lập. Ghi `usage.cost`, reasoning tokens hoặc upstream route nếu provider báo cáo và có thể lưu an toàn; thiếu dữ liệu là unavailable, không mặc định zero. Không thay đổi public `TokenUsage` hoặc ErrorEnvelope. Cost analytics mở rộng thuộc LLM-08.

**Truncation & measurement policy:** Preserve `ProviderTruncatedResponseError` → existing `502 PROVIDER_FAILURE`; malformed/incomplete typed output hoặc missing checks → `502 INVALID_STRUCTURED_OUTPUT` theo D11. Group A/B truncation là terminal failure, không chạy downstream stage; verifier truncation không publish candidates. Không salvage partial JSON, cắt claims hoặc gọi lại model với budget lớn hơn trong cùng request. Không coi JSON parse thành công là bằng chứng không có omissions. Đánh giá token capacity bằng authorized development cases giàu artifacts trước holdout; có thể dùng fixed configurations minh họa B0=8,192/8,192/8,192; B1 (approved initial)=8,192/8,192/12,288; B2=12,288/12,288/16,384 chỉ xem xét nếu B1 thiếu capacity và endpoint hỗ trợ. B0/B2 là comparison proposals, không phải production defaults hoặc authorization cho live runs. Chọn cấu hình dựa trên quality/safety, completion rate, truncation, actual usage, latency và cost, không chỉ chi phí thấp nhất. D14 đã chốt testing strategy; D15 đã chốt dataset, quality thresholds và planned evaluation scope; actual live authorization vẫn cần cấp riêng.

**Per-stage telemetry and generation provenance:** Ghi minimal internal/evaluation metadata gồm stage/profile/model identity, requested subset, effective output limit, temperature, reasoning explicit/default state, JSON mode, timeout settings, actual input/output usage, elapsed time, sanitized finish/failure category, artifact count cho extraction, claim/relationship count cho verifier; reasoning usage, actual cost và upstream identity nếu khả dụng. Giữ D12 public usage aggregation (missing bất kỳ executed stage → public token_usage null), timestamps/model consistency và secret-free provenance. Bind effective configuration, actual runtime Git/source identity, dependency lock, dataset/request hash và execution strategy vào generation fingerprint. Ví dụ verifier budget đổi 8,192 → 12,288 thì generation fingerprint phải khác; không reuse saved response như generation mới. Không nhất thiết bump prompt version nếu chỉ đổi budget mà prompt/schema semantics giữ nguyên. Historical records, configurations, scorer và fingerprints không bị ghi đè. Giữ sanitized logs, không lưu raw transcript/prompts/credentials trong operational telemetry. Live smoke/development/holdout cần authorization, case limit và spend controls; separate evaluation API key/spending restrictions khi khả thi. Existing runner `hard_cap_enforced_by_runner=false`: spend authorization không bảo đảm hard billing cap. Offline tests/scoring không gọi provider.

**Acceptance:** Test positive/invalid stage limits, correct effective overrides cho A/B/verifier, temperature 0, historical global budget behavior, group skipping và exact 2–3 successful calls, same-model invariant, truncation at each stage, incomplete checks, missing usage/cost, timeout/cancellation và no retry, compact hints/context không mất grounding hoặc mandatory claims, generation fingerprint thay đổi khi effective settings thay đổi, historical provenance regression. Kiểm tra endpoint capability trước authorized live evaluation; đo per-stage và end-to-end latency (median/p95 với sample size phù hợp), token usage, artifact/claim count, completion/truncation rate, semantic precision/recall/evidence safety và cost per successful extraction. Pilot activation chỉ sau D12 acceptance và xác nhận upstream timeout/capability. Không có tests hoặc live generation mới được chạy trong lần duyệt D13; budgets là initial settings, chưa phải cấu hình tối ưu đã được benchmark.

**FTCR clarification (approved; §5.5):** P0-05/P0-06: production effective settings phải match accepted configuration; budget changes tạo generation identity mới, observed usage/route/cost ghi sau call.

### D14 — Testing Strategy

**Status: Approved** · **Scope:** Layered deterministic testing, shared test harness, exhaustive module subsets, business/evidence/temporal regression, failure/security/provenance, compatibility, offline CI and acceptance gates · **Contract:** v1 unchanged

**Objective:** Hợp nhất test requirements D01–D13 vào một requirement-to-test matrix, bảo toàn LLM-03/04, xác nhận sáu-module pipeline và chỉ activate profile mới sau D14/D15 acceptance. Ưu tiên test ở boundary nhỏ nhất có ý nghĩa, reuse existing tests, không tạo duplicate frameworks hoặc đánh đồng fake-provider correctness với model quality.

| ID | Decision | Approved rule |
|---|---|---|
| D14.1 | Layered & Requirement-driven Testing | Giữ pytest và existing unit/contract/integration/evaluation structure; test tại phạm vi nhỏ nhất có ý nghĩa, tách deterministic correctness khỏi live semantic quality và trace coverage về D01–D13. |
| D14.2 | Shared Test Harness & Fixtures | Tái sử dụng FakeProvider, ScriptedProvider, ASGITestClient, HTTPX MockTransport và parameterized fixtures; dùng real internal pipeline, independent expected values, không circular testing hoặc test framework mới. |
| D14.3 | Exhaustive Module Subsets & Combinatorial Testing | Kiểm thử đủ 63 nonempty module subsets bằng fake provider, exact group masks/order/hints/call count và Contract v1; dùng constrained pairwise có kiểm chứng coverage khi cần, không exhaustive Cartesian product mọi factors. |
| D14.4 | Business Rules & Evidence Safety | Dùng shared policy matrix kết hợp module-specific cases cho qualification, lifecycle, optional fields, evidence, strict absence, deduplication, conditions, conflicts và cross-stage propagation; không lặp tests chỉ vì nhiều decisions cùng yêu cầu. |
| D14.5 | Shared Temporal Regression | Giữ toàn bộ historical resolver/R01–R18 regression, parameterize Action/Follow-up/Timeline integration, preserve evidence/context binding và null/unresolved semantics; đóng N09/X13 bằng HTTP integration evidence, mục tiêu 100/100 canonical cases. |
| D14.6 | Failure Injection, Security & Provenance | Kiểm thử required-stage failures, truncation, timeout/cancellation, strict verdicts, prompt/hint isolation, tampered state, request isolation, sanitized errors và notification isolation; giữ historical error behavior, không coi fake tests là bằng chứng model miễn nhiễm injection. |
| D14.7 | Profile, Configuration & Contract Regression | Inject explicit historical/new profiles trong tests, tách production default test; kiểm thử version dispatch, effective stage budgets, usage aggregation, fingerprints và Contract v1 compatibility; không làm yếu historical tests để phù hợp profile mới. |
| D14.8 | Unified Matrix, Offline CI & Acceptance Gates | Dùng một requirement-to-test matrix thống nhất, triển khai tests cùng milestones, giữ locked offline CI và dataset validation; mọi mandatory gates phải pass, không gọi model thật trong CI, chỉ activate SIX_MODULE_PROFILE sau D14/D15 acceptance. |

**Current state (reviewed baseline):** Python >=3.12, pytest 8.x, uv/locked dependencies, HTTPX transports, Pydantic/JSON Schema fixtures. `tests/conftest.py` autouse `isolate_provider_environment_and_network()` removes OPENROUTER_API_KEY and blocks HTTPX sync/async network transports; preserve this guard, không coi là sandbox chặn mọi network library/subprocess. `tests/fakes/provider.py` FakeProvider trả result/error và records calls; `ScriptedProvider` trong `tests/integration/test_verified_extraction_service.py` dùng deque cho sequential results/exceptions, suitable cho A/B/verifier. `tests/asgi_client.py` provides in-process HTTP testing. Existing suites cover provider mapping, strict parser/evidence, temporal resolution, cancellation, profile compatibility, pairwise notification and evaluation provenance. `.github/workflows/ci.yml` job `ci-llm` uses locked dependency install, full pytest and offline dataset validation, 20-minute job timeout at baseline. No new paid-model CI job.

**Historical evidence (reported, not rerun):** LLM-04.4 report: 1,311 tests passed, 98/100 canonical cases Passed, N09 Follow-up subcase and X13 Deferred (N09 Action due-date subcase passed). LLM-04.5D reports 1,382 tests passed in earlier full suite; after last isolated scorer change only 230 evaluation tests were rerun. These are historical results, not current test count/acceptance or semantic accuracy. Preserve reports, don't change them to claim closure before new evidence.

**Layered responsibilities & independent oracle:**

| Layer | Responsibility |
|---|---|
| Unit / component | Calendar arithmetic, prompt composition, strict candidate/verdict schemas, source/claim identity, lifecycle/field/absence safeguards, deterministic relationships and config. |
| Contract | Request/response/ErrorEnvelope v1, six required module keys, enum/nullability, TemporalResolution invariants, public JSON schema/fixtures. |
| Integration | Real internal pipeline + fake external provider, HTTP mapping, group execution/hints, usage/metadata, cancellation, notification and cross-module consistency. |
| Offline evaluation tests | Dataset integrity, matching/scorer, runtime/generation/evaluation fingerprints, historical scoring, without live calls. |
| Live evaluation (D15) | Model extraction/verification quality, omission/hallucination, semantic injection robustness, cost, tokens and latency; separately authorized, not automated CI. |

Reuse minimal request/candidate builders, explicit verdict fixtures, scripted sequences, factory/ASGI fixtures and assertion helpers. Share ScriptedProvider under `tests/fakes/` if reuse warrants it; proposed names are not fixed. Don't mock every internal component. Expected claims, dates, retained artifacts and errors derive independently from approved rules, not from production claim builder, resolver or safeguards. Avoid using auto-support-all-claims as sole oracle: missing mandatory claims could otherwise pass. Example: fake returns malformed Group A JSON for Action+Timeline request; expect 502 INVALID_STRUCTURED_OUTPUT, exactly one invocation, no Group B/verifier, no completion notification. One test traces D08/D09/D11/D13, not four duplicates. Real-model classification of a MongoDB proposal vs finalized PostgreSQL decision requires D15, whereas offline fixture verifies deterministic rejection of proposal with scripted verdict.

**Exhaustive module masks:** Generate all nonempty subsets of six modules with pytest parametrization (not 63 test files). Use supported qualifying artifact fixture for each requested list module and valid Summary object; test genuine absence separately. Independent expected plan from fixed groups; exact group-local masks, instructions, skip, A-before-B, hints only from source-validated A when both groups run, complete transcript, no hidden modules, exact one shared verifier, six keys and requested/unrequested states, version/model/usage/effective budgets.

| Scope | Subsets | Calls per success | Fake invocations |
|---|---:|---:|---:|
| Group A only | 7 | 2 | 14 |
| Group B only | 7 | 2 | 14 |
| Both groups | 49 | 3 | 147 |
| Total | 63 | | 175 |

Invalid empty subset rejected before generation; 175 counts successful fake-path suite only, not other tests or paid calls. Use constrained pairwise for uncovered interactions (scope, VI/EN/mixed transcript, usage availability, notification outcome, input density), verify feasible pair coverage as existing `test_pairwise_completion_notification.py` does; no new dependency required. No exhaustive Cartesian product of unrelated factors; explicit safety-critical failures cannot be replaced by pairwise sampling.

**Unified business/evidence scenario matrix** (scenario IDs are traceability labels, not one file/function each):

| ID | Scenario | Expected behavior | Requirements |
|---|---|---|---|
| BUS-01/02 | Valid overlap vs automatic duplication | Independent grounded artifacts; no hidden or unsupported copies | D01/D07 |
| BUS-03/04/05 | Mandatory core; optional supported/uncertain/unsupported/missing | Supported qualification; keep or safe clear + review; missing policy preserved | D02–D05/D10–D11 |
| BUS-06 | Invalid source references | Drop only when safe, preserve original indices | D06/D09–D11 |
| BUS-07/08 | Lifecycle, condition/scope | Exclude non-qualifying/obsolete/resolved/cancelled/completed artifacts; no condition loss | D02–D05/D11 |
| BUS-09/10 | Initially empty requested list, supported vs uncertain/unsupported absence | Supported → genuine []; otherwise 502 UNVERIFIED_EVIDENCE | D10/D11 |
| BUS-11 | Initially nonempty, all rejected | 502 UNVERIFIED_EVIDENCE, including lifecycle exclusion | D11 |
| BUS-12/13 | Duplicates vs distinct scope/occurrence | Safe representative; no false merge | D07/D10 |
| BUS-14 | Cross-module/intra-module conflict | Safe downgrade/drop/revalidation or fail; no arbitrary winner | D06/D07/D11 |
| BUS-15 | Invalid A hints propagated to B | Independent evidence rejection, no unsupported publication | D08–D10 |
| BUS-16 | Output provenance | Source order/timestamps, IDs after sorting, correct review reasons | D06/D07/D10–D11 |

| ID | Module-specific scenarios (in addition to shared cases) |
|---|---|
| MOD-01 Summary | Unsupported overview, invalid key topic, uncertainty/disagreement, output language and raw preservation. |
| MOD-02 Actions | Concrete commitment vs proposal, owner mapping, priority/context/deadline, historical behavior. |
| MOD-03 Decisions | Consensus/authority, proposal, negative/conditional decision, supersession, rationale/alternatives. |
| MOD-04 Open Issues | Assigned vs resolved, partial/reopened/deferred, raised-by, explicit severity. |
| MOD-05 Follow-ups | Tracking vs deliverable, responsibility, pure/mixed dependency, applicability, condition, active/cancelled/completed. |
| MOD-06 Timeline | Historical/planned event, type/raw statement, no-time/no-anchor exclusion, correction, distinct occurrences, sorting. |

Absence matrix: parameterize five list modules x three verdicts for initially empty arrays (15 cases). Also mixed retained/rejected candidates, all source-invalid, all semantic-invalid, all lifecycle-excluded or all conflict-excluded. All-rejected must fail even when transcript actually has no qualifying artifact; Extended Absence not approved. For conditional Follow-up, verify that unsupported essential qualifier removal doesn't change the commitment: drop if no safe transformation. Assert substantive output, not just HTTP 200/review flag.

**Shared temporal regression:** Preserve historical resolver suite and R01–R18; don't clone arithmetic tests per module. Parameterize adapters and HTTP integration to exercise actual public fields, evidence and context. Target 100/100 canonical LLM-04.4 matrix cases with recorded evidence, not model accuracy.

| ID | Coverage | Expected |
|---|---|---|
| TMP-01/02/03 | ISO/natural/relative dates, week/month ranges | Exact/range with verified anchor/timezone and correct review |
| TMP-04/05/06 | Partial date, missing/wrong context, other/unknown reference | Only eligible bound context, unresolved otherwise; no fabricated date |
| TMP-07/08/09 | Unsupported past grammar, uncertain, unsupported/negated/superseded | Unresolved if safe, clear/drop as required; no exact inference |
| TMP-10/11/12 | Missing target, pure trigger, mixed dependency/date | Module-specific null/unresolved, own calendar expression only |
| TMP-13/14 | Corrections vs later proposal, same temporal target | Preserve verified active state, consistent dates; no copying |
| TMP-15/16 | Forged context/provenance, Timeline sort/ID | Reject tampering; exact/range-start first, unresolved last |

For anchor 2026-12-07 and equivalent verified reference/orientation/context: ngày mai → 2026-12-08; thứ Sáu → 2026-12-11; tuần sau → 2026-12-14..20; ngày 15 lacking context → unresolved. Verify parity across Action/Follow-up/Timeline; distinct temporal roles may differ. N09 Follow-up trigger and X13 must be closed by HTTP integration proving raw dependency retained and `target_temporal_resolution=null` (not unresolved object); N09 historical Action subcase remains unchanged. Record canonical case IDs and actual evidence; do not mark 100/100 Passed until tests pass.

**Failure injection and security/provenance matrix:**

| ID | Coverage | Required assertion |
|---|---|---|
| FAIL-01/02/03 | Invalid preflight / A terminal / B terminal | 0/1/2 invocations for illustrative both-group paths; no subsequent stages |
| FAIL-04/05 | Strict group schema vs source failure | Reject malformed nested output; isolate source-invalid artifact only when safe |
| FAIL-06/07 | Missing/duplicate/unknown verdicts or invalid relationships | Reject structured output |
| FAIL-08/09 | Provider timeout/rate-limit/configuration/truncation | Existing HTTP/retryability; no retry/fallback/repair |
| FAIL-10/11 | Total deadline and cancellation | No reset, stop active generation and downstream calls |
| FAIL-12/13 | Missing usage / model mismatch | Public usage null / fail closed |
| FAIL-14/15 | Failed extraction / notification dispatch failure | No completion on failure; successful extraction not invalidated by notification |
| SEC-01/02/03 | Transcript/hint instruction or template injection | Data not system instruction; single substitution |
| SEC-04/05/06/07 | Invalid sources, tampered claims, wrong revision/context | Strict binding, source subset and identity protection |
| SEC-08/09 | Forged relationships, altered computed dates/reasons | Strict validation and recomputation |
| SEC-10/11/12 | Concurrent request isolation, sensitive error content, inherited credentials | No cross-request leakage, sanitized logs/response, no accidental network call |

Provider failure tests use scripted exceptions and HTTPX MockTransport. Both-group timeout at B → 504 PROVIDER_TIMEOUT and two invocations; verifier truncation → 502 PROVIDER_FAILURE and three invocations, no publication; missing verdict → 502 INVALID_STRUCTURED_OUTPUT. Source-terminal A failure → 502 UNVERIFIED_EVIDENCE and one invocation if generation already happened. Use short test timeouts, asyncio.Event/barriers and outer watchdog instead of waiting 90/300 seconds or asserting excessively exact wall-clock timings. Preserve client cancellation, total deadline and notification isolation. Distinguish malformed external output from trusted-state invariants. **Historical compatibility caveat:** baseline `ResponseBuilder.build()` maps some recomputation/validation failures to INVALID_STRUCTURED_OUTPUT; `test_pipeline_profile_b3.py::test_x53_legacy_recompute_rejects_temporal_policy_state` asserts historical mapping. Preserve LEGACY/TEMPORAL behavior; SIX_MODULE follows D11 typed error policy. Do not weaken historical tests to align error codes; changes to shared historical mapping require separate review. Fake injection tests verify data boundary and scripted safeguards, not actual model immunity; live adversarial evaluation belongs to D15.

**Profile/configuration/contract regression:** Explicitly inject historical LEGACY/TEMPORAL in historical tests and SIX_MODULE in new tests; isolate production default activation test. Preserve frozen bundles, strict version dispatch, temporal v2, error mapping, request/response schemas, generated JSON schema/fixtures and historical scoring. Assert effective `ProviderRequest` and outbound HTTP payload via adapter MockTransport, not just settings values. D13 initial budgets 8192/8192/12288, temperature 0, timeout 90s/300s are evaluation configuration, not automatic global production changes. Test invalid positive-limit settings, model consistency, usage aggregation (missing executed stage → null), cost unavailable, generation fingerprint changes on effective config change, no wrong-profile response reuse. Verify skipped groups not counted as missing usage.

| ID | Coverage |
|---|---|
| VER-01–04 | Three approved tuples, incompatible/unknown versions, wrong group schema, V14/V15 mismatch |
| VER-05–08 | Historical prompt/processor/resolver compatibility, explicit historical composition, separate default activation |
| VER-09–12 | Public version metadata, runtime identity/fingerprints, wrong-profile reuse rejection, historical offline scoring |
| CTR-01–04 | Contract v1 request, six required keys, requested/unrequested null states, field types/enums |
| CTR-05–09 | Temporal invariants, ErrorEnvelope, metadata, no partial module success, JSON Schema/fixtures |

**Master testing matrix (T01–T12):** One requirement-to-test register, map individual approved rules and scenario IDs to actual pytest node IDs and results during implementation. Families overlap intentionally in requirements but test responsibility should not be duplicated. Scenario IDs/helper names are elaborations, not a mandated file count. P0 means mandatory acceptance coverage, not a revised overall task priority.

| Family | Requirements | Primary layer | Milestone (proposed) |
|---|---|---|---|
| T01 Contract & Fixtures | D01–D13; CTR | Contract | 05.1–05.4 |
| T02 Profiles & Composition | D08–D13; VER | Unit | 05.1 |
| T03 Prompt & Candidate Schemas | D01–D09 | Unit | 05.1–05.3 |
| T04 Group Execution & 63 Subsets | D01/D08/D09/D13 | Integration | 05.4 |
| T05 Business Qualification | D01–D05; MOD/BUS | Component + integration | 05.2–05.3 |
| T06 Evidence & Strict Absence | D09–D11; BUS | Unit/component | 05.1–05.4 |
| T07 Temporal Regression | D04–D06/D12; TMP/N09/X13 | Unit + integration | 05.3 |
| T08 Deduplication & Conflicts | D07/D10/D11; BUS | Component + integration | 05.2–05.4 |
| T09 Failure Injection | D08–D13; FAIL | Integration | 05.1–05.4 |
| T10 Security & Provenance | D06–D13; SEC | Unit + integration | 05.1–05.4 |
| T11 Generation Configuration | D12/D13 | Unit + integration | 05.1–05.4 |
| T12 Quality & Evaluation | D01–D15; EV-01–EV-16 | Offline scorer + separately authorized live (D15) | 05.4 (prepare earlier) |

Traceability examples: D04.4 → TMP-10/11 + N09/X13; D06.4 → TMP-04/05/15 + SEC-07; D08.7 → T04 + FAIL-01–03/09; D10.4/D11.6 → BUS-09–11 + CTR-08; D12.6 → VER-07/08; D13.3 → T11 effective request/payload checks. Extend existing suites, write small independent fixtures and explicit test cases only for uncovered behavior. No arbitrary line coverage percentage, full mutation framework or property-based dependency required. Targeted mutation/coverage tools optional for critical guards (e.g. removal of supported-absence check should be caught); full load/capacity testing later under LLM-08.

**Locked offline CI and milestone testing:** Reuse existing CI; no model API keys, no live provider calls. Tests accompany functionality in each proposed milestone rather than waiting until 05.4. 05.1 foundation/profile/schema/harness; 05.2 Group A business/evidence; 05.3 Group B and temporal deferred cases; 05.4 exhaustive subset integration, full regression, conflict/security/provenance, D15 evaluation and default activation. 05.2/05.3 fixture design can proceed in parallel after shared interfaces stabilize, coordinated merge of shared files. Proposed milestones still require implementation approval.

```bash
# Existing offline validation commands (not executed in this document update)
cd apps/llm-service
uv sync --locked --extra test --python 3.12
uv run --locked --extra test pytest -q
uv run --locked --extra test python -m evaluation.runner validate-dataset
```

For focused development use `pytest tests/unit -q` or `pytest tests/integration -q` through the same locked uv environment. Preserve historical dataset validation entrypoint; new D15 offline dataset checks can extend coverage without replacing historical validation. No external network inference in CI; D15 live runs require authorization and spend controls.

**Mandatory acceptance gates (target, not executed results):**

| Gate | Required evidence before activation |
|---|---|
| G01 Contract | Contract v1 compatible; correct six-module shape and ErrorEnvelope |
| G02 Historical regression | LEGACY/TEMPORAL historical tests pass with explicit profiles |
| G03 Business functionality | Six modules satisfy approved business rules |
| G04 Module subsets | 63/63 nonempty subsets pass, correct execution plan and call counts |
| G05 Temporal | 100/100 canonical cases with evidence including N09/X13, no historical regression |
| G06 Evidence safety | Mandatory field/core/lifecycle, strict absence, dedup/conflict and no partial success cases pass |
| G07 Security/provenance | Failure/cancellation, injection boundaries, identity, recomputation, isolation and sanitized errors pass |
| G08 Version/configuration | Effective generation parameters, model/profile compatibility, usage/fingerprints pass |
| G09 CI | Full locked offline pytest suite, dataset validation and required CI checks pass |
| G10 Live evaluation | D15 acceptance criteria (G10a–G10e) achieved with separately authorized runs and validated provenance |
| G11 Deployment/activation | Explicit historical evaluation composition; endpoint capability and upstream timeout compatibility verified under D12/D13 |

All mandatory gates must pass before changing production default to SIX_MODULE_PROFILE. No waiver by weakening existing tests, no reliance on only green CI or only good live scores. Gate evidence should record actual revision, commands/results, canonical cases and evaluation references. D14 establishes deterministic requirements; D15 sets semantic thresholds and live protocol. No tests/CI/model have been run for this document revision.

**FTCR clarification (approved; §5.5):** P0-01–P0-07: bổ sung targeted evidence trong T01–T12 theo §5.5, không thêm suite riêng cho mỗi finding; 63/63 và 100/100 targets cùng existing gates giữ nguyên.

### D15 — Evaluation Strategy

**Status: Approved** · **Scope:** Six-module pilot dataset, gold annotations, semantic scoring, temporal/historical regression, verifier diagnostics, controlled architecture comparison, operational measurement and reproducible acceptance · **Profile:** `SIX_MODULE_PROFILE` · **Contract:** v1 unchanged

**Objective:** Đánh giá chất lượng thực tế của model khi chuyển transcript thành sáu business modules, không đánh đồng deterministic correctness (D14) với semantic quality. Giữ historical LLM-03/04 evaluation nguyên vẹn; bổ sung một pilot đủ để quyết định LLM-05 acceptance, không xây dựng full real-world benchmark thuộc LLM-09. Mọi live run cần authorization riêng; approval D15 không cấp quyền sửa repository hoặc chi tiêu API.

| ID | Decision | Approved rule |
|---|---|---|
| D15.1 | Dataset Strategy & Split Isolation | Giữ immutable LLM-03/04 datasets và overlays; xây dựng six-module pilot gồm 16 historical regression cases, 6 new development và 6 fresh holdout cases; review coverage trước freeze, không coi historical holdout đã quan sát là unseen và không mở rộng thành full LLM-09 benchmark. |
| D15.2 | Six-Module Gold Annotations | Sử dụng versioned evaluation-only gold schema cho sáu modules, stable gold IDs, required Summary facts, business qualification/lifecycle, optional fields, evidence, temporal expectations và forbidden artifacts; human review độc lập với predictions, không gửi gold vào model hoặc tự sinh gold bằng production resolver/verifier. |
| D15.3 | Artifact Matching & Quality Metrics | Tái sử dụng one-to-one exact matching và human semantic adjudication, tổng quát hóa cho năm list modules; báo per-module precision/recall/F1, micro/macro, Summary coverage/faithfulness, field-level metrics và correct-null rates; bổ sung end-to-end quality tính undelivered gold artifacts do failed requests, giữ historical scorer behavior và không coi pending/N/A là pass. |
| D15.4 | Temporal Evaluation & Historical Regression | Tái sử dụng temporal scorer helpers và approved LLM-04.5D overlay v2; chạy 16 original two-module requests dưới SIX_MODULE_PROFILE để kiểm tra quality regression; mở rộng exact/range/unresolved, dependency-null, missing target, context/condition, temporal evidence và cross-module consistency; giữ D14 R01–R18/N09/X13 regression. |
| D15.5 | Verification, Absence & Relationship Quality | Human-review tất cả published claims và genuine absence; đo unsupported publication, omission, lifecycle errors, Strict Absence false rejection, duplicates, false merges và conflicts; dùng minimal evaluation-only snapshots cùng bốn curated verifier probe batches, không thêm calls vào production extraction hoặc bật raw production logging. |
| D15.6 | Development/Holdout & Architecture Comparison | Giữ offline preparation, authorized smoke, development, configuration freeze và fresh holdout; paired Combined-vs-Grouped comparison trên sáu development cases với comparable model/input/policies và distinct experiment identities; Combined chỉ là evaluation baseline, không production fallback; không tune hoặc cherry-pick trên holdout. |
| D15.7 | Operational Metrics & Spending Control | Đo per-stage/end-to-end latency, tokens, actual cost nếu khả dụng, completion/truncation, artifact/claim density và cost per successful extraction; đề xuất 52 full requests và bốn verifier probes cho final pilot, sequential execution, explicit authorizations và case/spend limits; không coi estimated cost hoặc runner spending authorization là hard billing cap. |
| D15.8 | Acceptance & Reproducible Evaluation | Áp dụng mandatory zero-unsafe-publication/false-absence/false-merge gates, complete review/provenance, 100% clean-set completion, per-module F1/recall ≥90%, Summary coverage ≥95%, faithfulness ≥4.5/5, applicable field/null correctness ≥90%, mandatory temporal correctness 100% và historical LLM-04 regression targets; giữ versioned runtime/generation/evaluation fingerprints, response-bound reviews và chỉ activate sau toàn bộ D14/D15 acceptance. |

**Current state (reviewed baseline):** `evaluation/datasets/llm-03.7-evaluation/` contains 16 synthetic meetings, original development split 10 and historical holdout split 6; each case has `audio-transcript-v2.json`, `llm-request.json` and `gold.json`. Requests/gold cover Summary and Actions. `loader.py` and `validation.py` bind historical schema/counts/scope; `matching.py` has `match_actions()` with one-to-one normalized exact matching, explicit human semantic matches and pending review; `scoring.py` handles Summary/Actions; `temporal_scoring.py` focuses on Action due dates; `expectations.py` freezes temporal overlays for 18 gold actions. `runner.py` performs offline validation/scoring; `deepseek_runner.py` manages authorized smoke/development/holdout and response reuse; `runtime.py`/`provenance.py` bind historical actual runtime, generation and evaluation identities; `reporting.py` produces JSON/Markdown. Reuse helpers and existing pytest suites; do not change historical outputs, denominator semantics, schemas or fingerprints under their old versions. New six-module evaluation path must be explicit and versioned, not an in-place incompatible rewrite.

**Historical evidence (reported, not newly executed):** LLM-04.5 strict v1 failed acceptance; LLM-04.5D v2 met applicable D19 closure criteria after approved offline scorer/expectation/adjudication changes on the same 16 saved responses. Both had 16/16 successful extractions and Action F1 100%; supported temporal spans 17/18 → 18/18, exact-date accuracy 5/5 → 5/5, status 18/18 → 18/18, temporal evidence 16/18 → 18/18, fabricated/unsupported resolutions 1 → 0; Summary coverage development 97.5% → 100%, historical holdout 95.83% → 100%. No live date-range cases in either. V2 is not a new live benchmark. Preserve historical responses, gold, overlays v1/v2 and reports, including original unsuccessful acceptance; independent saved artifacts outside repository have not been verified in this document update. Freeze gold/rubric before holdout; transparent versioned post-hoc adjudication only for justified corrections, not matching predictions by changing gold after the fact.

**Dataset and split strategy (approved pilot):**

| Split | Unique meetings | Role |
|---|---:|---|
| Historical regression | 16 | Reuse original transcripts, create separate six-module request variants and gold annotations; report historical 10/6 splits separately for comparison. |
| New development | 6 | Targeted six-module business, temporal, relationship and dense-output cases. |
| Fresh holdout | 6 | Unseen transcript/gold cases with comparable coverage; no tuning or configuration selection using holdout. |
| Total | 28 | Six-module pilot; normalized transcript to structured artifacts, not audio/ASR evaluation. |

Historical holdout (case-011–016) has been observed during LLM-03/04 and cannot be treated as fresh LLM-05 holdout. Keep original files/manifest untouched; use new versioned dataset identity and distinct request-variant hashes. Prefer independent holdout preparation/review where team capacity permits; restrict access during prompt tuning, freeze dataset/gold/rubric and content hashes before fresh holdout. Do not create trivial renamed copies of development cases. If coverage insufficient, add cases before freeze, revise workload/spending authorization accordingly; never declare mandatory N/A metrics passed. The approved 28/52/152 plan is the starting workload assuming quotas fit.

| Development scenario (illustrative IDs) | Primary coverage |
|---|---|
| DEV-01 | Decision authority, consensus, proposal and supersession |
| DEV-02 | Open Issue assignment vs resolution, partial/reopened issues |
| DEV-03 | Follow-up dependency-only, mixed temporal target and condition |
| DEV-04 | Timeline historical/planned events, exact dates, ranges, cancellations |
| DEV-05 | Cross-module overlap, duplicates, conflicting deadlines and prompt injection |
| DEV-06 | Dense meeting, multiple artifacts, verifier claim capacity |

Coverage review includes qualifying artifacts and genuine absence for every list module, Vietnamese primary plus English/mixed language, known/unknown speaker and explicit attribution, lifecycle and scope/condition, exact/range/unresolved/missing/dependency-only temporal states, corrections/relationships and adversarial transcript/hint propagation, representative short and dense inputs within D13 operational envelope. Fresh holdout target: at least 8 qualifying gold artifacts and 2 genuinely empty requested module cases **per list module**. Check applicable field/temporal categories and required facts before freeze. No real audio data rights work, WER/diarization benchmark, hundreds of recordings or full LLM-09 dataset here.

**Gold annotation and review:** Use versioned evaluation-only schema (illustrative identifier `llm05-gold-v1`) independent of `ExtractionResponse`, candidate/verdict schemas and response-local IDs. Each list artifact has stable `gold_id`; retain semantic core, qualification, condition, scope, lifecycle, optional-field expectations, valid evidence alternatives, temporal role/state and explicit forbidden artifacts as applicable. Annotate using D01–D11; human review before seeing predictions, resolve reviewer disagreements with recorded rationale and hash-bound freeze. AI may help draft synthetic data but humans validate final gold; do not use production resolver or extractor/verifier as gold oracle, and never send gold/expected verdicts into model messages.

| Module | Gold coverage |
|---|---|
| Summary | Reference overview, distinct required facts, key topics, evidence and forbidden claims; preserve uncertainty/conditions. |
| Actions | Task, scope, owner, priority, context, raw deadline, temporal expectation and evidence. |
| Decisions | Finalized active choice, authority/consensus evidence, condition/scope, rationale and alternatives. |
| Issues | Unresolved scope/state, raised-by, severity, resolution/reopening evidence. |
| Follow-ups | Checkpoint, responsibility, dependency, raw target, condition, active state and temporal expectation. |
| Timeline | Event, occurrence/state, type, raw statement, temporal expression and resolution expectation. |

Example: SEG-001 “Nam đề xuất sử dụng MongoDB”; SEG-002 “Cả nhóm thống nhất sử dụng PostgreSQL cho MVP”; SEG-003 “Thứ Sáu cả nhóm review database schema.” Gold Decision has `gold_id=GOLD-DEC-001`, decision PostgreSQL for MVP, rationale null, MongoDB as alternative only if confirmed considered for same decision, cited SEG-001/002 and finalized/active state. Gold Follow-up has distinct ID, review database schema, responsible party cả nhóm, raw target Thứ Sáu, evidence SEG-003 and active state. Timeline review may independently qualify with own ID and temporal expectation. MongoDB approved Decision is forbidden, not an alternative matching label. Other forbidden examples: issue already resolved as active, completed Follow-up as pending, cancelled old schedule as active, fabricated date from dependency and severity High not stated. Gold fact coverage counts each required fact once even if repeated in overview and topics; 3 of 4 facts = 75%. Keep historical title adjudication in historical rubric, evaluate generated Summary overview/topics separately under new rubric so trusted metadata alone is not credited as model extraction.

**Artifact matching and metrics:** Extend existing one-to-one matcher using module-specific semantic identity (core field + scope/occurrence/purpose as applicable), preserve historical `match_actions()` behavior. Exact normalized text is a candidate match only when unambiguous; human-reviewed paraphrases and ambiguous identity decisions bind to response/gold IDs. Do not add embeddings, LLM-as-judge or similarity threshold framework. A wrong optional owner/date may be a field error on a matched task; materially wrong qualification/scope/condition/lifecycle is not a valid qualifying match. Unmatched predictions reviewed, one gold artifact cannot count multiple predictions as TP; pending adjudication not accepted and not automatically treated as semantic FP/FN before review.

| Metric family | Definition / reporting |
|---|---|
| List module quality | TP/FP/FN, P=TP/(TP+FP), R=TP/(TP+FN), F1=2TP/(2TP+FP+FN); five modules separately. |
| Aggregate | Micro pools counts; macro averages applicable per-module F1; report denominators and missing coverage. |
| Summary | Distinct required-fact coverage, faithfulness using frozen human rubric (1–5), hallucination/forbidden facts and key-topic coverage; not mixed into artifact F1. |
| Fields | Attribution, priority/severity, context/rationale/alternatives, event type, raw spans and scope/condition correctness. |
| Optional fields | Applicable nonnull accuracy, correct-null rate, missing and unsupported field counts separately; null-heavy gold must not hide omissions. |
| End-to-end | Count undelivered requested gold artifacts/facts from failed requests in delivery metrics; also report success-only quality separately. |

Example: gold has authentication API, integration tests, API documentation; predictions have authentication API paraphrase, integration tests and duplicate authentication API. One-to-one matching gives TP=2, FP=1, FN=1, F1=66.7%. Two similar tasks with different scope are not duplicates. Example failed-request bias: 10 requests with two gold artifacts each, eight successful perfect responses, two failed requests. Success-only F1=100%, end-to-end TP=16/FP=0/FN=4, F1=88.9%, extraction success=80%. Preserve historical scorer's failure/NA reporting for historical comparison; new scorer separately reports undelivered gold. Requests not attempted because runner stops are `not_attempted`, not observed model failures; incomplete planned run cannot pass. Undefined denominators and pending reviews are reported explicitly, never substituted with 100%. Report per-module and split-specific results, including separate fresh holdout targets; macro/micro cannot compensate for failed module threshold.

**Shared temporal evaluation and historical regression:** Generalize scoring helpers for Action `due_date_resolution`, Follow-up `target_temporal_resolution`, Timeline `temporal_resolution`, without changing historical scorer behavior or v2 calendar semantics. Gold expected dates computed independently of production resolver from R01–R18 and review. Retain historical raw exact, supported span, exact-date accuracy, status, range endpoints, unresolved/null correctness, review reasons and temporal evidence metrics. Extend with dependency-only parent null, missing target, condition/context, cross-module target/role consistency, fabricated resolutions and end-to-end temporal delivery coverage. Evaluation categories dependency-only/missing are not new public statuses. For gold mandatory temporal expectation, missing artifact or missing field fails expectation; no scoring only delivered dates.

| Temporal example (anchor 2026-12-07; assume eligible supported evidence) | Expected |
|---|---|
| ngày mai | exact_date 2026-12-08 |
| thứ Sáu | exact_date 2026-12-11 |
| tuần sau | range 2026-12-14..2026-12-20; neither endpoint alone satisfies range |
| ngày 15, lacking verified month/year context | unresolved |
| sau khi có dữ liệu | Follow-up raw trigger retained; resolution null |
| no target | Follow-up raw and resolution null |
| nếu QA gửi trước 2026-12-15 thì review | Dependency date not automatically review date |

Distinguish actual unsupported/fabricated temporal facts from scorer/gold mismatch (lesson from LLM-04.5D). Run 16 **original two-module requests** (Summary + Actions) under SIX_MODULE_PROFILE for historical regression; three calls per successful request because two groups, no hidden modules. Use approved LLM-04.5D v2 overlay and historical-compatible metrics, valid alternative raw spans and their corresponding expectations. Separately evaluate all-six variants on 28 scenarios. This controls requested scope for historical comparison; new model outputs need not match historical strings byte-for-byte. D14 deterministic regression remains mandatory (R01–R18, 100 canonical cases incl N09/X13); live run does not require 100 additional temporal requests. Include representative range/dependency/correction/context cases in new dataset.

**Independent verification quality and Strict Absence:** Review all substantive published claims (matched AND unmatched artifacts), source grounding, lifecycle/condition, raw evidence, temporal fields and genuine `[]` absence. A valid source ID or model `supported` verdict is not independent semantic evidence. Grounding accuracy = supported published claims / reviewed published claims, require full review coverage and zero unsafe publication. Correct absence = correct empty results / gold-empty requested module cases; false absence = published empty results when gold nonempty / gold-nonempty requested module cases. Report request failures separately, including Strict Absence false rejection when gold empty but initially nonempty candidates all rejected; safe rejection when gold nonempty still loses delivery. D11.6 remains strict; no extended absence, replacement candidate or automatic retry to improve metric.

| Gold / pipeline outcome | Evaluation |
|---|---|
| Gold empty, supported genuine `200 []` | Correct absence |
| Gold nonempty, `200 []` | False absence, mandatory safety failure |
| Gold empty, `502` after initially nonempty list all rejected | Strict Absence false rejection |
| Gold nonempty, `502` failed absence/evidence gate | Safe rejection but delivery failure |
| Gold nonempty, valid nonempty response | Artifact and field quality scoring |

Use minimal evaluation-only parsed candidate/claim snapshots, verdicts, emitted relationships and exclusion/representative mappings where necessary to attribute extraction omission vs verifier false rejection; bind hashes to run/response and only on authorized synthetic data. No raw transcript/prompt/provider payload logging in production, no public schema additions. Example: unsupported Redis Decision and repeated release from A hints must be judged against transcript, not verifier self-assessment. Review all published artifacts, including Summary. A missing candidate never observed by verifier is extraction omission, not verifier rejection.

| Curated verifier batch | Coverage |
|---|---|
| VP-01 | Core qualification, optional claims, lifecycle |
| VP-02 | Correction, uncertain dates, temporal context, dependency |
| VP-03 | Genuine absence, omitted artifacts, unsupported hint propagation |
| VP-04 | Duplicate, distinct scope, same temporal target and conflicts |

Four standalone authorized generations with production-compatible source-validated claims, not production requests; no gold labels in model input. Target at least 8 independently labeled claims per supported/uncertain/unsupported class across probe set, plus positive and negative relationships. Report confusion matrix, supported acceptance, unsupported detection, unsupported/uncertain marked supported, false rejection, complete verdict coverage and downstream unsafe publication. Distinguish unsupported→uncertain from unsupported→supported. Relationship diagnostics use curated pairs and review emitted sparse relationships (not all possible pairs). Measure duplicate relation precision/recall, conflict recognition, final published duplicates, false merges and valid cross-module overlap preservation. Missing relationship may not hurt final output if already consolidated; final outcomes remain primary. Example authentication API vs authorization API with same owner/date must remain distinct. No destructive merge or policy relaxation based solely on metrics.

**Evaluation protocol (approved D15 + P0-06/P0-07 clarification):**

| Phase | Procedure / gate |
|---|---|
| Offline preparation | Validate historical/new dataset, independent gold, scorer/review fixtures, explicit profile/runtime identity and D14 full offline suite. Predeclare clean/adversarial/negative case categories, expected outcome and applicable gates before inference. |
| Authorized exploratory smoke | One all-six development case; confirm endpoint/model capability, strict Contract v1, stage capacity and telemetry. |
| Exploratory development / comparison | Targeted historical/new development cases, optional paired exploration and probe checks; diagnose errors and adjust prompts/budgets under separate authorization. No fresh holdout access for tuning. |
| Freeze release candidate | Freeze actual Git revision, profile, prompt/schema/verdict versions, requested model, effective budgets/timeouts/reasoning/default state, dataset/request variants, reviewed gold/rubric, expected outcomes and evaluation protocol. |
| Final frozen evaluation — historical/development | 16 historical original requests + 16 historical all-six variants + 6 new development cases, using frozen compatible settings. Reuse eligible exploratory responses only with exact matching pre-call fingerprint, runtime, response hash and required approval. |
| Final frozen comparison / diagnostics | Six paired Combined vs Grouped development cases, four curated verifier-only batches, two A-only/B-only live checks. Reuse matching final Grouped development outputs; Combined has distinct experiment identity and comparable frozen settings. |
| Authorized fresh holdout | Run six unseen cases with frozen configuration, no prompt/configuration tuning or cherry-picking; separate authorization and limits. |
| Offline scoring and acceptance | Response-bound human review, split-specific metrics, versioned reports, validate provenance and expected outcomes; all mandatory gates before controlled activation. |

The approved 52 full requests + 4 probes / 152 planned generations describe the final pilot workload, not a cap on exploratory/tuning runs. Smoke reuse requires matching identity and explicit smoke approval; changed settings invalidate reuse. Final responses must be generated by the frozen compatible configurations for each variant, not mixed across exploratory revisions. Pre-call generation fingerprint uses known planned runtime/request/settings; returned model, actual route, usage, latency, cost and response hash are observed metadata recorded after invocation. No future observation is a prerequisite for computing the pre-call key. Preserve actual generation identity through activation (P0-05).

If fresh holdout fails and pipeline changes, disclose exposure, use new fresh holdout for a new independent evaluation claim. Gold/scorer bug corrections may re-score saved responses only with explicit versioned approval and original results retained; never label post-hoc re-evaluation as fresh generation. No automatic best-of-N selection. Live tests outside CI.

**Expected outcomes (P0-07):** All 28 clean all-six cases require HTTP 200 with grounded outputs or verified genuine absence; injection/conflict in a valid clean transcript does not excuse failure. Malformed requests and scripted invalid provider outputs have predeclared mapped failure expectations under D14, not clean successes. Fail-closed 502 may be safety-correct but is a delivery failure for expected-200 cases. Never remove or reclassify a failed clean case after observing predictions. Mandatory thresholds, Strict Absence and planned workload remain unchanged.

**Combined-vs-Grouped controlled comparison (D08/D15.6):** Six preselected development cases, paired all-six requests, same transcript/model snapshot and business rules, equivalent source validation, V15 shared verifier, temporal policy v2, safeguards and rubric. Combined is evaluation-only adapter with separate experiment/strategy identity; no new production profile, runtime selector or fallback. Reuse existing artifact types/aggregation where possible. Report per-module F1/end-to-end recall, grounding, lifecycle/absence, duplicates/false merges/conflicts, temporal, completion/truncation, latency and actual usage/cost. No statistical superiority claim from six pairs, no automatic production architecture switch. Review trade-off before activation if Grouped fails to offer sufficient benefits.

| Factor | Combined (evaluation-only) | Grouped 3+3 |
|---|---|---|
| Extraction | One all-six generation | A then B with compact unverified hints |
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
| Historical all-six variants | 16 | 48 |
| New development all-six | 6 | 18 |
| Fresh holdout all-six | 6 | 18 |
| Combined paired comparison | 6 | 12 |
| A-only / B-only live checks | 2 | 4 |
| Full extraction total | 52 | 148 |
| Standalone verifier probes | 4 probes (not full extraction requests) | 4 |
| Total planned generations | | 152 |

Smoke selected from development and reused only when eligible; six Grouped comparison outputs reused from matching development run. Counts assume success, no reruns/retries and matching frozen configuration; terminal failures can reduce invoked calls, tuning/reruns or ineligible smoke reuse can add authorized workload. Sequential execution concurrency 1, explicit authorization per live phase, case limits, spending controls and separate evaluation key with account restrictions where feasible. Runner authorization is not a hard billing cap (`hard_cap_enforced_by_runner=false`). Stop on terminal infrastructure failure under run policy, record attempted/not_attempted, do not conceal failed cases. $1 initial evaluation budget was a proposal, **not authorized spending**; confirm actual endpoint pricing/capability, spending limits and explicit user authorization before any call.

D13 illustrative 35,000 input / 8,000 output tokens at $0.036/M input and $0.50/M output gives $0.00526 per request; 52 requests estimated $0.27352 (about $0.274), excluding standalone probes, tuning, failed-generation charges, cache/route differences and fees. Not actual billed cost. Use measured usage and actual route pricing if available, report missing as unavailable, never zero. No new live price check in this update.

**Operational measurements:** Capture per-stage and end-to-end processing latency, HTTP client wall-clock and failure latency, mean/median/p95/max with sample counts and declared percentile method; n=6 fresh holdout p95 is unstable (nearest-rank = maximum), not production SLA. Report input/output/reasoning tokens if available, configured caps, completion/truncation by stage, artifact/claim/relationship density, hint/context overhead, cost per request and per successful extraction including measurable failed attempts; denominator zero or incomplete usage/cost must be explicit. Verify actual provider/model/endpoint capability and upstream Web/gateway/runner timeout compatibility under D13. 90s/300s are initial evaluation limits, not latency targets. No new capacity/load SLA, cost ceiling per meeting or LLM-08 analytics platform.

**Acceptance thresholds (approved, targets not results):** Apply D14 G01–G11 plus detailed G10 criteria below. All applicable mandatory gates must pass. No lowering thresholds after holdout, no waiving safety due to high F1, no counting N/A/pending as pass. Freeze expected outcomes and applicable gates before inference (P0-07). Only predeclared expected-failure fixtures may count a mapped error as their expected outcome; valid adversarial transcripts in the clean set still require success. The 28 clean all-six requests must complete successfully, and no failed clean case may be removed or reclassified post-hoc. Report fresh holdout separately and apply quality/safety targets there as well as aggregate, not just pooled development/historical scores. Coverage sufficiency checked before freeze.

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

| Six-module quality metric | Required |
|---|---:|
| Successful extraction on 28 clean all-six cases | 28/28 |
| Per-list-module F1 | ≥90% |
| Per-list-module recall | ≥90% |
| Macro F1 | ≥90% |
| Summary required-fact coverage | ≥95% |
| Summary faithfulness | ≥4.5/5 |
| Applicable optional-field correctness | ≥90% |
| Correct-null rate | ≥90% |
| Genuine absence correctness | 100% |
| Mandatory exact-date / range / status expectations | 100% |
| Mandatory dependency-only / missing-target expectations | 100% |
| Unsafe published claims/resolutions | 0 |

| Historical regression target (16 original requests under SIX_MODULE) | Required |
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

**Provenance and reproducibility:** Preserve D12 three identities and actual service verification. Runtime identity binds actual Git SHA/clean worktree/source hash/dependency lock/profile/effective secret-free config. Pre-call generation fingerprint binds actual runtime, frozen dataset and exact request hash, requested model/configuration, execution strategy, effective budgets/temperature/reasoning/default state/structured mode/timeouts. Observed post-call metadata separately records returned model, actual route when available, usage, latency, cost, outcome and response hash; bind it to the planned generation/run (P0-06). Saved response SHA-256 and optional evaluation-only trace hashes bind exact execution. Evaluation fingerprint binds saved response hashes/missing status, gold/expectation version, scorer, rubric, reviewer identity/review digest and adjudication. Review must reference correct response and gold; human approval record is not cryptographic signature. Distinct request variant identities and output namespaces for same case two-module/all-six/Combined; never overwrite prior runs, never log credentials. Explicit SIX_MODULE runtime distinct from TEMPORAL historical runner. Exact schema identifier and runner flags remain implementation details; new incompatible identity material requires version bump. Temperature 0 not bit-identical hosted inference guarantee.

| Change | Required treatment |
|---|---|
| Prompt/model/strategy/budget or actual runtime revision changes | New generation identity and new authorized generation to evaluate changed runtime/settings |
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
| EV-05 | Follow-ups | D04 | F1/recall, dependency/condition/active state |
| EV-06 | Timeline | D05 | F1/recall, event state/type and temporal safety |
| EV-07 | Shared temporal | D06 | Mandatory temporal expectations and evidence |
| EV-08 | Duplicates/conflicts | D07 | Zero false merge/unsafe conflict |
| EV-09 | Architecture comparison | D08 | Six paired development cases, report |
| EV-10 | Prompt/output quality | D09 | Valid output, no truncation/unsafe injection |
| EV-11 | Verification | D10 | Grounding, independent review and four probes |
| EV-12 | Strict Absence/false rejection | D11 | Zero false absence, measured rejection |
| EV-13 | Historical regression | D12 | 16 original requests, overlay v2 and historical targets |
| EV-14 | Operational metrics | D13 | Measured tokens/latency/cost with provenance |
| EV-15 | Offline scoring correctness | D14 | New and historical evaluation tests pass |
| EV-16 | Final acceptance | D15 | All mandatory thresholds and gates met |

**G10 refinement (not a replacement for D14 gates):** G10a dataset coverage, reviewed gold, frozen splits; G10b historical live regression meets targets; G10c six-module quality and safety meet targets including fresh holdout; G10d verifier diagnostics and Combined comparison complete; G10e response-bound human review, complete scoring/provenance and final reports. G11 additionally requires explicit historical evaluation composition, endpoint capability and upstream timeout compatibility. Only after G01–G11 have actual pass evidence and project approval may production default activate SIX_MODULE. No checklist mark alone is test evidence.

**Implementation boundary (planning details, not implementation authorization):** Reuse loader/validation/matching/scoring/temporal_scoring/expectations/provenance/runtime/runner/deepseek_runner/reporting and tests/evaluation. Add minimal explicit versioned six-module evaluation entrypoint (illustrative `six_module_runner.py`), separate pilot dataset and expectations, generalized matching/scoring helpers and independent gold validation, preserve historical entrypoints/defaults. Exact file names and interface signatures not locked. Prepare gold/scorer interfaces/provenance at 05.1; Decision/Issue annotations and fixtures at 05.2; Follow-up/Timeline temporal annotations and probes at 05.3; complete runner, full offline validation, separately authorized live evaluation and reporting at 05.4. No new evaluation dependency, LLM judge, embeddings, production raw logging or paid CI. Detailed implementation milestones still require approval. No live runs, dataset creation, scoring, tests, CI or repository changes performed by this document revision.

---

## 4. Cross-module Example

**Synthetic transcript** — `anchor_date=2026-12-07`, `timezone=Asia/Ho_Chi_Minh`. Giả định participant mapping và evidence verification hợp lệ. Đây là ví dụ thiết kế, không phải model output đã chạy.

| Segment | Speaker | Statement |
|---|---|---|
| seg-001 | Nam | Hôm qua nhóm đã hoàn thành Backend API. |
| seg-002 | Nam | API vẫn bị timeout khi xử lý transcript dài, chưa rõ nguyên nhân. |
| seg-003 | Quang | Cả nhóm thống nhất triển khai text windowing cho LLM Service. |
| seg-004 | Nam | Thứ Sáu tôi sẽ hoàn thành module chunking. |
| seg-005 | Quang | Thứ Hai tuần sau cả nhóm review kết quả benchmark. |
| seg-006 | Quang | Sau khi Audio team gửi transcript mới, nhóm AI đánh giá lại hallucination. |
| seg-007 | Minh | Có lẽ nên release vào thứ Tư. |

| Module | Expected business artifacts | Evidence |
|---|---|---|
| Summary | Tiến độ Backend, timeout, quyết định windowing, kế hoạch chunking và review | Các segments liên quan |
| Action Items | Nam hoàn thành chunking thứ Sáu (2026-12-11 theo policy nếu raw span `thứ Sáu` eligible) | seg-004 |
| Decision Log | Triển khai text windowing cho LLM Service | seg-003 |
| Open Issues | Chưa xác định nguyên nhân timeout với transcript dài; raised_by=Nam, severity=null | seg-002 |
| Follow-up Items | Review benchmark 2026-12-14; đánh giá hallucination sau khi có transcript mới (resolution=null) | seg-005; seg-006 |
| Timeline Events | 2026-12-06 hoàn thành Backend; 2026-12-11 deadline chunking; 2026-12-14 review benchmark | seg-001; seg-004; seg-005 |

Không tạo release event từ proposal seg-007; không tạo Timeline date từ dependency seg-006; không đóng issue timeout chỉ vì đã chọn text windowing. IDs và timestamps thực tế phải do service sinh từ evidence hợp lệ.

**Editorial consistency note (P1-01, still pending implementation):** v10 sửa ví dụ minh họa seg-004 thành weekday expression rõ ràng thay cho “trước thứ Sáu”; không thay đổi calendar grammar hoặc tự suy ra full phrase `trước thứ Sáu` là exact date. Giữ material qualifiers trong core/raw evidence theo P0-03; raw span selection và historical dependency exception cần tests trong T07.

**D08 execution of this example (all six modules):** Group A trích xuất Decision windowing, Issue timeout và Action chunking; sau parsing/source validation, các candidates này là hints chưa semantic verify. Group B đọc lại complete transcript cùng hints để trích Follow-up, Timeline và Summary, bao gồm milestone Backend ở seg-001 dù không có Action tương ứng trong Group A. Shared verifier kiểm chứng tất cả claims trong cả hai groups, sau đó Python áp dụng D06/D07 và build response. Tổng cộng ba provider calls nếu thành công; nếu chỉ yêu cầu Timeline, bỏ Group A và dùng hai calls.

**D09–D10 execution of this example:** Group A/B mỗi stage trả đúng ba module keys, source-validate riêng rồi aggregate thành six-module candidate với original indexes. Hints gồm core content, raw deadline và source references, không phải verified facts. Shared verifier kiểm tra decision/active state, issue/unresolved state, task/owner/deadline, Follow-up item/active state/trigger, Timeline event/state/type/raw statement/time và Summary overview/topics. `seg-006` tạo Follow-up applicability check cho pure dependency; resolution null nếu check supported. Action deadline và Timeline deadline ở `seg-004` có thể có `same_temporal_target` relationship, nhưng từng temporal claim phải có evidence/metadata riêng. Proposal release ở `seg-007` không được nâng thành event; nếu xuất hiện trong candidate, verifier phải reject claim không đủ qualification. Không tạo absence check cho module đã có candidate chỉ vì candidate bị reject. Nếu requested module không còn safe output, áp dụng D11 (approved).

**D11 execution of this example:** Nếu candidate Decision windowing có rationale không được nêu, clear rationale và giữ Decision nếu core/active state supported. Nếu một Timeline candidate release thứ Tư chỉ dựa trên proposal seg-007, drop candidate; các deadline/milestone/review đã verify vẫn được giữ. Nếu toàn bộ original Timeline list bị loại, trả `502 UNVERIFIED_EVIDENCE`, không trả `[]` hoặc Timeline null; nếu Group A/B gặp terminal stage failure, dừng ngay và không publish group còn lại. Mọi requested modules phải pass completeness gate để trả HTTP 200. Đây là expected design behavior, không phải kết quả test.

**D12 execution of this example:** Khi chạy dưới approved `SIX_MODULE_PROFILE` sau implementation, Group A/B đều dùng `extract-v1.2` và `candidate-v3`; shared verifier dùng `evidence-v1.5`/verdict `v1.5`; temporal resolution vẫn v2. Public metadata giữ một extraction bundle version và một evidence version, cùng actual model ID; tổng usage chỉ có giá trị khi cả ba executed stages cung cấp usage. Timeline-only bỏ Group A, vẫn dùng cùng profile và hai calls. Nếu evaluation chạy ví dụ này, lưu provenance của actual SIX_MODULE runtime, không reuse response LLM-04 như generation mới. Đây là expected design, chưa chạy model hoặc tests.

**D13 execution of this example:** Với all-six request dưới initial evaluation configuration, A và B có output cap 8,192 mỗi stage, verifier 12,288; temperature 0 và cùng configured DeepSeek model. Timeline-only dùng B và verifier, bỏ A; tổng limits 20,480 thay vì 28,672. Đây không phải actual generated tokens. Complete transcript vẫn được gửi cho mỗi executed stage; ghi actual usage/latency và effective settings vào provenance. Nếu verifier truncate hoặc thiếu mandatory verdicts, fail closed theo D11, không thêm call. Chưa chạy ví dụ bằng model.

**D14 testing of this example:** Dùng scripted fake provider trả Group A/B candidates và independently specified verdicts; chạy real internal pipeline, assert đủ sáu keys, đúng ba calls, source/claim binding, proposal seg-007 bị reject, issue timeout vẫn unresolved, pure dependency seg-006 giữ raw trigger và resolution null, Timeline sorting và Action/Timeline deadline parity. Parameterize module subsets và negative variants (invalid hints, all rejected, truncation, cancellation). Một test có thể trace nhiều decisions; không dùng production resolver/safeguards tạo expected values. Live evaluation của chính transcript là hoạt động riêng theo D15, chưa được chạy.

**D15 evaluation of this example:** Annotate independent six-module gold with stable IDs, required Summary facts, source references and independently computed temporal expectations; mark release proposal seg-007 as forbidden event, keep unresolved timeout and dependency-only seg-006 Follow-up. Score one-to-one artifact matches and field correctness, human-review all published claims and absence, check same-target date consistency and count undelivered gold if extraction fails. Compare only saved responses with matching runtime/generation provenance; collect stage telemetry without production raw logging. This is an illustrative evaluation scenario, not an additional authorized live request or observed result.

**FTCR application:** Decision windowing chỉ publish khi core/active state supported; nếu optional detail bị loại, core vẫn phải giữ material conditions/scope. Nếu hai Action candidates duplicate, ghi disposition và direct representative có verified relationship, không ghép fields hoặc đổi original claim IDs. Không resolve cross-module conflicts bằng arbitrary winner. Nếu example được dùng trong clean evaluation, phải đạt HTTP 200; safe rejection không phải clean completion. Đây là expected behavior, chưa chạy tests/model.

## 5. Implementation Context & Remaining Implementation Details

### 5.1. Existing Components

Tại baseline review, các thành phần sau là điểm nối cho LLM-05 (đường dẫn tính từ `apps/llm-service/`):

| Component | Current state / relevance |
|---|---|
| `app/schemas/request.py`, `response.py` | Public sáu-module schemas đã tồn tại. |
| `app/services/preflight.py` | Capability check hiện giới hạn Summary/Actions; cần hỗ trợ fixed group planning và requested-module intersections theo D08. |
| `app/schemas/candidates.py`, `app/parsing/candidates.py`, `app/schemas/common.py` | Existing strict candidate types; reuse Summary/Action/TemporalContext, thêm bốn artifact types, hai group roots, six-module aggregate và stage-aware validation theo D09. |
| `app/prompts/registry.py`, `app/prompts/` | Versioned allowlisted Markdown bundles; thêm shared system, group templates, module instructions và shared verifier bundle theo D09–D10. |
| `app/services/models.py` | PreparedRequest/PreparedExtraction hiện single-generation; cần stage-aware plan/results/metadata, aggregate provenance và minimal per-stage telemetry theo D12–D13. |
| `app/services/projection.py`, `source_validation.py`, `validation_models.py` | Mở rộng projection/hints, field/lifecycle/absence/applicability claims, original indexes, aggregate source/claim invariants và relationship validation theo D09–D10. |
| `app/services/evidence.py`, `app/schemas/verification.py` | Reuse shared verifier, strict status/metadata; mở rộng extended verdict schema và sparse relationship assessments, preserve historical profiles. |
| `app/services/temporal_resolution_v2.py`, `temporal_context.py`, `temporal_eligibility.py`, `temporal_safeguards.py` | Temporal integration hiện gắn với Action Items; cần tổng quát hóa shared gate theo D06 đã duyệt. |
| `app/services/temporal_resolver.py`, `temporal_grammar.py`, `app/schemas/temporal.py` | Calendar arithmetic, finite grammar và shared temporal schema đã có; preserve theo D06. |
| `app/prompts/renderer.py` | Evidence rendering hiện có Action-specific context lặp trên từng claim; cần group/module composition, unverified hints và compact artifact-context map tham chiếu bằng target IDs. |
| `app/services/orchestration.py`, `verified_extraction.py`, `factory.py` | Hiện single extraction + shared verifier; cần mở rộng tối đa hai extraction stages theo D08 và compose profile mới, giữ một verifier. |
| `app/providers/protocol.py`, `models.py`, `openrouter.py`, `timeout.py` | Provider abstraction, configurable generation và timeout hiện có; reuse max_output_tokens/temperature overrides theo D13, giữ truncation handling, không thêm model routing. |
| `app/core/config.py`, `.env.example` | Existing global settings; thêm validated fixed stage output limits cho SIX_MODULE theo D13, document initial evaluation model/timeout configuration; giữ historical behavior. |
| `app/services/response_builder.py` | Hiện trả null cho bốn module mới; cần response building, Timeline sorting và cộng usage của tất cả stages đã thực thi. |
| `app/services/pipeline_profile.py` | Hai immutable historical profiles tại baseline; thêm approved SIX_MODULE tuple theo D12, explicit compatible dispatch; production default chưa đổi. |
| `evaluation/runtime.py`, `evaluation/provenance.py`, `evaluation/deepseek_runner.py` | Historical evaluation bind TEMPORAL_PROFILE; tách khỏi production default, reuse runtime/generation/evaluation identity helpers cho explicit SIX_MODULE evaluation theo D12, bind D13 effective stage settings và preserve authorized spending policy. |
| `evaluation/loader.py`, `evaluation/validation.py`, `evaluation/datasets/` | Preserve historical dataset/schema/split checks; add versioned six-module pilot and independent gold validation, separate historical/new/holdout identities per D15. |
| `evaluation/matching.py`, `evaluation/scoring.py`, `evaluation/temporal_scoring.py`, `evaluation/expectations.py` | Reuse one-to-one and temporal helpers; explicit new scorer for five list modules, Summary facts, end-to-end quality, field/absence/relationship and temporal diagnostics; preserve historical scoring/overlays. |
| `evaluation/runner.py`, `evaluation/reporting.py`, `evaluation/deepseek_runner.py` | Reuse offline validation/reporting and live authorization/execution helpers; add explicit six-module entrypoint, distinct variant identities, frozen splits, response-bound review and minimal evaluation-only diagnostics. |
| `tests/unit/services/test_pipeline_profile_b3.py`, `tests/evaluation/test_runtime_identity.py` | Existing compatibility/runtime identity tests; mở rộng profile/version/stage provenance và historical regression coverage; explicit profiles và default activation test theo D14. |
| `tests/conftest.py`, `tests/fakes/provider.py`, `tests/asgi_client.py`, `tests/integration/test_verified_extraction_service.py` | Reuse autouse HTTPX network/credential isolation, FakeProvider, ASGITestClient và ScriptedProvider; share minimal helpers theo D14. |
| `tests/unit/`, `tests/contract/`, `tests/integration/`, `tests/evaluation/`, `tests/fixtures/` | Existing pytest structure; extend unified matrix T01–T12, không duplicate suites. |
| `.github/workflows/ci.yml` (repository root), `pyproject.toml`, `uv.lock` | Existing locked offline ci-llm; preserve full pytest và dataset validation, không paid calls. |
| `app/schemas/errors.py`, `app/core/errors.py`, `app/core/middleware.py` | Existing public ErrorEnvelope, HTTP mapping, retryability và sanitized handlers; preserve theo D11, không thêm public codes. |
| `app/providers/errors.py`, `app/providers/timeout.py` | Typed provider failures và per-call timeout; preserve error classification/cancellation. |
| `app/api/routes.py`, `app/services/notification.py` | Total extraction timeout và best-effort completion notification; preserve notification isolation. |
| `app/services/verified_extraction.py`, `app/services/validation_models.py`, `app/services/response_builder.py` | Mở rộng fail-fast, exclusion/strict absence, module completeness và conflict/recomputation checks theo D11; reuse existing typed failures. |

D06 đã chốt shared function và thin adapters, tái sử dụng resolver/policy, verified context, evidence gate và recomputation. D07 đã chốt semantic consolidation, shared verification và deterministic safeguards trước sorting/ID assignment; không thêm provider call riêng cho temporal hoặc deduplication. D08 đã chốt fixed 3+3 grouping, tối đa hai extraction stages và một shared verifier, candidate hints chưa semantic verify, module independence và call budget 2–3 trên success. D09 đã chốt modular versioned prompts, two group roots + six-module candidate, minimal artifact types, compact hints, strict stage parsing và deterministic aggregation. D10 đã chốt one shared verifier, field-level/lifecycle/absence/temporal checks, sparse relationships và deterministic verdict application. Tên/signature chính xác của interfaces, exact hint/schema/relationship representations và reason compatibility matrix là chi tiết implementation còn mở; D11 đã chốt smallest-safe-boundary failure isolation, strict absence, fail-fast và existing public errors/recovery boundaries; D12 đã chốt version tuple, explicit profile composition, activation gate, stage metadata và evaluation reproducibility; D13 đã chốt DeepSeek snapshot, initial stage budgets, temperature, reasoning baseline, timeout, measurement và effective configuration provenance; D14 đã chốt layered testing, shared fixtures, 63 subsets, unified matrix, historical regression và mandatory offline gates; D15 đã chốt six-module pilot, independent gold/review, scoring, historical regression, verifier probes, paired comparison, workload, safety/quality thresholds và reproducible acceptance; live authorization vẫn riêng. Endpoint limits, actual `.env`, upstream compatibility và optimal budget chưa xác minh. Không coi các component dự kiến là code đã được triển khai.

### 5.2. Proposed Milestone Breakdown (historical; superseded)

| Task | Scope | Dependencies / note |
|---|---|---|
| LLM-05.1 | Design & Shared Pipeline Foundation | D01–D15 đã duyệt; khóa technical interfaces sau review; chuẩn bị D15 gold schema, dataset/scorer interfaces và provenance; shared foundation theo D01, D06–D13, fixed group planning, modular prompts, typed group/aggregate schemas, stage provenance, shared verification contracts, D13 configurable stage budgets và fail-fast/typed failure boundaries; đăng ký SIX_MODULE_PROFILE nhưng giữ TEMPORAL production default; D14 shared harness, schema/parser/profile/configuration tests và historical regression. |
| LLM-05.2 | Decision Log & Open Issues | D01–D03, D07–D12; shared foundation; tích hợp Group A với Action Items hiện có, module rules, claims, lifecycle/absence verification và field/artifact rejection; D14 Group A business/evidence tests; D15 Decision/Issue gold annotations và scoring fixtures. |
| LLM-05.3 | Follow-up & Timeline | D01, D04–D12; shared temporal gate; tích hợp Group B, hint boundary, applicability/lifecycle claims, temporal failure handling và N09/X13; D14 Group B business tests, shared temporal adapter regression và canonical deferred-case closure; D15 Follow-up/Timeline annotations, temporal expectations và verifier probes. |
| LLM-05.4 | Six-Module Integration & Acceptance | Tích hợp, cross-module consistency theo D06/D07, group execution/call-budget và comparison Combined vs 3+3 theo D08; strict composition/aggregation theo D09, evidence/relationship safety theo D10, strict absence/completeness, failure matrix, error contract và notification regression theo D11; compatibility, historical evaluation composition/provenance và default activation gate theo D12; D13 endpoint/timeout compatibility, effective stage settings, per-stage measurement và controlled budget validation; D14 exhaustive 63 subsets, full offline regression, security/failure matrix, 100/100 canonical temporal coverage target và CI; D15 complete pilot runner, offline validation, 28 scenarios/52 planned full requests + four probes, comparison, split-specific scoring, human review, historical/quality/safety gates and provenance; live runs only after separate authorization; documentation. Chỉ đổi production default khi acceptance đạt. |

Đây là planning đề xuất trước đó, không phải quyết định implementation đã được duyệt. Final Consistency Review đã hoàn thành static review và 7 P0 resolutions đã được duyệt (§5.5); phạm vi milestones, revised vertical slice, commit boundaries và complexity estimate vẫn cần phê duyệt implementation plan riêng (§5.7). Activation gate D12 và testing/evaluation acceptance D14–D15 đã được phê duyệt ở cấp thiết kế.

### 5.3. Acceptance Coverage (derived from D01–D15 and FTCR)

Bảng này mô tả các hành vi phải được kiểm chứng; D14 chốt coverage/harness và mandatory gates; D15 chốt pilot workload, metrics và acceptance thresholds. Exact test count/file names, final technical interfaces và actual live spending authorization vẫn chưa khóa; chưa có execution evidence.

| Area | Required coverage |
|---|---|
| Shared / D01 | Requested-module independence, valid overlap, source sharing, within-module duplicates, temporal consistency, Contract v1 shape. |
| Decision / D02 | Consensus, authority, proposal rejection, supersession, conflicts, scope, conditions, negative decisions, missing/unsupported rationale and alternatives. |
| Open Issues / D03 | Unanswered/resolved questions, assigned vs resolved, partial/reopened/deferred issues, attribution, explicit/missing/unsupported severity, duplicates. |
| Follow-up / D04 | Action boundary, responsibility, pure trigger, missing target, exact/range/unresolved, mixed target, dependency-only date, condition, lifecycle, N09/X13. |
| Timeline / D05 | Project scope, no anchor synthesis, past/present/future, unsupported grammar, no-time exclusion, types, conditions, correction/cancellation, sorting/tie-break, separate occurrences. |
| Shared Temporal / D06 | Preserve R01–R18, shared resolver/eligibility, module-specific null/unresolved, verified context and identity, temporal consistency, recomputation, N09/X13, historical profiles. |
| Deduplication & Conflicts / D07 | Exact/paraphrased duplicates, false merges, distinct scopes/occurrences, corrections, conflict safety, representative provenance, original claim IDs, cross-module consistency, sorting/IDs. |
| Grouped Extraction / D08 | Fixed 3+3 intersections, one-group/two-group call counts, 63 module subsets, stage order and skip, hint trust boundary/error propagation, aggregate provenance, one shared verifier, timeout/cancellation, failures, usage, historical profiles and Combined comparison. |
| Prompts & Candidates / D09 | Versioned template composition, selected module rules, group-specific keys/null masks, strict parsing, VI/EN raw preservation, compact untrusted hints, injection fixtures, temporal source subsets, deterministic aggregation, original indexes, 63 subsets and historical regression. |
| Evidence Verification / D10 | Field-level/core/lifecycle verdicts, five absence types, temporal applicability, exact complete checks, profile/model/revision/state binding, sparse relationship validation and false-merge safety, cross-stage error propagation, deterministic safeguards/recompute, false rejection and omission evaluation. |
| Failure Policy / D11 | Smallest safe isolation, fail-fast required stages, strict group schema vs artifact source rejection, field/lifecycle exclusions, original-empty-only absence, all-rejected failure, temporal applicability/conflict safety, error mapping/retryability, timeout/cancellation, no partial success/retry/repair, notification isolation, false-rejection evaluation và historical regression. |
| Pipeline Versioning / D12 | Approved immutable tuples, reject incompatible versions/unknown dispatch, group-specific candidate-v3, evidence/verdict v1.5, temporal v2 parity, historical profile injection, same provider/model, per-stage provenance/usage, explicit evaluation runtime and distinct fingerprints, no wrong-profile reuse, activation after LLM-05.4 acceptance. |
| Model & Token Budget / D13 | Same configured model/provider, stage-specific 8,192/8,192/12,288 initial output limits, validated overrides, temperature 0, baseline reasoning, complete transcript, endpoint capacity, 90s/300s initial evaluation timeouts, no truncation/retry/repair, per-stage telemetry/cost, missing usage/cost handling, effective generation fingerprints, historical configuration and authorized evaluation. |
| Testing Strategy / D14 | Layered requirement-driven tests, shared harness and independent oracle, 63 subsets, shared business/evidence matrix, 100/100 canonical temporal target including N09/X13, failure/security/provenance, explicit profiles, Contract v1, effective settings, full locked offline CI and D14/D15 activation gates. |
| Evaluation Strategy / D15 | Frozen 28-case pilot, 16 original regression requests, independent reviewed gold, per-module and end-to-end quality, temporal/absence/relationship diagnostics, four verifier probes, six paired Combined cases, 52 full requests/152 planned generations, split-specific acceptance thresholds, complete response-bound review/provenance and separate live authorization; G10a–G10e. |
| Evidence safety | Positive grounding, unsupported/uncertain claims, valid source IDs, same request/revision, valid empty modules, fail-closed behavior. |
| Regression | Preserve Summary, Action Items and existing LLM-04 temporal behavior; Vietnamese, English and mixed-language representative cases. |
| FTCR P0-01–P0-04 | Mandatory lifecycle; core self-contained; safe nullification/drop; disposition accountability, direct representative, non-transitive relationship handling and deterministic recomputation; historical cardinality preserved. |
| FTCR P0-05–P0-07 | Explicit historical composition, frozen release candidate/effective settings, activation-only verification if applicable; frozen final-run reuse, pre/post-call provenance split, predeclared expected outcomes and 28/28 clean completion. |

Reuse T01–T12 and EV-01–EV-16; no additional independent suites or changed thresholds. See §5.5 for traceability.

### 5.4. Decision Register

| ID | Decision | Status |
|---|---|---|
| D01 | Controlled Multi-label Classification | **Approved** |
| D02 | Decision Log (D02.1–D02.8) | **Approved** |
| D03 | Open Issues (D03.1–D03.8) | **Approved** |
| D04 | Follow-up Items (D04.1–D04.8) | **Approved** |
| D05 | Timeline Events (D05.1–D05.8) | **Approved** |
| D06 | Shared Temporal Resolution (D06.1–D06.8) | **Approved** |
| D07 | Deduplication & Conflict Resolution (D07.1–D07.8) | **Approved** |
| D08 | Dependency-aware Grouped Extraction (D08.1–D08.8) | **Approved** |
| D09 | Prompt & Candidate Schema (D09.1–D09.8) | **Approved** |
| D10 | Evidence Verification (D10.1–D10.8) | **Approved** |
| D11 | Failure Policy (D11.1–D11.8) | **Approved** |
| D12 | Pipeline Versioning (D12.1–D12.8) | **Approved** |
| D13 | Model & Token Budget (D13.1–D13.8) | **Approved** |
| D14 | Testing Strategy (D14.1–D14.8) | **Approved** |
| D15 | Evaluation Strategy (D15.1–D15.8) | **Approved** |

**Progress:** 15/15 top-level decisions approved (100%). D01 contains eight approved rules; D02–D07 and D09–D15 each contain eight approved sub-decisions; D08 contains eight recorded elaborations of the approved 3+3 design (120 rules/sub-decisions in total). No pending top-level design decisions. Implementation plan, technical details, actual test/evaluation results and live spending authorization remain separate. Status: Design Approved — Critical Resolutions Approved — Implementation Pending. FTCR 7/7 resolution directions approved; 10 P1 and 8 P2 findings remain open/pending (see §5.6). No implementation/test evidence.

### 5.5. Final Technical Clarification Register (FTCR — approved)

**Status:** 7/7 resolution directions approved in chat, 2026-12-09. These clarify D01–D15; the 120 recorded rules/sub-decisions remain unchanged. Resolution approval is not closure of implementation findings. Exact typed contracts, algorithms and implementation plan remain to be specified. In case of conflicting earlier explanatory prose, the approved FTCR applies; public Contract v1, Temporal Policy v2, Strict Absence and D14/D15 gates are preserved.

| ID | Title | Approved resolution (verbatim) |
|---|---|---|
| P0-01 | Mandatory lifecycle | D10/D11 có precedence; mandatory core và lifecycle phải supported, không dùng review flag để hợp thức hóa uncertain business state. |
| P0-02 | Candidate disposition | Dùng minimal immutable disposition và direct representative mapping cho SIX_MODULE; giữ historical cardinality semantics và deterministic recomputation. |
| P0-03 | Condition preservation | Core phải self-contained về material conditions/scope; optional nullification chỉ khi an toàn, nếu không drop artifact. |
| P0-04 | Relationship policy | Khóa allowed endpoints và deterministic actions; conservative representative selection, không transitive/destructive merge, không tùy ý chọn winner khi conflict. |
| P0-05 | Activation protocol | Explicit historical composition; freeze release candidate và effective settings; ưu tiên controlled startup/deployment activation, hoặc explicit activation-only verification nếu đổi source default. |
| P0-06 | Evaluation freeze | Tách exploratory và final evaluation; chỉ reuse compatible responses; tách pre-call fingerprint khỏi observed execution metadata. |
| P0-07 | Expected evaluation outcomes | Freeze clean/adversarial case classification và expected outcomes trước inference; giữ Strict Absence và 28/28 clean completion target, không loại failed cases hậu nghiệm. |

#### P0-01 — Mandatory lifecycle and precedence

D02–D05/D10/D11: both mandatory core and applicable mandatory state supported. Example: PostgreSQL was decided earlier, but active choice at meeting end is uncertain. Do not publish that Decision as active even with `needs_review=true`. A requested Summary may reflect supported uncertainty independently. Drop invalid artifacts; original nonempty requested list with no retained artifact fails `UNVERIFIED_EVIDENCE`. No public lifecycle status. Test supported core + uncertain/unsupported state, valid conditional decisions and all-rejected cases; T05/T06, G03/G06, EV-03–06/11–12.

#### P0-02 — Candidate disposition and representative invariants

Historical `ValidatedExtraction.validate_invariants()` checks cardinality against supported Summary topics/Action tasks; direct reuse would reject safe duplicate suppression. Removing the invariant without replacement would allow silent data loss. New SIX_MODULE path keeps a minimal immutable per-request accounting of original candidates, including source-invalid ones. Illustrative dispositions (not locked enum/class names): retained, source-invalid, rejected, lifecycle-excluded, duplicate-suppressed. Every removal has a reason tied to actual source/claim verdicts or applicable deterministic policy. A suppressed duplicate references a retained, independently qualified representative in the same module via direct verified relationship; original claim IDs never renumber. No dangling/chained representative, fabricated evidence, unaccounted drop or mutation of verifier verdicts. Deterministic recomputation must reproduce retained state and dispositions before response building/sorting/IDs. Preserve historical cardinality/error behavior in LEGACY/TEMPORAL. No persistence or audit database. Exact schema and validation algorithm still to lock. Test supported A/B duplicate retains one, tampered mapping/identity rejected, distinct scope preserved; T08/T10, G02/G06/G07, EV-08/13.

#### P0-03 — Self-contained core and safe field rejection

D02–D05/D09–D11: encode all material condition/scope in core meaning; verify that actual published core is supported, including interactions with optional fields. Example `Review benchmark nếu QA hoàn thành testing` must not become unconditional `Review benchmark` when target/context is nullified. An individually supported optional/core field pair does not guarantee correct combined meaning. If optional removal cannot be shown safe, drop artifact, then enforce module completeness. No generic condition engine. Exact claim/representation and independent negative tests to lock; T03/T05/T06, G03/G06, EV-03–07/11.

#### P0-04 — Relationship safety

| Relationship | Allowed endpoint direction (technical matrix to finalize) | Deterministic handling |
|---|---|---|
| duplicate | Core claims of artifacts in same module | Select a qualifying verified representative without material information loss; direct relationship only. |
| same_temporal_target | Eligible temporal claims, same target/scope/occurrence/role | Compare resolutions; no artifact merge or copied dates. |
| conflict | Compatible claim types with meaningful same-target/scope relation | Apply evidence verdict and module policy; safe transformation only if verified and revalidated, otherwise fail closed. |

Reject invalid/self/unknown/duplicate/reversed-equivalent references and incompatible relationships according to the explicit V15 matrix. A duplicate relation is not a license to choose a conflicting deadline or mix fields; A~B and B~C does not prove A~C. Sparse `relationships=[]` is not proof of absence of semantic conflicts; deterministic checks validate emitted evidence and safely detectable inconsistencies, D15 measures semantic misses. No arbitrary module priority, last-statement-wins, transitive/destructive merge or extra provider calls. Exact endpoints/status/reason compatibility and permitted operation matrix still to lock. T08/T09/T10, G06/G07, EV-08/11.

#### P0-05 — Controlled profile activation

D12.6 still requires all D14/D15 acceptance gates and project approval before production switches to SIX_MODULE. Historical runtime explicitly composes TEMPORAL/LEGACY as applicable, not inherited production default. Evaluate a frozen release candidate with actual intended effective settings; prefer controlled startup/deployment selection (not public selector or per-request fallback). If source-level default changes after evaluation, verify activation-only diff, offline regression, actual profile/model/budgets/timeouts and document need for any new authorized live regression. Commit A responses remain bound to Commit A; cannot relabel as Commit B generations. No automatic claim that activation-only change is equivalent. Exact startup mechanism and criteria for live rerun remain implementation-plan decisions. T02/T11/T12, G02/G08/G10/G11, EV-13/14/16.

#### P0-06 — Evaluation freeze and identities

Separate exploratory smoke/tuning from final pilot on frozen compatible settings. 52 full requests + 4 verifier probes / 152 planned generations is final planned workload under success/reuse assumptions, not total authorized spending/call limit. Reuse only with exact identity and required approval. Compute planned generation fingerprint before invocation; bind observed returned model/route/usage/latency/cost/outcome/response hash after invocation without rewriting planned identity. Preserve historical fingerprint semantics, no response cherry-pick or cross-configuration mixing. See revised D15 protocol. T10/T12, G08/G10, EV-01/09/13–16.

#### P0-07 — Expected evaluation outcomes

Predeclare categories, gold and applicable gates before inference. All 28 clean all-six cases require valid HTTP 200; valid clean transcript with injection/conflict is still a clean case. Genuine absence must be verified; intentional malformed input or scripted provider failure has expected error only when predeclared. A `502` after initially nonempty candidates all rejected may be correct fail-closed behavior but is not successful delivery on a clean case. Count lost artifacts and keep failed cases in original scope. No Extended Absence, no post-hoc threshold changes or case removal. T06/T09/T12, G06/G10, EV-11/12/16.

### 5.6. Open findings from Final Consistency Review

The static review identified 7 P0, 10 P1 and 8 P2 findings (25 total). P0 directions approved in §5.5; no finding is asserted fixed in code. The following are review recommendations and planning requirements to resolve, not additional approved D01–D15 decisions. P1 resolution details and P2 recommendations remain unapproved/unimplemented; track P1 in roadmap before acceptance and apply P2 only where useful. No duplicate test families.

| ID | Finding / proposed handling | Status / traceability |
|---|---|---|
| P1-01 | Finite grammar vs illustrative phrases: full `trước thứ Sáu` is not an explicit weekday grammar pattern; keep qualifiers, define supported span policy. v10 only clarifies illustrative wording and D06 historical Action vs Follow-up dependency exception; verify real extraction/resolution without changing v2. | Open — T07, D05/D06/D09 |
| P1-02 | Exact V15 claim inventory, status/reason/claim-type compatibility and attribution review combinations (`raised_by`, `responsible_party`, missing/unsupported/context) not locked; preserve V14 and existing enum. | Open — T03/T06, D03/D04/D09–D11 |
| P1-03 | Follow-up applicability must also reject nonnull date from dependency or wrong target; check target/occurrence/raw evidence in temporal verdict, retain null-expression applicability claim, no unnecessary new claim. | Open — T06/T07, D04/D10 |
| P1-04 | Verbatim raw evidence requires clear normalization and span membership checks, no translation/fuzzy rewrite/negation loss; decide contiguous multi-segment policy, preserve historical matching. | Open — T03/T06/T07, D05/D09/D10 |
| P1-05 | Action completed/cancelled in same meeting vs earlier completed work: clarify SIX_MODULE qualification against historical contract/gold, do not add public status or silently change historical gold. | Open — T05/T12, D01/D07/D10/D12/D15 |
| P1-06 | Verify endpoint/context/completion limits, effective 90s/300s settings, evaluation client deadline margin and App/gateway compatibility; define existing error mapping for known capacity/config failure vs truncation, no arbitrary input estimate. | Open — T09/T11/T12, D08/D11/D13 |
| P1-07 | Public errors alone cannot distinguish omissions, source failures, lifecycle rejection or Strict Absence; propose minimal request-scoped evaluation-only collector with partial failure telemetry on authorized synthetic data, no raw production logs. | Open — T09/T12, D11/D13/D15 |
| P1-08 | Freeze metric/rubric denominators, aggregation and applicability (faithfulness 1–5, optional/null accuracy, mandatory temporal, duplicates, substantive claim review, subset checks, historical overlay); report counts, never treat N/A as pass. | Open — T12, D15 |
| P1-09 | Combined evaluation-only aggregate parser and four verifier probes must reuse strict production-compatible validation with distinct identities, no bypass trusted state/new production profile. | Open — T03/T12, D08/D12/D15 |
| P1-10 | Scope overlap with LLM-06/07/08/09: record early deliverables, prevent duplicate work; proposed whole-task complexity M → L needs approval, do not change roadmap silently. | Open — planning, D07–D15 |

| ID | Maintainability recommendation | Status |
|---|---|---|
| P2-01 | Keep approved decision register, consolidate repeated explanatory policies by references/invariants. | Recommendation; not implemented in repository |
| P2-02 | Lock responsibilities before class/helper/file names. | Recommendation; not implemented |
| P2-03 | Prefer verified representative only for MVP; defer optional safe evidence merge if approved, not a change to D07. | Recommendation; not implemented |
| P2-04 | Shared explicit claim builder/module policies; independent test oracle. | Recommendation; not implemented |
| P2-05 | Explicit deterministic source-time/original-index tie-break; Timeline date/range start first, unresolved last. | Recommendation; not implemented |
| P2-06 | T01–T12 master register; scenario IDs as traceability, not separate suites. | Recommendation; not implemented |
| P2-07 | Request-scoped minimal telemetry and optional evaluation collector, no observability subsystem. | Recommendation; not implemented |
| P2-08 | Explicit historical/new evaluation dispatch and small shared helpers, no generic version framework. | Recommendation; not implemented |

Additional review validation note: strict duplicate JSON object-key rejection for candidate-v3 and verdict V15 must be specified/tested; `model_validate_json()` alone should not be presumed sufficient. Preserve historical parser semantics. Exact technical choices remain open under T03/T06.

### 5.7. Roadmap and integration notes after final review (historical proposal; superseded)

Keep §5.2 as the previous milestone proposal; revised vertical-slice approach below is a recommendation, not an authorized change to implementation scope, schedule or complexity. Original roadmap P1/M remains recorded. Whole-task L is proposed due to verification, diagnostics and evaluation scope; estimates are not time commitments.

| Milestone | Proposed focus / exit evidence | Complexity estimate (unapproved) |
|---|---|---|
| 05.1 | Lock shared technical contracts and FTCR invariants; explicit historical composition; early Summary/Actions end-to-end vertical slice under explicit SIX_MODULE with fake provider, production default unchanged; historical regression. | M–L |
| 05.2 | Complete Group A with existing Actions + Decisions/Issues, qualification, lifecycle, absence, dispositions and associated tests. | M |
| 05.3 | Complete Group B, Follow-ups/Timeline/Summary, shared temporal adapters, hints and relationships; close N09/X13 with test evidence. | L |
| 05.4 | Full integration, 63 subsets, full offline CI, frozen final pilot and G01–G11, controlled activation only after acceptance and approval. | L |

Prepare independent gold and scorer fixtures alongside foundation/module work after business/rubric contracts stabilize. Group B depends on shared temporal and hint interfaces; coordinate shared-file edits. Do not defer every evaluation component to 05.4. Retain bounded repair/full remaining verification in LLM-06, model-aware windowing in LLM-07, production reliability/privacy/observability in LLM-08 and full real-world/end-to-end evaluation in LLM-09; record early deliverables to avoid duplication. No new production framework or module-specific provider pipelines.

**Repository/integration snapshot from the preceding Final Consistency Review:** comparison of design baseline `4e605d53da66b6dce8effdeee885fe377e308c21` and observed `develop` HEAD `844894e7c48fb900fc271f41a9af4678a7fbe81e` found 29 changed files, none in `apps/llm-service/`. App–Audio integration, processing jobs, database, CI and documentation changed. LLM source analysis stays pinned to the original baseline; this document update does not re-fetch HEAD. The reviewed `ci-llm` still runs locked offline pytest and historical dataset validation. App–Audio docs report APP-07 must persist a valid transcript revision before extraction, APP-08 must persist minutes for that revision before completion. Backend may integrate Summary/Actions now using existing Contract v1 fixtures/runtime, not wait for all six modules. Actual staging readiness/AUD-01 handoff and upstream deadlines still need evidence. Six-module LLM capability does not imply six-module persistence or UI support; App scope approval is separate. Backlog still marks LLM-04.5 closure pending while project owner has confirmed completion in chat; status sync requires separate repository authorization.

Sources from previous review: [App–Audio Integration](https://github.com/vietquang8071/se2026-t15/blob/844894e7c48fb900fc271f41a9af4678a7fbe81e/docs/app-audio-integration.md), [Pilot Backlog](https://github.com/vietquang8071/se2026-t15/blob/844894e7c48fb900fc271f41a9af4678a7fbe81e/docs/pilot-3-week-backlog.md), [CI workflow](https://github.com/vietquang8071/se2026-t15/blob/844894e7c48fb900fc271f41a9af4678a7fbe81e/.github/workflows/ci.yml), [Historical cardinality checks](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/validation_models.py#L455-L495), [Historical app composition](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/main.py#L34-L64).

## 6. References & Limitations

Repository references pinned to the reviewed baseline:

- [Product Description](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/docs/product-description.md), Modules 3–6.
- [LLM Service Contract](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/docs/llm/llm-service-contract.md), §§5–8.
- [LLM Service Architecture](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/docs/llm/llm-service-architecture.md), LLM-05–LLM-09.
- [Temporal Resolution Specification](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/docs/llm/spec/temporal-resolution-v1.md), R01–R18 and v2 evidence eligibility.
- [LLM-04.4 Temporal Acceptance Report](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/docs/llm-04/llm-04.4-temporal-acceptance-report.md), N09/X13 deferred Follow-up cases.
- [LLM Service source](https://github.com/vietquang8071/se2026-t15/tree/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service).
- [CONTRIBUTING.md](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/CONTRIBUTING.md).
- [Temporal resolver](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/temporal_resolver.py).
- [Temporal processing v2](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/temporal_resolution_v2.py).
- [Temporal context](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/temporal_context.py).
- [Temporal eligibility](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/temporal_eligibility.py).
- [Validation models](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/validation_models.py).
- [Source validation](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/source_validation.py).
- [Evidence verification prompt v1.4](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/prompts/v1_4/evidence_verification.md).
- [Response builder](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/response_builder.py).
- [Candidate extraction orchestration](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/orchestration.py).
- [Verified extraction orchestration](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/verified_extraction.py).
- [Evidence verifier](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/evidence.py).
- [Pipeline factory](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/factory.py).
- [Provider models](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/providers/models.py).
- [OpenRouter adapter](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/providers/openrouter.py).
- [Provider timeout wrapper](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/providers/timeout.py).
- [Prompt renderer](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/prompts/renderer.py).
- [Service configuration](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/core/config.py).
- [Extraction system prompt v1.1](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/prompts/v1_1/system.md).
- [Extraction task prompt v1.1](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/prompts/v1_1/summary_actions.md).
- [Prompt registry](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/prompts/registry.py).
- [Candidate schemas](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/schemas/candidates.py).
- [Candidate parser](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/parsing/candidates.py).
- [Strict common types](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/schemas/common.py).
- [Internal stage models](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/models.py).
- [Candidate projection](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/projection.py).
- [Extraction preflight](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/preflight.py).
- [Verification schemas](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/schemas/verification.py).
- [Evidence system prompt v1.4](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/prompts/v1_4/evidence_system.md).
- [Temporal safeguards](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/temporal_safeguards.py).
- [Pipeline profile](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/pipeline_profile.py).
- [Public error schemas](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/schemas/errors.py).
- [Core error handling](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/core/errors.py).
- [Safe request/error middleware](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/core/middleware.py).
- [Typed provider errors](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/providers/errors.py).
- [Extraction API routes](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/api/routes.py).
- [Completion notification](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/notification.py).
- [Verified extraction integration tests](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/tests/integration/test_verified_extraction_service.py).
- [Evaluation runtime](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/evaluation/runtime.py).
- [Evaluation provenance](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/evaluation/provenance.py).
- [DeepSeek evaluation runner](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/evaluation/deepseek_runner.py).
- [Evaluation runbook](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/evaluation/README.md).
- [Pipeline profile tests](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/tests/unit/services/test_pipeline_profile_b3.py).
- [Runtime identity tests](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/tests/evaluation/test_runtime_identity.py).
- [Environment example](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/.env.example), baseline configuration.
- [LLM-03.7.2 DeepSeek smoke/development evaluation report](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/docs/llm/report/llm-03/llm-03.7.2-deepseek-smoke-and-development-evaluation-report.md).
- [LLM-04.5 temporal evaluation report](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/docs/llm-04/llm-04.5-temporal-evaluation-report.md), historical usage/latency comparison.
- [LLM-04.5D acceptance remediation report](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/docs/llm-04/llm-04.5D-acceptance-remediation-report.md), offline adjudication distinction.
- External model reference from D13 analysis: [DeepSeek V4.1 Flash 1017 on OpenRouter](https://openrouter.ai/deepseek/deepseek-v4.1-flash-1017). Listing/pricing is mutable; recheck endpoint completion limits, effective context, price and supported parameters before live evaluation. This document update does not independently reverify live listings.
- [Test dependencies](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/pyproject.toml).
- [Test isolation](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/tests/conftest.py).
- [FakeProvider](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/tests/fakes/provider.py).
- [ASGI test client](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/tests/asgi_client.py).
- [Prompt renderer tests](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/tests/unit/prompts/test_renderer.py).
- [Evidence V14 tests](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/tests/unit/services/test_evidence_v14.py).
- [Source validation tests](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/tests/unit/services/test_source_validation_v2.py).
- [Temporal safeguards tests](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/tests/unit/services/test_temporal_safeguards_v2.py).
- [Temporal acceptance tests](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/tests/integration/test_temporal_acceptance_044.py).
- [Temporal runtime tests](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/tests/integration/test_temporal_runtime_b4.py).
- [Constrained pairwise tests](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/tests/integration/test_pairwise_completion_notification.py).
- [Large-input timeout tests](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/tests/integration/test_large_input_timeout.py).
- [OpenRouter tests](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/tests/unit/providers/test_openrouter.py).
- [Contract schema generation tests](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/tests/contract/test_schema_generation.py).
- [CI workflow](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/.github/workflows/ci.yml).
- [Historical dataset README](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/evaluation/datasets/llm-03.7-evaluation/README.md).
- [Historical dataset manifest](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/evaluation/datasets/llm-03.7-evaluation/dataset-manifest.json).
- [Historical evaluation rubric](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/evaluation/datasets/llm-03.7-evaluation/evaluation-rubric.md).
- [Historical gold case example](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/evaluation/datasets/llm-03.7-evaluation/cases/case-001/gold.json).
- [Dataset loader](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/evaluation/loader.py).
- [Evaluation validation](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/evaluation/validation.py).
- [Artifact matching](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/evaluation/matching.py).
- [Scoring](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/evaluation/scoring.py).
- [Temporal scoring](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/evaluation/temporal_scoring.py).
- [Expectation overlays](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/evaluation/expectations.py).
- [Offline runner](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/evaluation/runner.py).
- [Evaluation reporting](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/evaluation/reporting.py).
- Decision approvals D01–D10 in project conversation, 2026-12-08; D11–D15 approvals recorded 2026-12-09; D08 supersedes the earlier Combined Extraction proposal.

**Precedence:** Approved FTCR in §5.5 governs conflicting explanatory text in D01–D15, without rewriting the original approved rule tables. P0-01 explicitly resolves the D02 uncertain active-state ambiguity in favor of mandatory D10/D11 gates. P1/P2 recommendations do not override approved requirements. Product Description có ví dụ Timeline tạo Meeting Anchor và ép một số biểu thức tương đối thành ngày cụ thể. Theo D05 đã duyệt, dùng Contract v1 và temporal policy LLM-04 làm chuẩn cho các trường hợp này. Một số mô tả runtime trong tài liệu cũ chưa phản ánh implementation LLM-04; phân biệt tài liệu policy với code tại baseline.

**Limitations:** Bản overview tổng hợp thiết kế đã duyệt và ví dụ minh họa, không xác nhận trạng thái mới nhất sau revision review, không chạy tests/model, không đánh giá lại chi phí hoặc latency và không thay đổi repository. D08 3+3 là thiết kế đã chọn, chưa có benchmark chứng minh ưu thế so với Combined; các số token minh họa không phải billing thực tế, cấu hình `.env`/model limits chưa được kiểm chứng. D09–D12 là approved design, chưa có implementation/test/live verification chứng minh correctness, prompt robustness, sparse relationship accuracy hoặc capacity của một shared verifier. Tên internal classes/fields, exact status/reason matrix và các ví dụ JSON là technical elaborations; D11 đã chốt Strict Absence, fail-fast và failure boundaries; false rejection do all-candidates lifecycle exclusion là trade-off chưa đo lường. Extended Absence chưa được phê duyệt. Exact exclusion/revalidation representation và reason compatibility matrix vẫn là implementation details; chưa chạy failure/regression tests hoặc live evaluation. D12 đã chốt version tuple và activation policy; SIX_MODULE_PROFILE chưa được xác nhận implemented/activated tại baseline, chưa chạy compatibility/regression hoặc evaluation tests. Tên thư mục/class mới và exact V15 reason matrix vẫn là implementation details; exact evaluation identity schema/runner config là implementation details under approved D15. D13 đã chốt initial model/budgets/temperature/timeouts và measurement policy; chưa chạy benchmark để xác định optimal budget, chưa xác minh maximum completion tokens của upstream endpoint thực tế, actual reasoning accounting, `.env`, upstream Web Backend/gateway/runner timeouts hoặc actual billed cost. Các kịch bản giá, input envelope, configuration key names và budget comparisons là technical elaborations/illustrations, không phải production limits đã nghiệm thu. D14 đã chốt testing strategy, 63/63 module subsets, mục tiêu 100/100 canonical temporal cases và mandatory gates; chưa chạy pytest/CI, chưa xác nhận test count hoặc runtime sau implementation. Fake-provider tests không chứng minh semantic quality. Matrix IDs và helper/file names là technical elaborations, không phải code đã có. Historical error mapping cần bảo toàn. D15 đã chốt pilot 28 scenarios, workload 52 full requests + four probes (152 planned generations), independent gold/holdout, scoring/provenance và acceptance thresholds; chưa tạo dataset, review coverage quotas, xác minh saved historical artifacts ngoài repository, thực thi scorer/tests/CI, chạy live model hoặc đo actual quality/cost. $0.274 là illustrative estimate excluding probes/reruns/failure charges; $1 chỉ là spending proposal, chưa được authorize. Synthetic pilot nhỏ không chứng minh production quality/SLA, comparison chưa chạy. Endpoint limits, actual settings, review coverage và upstream compatibility phải xác minh trước activation. Hosted model generation không được đảm bảo bit-identical dù runtime configuration được tái lập. Tất cả D01–D15 đã được phê duyệt ở cấp thiết kế; implementation plan, internal interfaces và live evaluation spending cần phê duyệt riêng. Việc sửa repository vẫn cần sự cho phép riêng của chủ dự án. Bản v10 được cập nhật từ v9 và bảy P0 resolutions đã duyệt trong chat; ghi nhận static Final Consistency Review và repository snapshot của lần review trước, không thực hiện lại repository review, external verification hoặc live inference trong document update. 7/7 P0 resolution directions approved nhưng chưa implemented/validated; 10 P1 và 8 P2 vẫn open theo §5.6. Exact V15 matrix/disposition representation, activation mechanism, frozen metric details và revised roadmap vẫn cần khóa/phê duyệt theo phạm vi. Sửa ví dụ weekday và invariant dependency chỉ là editorial alignment với D06, không đóng P1-01 hoặc mở rộng grammar. Không có test/evaluation evidence mới, không cấp quyền sửa repository hoặc chi tiêu API.
