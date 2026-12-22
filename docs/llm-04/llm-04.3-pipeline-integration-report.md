# Báo cáo LLM-04.3 — Foundation và Pipeline Integration

**Trạng thái hiện tại:** LLM-04.3 đã triển khai trên feature branch; PR chờ review/merge vào `develop`. LLM-04.4 full acceptance và LLM-04.5 evaluation chưa thực hiện. Nội dung A bên dưới là snapshot lịch sử của checkpoint 04.3A.

## Phạm vi và trạng thái

Foundation được triển khai trên `feature/llm-04-pipeline-integration`, base
`3af7482bf5bc654a2895080433b798c3bfd08433`. LLM-04.2 đã merge vào develop qua
PR #38. LLM-04.3A chưa được merge; LLM-04.3 chưa hoàn thành và extraction
runtime chưa gọi TemporalResolver. Không thực hiện LLM-04.3B, 04.4 hay 04.5.

| Checkpoint | Nội dung | Commit |
|---|---|---|
| A1 | Candidate và prompt versioning | `78cda20` |
| A2 | Claim-specific sources | `38fc928` |
| A3 | Extended evidence verification | `f8f4343` |
| A4 | Verified context và source ordering | `58c4721` |
| Review fix | Snapshot consistency và prompt naming | `ab60214` |

## Quyết định D1–D11

| ID | Trạng thái và phạm vi |
|---|---|
| D1 | Metadata reference/orientation được xác minh dưới dạng verdict v1.4; semantic eligibility còn ở 04.3B. |
| D2 | Candidate-v2, expression và context claims có sources riêng. |
| D3 | Prompt chỉ dẫn chọn active confirmed deadline; chất lượng model chưa được đánh giá. |
| D4 | Các bundles `extract-v1.1` / `candidate-v2` / `evidence-v1.4` tồn tại cho component tests; public contract vẫn 1.0. |
| D5 | ISO upper-bound grammar đã có trong resolver LLM-04.2. |
| D6 | Candidate-v1 và candidate-v2 dùng schemas riêng, parser chọn version tường minh. |
| D7 | Default runtime giữ LLM-03; atomic activation deferred 04.3B. |
| D8 | Backend tạo VerifiedTemporalContext từ verified claims. |
| D9 | Evidence union sắp xếp `(start, transcript_order)` theo source metadata. |
| D10 | Không reuse LLM-03 predictions; migration fingerprint deferred 04.5. |
| D11 | Shared grammar recognition deferred 04.3B. |

## Interfaces và tính toàn vẹn

`SummaryActionsCandidate` / `ActionItemCandidate` là v1; v2 dùng
`SummaryActionsCandidateV2`, `ActionItemCandidateV2`, `TemporalContextCandidate`.
`parse_candidate(content, request, schema_version=...)` chọn schema không fallback.
Registry ánh xạ `extract-v1.0` → `candidate-v1`, `extract-v1.1` → `candidate-v2`.
EvidenceVerifier mặc định `evidence-v1.3`; explicit `evidence-v1.4` chỉ tương
thích v2. Legacy service guard từ chối v2 trước source/evidence processing.

SourceValidator giữ original action index `actions[N]`. Task và các fields
thông thường dùng artifact sources; `actions[N].raw_due_expression` dùng
`temporal_source_segment_ids`; `actions[N].temporal_context` dùng sources của
context và nội dung canonical JSON từ `temporal_context_content()`. Source
membership, thứ tự, claim content, identities và candidate state được kiểm tra
lại; một action invalid không tạo orphan claims.

`VerificationVerdict` gắn request/revision/claim identity do backend kiểm soát,
`status`, `schema_version` (`legacy` hoặc `v1.4`) và các trường nullable `reason`,
`reference_kind`, `temporal_orientation`. V1.4 kiểm tra status/reason và metadata
phù hợp claim type; unknown không đồng nghĩa meeting anchor. EvidenceVerifier
revalidate source state và so sánh snapshot trong bộ nhớ trước/sau provider call;
không ghi transcript vào log hoặc persistence. Verified state không chứng minh
semantic accuracy của model thật.

