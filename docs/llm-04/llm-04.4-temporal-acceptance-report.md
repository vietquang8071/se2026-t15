# Báo cáo LLM-04.4 — Temporal Acceptance

LLM-04.4 được triển khai trên feature branch; PR chưa merge vào `develop`. LLM-04.3 đã merge qua PR #40. LLM-04.5 và toàn bộ LLM-04 chưa hoàn thành.

## Scope và chính sách

Baseline `621e6bc`: full suite 1.167 passed. D12–D15: zero offset và within-N cần present/future; current week/month-end cần present/future, next week/month-end cần future; context-dependent expressions chấp nhận orientation hợp lệ khi context verified. Relative expressions vẫn cần meeting_anchor. Absolute không cần meeting reference. Không thay calendar arithmetic hay public Contract v1.

Trước thay đổi: zero/within-N cho phép past; week/month ranges không kiểm tra orientation. Sau thay đổi: các tổ hợp ngoài policy unresolved, giữ raw/claim sources và không gọi resolver.

## Validation thực tế

| Lệnh | Kết quả |
|---|---|
| `pytest tests/unit/services/test_temporal_resolver.py -q` | 160 passed |
| `pytest tests/unit -q` | 825 passed |
| `pytest tests/contract -q` | 111 passed |
| `pytest tests/integration -q` | 219 passed |
| `pytest -q` | 1.311 passed, không skipped |
| `python -m evaluation.runner validate-dataset` | 16 cases hợp lệ |

Các lệnh trên chạy qua `uv run --locked --extra test`. Public request/response schemas, historical prompts, evaluation datasets, gold và reports không đổi. Không gọi live provider.

## Mapping 100 canonical Test IDs

Bảng matrix ban đầu là audit tĩnh 56 Passed / 41 Partial / 1 Missing / 2 Deferred, không phải kết quả test run. Mapping sau phân biệt resolver unit, contract và fake-provider HTTP. 98 Passed, 2 Deferred; N09 due-date subcase đã pass, Follow-up trigger và X13 deferred LLM-05. E12 là fake-provider regression; live evaluation deferred LLM-04.5.

Các parameter IDs được lấy từ pytest collection; `tests/...` là đường dẫn dưới `apps/llm-service/`. Expected behavior là cột của canonical matrix; kết quả Passed dựa trên test được dẫn, không phải bằng chứng semantic quality của model.

