# Temporal Test Matrix v1

> **Trạng thái:** thiết kế LLM-04.1; resolver tests LLM-04.2 có mapping trong báo cáo implementation.
> **Specification:** [Temporal Resolution v1](temporal-resolution-v1.md).
> **Timezone mặc định trong matrix:** Asia/Ho_Chi_Minh; vẫn ghi rõ ở từng case. Ngày output là civil date, không có time-of-day.

## Cách đọc và coverage hiện có

- Expected fields viết theo dạng **status / ngày hoặc range**. Với unresolved, cả ba date fields phải null. **Parent null** nghĩa không có TemporalResolution object, không phải status unresolved.
- **Review** là TemporalResolution.needs_review: Y = true, N = false, — = không có object. **Reasons** là review_reasons của artifact cha; dấu — nghĩa không thêm reason temporal.
- Coverage: **Covered** chỉ khi test hiện có assertion tương đương; **Partial** khi test chỉ chạm behavior liên quan nhưng chưa chứng minh trường hợp/mức cần thiết; **Missing** khi chưa có assertion tương ứng. Đường dẫn và tên test là repository state tại base commit.
- Các case yêu cầu evidence SUPPORTED/UNSUPPORTED/UNCERTAIN là pipeline fixture/verdict test; không dùng source ID đơn lẻ làm semantic evidence.

## 6.1 Positive Cases

| Test ID | Rule | Category | Raw expression | Anchor date | Timezone | Context/evidence bắt buộc | Expected status / date(s) | Review | Reasons | Expected behavior / notes | Target future level | Existing coverage |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| P01 | R01 | Positive | 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | Một deadline claim SUPPORTED, source segment chứa cùng ngày | exact_date / 2026-12-15 | N | — | Ngày tuyệt đối; anchor không dịch kết quả. | Resolver unit + safeguard | Partial: unit/services/test_temporal_safeguards.py::test_unambiguous_iso_deadline_resolves_deterministically |
| P02 | R02 | Positive | vào 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED deadline; ISO wrapper độc lập | exact_date / 2026-12-15 | N | — | Giữ nguyên raw expression có tiền tố; regression ISO wrapper. | Resolver unit | Missing: chưa có regression assertion cho wrapper. |
| P03 | R03 | Positive | ngày 15 tháng 12 năm 2026 | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED date cùng target | exact_date / 2026-12-15 | N | — | Parser phải xử lý tiếng Việt tự nhiên; raw vẫn nguyên văn. | Resolver unit + safeguard | Partial: unit/services/test_temporal_safeguards.py::test_supported_vietnamese_natural_date_resolves_canonical_candidate dùng candidate ISO, không parse raw natural phrase. |
| P04 | R04 | Positive | December 15, 2026 | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED date cùng target | exact_date / 2026-12-15 | N | — | Không phụ thuộc locale máy chạy. | Resolver unit + safeguard | Partial: unit/services/test_temporal_safeguards.py::test_supported_english_natural_date_resolves_canonical_candidate dùng candidate ISO. |
| P05 | R05 | Positive | thứ Sáu này | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED temporal claim | exact_date / 2026-10-09 | N | — | Ví dụ canonical của Contract v1. | Resolver unit | Missing: unit/services/test_temporal_safeguards.py::test_non_iso_or_invalid_deadline_stays_unresolved chỉ xác nhận weekday chưa hỗ trợ bị unresolved. |
| P06 | R06 | Positive | tuần này | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED temporal claim | date_range / 2026-10-05..2026-10-11 | Y | date_range_needs_confirmation | Inclusive ISO week chứa anchor. | Resolver unit + safeguard | Missing: fixture kiểm tra output range, nhưng processor hiện không resolve current week hoặc gắn reason. |
| P07 | R07 | Positive | tuần sau | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED temporal claim | date_range / 2026-10-12..2026-10-18 | Y | date_range_needs_confirmation | Không ép thành ngày Monday 2026-10-12. | Resolver unit + safeguard | Missing: existing test asserts unresolved, chưa kiểm tra policy range. |
| P08 | R08 | Positive | cuối tháng | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED deadline/event | date_range / 2026-10-27..2026-10-31 | Y | date_range_needs_confirmation | Năm ngày cuối tháng theo policy đã duyệt. | Resolver unit + safeguard | Missing: chưa có calendar resolver assertion. |
| P09 | R08 | Positive | cuối tháng sau | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED deadline/event | date_range / 2026-11-26..2026-11-30 | Y | date_range_needs_confirmation | Tính tháng kế tiếp bằng calendar, không fixed 30/31. | Resolver unit | Missing: chưa có assertion cho end-of-next-month. |
| P10 | R09 | Positive | ngày 12 | 2026-10-05 | Asia/Ho_Chi_Minh | Một verified context cùng task nói hạn ở tháng 12 năm 2026; context/source IDs trace được | exact_date / 2026-12-12 | N | — | Chỉ context duy nhất, verified mới bổ sung tháng/năm; không lấy từ anchor. | Resolver unit + safeguard | Missing: existing uncertain test không cung cấp verified context để hoàn tất ngày. |

## 6.2 Boundary Cases

