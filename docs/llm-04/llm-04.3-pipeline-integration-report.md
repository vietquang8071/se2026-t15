# Báo cáo foundation LLM-04.3A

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