| ID | Rule | Level / test thực tế | Expected / actual | Status / giới hạn |
|---|---|---|---|---|
| P01 | R01 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[P01]` | exact_date / 2026-12-15 | Passed; resolver unit |
| P02 | R02 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[P02]` | exact_date / 2026-12-15 | Passed; resolver unit |
| P03 | R03 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[P03]` | exact_date / 2026-12-15 | Passed; resolver unit |
| P04 | R04 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[P04]` | exact_date / 2026-12-15 | Passed; resolver unit |
| P05 | R05 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[P05]` | exact_date / 2026-10-09 | Passed; resolver unit |
| P06 | R06 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[P06]` | date_range / 2026-10-05..2026-10-11 | Passed; resolver unit |
| P07 | R07 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[P07]`; `tests/integration/test_temporal_acceptance_044.py::test_e06_range_preserves_ordered_owner_review_reasons` | date_range / 2026-10-12..2026-10-18 | Passed; resolver unit |
| P08 | R08 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[P08]`; `tests/integration/test_temporal_runtime_b4.py::test_active_temporal_reference_and_ranges` | date_range / 2026-10-27..2026-10-31 | Passed; resolver unit |
| P09 | R08 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[P09]` | date_range / 2026-11-26..2026-11-30 | Passed; resolver unit |
| P10 | R09 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_supported_context_completes_only_missing_components[P10]` | exact_date / 2026-12-12 | Passed; scripted verdict nếu semantic |
| B01 | R05 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[B01]` | exact_date / 2026-10-09 | Passed; resolver unit |
| B02 | R05 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[B02]` | exact_date / 2026-02-06 | Passed; resolver unit |
| B03 | R05 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[B03]` | exact_date / 2027-01-01 | Passed; resolver unit |
| B04 | R06 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[B04]` | date_range / 2025-12-29..2026-01-04 | Passed; resolver unit |
| B05 | R07 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[B05]` | date_range / 2027-01-04..2027-01-10 | Passed; resolver unit |
| B06 | R08 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[B06]` | date_range / 2024-02-25..2024-02-29 | Passed; resolver unit |
| B07 | R08 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[B07]` | date_range / 2025-02-24..2025-02-28 | Passed; resolver unit |
| B08 | R01/R10 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[B08]`; `tests/unit/services/test_temporal_safeguards.py::test_leap_day_is_valid_when_canonical_iso_appears_in_cited_source` | exact_date / 2024-02-29 | Passed; resolver unit |
| B09 | R08 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[B09]` | date_range / 2027-01-27..2027-01-31 | Passed; resolver unit |
| B10 | R10 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[B10]` | unresolved / all date fields null | Passed; resolver unit |
| N01 | R10 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[N01]` | unresolved / all date fields null | Passed; resolver unit |
| N02 | R09 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[N02]` | unresolved / all date fields null | Passed; resolver unit |
| N03 | R09 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[N03]` | unresolved / all date fields null | Passed; resolver unit |
| N04 | R11 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[N04]` | unresolved / all date fields null | Passed; resolver unit |
| N05 | R11 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[N05]` | unresolved / all date fields null | Passed; resolver unit |
| N06 | R11/R14 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_scripted_verdict_semantics[N06]` | unresolved / all date fields null | Passed; scripted verdict nếu semantic |
| N07 | R13 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_scripted_verdict_semantics[N07]` | Parent null after candidate removal | Passed; scripted verdict nếu semantic |
| N08 | R12 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_scripted_verdict_semantics[N08]; tests/integration/test_temporal_acceptance_044.py::test_n08_conditional_task_without_commitment_is_not_published` | unresolved / all date fields null | Passed; scripted verdict nếu semantic |
| N09 | R12 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_matrix_safeguard_and_contract[N09-due]` | For due-date input: unresolved / all date fields null; for Follow-up trigger: parent temporal resolution null | Deferred; due-date pass; Follow-up LLM-05 |
| N10 | R11/R13 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_scripted_verdict_semantics[N10]` | Parent null after candidate removal | Passed; scripted verdict nếu semantic |
| N11 | R15 | unit: `tests/unit/services/test_temporal_safeguards_v2.py::test_no_deadline_does_not_retain_temporal_metadata` | Parent null; no TemporalResolution | Passed; scripted verdict nếu semantic |
| E01 | R01 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_matrix_safeguard_and_contract[P01]`; `tests/integration/test_temporal_runtime_b4.py::test_case_008_http_temporal_regression[supported]`; `tests/unit/services/test_source_validation_v2.py::test_v2_claim_specific_sources_and_context_content` | exact_date / 2026-12-15; Case-008 output contains dedicated SEG-0002/SEG-0003, not artifact SEG-0001..SEG-0004 | Passed; scripted verdict, no model semantic claim |
| E02 | R13 | HTTP/component: `tests/integration/test_temporal_runtime_b4.py::test_case_008_http_temporal_regression[unsupported]` | Parent null after raw due removal | Passed; scripted verdict nếu semantic |
| E03 | R12/R13 | HTTP/component: `tests/integration/test_temporal_runtime_b4.py::test_case_008_http_temporal_regression[uncertain]` | unresolved / all date fields null | Passed; scripted verdict nếu semantic |
| E04 | R15 | unit: `tests/unit/services/test_temporal_safeguards_v2.py::test_no_deadline_does_not_retain_temporal_metadata` | Parent null; no TemporalResolution | Passed; scripted verdict nếu semantic |
| E05 | R16 | HTTP/component: `tests/integration/test_temporal_runtime_b4.py::test_active_candidate_invalid_json_and_unknown_source` | No published resolution; fail closed with UNVERIFIED_EVIDENCE | Passed; scripted verdict nếu semantic |
| E06 | R07/R16 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_e06_range_preserves_ordered_owner_review_reasons` | date_range / 2026-10-12..2026-10-18 | Passed; scripted verdict nếu semantic |
| E07 | R05/R16 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_e07_same_expression_uses_each_request_anchor[2026-10-05-2026-10-09]; tests/integration/test_temporal_acceptance_044.py::test_e07_same_expression_uses_each_request_anchor[2026-10-10-2026-10-16]` | exact_date / 2026-10-09 and 2026-10-16 | Passed; scripted verdict nếu semantic |
| E08 | R14 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_confirmed_deadline_not_replaced_by_proposal[E08-X16]` | exact_date / 2026-12-20 | Passed; scripted verdict nếu semantic |
| E09 | R13/R16 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_scripted_verdict_semantics[N10]` | Parent null after candidate removal | Passed; scripted verdict nếu semantic |
| E10 | Contract | Contract: `tests/contract/test_temporal_models.py::test_temporal_state_fixtures_validate`; `test_date_range_rejects_inconsistent_dates_or_review_state`; `test_exact_date_rejects_range_fields_or_review_state`; `test_unresolved_rejects_any_resolved_date`; `test_temporal_source_ids_must_be_nonempty_and_unique[empty]`; `[duplicate]`; source validation: `tests/unit/services/test_source_validation_v2.py::test_mutated_temporal_sources_fail_closed[temporal_source_segment_ids-value2]`; `test_mutated_context_sources_outside_artifact_fail_closed`; integration: `tests/integration/test_temporal_acceptance_044.py::test_e06_range_preserves_ordered_owner_review_reasons` | Exact/range/unresolved invariants, direct empty and duplicate source rejection, and request/artifact source membership | Passed; scripted verdict for integration semantics |
| E11 | R16 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_e11_invalid_timezone_rejected_before_resolver_and_provider` | No resolver output; request validation error | Passed; scripted verdict nếu semantic |
| E12 | R02 | HTTP/component: `tests/integration/test_temporal_runtime_b4.py::test_case_008_http_temporal_regression[supported]` | exact_date / 2026-12-15 | Passed; fake-provider; live evaluation deferred LLM-04.5 |
| X01 | R05 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X01]` | exact_date / 2026-10-16 | Passed; resolver unit |
| X02 | R05 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X02]` | exact_date / 2026-10-16 | Passed; resolver unit |
| X03 | R05 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X03]` | exact_date / 2026-10-16 | Passed; resolver unit |
| X04 | R05 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X04]` | exact_date / 2026-10-16 | Passed; resolver unit |
| X05 | R05 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X05]` | exact_date / 2027-01-01 | Passed; resolver unit |
| X06 | R05 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_matrix_safeguard_and_contract[X06]` | unresolved / null | Passed; scripted verdict nếu semantic |
| X07 | R09 | HTTP/component: `tests/integration/test_verified_extraction_service.py::test_default_profile_preserves_verified_context_evidence_order` | exact_date / 2026-12-15 | Passed; scripted verdict nếu semantic |
| X08 | R09 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X08]` | unresolved / null | Passed; resolver unit |
| X09 | R09 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_wrong_or_conflicting_semantic_context[X09]; tests/unit/services/test_temporal_resolver.py::test_context_identity_mismatch_fails_closed[target_id]` | unresolved / null | Passed; scripted verdict nếu semantic |
| X10 | R09 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_wrong_or_conflicting_semantic_context[X10]; tests/integration/test_temporal_runtime_b4.py::test_context_verdict_conflict_and_unused_evidence[15 th\xe1ng 11-supported-unresolved-None-None]` | unresolved / null | Passed; scripted verdict nếu semantic |
| X11 | R09 | HTTP/component: `tests/integration/test_temporal_runtime_b4.py::test_context_verdict_conflict_and_unused_evidence[ng\xe0y 15-unsupported-unresolved-None-None]` | unresolved / null | Passed; scripted verdict nếu semantic |
| X12 | R12 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_scripted_verdict_semantics[X12]` | parent null | Passed; scripted verdict nếu semantic |
| X13 | R12 | unit: `tests/unit/services/test_temporal_resolver.py::test_unresolved_grammar[sau khi c\xf3 d\u1eef li\u1ec7u]` | parent null | Deferred; Follow-up LLM-05 |
| X14 | R13 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_scripted_verdict_semantics[N07]` | parent null | Passed; scripted verdict nếu semantic |
| X15 | R13 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_matrix_safeguard_and_contract[X15]` | exact_date / 2026-12-15 | Passed; scripted verdict nếu semantic |
| X16 | R14 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_confirmed_deadline_not_replaced_by_proposal[E08-X16]` | exact_date / 2026-12-20 | Passed; scripted verdict nếu semantic |
| X17 | R14 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_confirmed_deadline_not_replaced_by_proposal[X17a]; tests/integration/test_temporal_acceptance_044.py::test_scripted_verdict_semantics[X17b]` | deadline cũ exact_date / 2026-12-15; đề xuất chưa chốt unresolved / null | Passed; scripted verdict nếu semantic |
| X18 | R14 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_x18_deadlines_remain_bound_to_each_task` | hai exact_date riêng | Passed; scripted verdict nếu semantic |
| X19 | R14 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_scripted_verdict_semantics[X19]` | parent null | Passed; scripted verdict nếu semantic |
| X20 | R11 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_scripted_verdict_semantics[N06]` | unresolved / null | Passed; scripted verdict nếu semantic |
| X21 | R09 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_scripted_verdict_semantics[X21]` | unresolved / null | Passed; scripted verdict nếu semantic |
| X22 | R13 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_x22_x23_invalid_verifier_reason_fails_closed[negated]` | lỗi structured output | Passed; scripted verdict nếu semantic |
| X23 | R14 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_x22_x23_invalid_verifier_reason_fails_closed[unknown_reason]` | lỗi structured output | Passed; scripted verdict nếu semantic |
| X24 | R12 | unit: `tests/unit/services/test_evidence_v14.py::test_v14_invalid_output_fails_closed[missing]` | lỗi structured output | Passed; scripted verdict nếu semantic |
| X25 | R17 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X25]` | exact_date / 2026-10-05 | Passed; resolver unit |
| X26 | R17 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X26]` | exact_date / 2026-10-06 | Passed; resolver unit |
| X27 | R17 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X27]` | exact_date / 2026-10-07 | Passed; resolver unit |
| X28 | R17 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X28]` | exact_date / 2026-10-04 | Passed; resolver unit |
| X29 | R17 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X29]` | exact_date / 2026-10-03 | Passed; resolver unit |
| X30 | R17 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X30]` | exact_date / 2026-10-08 | Passed; resolver unit |
| X31 | R17 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X31]` | exact_date / 2026-10-02 | Passed; resolver unit |
| X32 | R17 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X32]` | date_range / 2026-10-05..2026-10-08 | Passed; resolver unit |
| X33 | R17 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X33]` | exact_date / 2026-10-05 | Passed; resolver unit |
| X34 | R17 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X34]` | date_range / 2026-10-05..2026-10-05 | Passed; resolver unit |
| X35 | R17 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X35]` | unresolved / null | Passed; resolver unit |
| X36 | R17 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X36]` | unresolved / null | Passed; resolver unit |
| X37 | R17 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X37]` | unresolved / null | Passed; resolver unit |
| X38 | R17 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_x38_other_reference_never_uses_meeting_anchor` | unresolved / null | Passed; scripted verdict nếu semantic |
| X39 | R18 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X39]` | date_range / 2026-12-10..2026-12-15 | Passed; resolver unit |
| X40 | R18 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X40]` | date_range / 2026-12-10..2026-12-15 | Passed; resolver unit |
| X41 | R18 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X41]` | date_range / 2026-12-10..2026-12-15 | Passed; resolver unit |
| X42 | R18 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X42]` | unresolved / null | Passed; resolver unit |
| X43 | R18 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X43]` | unresolved / null | Passed; resolver unit |
| X44 | R18 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X44]` | unresolved / null | Passed; resolver unit |
| X45 | R18 | HTTP/component: `tests/integration/test_temporal_runtime_b4.py::test_context_verdict_conflict_and_unused_evidence[t\u1eeb ng\xe0y 10 \u0111\u1ebfn ng\xe0y 15-supported-date_range-2026-12-10-2026-12-15]` | date_range / 2026-12-10..2026-12-15 | Passed; scripted verdict nếu semantic |
| X46 | R02 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X46]` | unresolved / null | Passed; resolver unit |
| X47 | R02 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_matrix_safeguard_and_contract[X47]` | exact_date / 2026-12-15 | Passed; scripted verdict nếu semantic |
| X48 | R03 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X48]` | exact_date / 2026-12-15 | Passed; resolver unit |
| X49 | R04 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X49]` | exact_date / 2026-12-15 | Passed; resolver unit |
| X50 | R01 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_x50_exact_temporal_with_uncertain_owner` | exact_date / 2026-12-15 | Passed; scripted verdict nếu semantic |
| X51 | R16 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_x51_missing_temporal_metadata_fails_before_evidence` | lỗi structured output | Passed; scripted verdict nếu semantic |
| X52 | R16 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_x52_shared_resolver_recomputes_range_without_provider_calls` | date_range / 2026-10-12..2026-10-18 | Passed; scripted verdict nếu semantic |
| X53 | R16 | unit: `tests/unit/services/test_pipeline_profile_b3.py::test_x53_legacy_recompute_rejects_temporal_policy_state` | lỗi structured output | Passed; scripted verdict nếu semantic |
| X54 | R08 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X54]` | unresolved / null | Passed; resolver unit |
| X55 | R06 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X55]` | date_range / 2026-10-05..2026-10-11 | Passed; resolver unit |
| X56 | R07 | unit: `tests/unit/services/test_temporal_resolver.py::test_matrix_resolver_cases[X56]` | date_range / 2026-10-12..2026-10-18 | Passed; resolver unit |
| X57 | R09 | HTTP/component: `tests/integration/test_temporal_acceptance_044.py::test_supported_context_completes_only_missing_components[X57]` | exact_date / 2026-12-15 | Passed; scripted verdict nếu semantic |

## Review và handover

- D12–D15 đã được kiểm thử bằng combinations VN/EN, reference và orientation; test ineligible kiểm tra resolver không được gọi.
- E11: invalid IANA timezone trả HTTP 400 `VALIDATION_ERROR` trước provider và resolver. N08 phân biệt task uncertain với task supported có deadline uncertain. X09/X10 phân biệt semantic conflict và trusted metadata/calendar conflict.
- X17a giữ deadline cũ đã xác nhận; X17b không tự khôi phục deadline khi proposal uncertain. X50 dùng speaker mapping và phân biệt temporal review với artifact review.
- Kết quả fake-provider không chứng minh model hiểu correction, condition hoặc source entailment. Không còn P0/P1 được phát hiện trong phạm vi thay đổi; repeated validation chưa được benchmark/tối ưu.
- LLM-04.5 cần version-aware evaluation fingerprint, kiểm tra actual/expected versions, output directory mới và giữ nguyên historical artifacts. Không reuse LLM-03 predictions.
