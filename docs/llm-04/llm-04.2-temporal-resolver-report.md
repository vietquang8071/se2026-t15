# Báo cáo triển khai TemporalResolver LLM-04.2

Resolver độc lập được triển khai trên nhánh `feature/llm-04-temporal-resolver`,
base `0756eb4`. Phần semantic verification và pipeline integration chưa thuộc milestone này. Extraction pipeline chưa
gọi resolver và Contract v1 không được sửa trong diff hiện tại.

`TemporalInput` nhận expression, civil anchor, timezone, expression sources và
context đã xác minh tùy chọn. Với context, caller phải cung cấp identity của
request, transcript revision, target, temporal claim và context claim khớp context;
`evidence_order` phải là hợp unique của hai tập source theo thứ tự transcript.
Resolver kiểm tra identity và tập IDs, nhưng không có transcript để tự xác minh
thứ tự hoặc semantic support. LLM-04.3 phải xác minh những thuộc tính đó trước
khi gọi resolver và chỉ truyền context SUPPORTED cùng target và revision.

Resolver xử lý các grammar lịch R01–R11, R16–R18 bằng calendar arithmetic;
semantic gate R12–R14 và missing expression R15 thuộc caller. D5 thêm ba
upper-bound ISO wrappers; D1–D4 vẫn cần pipeline integration. Không dùng provider
hay system clock. Kết quả `TemporalResolution` dùng schema hiện hữu.

Baseline `uv run --locked --extra test pytest -q`: **746 passed**. Final:
resolver suite **160 passed in 0.16s**, contract suite **111 passed in 0.20s**, full suite
**906 passed in 3.61s**, offline `validate-dataset` hợp lệ với 16 cases
(10 development, 6 holdout). Không gọi live provider.


Case-008 resolver test đọc request fixture, giữ `vào 2026-12-15`, anchor
2026-11-23 và SEG-0002/SEG-0003; test kiểm tra exact 2026-12-15. Đây không phải
kết quả extraction end-to-end hay live-model evaluation.

Tests hiện có tại `tests/unit/services/test_temporal_resolver.py` bao gồm wrappers,
weekdays, offsets, ranges, context identity, ordering và rejection grammar. Mapping theo Test ID ở bảng dưới; không coi số pytest cases là số matrix scenarios. Các case verification/integration và
live evaluation được defer đúng milestone.


## Traceability checkpoint từng Test ID

Tên test resolver bên dưới thuộc `apps/llm-service/tests/unit/services/test_temporal_resolver.py`. Các dấu `...` biểu thị parameter ID pytest dài; đọc parameter tương ứng trong test. Partial không được tính là Passed.