| Test ID | Rule | Category | Raw expression | Anchor date | Timezone | Context/evidence bắt buộc | Expected status / date(s) | Review | Reasons | Expected behavior / notes | Target future level | Existing coverage |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B01 | R05 | Boundary | thứ Sáu này | 2026-10-09 | Asia/Ho_Chi_Minh | SUPPORTED | exact_date / 2026-10-09 | N | — | Anchor đã là Friday nên trả cùng ngày. | Resolver unit | Missing: chưa có anchor-on-weekday resolver test. |
| B02 | R05 | Boundary | thứ Sáu này | 2026-01-31 | Asia/Ho_Chi_Minh | SUPPORTED | exact_date / 2026-02-06 | N | — | Rollover sang tháng kế tiếp; anchor là Saturday. | Resolver unit | Missing: chưa có weekday rollover test. |
| B03 | R05 | Boundary | thứ Sáu này | 2026-12-31 | Asia/Ho_Chi_Minh | SUPPORTED | exact_date / 2027-01-01 | N | — | Rollover sang năm kế tiếp. | Resolver unit | Missing: chưa có weekday year rollover test. |
| B04 | R06 | Boundary | tuần này | 2026-01-01 | Asia/Ho_Chi_Minh | SUPPORTED | date_range / 2025-12-29..2026-01-04 | Y | date_range_needs_confirmation | ISO week 2026-W01 bắt đầu ở năm trước. | Resolver unit | Missing: chưa có ISO-week year-boundary test. |
| B05 | R07 | Boundary | tuần sau | 2026-12-30 | Asia/Ho_Chi_Minh | SUPPORTED | date_range / 2027-01-04..2027-01-10 | Y | date_range_needs_confirmation | Next ISO week đi qua năm mới. | Resolver unit + safeguard | Missing: chưa có next-week calendar test. |
| B06 | R08 | Boundary | cuối tháng | 2024-02-20 | Asia/Ho_Chi_Minh | SUPPORTED | date_range / 2024-02-25..2024-02-29 | Y | date_range_needs_confirmation | February của năm nhuận có 29 ngày. | Resolver unit | Missing: test leap day của contract không kiểm tra calendar range. |
| B07 | R08 | Boundary | cuối tháng | 2025-02-20 | Asia/Ho_Chi_Minh | SUPPORTED | date_range / 2025-02-24..2025-02-28 | Y | date_range_needs_confirmation | February không nhuận có 28 ngày. | Resolver unit | Missing: chưa có month-end calendar assertion. |
| B08 | R01/R10 | Boundary | 2024-02-29 | 2024-02-01 | Asia/Ho_Chi_Minh | SUPPORTED source có cùng ISO date | exact_date / 2024-02-29 | N | — | Leap-day ISO hợp lệ. | Resolver unit + contract | Partial: contract/test_temporal_models.py::test_leap_day_is_a_valid_calendar_date và safeguard leap-day test validate, nhưng không phải relative resolution. |
| B09 | R08 | Boundary | cuối tháng sau | 2026-12-20 | Asia/Ho_Chi_Minh | SUPPORTED | date_range / 2027-01-27..2027-01-31 | Y | date_range_needs_confirmation | December-to-January rollover; tháng sau là January 2027. | Resolver unit | Missing: chưa có end-next-month year rollover assertion. |
| B10 | R10 | Boundary | 2026-02-29 | 2026-02-01 | Asia/Ho_Chi_Minh | Candidate temporal claim SUPPORTED nhưng date không tồn tại | unresolved / all date fields null | Y | temporal_unresolved | Không tự sửa sang 28/02 hoặc 01/03. | Resolver unit + safeguard | Partial: unit/services/test_temporal_safeguards.py::test_non_iso_or_invalid_deadline_stays_unresolved dùng 2026-02-31; chưa có invalid leap-day case. |

## 6.3 Negative and Ambiguous Cases