`prepare_temporal_context(extraction, original_action_index)` trả immutable
`PreparedTemporalContext(expression_source_ids, verified_context, evidence_order)`.
Helper chỉ tạo context khi task, expression và context có verdict v1.4 SUPPORTED,
identity và provenance hợp lệ. Context absent/unsupported trả `None`; corrupted
state trả `ValueError` generic. Union là đúng expression/context sources unique
sắp theo `(start, transcript_order)`, không fallback toàn bộ artifact sources.

## Validation và compatibility

Baseline LLM-04.2: **906 passed**; checkpoint A4: **1031 passed**. Final:

| Lệnh | Kết quả |
|---|---|
| `uv run --locked --extra test pytest tests/unit -q` | 619 passed |
| `uv run --locked --extra test pytest tests/contract -q` | 111 passed |
| `uv run --locked --extra test pytest tests/integration -q` | 146 passed |
| `uv run --locked --extra test pytest -q` | 1032 passed in 4.22s |
| `python -m evaluation.runner validate-dataset` qua `uv run --locked --extra test` | 16 cases hợp lệ: 10 development, 6 holdout |

Resolver tests nằm trong unit suite; lệnh riêng `pytest tests/unit/services/test_temporal_resolver.py -q` cho **160 passed in 0.18s**. Fake-provider tests chứng minh cấu trúc, provenance và gates, không phải
semantic quality hay live evaluation. Test matrix ghi rõ mức coverage component
và deferred integration. Contract v1, historical prompts, evaluation datasets,
gold và historical reports được giữ nguyên. Default preflight và verifier vẫn
là `extract-v1.0` / `candidate-v1` / `evidence-v1.3`; guard chặn v2 tại legacy
runtime boundary. Không gọi live provider.

## Independent review

| Finding | Status | Bằng chứng / giới hạn |
|---|---|---|
| P2-01 snapshot consistency | Resolved | `test_consistent_request_mutation_during_provider_fails_closed`; snapshot so sánh state trước/sau provider và lỗi sanitized `INTERNAL_ERROR`. |
| P2-02 duplicated version ownership | Deferred 04.3B | Quyết định tập trung version ownership cùng atomic activation; chưa refactor ở 04.3A. |
| P2-03 repeated validation | Deferred 04.3B | Đánh giá chi phí khi tích hợp thực tế; giữ safety checks. |
| P3-01 prompt model naming | Resolved | Templates v1.1 gọi `SummaryActionsCandidateV2`; v1.0 giữ nguyên. |
| P3-02 documentation status | Resolved | LLM-04.2 đã merge; 04.3A chỉ trên feature branch, runtime vẫn LLM-03. |
| P3-03 test mapping | Resolved | Matrix phân biệt resolver, schema, source, verifier, context, integration và live evaluation. |

Thay đổi bao gồm internal candidate/parsing, versioned prompts, source/evidence
services, context helper và tests; không sửa Web, App API, Audio, Database hay CI.

## Handover LLM-04.3B

1. Áp dụng D11 shared grammar recognition và semantic eligibility gate; chỉ gọi
   resolver khi temporal claim supported và đủ điều kiện.
2. Helper result không phải quyền resolve. Absolute dates không yêu cầu meeting
   anchor; relative expressions với unknown/other reference không được tự dùng
   meeting anchor. Chỉ dùng context union khi context thực sự được resolver dùng.
3. Migrate safeguarded state và invariants; inject cùng immutable processor/
   resolver cho initial processing và ResponseBuilder deterministic recomputation.
4. Kích hoạt atomically extraction v1.1 / candidate v2 / evidence v1.4 và
   safeguard mới; gỡ legacy guard chỉ trong migration có tests.
5. Thêm Case-008 fake-provider end-to-end regression, context ordering và
   boundary tests. P2-02 và P2-03 tiếp tục deferred như trên.
6. `evaluation/deepseek_runner.py::_fingerprint()` hiện không bao gồm prompt,
   schema hoặc temporal policy versions. LLM-04.5 phải dùng version-aware
   fingerprint, validate actual/expected versions và output directory mới;
   không reuse LLM-03 predictions.


## LLM-04.3B — Integration và finalization

| Checkpoint | Nội dung | Commit |
|---|---|---|
| B1 | Shared grammar recognition, semantic eligibility | `7626462` |
| B2 | Resolver safeguards và safeguarded state | `4d8aac7` |
| B3 | PipelineProfile, shared dependency, atomic activation | `a7960e9` |
| B4 | Runtime regression, Case-008, constructor guard | `fc1b9df` |

