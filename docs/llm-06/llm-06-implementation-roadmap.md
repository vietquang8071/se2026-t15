# Roadmap triển khai LLM-06

[Quyết định D01–D07](llm-06-overview.md) là nguồn đặc tả. LLM-06 là milestone cuối của LLM Service MVP trên nhánh `feature/llm-05-evaluation-framework`. Grouped 1+3, bản sửa đổi Contract v1 và Human Review Level 2 là mục tiêu. Runtime và acceptance còn chờ LLM-06.2–06.3.

## LLM-06.1 — Architecture & Contract Revision

Đồng bộ [kiến trúc LLM](../llm/llm-service-architecture.md), [Contract v1](../llm/llm-service-contract.md) và roadmap LLM trong một batch tài liệu. Việc cập nhật tài liệu Application và sản phẩm thuộc luồng phối hợp riêng. Ghi rõ draft semantics, review flags, publication/empty/null policy, temporal eligibility và nullable verifier metadata. Mô tả phần triển khai hiện tại và bước bàn giao Backend riêng với target.

Hoàn thành khi tài liệu nhất quán với D01–D07, các quy tắc verifier cũ được đánh dấu lịch sử hoặc thay thế, ví dụ JSON và links hợp lệ. Giữ nguyên executable schemas, runtime, tests, database và dữ liệu/bằng chứng LLM-05.

## LLM-06.2 — Simplified Pipeline Implementation

Phụ thuộc LLM-06.1. Giao một batch implementation với kiểm tra targeted offline:

- Cập nhật grouping, prompts, candidate schemas và runtime identity. Tái sử dụng OpenRouter adapter và typed parsing. Cả 15 supported subsets chạy đúng group và số call; unsupported masks bị reject trước generation.
- Thực hiện deterministic cleanup, exact dedup, review mapping, Action TemporalResolver và response construction. Test recoverable defects, empty lists, Summary bắt buộc, temporal downgrade, group failure/cancellation và final invariants.
- Đồng bộ Pydantic, JSON Schema, Backend AJV/types/semantic validators, fixtures và handoff. Kiểm tra identity, pinned revision, sources, timeout/retry và nullable metadata. Giữ job persistence/fencing, quyền truy cập và notification isolation.
- Adapt evaluator và tests phụ thuộc verifier. Sau khi replacement được kiểm tra offline, gỡ verifier, claim/relationship machinery, các runtime paths/selectors lỗi thời và fixtures/tests chỉ dành cho paths đó. Rà dependencies, imports, settings, prompts và CI trước final freeze. Giữ datasets/gold, scoring, matching, provenance, reports và safeguards còn áp dụng.

Hoàn thành khi Grouped 1+3 là runtime mục tiêu duy nhất, các boundary checks bị ảnh hưởng chạy offline đạt, và Backend có fixtures/điều kiện cấu hình để tích hợp. Không chạy paid evaluation hoặc kích hoạt rollout ở task này.

## LLM-06.3 — Evaluation & Final Acceptance

Phụ thuộc LLM-06.2. Áp dụng [D06](llm-06-overview.md#9-d06--evaluation--acceptance) theo ba stage:

1. **Offline validation.** Dùng targeted evidence từ LLM-06.2 và chạy full offline regression ở final acceptance, gồm contract, temporal, safety và Backend integration. Giữ canonical N09 Action; ghi N09 Follow-up/X13 deferred.
2. **Development evaluation.** Sau khi được cấp quyền, dùng representative dev cases, ưu tiên cùng model/config baseline cho so sánh. Xác nhận full-transcript capacity và settings theo group, budget, reasoning, deadlines; tuning chỉ trên dữ liệu development.
3. **Final acceptance.** Freeze runtime/model/config, dataset/gold, rubric, severity và expected outcomes trước inference. Áp dụng independent human adjudication. Dùng 16 historical, 6 dev và 6 fresh holdout V4 nếu custody hợp lệ. Mục tiêu clean completion là 28/28 và fresh 6/6 khi split hợp lệ. Holdout đã lộ cần fresh replacement hoặc phạm vi regression-only được phê duyệt. Paid runs cần quyền riêng.

Báo cáo technical gates và semantic gates theo D06. Giữ 100% contract/identity/source/temporal invariants áp dụng, 0 invalid successes và đúng call counts. Giữ F1 và recall từng list module cùng macro F1 ≥ 90%, Summary coverage ≥ 95% và faithfulness ≥ 4.5/5, optional non-null correctness và correct-null ≥ 90% với mẫu số riêng, mandatory temporal expectations 100% và clean completion 100%.

Một serious hallucination hoặc fabricated temporal resolution đủ để không đạt nghiệm thu. Cổng kỹ thuật D06 cũng yêu cầu 0 temporal resolutions thiếu căn cứ. Unsupported claims nói chung là chỉ số theo dõi với mục tiêu bằng 0. Áp dụng rubric đã chốt để phân loại những lỗi thuộc nhóm nghiêm trọng.

Ghi rõ applicability của historical regressions. Kết quả thiếu hoặc chưa adjudicate chưa được tính đạt. Báo cáo latency theo group và end-to-end, tokens, cost, truncation, capacity và giới hạn so sánh baseline. Các tiêu chí này áp dụng cho nghiệm thu LLM-06.3. Runtime dùng publication policy của Contract v1.

Bàn giao cấu hình, fixtures, evidence và trạng thái integration cho Backend. Activation bốn module cần acceptance và phê duyệt riêng. Product MVP còn phụ thuộc delivery Human Review Level 2 ở App và kiểm tra end-to-end từ audio đến export biên bản đã chỉnh.

## Post-MVP

| Milestone | Phạm vi deferred |
| --- | --- |
| LLM-07 | Advanced token budgeting, long-transcript windowing, cross-window aggregation. |
| LLM-08 | Advanced reliability, capacity và observability platform. |
| LLM-09 | Benchmark real/gold mở rộng và evaluation rộng hơn. |

MVP vẫn yêu cầu xử lý đầy đủ input trong giới hạn hoặc từ chối rõ ràng, bounded deadlines/capacity, authentication và privacy, cancellation/error handling, notification isolation, contract integration, representative end-to-end checks và acceptance evidence. Không suy ra production SLA từ mẫu pilot.

Giữ [tài liệu và bằng chứng LLM-05](../llm-05/llm-05-overview.md), cùng tag `llm-05-experimental-baseline` tại commit `706a20962722c93841605118fc149d724872817f`. Kết quả lịch sử cần provenance tương thích trước khi dùng để so sánh. Evaluation artifacts chưa commit cần lưu riêng theo quyền truy cập và privacy hiện có.