| Test ID | Rule | Category | Raw expression | Anchor date | Timezone | Context/evidence bắt buộc | Expected status / date(s) | Review | Reasons | Expected behavior / notes | Target future level | Existing coverage |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| N01 | R10 | Negative | 30/02/2026 | 2026-10-05 | Asia/Ho_Chi_Minh | Candidate giữ nguyên, source không có ngày hợp lệ tương ứng | unresolved / all date fields null | Y | temporal_unresolved | Không tự sửa invalid calendar date. | Resolver unit + safeguard | Partial: unit/services/test_temporal_safeguards.py::test_non_iso_or_invalid_deadline_stays_unresolved kiểm tra invalid ISO 2026-02-31, không phải slash date. |
| N02 | R09 | Ambiguous | ngày 12 | 2026-10-05 | Asia/Ho_Chi_Minh | Không có verified month/year context | unresolved / all date fields null | Y | temporal_unresolved | Không lấy ngày/tháng/năm từ anchor. | Resolver unit + safeguard | Partial: test_uncertain_noncanonical_deadline_remains_reviewable có raw “15 tháng 12”, nhưng không assert “ngày 12” hoặc context policy. |
| N03 | R09 | Ambiguous | 15 tháng 12 | 2026-10-05 | Asia/Ho_Chi_Minh | Không có verified year context | unresolved / all date fields null | Y | temporal_unresolved | Không suy ra năm 2026 từ anchor. | Resolver unit + safeguard | Partial: unit test cùng expression chỉ qua đường UNCERTAIN; không kiểm tra thiếu năm khi SUPPORTED. |
| N04 | R11 | Ambiguous | thứ Sáu hoặc thứ Hai | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED statement có hai lựa chọn | unresolved / all date fields null | Y | temporal_unresolved | Không chọn một weekday, không biến hai ngày thành range. | Resolver unit + safeguard | Missing: chưa có multiple-alternative date test. |
| N05 | R11 | Ambiguous | cuối tuần | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED phrase nhưng chưa có approved weekend policy | unresolved / all date fields null | Y | temporal_unresolved | Không tự định nghĩa Saturday/Sunday hay một ngày cuối tuần. | Resolver unit | Missing: chưa có weekend policy test. |
| N06 | R11/R14 | Ambiguous | hạn 2026-12-15; hạn 2026-12-20 | 2026-10-05 | Asia/Ho_Chi_Minh | Hai deadline cùng target, không có correction được xác nhận | unresolved / all date fields null | Y | temporal_unresolved, conflicting_statements, claim_uncertain | Verdict UNCERTAIN conflicting_deadlines; không chọn ngày cuối chỉ theo vị trí. | Safeguard + extraction integration | Partial: correction tests có ngày cũ/mới nhưng không có conflict chưa được giải quyết. |
| N07 | R13 | Negative | không cần trước 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | Verifier UNSUPPORTED deadline candidate; evidence xác nhận câu phủ định | Parent null after candidate removal | — | evidence_unverified | Ngày bị phủ định không trở thành due date; không resolve substring. | Safeguard + extraction integration | Missing: chưa có negated-deadline assertion. |
| N08 | R12 | Ambiguous | nếu dữ liệu về trước 2026-12-15 thì gửi bản nháp | 2026-10-05 | Asia/Ho_Chi_Minh | Commitment/temporal claim UNCERTAIN; date chỉ là condition | unresolved / all date fields null | Y | temporal_unresolved, claim_uncertain | Không biến condition thành confirmed deadline/task. | Safeguard + extraction integration | Partial: integration/unit tests cover UNCERTAIN dates, nhưng chưa cover conditional date semantics. |
| N09 | R12 | Negative | sau khi có dữ liệu | 2026-10-05 | Asia/Ho_Chi_Minh | Dependency trigger; không có ngày lịch | For due-date input: unresolved / all date fields null; for Follow-up trigger: parent temporal resolution null | Y for due-date input; — for trigger-only | temporal_unresolved only for due-date input | Trigger được giữ làm Follow-up text, không tính date. | Resolver unit + LLM-05 integration | Missing: chưa có dependency-only resolver/pipeline test. |
| N10 | R11/R13 | Ambiguous | 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | Cited valid segment nói về deadline task khác; verifier UNSUPPORTED current claim | Parent null after candidate removal | — | evidence_unverified | Parseable date và valid source ID không chứng minh semantic support. | Safeguard + extraction integration | Covered for unrelated cited text: unit/services/test_temporal_safeguards.py::test_unsupported_deadline_in_unrelated_cited_text_is_cleared; multiple-date disambiguation itself remains missing. |
| N11 | R15 | Negative | null / no temporal expression | 2026-10-05 | Asia/Ho_Chi_Minh | Không có temporal claim | Parent null; no TemporalResolution | — | — | Không tạo unresolved object và không thêm temporal_unresolved. | Safeguard + contract | Covered: unit/services/test_temporal_safeguards.py::test_missing_deadline_has_all_temporal_fields_null. |

## 6.4 Evidence and Integration Cases