| Test ID | Rule | Status | Evidence hoặc phần còn lại |
|---|---|---|---|
| P01 | R01 | Partial | `test_matrix_resolver_cases[P01]` — calendar fields, review flag, sources pass. Gate/reasons hoặc integration deferred to LLM-04.3/LLM-05. |
| P02 | R02 | Passed | `test_matrix_resolver_cases[P02]` — calendar fields, review flag, sources pass. |
| P03 | R03 | Partial | `test_matrix_resolver_cases[P03]` — calendar fields, review flag, sources pass. Gate/reasons hoặc integration deferred to LLM-04.3/LLM-05. |
| P04 | R04 | Partial | `test_matrix_resolver_cases[P04]` — calendar fields, review flag, sources pass. Gate/reasons hoặc integration deferred to LLM-04.3/LLM-05. |
| P05 | R05 | Passed | `test_matrix_resolver_cases[P05]` — calendar fields, review flag, sources pass. |
| P06 | R06 | Partial | `test_matrix_resolver_cases[P06]` — calendar fields, review flag, sources pass. Gate/reasons hoặc integration deferred to LLM-04.3/LLM-05. |
| P07 | R07 | Partial | `test_matrix_resolver_cases[P07]` — calendar fields, review flag, sources pass. Gate/reasons hoặc integration deferred to LLM-04.3/LLM-05. |
| P08 | R08 | Partial | `test_matrix_resolver_cases[P08]` — calendar fields, review flag, sources pass. Gate/reasons hoặc integration deferred to LLM-04.3/LLM-05. |
| P09 | R08 | Passed | `test_matrix_resolver_cases[P09]` — calendar fields, review flag, sources pass. |
| P10 | R09 | Partial | `test_matrix_p10` pass resolver; safeguard deferred to LLM-04.3. |
| B01 | R05 | Passed | `test_matrix_resolver_cases[B01]` — calendar fields, review flag, sources pass. |
| B02 | R05 | Passed | `test_matrix_resolver_cases[B02]` — calendar fields, review flag, sources pass. |
| B03 | R05 | Passed | `test_matrix_resolver_cases[B03]` — calendar fields, review flag, sources pass. |
| B04 | R06 | Passed | `test_matrix_resolver_cases[B04]` — calendar fields, review flag, sources pass. |
| B05 | R07 | Partial | `test_matrix_resolver_cases[B05]` — calendar fields, review flag, sources pass. Gate/reasons hoặc integration deferred to LLM-04.3/LLM-05. |
| B06 | R08 | Passed | `test_matrix_resolver_cases[B06]` — calendar fields, review flag, sources pass. |
| B07 | R08 | Passed | `test_matrix_resolver_cases[B07]` — calendar fields, review flag, sources pass. |
| B08 | R01/R10 | Partial | `test_matrix_resolver_cases[B08]` — calendar fields, review flag, sources pass. Gate/reasons hoặc integration deferred to LLM-04.3/LLM-05. |
| B09 | R08 | Passed | `test_matrix_resolver_cases[B09]` — calendar fields, review flag, sources pass. |
| B10 | R10 | Partial | `test_matrix_resolver_cases[B10]` — calendar fields, review flag, sources pass. Gate/reasons hoặc integration deferred to LLM-04.3/LLM-05. |
| N01 | R10 | Partial | `test_matrix_resolver_cases[N01]` — calendar fields, review flag, sources pass. Gate/reasons hoặc integration deferred to LLM-04.3/LLM-05. |
| N02 | R09 | Partial | `test_matrix_resolver_cases[N02]` — calendar fields, review flag, sources pass. Gate/reasons hoặc integration deferred to LLM-04.3/LLM-05. |
| N03 | R09 | Partial | `test_matrix_resolver_cases[N03]` — calendar fields, review flag, sources pass. Gate/reasons hoặc integration deferred to LLM-04.3/LLM-05. |
| N04 | R11 | Partial | `test_matrix_resolver_cases[N04]` — calendar fields, review flag, sources pass. Gate/reasons hoặc integration deferred to LLM-04.3/LLM-05. |
| N05 | R11 | Passed | `test_matrix_resolver_cases[N05]` — calendar fields, review flag, sources pass. |
| N06 | R11/R14 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| N07 | R13 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| N08 | R12 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| N09 | R12 | Partial | `test_matrix_resolver_cases[N09]` — calendar fields, review flag, sources pass. Gate/reasons hoặc integration deferred to LLM-04.3/LLM-05. |
| N10 | R11/R13 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| N11 | R15 | Partial | Contract suite có coverage hiện hữu; cần đối chiếu boundary cụ thể. |
| E01 | R01 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| E02 | R13 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| E03 | R12/R13 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| E04 | R15 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| E05 | R16 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| E06 | R07/R16 | Partial | Contract suite có coverage hiện hữu; cần đối chiếu boundary cụ thể. |
| E07 | R05/R16 | Partial | `test_matrix_e07` pass resolver; safeguard deferred to LLM-04.3. |
| E08 | R14 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| E09 | R13/R16 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| E10 | Contract | Partial | Contract suite có coverage hiện hữu; cần đối chiếu boundary cụ thể. |
| E11 | R16 | Partial | `tests/contract/test_request_models.py::test_invalid_iana_timezone_is_rejected` kiểm tra request model từ chối UTC+7; extraction-boundary integration và assertion resolver không được gọi chưa được kiểm chứng. |
| E12 | R02 | Deferred to LLM-04.4 | test_case_008_resolver_regression pass ở resolver; extraction integration deferred; LLM-04.5 đánh giá model. |
| X01 | R05 | Passed | `test_matrix_resolver_cases[X01]` — calendar fields, review flag, sources pass. |
| X02 | R05 | Passed | `test_matrix_resolver_cases[X02]` — calendar fields, review flag, sources pass. |
| X03 | R05 | Passed | `test_matrix_resolver_cases[X03]` — calendar fields, review flag, sources pass. |
| X04 | R05 | Passed | `test_matrix_resolver_cases[X04]` — calendar fields, review flag, sources pass. |
| X05 | R05 | Passed | `test_matrix_resolver_cases[X05]` — calendar fields, review flag, sources pass. |
| X06 | R05 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X07 | R09 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X08 | R09 | Passed | `test_matrix_resolver_cases[X08]` — calendar fields, review flag, sources pass. |
| X09 | R09 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X10 | R09 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X11 | R09 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X12 | R12 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X13 | R12 | Deferred to LLM-05 | Follow-up integration deferred; dependency resolver: test_unresolved_grammar. |
| X14 | R13 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X15 | R13 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X16 | R14 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X17 | R14 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X18 | R14 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X19 | R14 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X20 | R11 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X21 | R09 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X22 | R13 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X23 | R14 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X24 | R12 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X25 | R17 | Passed | `test_matrix_resolver_cases[X25]` — calendar fields, review flag, sources pass. |
| X26 | R17 | Passed | `test_matrix_resolver_cases[X26]` — calendar fields, review flag, sources pass. |
| X27 | R17 | Passed | `test_matrix_resolver_cases[X27]` — calendar fields, review flag, sources pass. |
| X28 | R17 | Passed | `test_matrix_resolver_cases[X28]` — calendar fields, review flag, sources pass. |
| X29 | R17 | Passed | `test_matrix_resolver_cases[X29]` — calendar fields, review flag, sources pass. |
| X30 | R17 | Passed | `test_matrix_resolver_cases[X30]` — calendar fields, review flag, sources pass. |
| X31 | R17 | Passed | `test_matrix_resolver_cases[X31]` — calendar fields, review flag, sources pass. |
| X32 | R17 | Passed | `test_matrix_resolver_cases[X32]` — calendar fields, review flag, sources pass. |
| X33 | R17 | Passed | `test_matrix_resolver_cases[X33]` — calendar fields, review flag, sources pass. |
| X34 | R17 | Passed | `test_matrix_resolver_cases[X34]` — calendar fields, review flag, sources pass. |
| X35 | R17 | Passed | `test_matrix_resolver_cases[X35]` — calendar fields, review flag, sources pass. |
| X36 | R17 | Passed | `test_matrix_resolver_cases[X36]` — calendar fields, review flag, sources pass. |
| X37 | R17 | Passed | `test_matrix_resolver_cases[X37]` — calendar fields, review flag, sources pass. |
| X38 | R17 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X39 | R18 | Passed | `test_matrix_resolver_cases[X39]` — calendar fields, review flag, sources pass. |
| X40 | R18 | Passed | `test_matrix_resolver_cases[X40]` — calendar fields, review flag, sources pass. |
| X41 | R18 | Passed | `test_matrix_resolver_cases[X41]` — calendar fields, review flag, sources pass. |
| X42 | R18 | Passed | `test_matrix_resolver_cases[X42]` — calendar fields, review flag, sources pass. |
| X43 | R18 | Passed | `test_matrix_resolver_cases[X43]` — calendar fields, review flag, sources pass. |
| X44 | R18 | Passed | `test_matrix_resolver_cases[X44]` — calendar fields, review flag, sources pass. |
| X45 | R18 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X46 | R02 | Passed | `test_matrix_resolver_cases[X46]` — calendar fields, review flag, sources pass. |
| X47 | R02 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X48 | R03 | Passed | `test_matrix_resolver_cases[X48]` — calendar fields, review flag, sources pass. |
| X49 | R04 | Passed | `test_matrix_resolver_cases[X49]` — calendar fields, review flag, sources pass. |
| X50 | R01 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X51 | R16 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X52 | R16 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X53 | R16 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |
| X54 | R08 | Passed | `test_matrix_resolver_cases[X54]` — calendar fields, review flag, sources pass. |
| X55 | R06 | Passed | `test_matrix_resolver_cases[X55]` — calendar fields, review flag, sources pass. |
| X56 | R07 | Passed | `test_matrix_resolver_cases[X56]` — calendar fields, review flag, sources pass. |
| X57 | R09 | Deferred to LLM-04.3 | Semantic verification hoặc pipeline integration không thuộc resolver. |