D1–D11 được áp dụng theo phạm vi: D1/D2 evidence metadata và claim-specific
sources, D3 active deadline theo prompt và verdict, D4/D6 versioned schema,
D5 ISO wrappers, D7 atomic activation, D8 backend verified context, D9
canonical ordering, D10 evaluation migration chưa thực hiện và D11 shared
grammar. Prompt/fake verdict không chứng minh model thật hiểu correction.

`recognize_temporal_expression()` dùng finite full-match grammar chung với
resolver. `is_temporally_eligible()` kiểm tra status, reference và orientation
trước calendar arithmetic: absolute không cần meeting reference; relative
không được dùng anchor khi reference là unknown/other. `TemporalReviewProcessor`
chỉ gọi resolver cho supported eligible expression. Context được tạo từ claims
độc lập cùng target/request/revision; union expression/context sources được
sắp `(start, transcript_order)` và chỉ dùng khi resolution cần context.
Unsupported deadline bị clear, uncertain/ineligible unresolved; independent
task và review reasons được giữ theo evidence gate.

`PipelineProfile` cố định các tổ hợp legacy và temporal; default factory và
FastAPI dùng `extract-v1.1`, `candidate-v2`, `evidence-v1.4`, verdict `v1.4`
và temporal policy `v2`. Factory inject cùng resolver/processor cho processing,
`ValidatedExtraction` invariants và `ResponseBuilder` recomputation; legacy
profile vẫn có regression riêng. P2-02 constructor guard đã sửa cho cả hai
profile, chặn dependency không tương thích. Processing metadata phản ánh prompt
thực thi; không fallback và không thêm provider call.

### Validation B4

| Lệnh từ `apps/llm-service` | Kết quả thực tế |
|---|---|
| `uv run --locked --extra test pytest tests/unit -q` | 721 passed |
| `uv run --locked --extra test pytest tests/contract -q` | 111 passed |
| `uv run --locked --extra test pytest tests/integration -q` | 179 passed |
| `uv run --locked --extra test pytest tests/unit/services/test_temporal_resolver.py -q` | 160 passed |
| `uv run --locked --extra test pytest -q` | 1167 passed, không skipped |
| `uv run --locked --extra test python -m evaluation.runner validate-dataset` | 16 cases hợp lệ: 10 development, 6 holdout |

`tests/integration/test_temporal_runtime_b4.py` kiểm thử runtime mặc định v2
với source/verdict errors, empty actions, filtering, deadlines, context,
authentication, concurrent requests và notification failure isolation.
Timeout và cancellation được kiểm thử ở
`tests/integration/test_verified_extraction_service.py`. Successful extraction
có đúng hai fake-provider generations; recomputation không gọi provider.

Case-008 HTTP dùng request/gold thực tế nhưng candidate/verdict giả. Supported
giữ raw `vào 2026-12-15`, trả `2026-12-15` / `exact_date`, temporal
`needs_review=false` và sources SEG-0002/SEG-0003. Uncertain giữ raw và
unresolved; unsupported xóa deadline. Đây không phải live-model evaluation.
Public request/response schemas, historical prompts, dataset/gold và reports
không đổi; `contract_version=1.0`. Không gọi live provider.

### Review, giới hạn và bàn giao

- P1-01 active runtime regression coverage: **Resolved** bằng fake-provider
  HTTP integration; không thay thế full temporal matrix acceptance.
- P2-02 constructor compatibility: **Resolved** cho cả legacy và v2.
- P2-03 repeated validation: **Deferred**, còn validation/recompute lặp lại
  theo action; chưa có benchmark và không bỏ provenance checks.
- Orientation boundary cases từ B1 cần kiểm chứng theo policy trong LLM-04.4;
  không mở rộng business rules trong B4.
- LLM-04.4 cần hoàn tất full acceptance matrix, bao gồm boundary cases và
  các negative semantic scenarios chưa được covered end-to-end.
- `evaluation/deepseek_runner.py::_fingerprint()` chưa bao gồm đầy đủ prompt,
  schema và temporal policy versions. LLM-04.5 phải thêm version-aware
  fingerprint, kiểm tra actual/expected versions và dùng output directory mới;
  không reuse LLM-03 predictions, giữ historical artifacts.
- PR chưa merge; không tuyên bố toàn bộ LLM-04 hoặc live evaluation hoàn tất.