| Test ID | Rule | Category | Raw expression | Anchor date | Timezone | Context/evidence bắt buộc | Expected status / date(s) | Review | Reasons | Expected behavior / notes | Target future level | Existing coverage |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| E01 | R01 | Evidence | 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED verdict cho claim raw deadline; source text entail đúng task/date | exact_date / 2026-12-15 | N | — | Source IDs temporal là IDs từ claim đã verify, không thay bằng artifact sources. | Temporal safeguard + extraction integration | Covered: integration/test_temporal_acceptance_044.py::test_matrix_safeguard_and_contract[P01] xác nhận ISO exact date; integration/test_temporal_runtime_b4.py::test_case_008_http_temporal_regression[supported] xác nhận resolution chỉ giữ dedicated SEG-0002/SEG-0003 trong khi artifact có SEG-0001..SEG-0004; unit/services/test_source_validation_v2.py::test_v2_claim_specific_sources_and_context_content xác nhận claim-specific sources. |
| E02 | R13 | Evidence | 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | UNSUPPORTED verdict | Parent null after raw due removal | — | evidence_unverified | Không resolve exact date; task độc lập vẫn có thể còn lại. | Temporal safeguard + extraction integration | Covered: unit/services/test_unsupported_deadline_does_not_remove_independently_supported_task; integration test_obsolete_deadline_verdict_clears_candidate_without_replacing_it. |
| E03 | R12/R13 | Evidence | 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | UNCERTAIN verdict dù expression là ISO canonical | unresolved / all date fields null | Y | temporal_unresolved, claim_uncertain | Không để ISO parseability nâng UNCERTAIN lên SUPPORTED. | Temporal safeguard + extraction integration | Partial: unit/services/test_temporal_safeguards.py::test_uncertain_proposed_deadline_change_stays_unresolved asserts canonical candidate remains unresolved; integration uncertainty coverage exists for noncanonical phrase. |
| E04 | R15 | Evidence | null | 2026-10-05 | Asia/Ho_Chi_Minh | Không có deadline claim | Parent null; no TemporalResolution | — | — | Không giả định deadline từ task hoặc meeting date. | Temporal safeguard | Covered: unit/services/test_temporal_safeguards.py::test_missing_deadline_has_all_temporal_fields_null. |
| E05 | R16 | Integration | 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | source_segment_ids chứa ID không có trong request/revision | No published resolution; fail closed with UNVERIFIED_EVIDENCE | — | Structured error; no success artifact | Resolver không tự xác thực hoặc tạo source ID. | Source validation + extraction integration | Covered: integration/test_verified_extraction_service.py::test_unknown_source_id_returns_unverified_evidence_error. |
| E06 | R07/R16 | Integration | tuần sau | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED range; owner chưa xác nhận | date_range / 2026-10-12..2026-10-18 | Y | owner_unconfirmed, date_range_needs_confirmation | Artifact needs_review true; giữ thứ tự runtime đã đồng bộ trong contract. | Temporal safeguard + response contract | Partial: contract fixture/model test validates date_range state, nhưng processor chưa tạo range hoặc assert combined reason order. |
| E07 | R05/R16 | Boundary | thứ Sáu này | 2026-10-05 and 2026-10-10 | Asia/Ho_Chi_Minh | Same SUPPORTED expression on separate requests | exact_date / 2026-10-09 and 2026-10-16 | N | — | Output phụ thuộc anchor, không cache theo raw phrase hoặc ngày hệ thống. | Resolver unit + safeguard | Missing: chưa có paired-anchor test. |
| E08 | R14 | Integration | 2026-12-20 | 2026-10-05 | Asia/Ho_Chi_Minh | Earlier date 2026-12-15 is explicitly superseded; final date claim SUPPORTED for same target | exact_date / 2026-12-20 | N | — | Giữ final raw phrase/correction và source IDs cần thiết; không resolve date cũ. | Safeguard + extraction integration | Partial: unit/services/test_supported_final_natural_language_correction_is_not_auto_rewritten resolves canonical candidate; no exact raw natural parsing. |
| E09 | R13/R16 | Evidence | 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | Source ID tồn tại nhưng text không hỗ trợ claim; verifier UNSUPPORTED | Parent null after candidate removal | — | evidence_unverified | ID membership không được coi là semantic entailment. | Evidence verification + extraction integration | Covered: integration/test_verified_extraction_service.py::test_valid_source_id_with_unrelated_text_does_not_pass_semantic_gate. |
| E10 | Contract | Contract | ISO date / tuần sau / expression ambiguous | 2026-10-05 | Asia/Ho_Chi_Minh | Source IDs non-empty, unique, thuộc request | Exact / range / unresolved invariants tương ứng; range 2026-10-12..2026-10-18 | Exact N; range/unresolved Y | date_range_needs_confirmation for range; temporal_unresolved for unresolved | Validate null/date field combinations, inclusive ordered endpoints, and source ID constraints. | Contract tests | Covered: contract/test_temporal_models.py::test_temporal_state_fixtures_validate; test_date_range_rejects_inconsistent_dates_or_review_state; test_exact_date_rejects_range_fields_or_review_state; test_unresolved_rejects_any_resolved_date; test_temporal_source_ids_must_be_nonempty_and_unique[empty/duplicate]; unit/services/test_source_validation_v2.py::test_mutated_temporal_sources_fail_closed[temporal_source_segment_ids-value2] và test_mutated_context_sources_outside_artifact_fail_closed xác nhận source membership. |
| E11 | R16 | Contract | thứ Sáu này | 2026-10-05 | Invalid/Timezone | Request uses an invalid IANA timezone key | No resolver output; request validation error | — | Request error, not temporal review reason | Resolver requires validated MeetingContext. | Request contract + extraction boundary | Partial: tests/contract/test_request_models.py::test_invalid_iana_timezone_is_rejected kiểm tra request model từ chối UTC+7; extraction-boundary integration và assertion resolver không được gọi chưa được kiểm chứng. |
| E12 | R02 | Integration | vào 2026-12-15 | 2026-11-23 | Asia/Ho_Chi_Minh | Exact case-008 request/transcript/gold; SUPPORTED deadline evidence SEG-0002/SEG-0003 | exact_date / 2026-12-15 | N | — | Preserve raw string with “vào”; do not change evaluation input/gold/report. | Extraction integration + offline evaluation | Passed fake-provider HTTP regression: tests/integration/test_temporal_runtime_b4.py::test_case_008_http_temporal_regression; live evaluation deferred LLM-04.5. |

## 6.5 Cases bổ sung sau review

Mỗi case giữ raw expression nguyên vẹn. Ngày và range dùng civil date, endpoints inclusive. Trừ khi ghi khác, evidence có source IDs thuộc revision và claim đúng target. Temporal review và reasons của artifact có thể khác nhau. Coverage ở đây là assertion policy mới tại base hiện hành.