## Self-review và handover

- Đã sửa P1: context claim trùng temporal claim có thể phá phân biệt claim;
  `test_context_claim_must_be_distinct_from_temporal_claim` kiểm tra rejection.
- Đã sửa weekday grammar pha ngôn ngữ và context day mâu thuẫn với range;
  các test tương ứng xác nhận unresolved. Các regression tests tương ứng đã pass.
- `evidence_order` là union chính xác, unique của expression/context sources
  theo thứ tự transcript, không phải toàn bộ artifact sources. Resolver kiểm tra
  membership, completeness và uniqueness; không tự xác minh chronology hoặc
  semantic support. LLM-04.3 phải xây dựng thứ tự từ source-validated metadata;
  LLM-04.3/04.4 cần integration tests cho context sources trước, sau và xen kẽ
  expression sources. Không fallback toàn bộ artifact evidence.


## Independent Review Follow-up

| Finding | Status | Bằng chứng / lý do |
| --- | --- | --- |
| P2-01 | Resolved | Ẩn meeting data khỏi dataclass repr; `test_temporal_internal_representations_hide_meeting_data` xác minh repr và resolver behavior. |
| P2-02 | Deferred | Tránh mở rộng phạm vi và tạo regression trước pipeline integration; có thể tách private helpers theo nhóm grammar/calendar khi cần bảo trì thực tế. |
| P3-01 | Resolved | Phân biệt resolver độc lập đã triển khai trên PR với pipeline chưa tích hợp. |
| P3-02 | Resolved | E11 ghi rõ request-model test và phần extraction boundary chưa được kiểm chứng. |