| Test ID | Rule | Category | Raw expression | Anchor date | Timezone | Context/evidence bắt buộc | Expected status / date(s) | Review | Reasons | Expected behavior / notes | Target future level | Existing coverage |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| X01 | R05 | Review | thứ Sáu tới | 2026-10-09 | Asia/Ho_Chi_Minh | SUPPORTED, cùng task | exact_date / 2026-10-16 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X02 | R05 | Review | thứ Sáu | 2026-10-09 | Asia/Ho_Chi_Minh | SUPPORTED, cùng task | exact_date / 2026-10-16 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X03 | R05 | Review | thứ Sáu tuần sau | 2026-10-09 | Asia/Ho_Chi_Minh | SUPPORTED, cùng task | exact_date / 2026-10-16 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X04 | R05 | Review | upcoming Friday | 2026-10-10 | Asia/Ho_Chi_Minh | SUPPORTED, claim tương lai | exact_date / 2026-10-16 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X05 | R05 | Review | Friday | 2026-12-31 | Asia/Ho_Chi_Minh | SUPPORTED, claim tương lai | exact_date / 2027-01-01 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X06 | R05 | Review | Friday | 2026-10-10 | Asia/Ho_Chi_Minh | SUPPORTED, sự kiện quá khứ | unresolved / null | Y | temporal_unresolved | Áp dụng gate và preserve evidence theo tình huống. | Safeguard unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X07 | R09 | Review | ngày 15 | 2026-10-05 | Asia/Ho_Chi_Minh | Context tháng 12 năm 2026 cùng target SUPPORTED SEG-001 và expression SEG-002 | exact_date / 2026-12-15 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Integration | Missing: chưa có assertion đầy đủ cho policy này. |
| X08 | R09 | Review | ngày 15 | 2026-10-05 | Asia/Ho_Chi_Minh | Không có context | unresolved / null | Y | temporal_unresolved | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X09 | R09 | Review | ngày 15 | 2026-10-05 | Asia/Ho_Chi_Minh | Context sai target | unresolved / null | Y | temporal_unresolved | Áp dụng gate và preserve evidence theo tình huống. | Verification | Missing: chưa có assertion đầy đủ cho policy này. |
| X10 | R09 | Review | ngày 15 | 2026-10-05 | Asia/Ho_Chi_Minh | Hai context mâu thuẫn cùng target | unresolved / null | Y | temporal_unresolved, conflicting_statements | Áp dụng gate và preserve evidence theo tình huống. | Verification | Missing: chưa có assertion đầy đủ cho policy này. |
| X11 | R09 | Review | ngày 15 | 2026-10-05 | Asia/Ho_Chi_Minh | Context UNSUPPORTED, expression SUPPORTED | unresolved / null | Y | temporal_unresolved | Áp dụng gate và preserve evidence theo tình huống. | Verification | Missing: chưa có assertion đầy đủ cho policy này. |
| X12 | R12 | Review | nếu dữ liệu về trước 2026-12-15 thì gửi | 2026-10-05 | Asia/Ho_Chi_Minh | temporal UNSUPPORTED conditional_only, task verified độc lập | parent null | — | evidence_unverified | Áp dụng gate và preserve evidence theo tình huống. | Verification | Missing: chưa có assertion đầy đủ cho policy này. |
| X13 | R12 | Review | sau khi có dữ liệu | 2026-10-05 | Asia/Ho_Chi_Minh | Follow-up trigger dependency_only, không có ngày | parent null | — | — | Áp dụng gate và preserve evidence theo tình huống. | Integration | Missing: chưa có assertion đầy đủ cho policy này. |
| X14 | R13 | Review | không cần trước 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | UNSUPPORTED negated | parent null | — | evidence_unverified | Áp dụng gate và preserve evidence theo tình huống. | Verification | Missing: chưa có assertion đầy đủ cho policy này. |
| X15 | R13 | Review | không muộn hơn 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | Giữ nguyên raw upper-bound expression, claim SUPPORTED | exact_date / 2026-12-15 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Verification | Missing: chưa có assertion đầy đủ cho policy này. |
| X16 | R14 | Review | 2026-12-20 | 2026-10-05 | Asia/Ho_Chi_Minh | Correction cùng target, chốt SUPPORTED | exact_date / 2026-12-20 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Integration | Missing: chưa có assertion đầy đủ cho policy này. |
| X17 | R14 | Review | 2026-12-20 | 2026-10-05 | Asia/Ho_Chi_Minh | Đề xuất chưa chốt UNCERTAIN, deadline cũ vẫn SUPPORTED | deadline cũ exact_date / 2026-12-15; đề xuất chưa chốt unresolved / null | Y | temporal_unresolved, claim_uncertain | Áp dụng gate và preserve evidence theo tình huống. | Verification | Missing: chưa có assertion đầy đủ cho policy này. |
| X18 | R14 | Review | 2026-12-15 và 2026-12-20 | 2026-10-05 | Asia/Ho_Chi_Minh | Hai task khác nhau, claims tách target | hai exact_date riêng | N | — | Áp dụng gate và preserve evidence theo tình huống. | Integration | Missing: chưa có assertion đầy đủ cho policy này. |
| X19 | R14 | Review | 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | UNSUPPORTED superseded, không tìm ngày thay thế | parent null | — | evidence_unverified | Áp dụng gate và preserve evidence theo tình huống. | Safeguard unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X20 | R11 | Review | 2026-12-15 hoặc 2026-12-20 | 2026-10-05 | Asia/Ho_Chi_Minh | UNCERTAIN conflicting_deadlines | unresolved / null | Y | temporal_unresolved, conflicting_statements, claim_uncertain | Áp dụng gate và preserve evidence theo tình huống. | Verification | Missing: chưa có assertion đầy đủ cho policy này. |
| X21 | R09 | Review | ngày 15 | 2026-10-05 | Asia/Ho_Chi_Minh | UNCERTAIN insufficient_context | unresolved / null | Y | temporal_unresolved, claim_uncertain | Áp dụng gate và preserve evidence theo tình huống. | Verification | Missing: chưa có assertion đầy đủ cho policy này. |
| X22 | R13 | Review | 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED kèm reason negated, tổ hợp sai | lỗi structured output | — | lỗi response | Áp dụng gate và preserve evidence theo tình huống. | Verification | Missing: chưa có assertion đầy đủ cho policy này. |
| X23 | R14 | Review | 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | Reason không thuộc enum | lỗi structured output | — | lỗi response | Áp dụng gate và preserve evidence theo tình huống. | Verification | Missing: chưa có assertion đầy đủ cho policy này. |
| X24 | R12 | Review | 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | Thiếu verdict hoặc claim identity | lỗi structured output | — | lỗi response | Áp dụng gate và preserve evidence theo tình huống. | Verification | Missing: chưa có assertion đầy đủ cho policy này. |
| X25 | R17 | Review | hôm nay | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED, mốc ngày họp | exact_date / 2026-10-05 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X26 | R17 | Review | tomorrow | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED, mốc ngày họp | exact_date / 2026-10-06 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X27 | R17 | Review | ngày kia | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED, mốc ngày họp | exact_date / 2026-10-07 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X28 | R17 | Review | yesterday | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED, mốc ngày họp | exact_date / 2026-10-04 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X29 | R17 | Review | hôm kia | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED, mốc ngày họp | exact_date / 2026-10-03 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X30 | R17 | Review | sau 3 ngày | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED, mốc ngày họp | exact_date / 2026-10-08 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X31 | R17 | Review | 3 days ago | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED, mốc ngày họp | exact_date / 2026-10-02 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X32 | R17 | Review | trong vòng 3 ngày | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED, mốc ngày họp | date_range / 2026-10-05..2026-10-08 | Y | date_range_needs_confirmation | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X33 | R17 | Review | in 0 days | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED, mốc ngày họp | exact_date / 2026-10-05 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X34 | R17 | Review | within 0 days | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED, mốc ngày họp | date_range / 2026-10-05..2026-10-05 | Y | date_range_needs_confirmation | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X35 | R17 | Review | in -3 days | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED, số âm sai grammar | unresolved / null | Y | temporal_unresolved | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X36 | R17 | Review | in 365001 days | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED, vượt giới hạn | unresolved / null | Y | temporal_unresolved | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X37 | R17 | Review | tomorrow | 9999-12-31 | Asia/Ho_Chi_Minh | SUPPORTED, calendar overflow | unresolved / null | Y | temporal_unresolved | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X38 | R17 | Review | sau 3 ngày | 2026-10-05 | Asia/Ho_Chi_Minh | Mốc là dependency chưa xảy ra | unresolved / null | Y | temporal_unresolved | Áp dụng gate và preserve evidence theo tình huống. | Safeguard unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X39 | R18 | Review | từ ngày 10 đến ngày 15 tháng 12 năm 2026 | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED cùng target | date_range / 2026-12-10..2026-12-15 | Y | date_range_needs_confirmation | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X40 | R18 | Review | từ 2026-12-10 đến 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED cùng target | date_range / 2026-12-10..2026-12-15 | Y | date_range_needs_confirmation | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X41 | R18 | Review | from December 10 to December 15, 2026 | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED cùng target | date_range / 2026-12-10..2026-12-15 | Y | date_range_needs_confirmation | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X42 | R18 | Review | từ 2026-12-15 đến 2026-12-10 | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED, start > end | unresolved / null | Y | temporal_unresolved | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X43 | R18 | Review | từ 2026-02-30 đến 2026-03-05 | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED, endpoint invalid | unresolved / null | Y | temporal_unresolved | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X44 | R18 | Review | 2026-12-10 hoặc 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | Hai lựa chọn, không phải range | unresolved / null | Y | temporal_unresolved | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X45 | R18 | Review | từ ngày 10 đến ngày 15 | 2026-10-05 | Asia/Ho_Chi_Minh | Verified context tháng 12 năm 2026 cùng target | date_range / 2026-12-10..2026-12-15 | Y | date_range_needs_confirmation | Áp dụng gate và preserve evidence theo tình huống. | Integration | Missing: chưa có assertion đầy đủ cho policy này. |
| X46 | R02 | Review | deadline 2026-12-15 extra | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED nhưng wrapper ngoài whitelist | unresolved / null | Y | temporal_unresolved | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X47 | R02 | Review |   VÀO 2026-12-15   | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED, NFC/casefold bản sao, giữ raw | exact_date / 2026-12-15 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Integration | Missing: chưa có assertion đầy đủ cho policy này. |
| X48 | R03 | Review | 15 tháng 12 năm 2026 | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED | exact_date / 2026-12-15 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X49 | R04 | Review | 15 December 2026 | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED, locale độc lập | exact_date / 2026-12-15 | N | — | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X50 | R01 | Review | 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED deadline, owner UNCERTAIN | exact_date / 2026-12-15 | N | owner_unconfirmed, claim_uncertain | Áp dụng gate và preserve evidence theo tình huống. | Safeguard unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X51 | R16 | Review | 2026-12-15 | 2026-10-05 | Asia/Ho_Chi_Minh | Thiếu temporal claim metadata, không fallback artifact IDs | lỗi structured output | — | lỗi response | Áp dụng gate và preserve evidence theo tình huống. | Integration | Missing: chưa có assertion đầy đủ cho policy này. |
| X52 | R16 | Review | tuần sau | 2026-10-05 | Asia/Ho_Chi_Minh | Cùng immutable resolver policy tại pipeline và ResponseBuilder | date_range / 2026-10-12..2026-10-18 | Y | date_range_needs_confirmation | Áp dụng gate và preserve evidence theo tình huống. | Integration | Missing: chưa có assertion đầy đủ cho policy này. |
| X53 | R16 | Review | tuần sau | 2026-10-05 | Asia/Ho_Chi_Minh | Inject policy khác khi recompute | lỗi structured output | — | lỗi response | Áp dụng gate và preserve evidence theo tình huống. | Integration | Missing: chưa có assertion đầy đủ cho policy này. |
| X54 | R08 | Review | khoảng cuối tháng | 2026-10-05 | Asia/Ho_Chi_Minh | SUPPORTED nhưng ngoài grammar | unresolved / null | Y | temporal_unresolved | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X55 | R06 | Review | tuần này | 2026-10-07 | Asia/Ho_Chi_Minh | SUPPORTED | date_range / 2026-10-05..2026-10-11 | Y | date_range_needs_confirmation | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X56 | R07 | Review | tuần sau | 2026-10-07 | Asia/Ho_Chi_Minh | SUPPORTED | date_range / 2026-10-12..2026-10-18 | Y | date_range_needs_confirmation | Áp dụng gate và preserve evidence theo tình huống. | Resolver unit | Missing: chưa có assertion đầy đủ cho policy này. |
| X57 | R09 | Review | tháng 12 năm 2026 | 2026-10-05 | Asia/Ho_Chi_Minh | Context day 15 cùng target, source và evidence SUPPORTED | exact_date / 2026-12-15 | N | — | Bổ sung ngày thiếu từ context đã xác minh. | Integration | Missing: chưa có assertion đầy đủ cho policy này. |

## 6.6 Existing Test Coverage Mapping

Các đường dẫn dưới đây là test thật đã đọc; coverage trên chỉ được đánh dấu covered khi assertions hiện tại chứng minh cùng policy:

| Existing test area | Behavior already asserted | Proposed cases not proven by those assertions |
|---|---|---|
| Contract model: apps/llm-service/tests/contract/test_temporal_models.py | Fixture states exact/range/unresolved; invalid state combinations; leap date acceptance; ISO date validation; source IDs non-empty/unique. | Calendar calculation, anchor semantics, contextual ISO, natural-language parsing, reason composition, evidence gate. |
| Safeguards: apps/llm-service/tests/unit/services/test_temporal_safeguards.py | Canonical ISO exact; supported/unsupported/uncertain deadline behavior; natural-language source with canonical candidate; correction cases; invalid/noncanonical unresolved; missing deadline null; source IDs preserved. | New resolver parses raw expressions; weekday/week/month rules; range creation; conditional/negated parsing; context completion and case-008 prefix. |
| Extraction integration: apps/llm-service/tests/integration/test_verified_extraction_service.py | Supported natural-language transcript with canonical candidate; uncertain/unsupported deadline contract output; obsolete deadline clear; unknown ID and valid-but-unrelated source fail closed. | Resolver output for raw natural expressions/ranges; case-008 success; invalid timezone direct test; semantic correction/reason combinations. |
| Temporal fixtures: apps/llm-service/tests/fixtures/temporal/ | Exact, inclusive range and unresolved model payload examples. | No input-expression-to-output calculation or evidence verdict semantics. |
| Offline evaluation: apps/llm-service/evaluation/ | Gold validation and separate raw-expression/date/status deadline metrics; case-008 gold expects exact ISO date, report records prediction unresolved. | The benchmark is not a resolver unit test and current result is a known failure; no dataset/gold changes are proposed here. |

### Future test placement

- **Resolver unit:** P01–P10, B01–B10, N01–N05, N09, E07; deterministic date arithmetic without provider.
- **Temporal safeguard unit:** N06–N11, E01–E04, E06, E08–E09; verdict gating, parent resolution nullability, reasons and correction behavior.
- **Contract tests:** E05/E10/E11; model invariants, request timezone/anchor boundary and source IDs.
- **Extraction integration:** P02, E02/E03/E05/E08/E09/E12; run fake provider/verifier only, assert Contract v1 response and fail-closed behavior.
- **Offline evaluation:** E12 and relevant date/range gold cases after LLM-04.4. Keep existing evaluation input and gold immutable in LLM-04.1; do not call a live provider.

## Kết quả thiết kế

Matrix có **100 test cases** gồm 43 case ban đầu và 57 case bổ sung. R01–R18 đều có case. E12 là regression case-008. P02 kiểm tra wrapper ISO độc lập. Coverage theo từng assertion được ghi trong cột cuối, không tính Partial hoặc Missing thành Covered.

Coverage theo assertion trong 100 rows gồm **6 Covered, 16 Partial và 78 Missing**. Các nhóm X01–X57 chỉ định 31 resolver unit, 12 verification, 10 integration và 4 safeguard unit theo cột level. Các mức có thể phối hợp trong 43 case ban đầu.

## Checkpoint resolver LLM-04.2

`apps/llm-service/tests/unit/services/test_temporal_resolver.py` kiểm tra
absolute dates, bảy weekdays hai ngôn ngữ, week/month rollover, relative
offset, range, context identity và evidence ordering. `test_case_008_resolver_regression`
kiểm tra Case-008 ở mức resolver, không phải extraction integration. Mapping từng Test ID và trạng thái hiện tại nằm trong [báo cáo LLM-04.2](../report/llm-04/llm-04.2-temporal-resolver-report.md); các cases semantic, integration và evaluation vẫn thuộc các milestone sau.

## Coverage foundation LLM-04.3A

Các cột coverage lịch sử trong bảng ở trên mô tả baseline LLM-04.1. Mapping
resolver theo Test ID ở [báo cáo LLM-04.2](../report/llm-04/llm-04.2-temporal-resolver-report.md).
Các tests dưới đây chứng minh **component behavior**, không chứng minh model thật
hiểu đúng ngữ nghĩa hay xác nhận pipeline đã tích hợp resolver.

| Phạm vi | Bằng chứng actual | Trạng thái / giới hạn |
|---|---|---|
| Resolver calendar R01–R11, R16–R18 | `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases` và các tests context/range | Resolver unit; không kiểm tra semantic gate. |
| Candidate v2 temporal sources | `tests/unit/schemas/test_candidates_v2.py` | Schema validation; không chứng minh nguồn hỗ trợ claim. |
| Expression/context claims và source ordering | `tests/unit/services/test_source_validation_v2.py` | Source validation component; không chứng minh semantic entailment. |
| Verification v1.4 và claim metadata | `tests/unit/services/test_evidence_v14.py`, `tests/unit/schemas/test_verification_v14.py` | Fake-provider component; verdict là dữ liệu test, không phải model-quality evaluation. |
| Verified context và evidence union | `tests/unit/services/test_temporal_context.py` | Component + resolver compatibility; đã có fake-provider HTTP integration trên feature branch. |
| LLM-03 pipeline / guard v2 | `tests/integration/test_verified_extraction_service.py` | Legacy profile được kiểm thử riêng; default profile v2 được kiểm thử qua HTTP. |
| Case-008 | `tests/unit/services/test_temporal_resolver.py::test_case_008_resolver_regression` | Resolver và fake-provider HTTP regression đã pass; live date đúng nhưng temporal evidence không khớp frozen expectation, xem báo cáo LLM-04.5. |
| Live model quality | [Báo cáo LLM-04.5](../report/llm-04/llm-04.5-temporal-evaluation-report.md) | 16 cases đã chạy và review; strict D19 chưa đạt. |
| Follow-up / Timeline | Chưa tích hợp | Deferred LLM-05. |


## Integration regression LLM-04.3B trên feature branch

`tests/integration/test_temporal_runtime_b4.py` kiểm thử E12 (supported,
uncertain, unsupported), source/verdict failures, temporal ranges, context,
review reasons, authentication và request isolation qua default profile.
`tests/integration/test_verified_extraction_service.py` kiểm thử module
semantics, shared resolver và hai provider generations với fake provider.
Các test này không chứng minh semantic quality của model. Full matrix
acceptance và orientation boundary cases tiếp tục thuộc LLM-04.4; offline
evaluation infrastructure thuộc LLM-04.5A và live evaluation thuộc
LLM-04.5B/C.


## LLM-04.4 acceptance merged qua PR #41

Mapping của từng 100 canonical Test IDs, actual pytest function/parameter và
kết quả nằm trong [báo cáo LLM-04.4](../report/llm-04/llm-04.4-temporal-acceptance-report.md).
Các cột Existing coverage ở bảng gốc là audit lịch sử LLM-04.1; không dùng
làm trạng thái hiện tại. Mapping mới ghi 98 Passed và 2 Deferred: N09
(due-date pass, Follow-up trigger deferred) và X13 (Follow-up LLM-05).
E12 fake-provider HTTP pass; PR #41 đã merge vào develop tại `68c6b25`.
LLM-04.5A infrastructure, 04.5B live evaluation/review và 04.5C report đã
thực hiện; strict D19 chưa đạt. Scripted semantic verdicts không chứng minh
model thật hiểu evidence.
