# Roadmap triển khai LLM-06

[Quyết định D01–D07](llm-06-overview.md) là nguồn đặc tả. Milestone LLM Service MVP trên nhánh `feature/llm-05-evaluation-framework` đã hoàn tất đánh giá và regression cho Grouped 1+3 và Contract v1. Human Review Level 2 tại Application và việc kích hoạt production vẫn là các bước riêng.

## LLM-06.1 — Architecture & Contract Revision (hoàn thành)

Đồng bộ [kiến trúc LLM](../llm/llm-service-architecture.md), [Contract v1](../llm/llm-service-contract.md) và roadmap LLM trong một batch tài liệu. Việc cập nhật tài liệu Application và sản phẩm thuộc luồng phối hợp riêng. Ghi rõ draft semantics, review flags, publication/empty/null policy, temporal eligibility và nullable verifier metadata. Mô tả phần triển khai hiện tại và bước bàn giao Backend riêng với target.

Hoàn thành khi tài liệu nhất quán với D01–D07, các quy tắc verifier cũ được đánh dấu lịch sử hoặc thay thế, ví dụ JSON và links hợp lệ. Giữ nguyên executable schemas, runtime, tests, database và dữ liệu/bằng chứng LLM-05.

## LLM-06.2 — Simplified Pipeline Implementation (hoàn thành)

[Báo cáo triển khai LLM-06.2](report/llm-06.2.md) ghi bằng chứng runtime, schema và Backend fixtures.

Phụ thuộc LLM-06.1. Giao một batch implementation với kiểm tra targeted offline:

- Cập nhật grouping, prompts, candidate schemas và runtime identity. Tái sử dụng OpenRouter adapter và typed parsing. Cả 15 supported subsets chạy đúng group và số call; unsupported masks bị reject trước generation.
- Thực hiện deterministic cleanup, exact dedup, review mapping, Action TemporalResolver và response construction. Test recoverable defects, empty lists, Summary bắt buộc, temporal downgrade, group failure/cancellation và final invariants.
- Đồng bộ Pydantic, JSON Schema, Backend AJV/types/semantic validators, fixtures và handoff. Kiểm tra identity, pinned revision, sources, timeout/retry và nullable metadata. Giữ job persistence/fencing, quyền truy cập và notification isolation.
- Adapt evaluator và tests phụ thuộc verifier. Sau khi replacement được kiểm tra offline, gỡ verifier, claim/relationship machinery, các runtime paths/selectors lỗi thời và fixtures/tests chỉ dành cho paths đó. Rà dependencies, imports, settings, prompts và CI trước final freeze. Giữ datasets/gold, scoring, matching, provenance, reports và safeguards còn áp dụng.

Hoàn thành khi Grouped 1+3 là runtime mục tiêu duy nhất, các boundary checks bị ảnh hưởng chạy offline đạt, và Backend có fixtures/điều kiện cấu hình để tích hợp. Không chạy paid evaluation hoặc kích hoạt rollout ở task này.

## LLM-06.3 — Evaluation & Final Acceptance (hoàn thành)

Phụ thuộc LLM-06.2 và áp dụng [đặc tả Evaluation Readiness](llm-06-evaluation-readiness.md).

1. **LLM-06.3.1 — Evaluation Readiness (hoàn thành).** Kiểm tra integrity của V4 và khóa gold đã review. Dùng runner scripted offline để kiểm tra plan, failure handling, từng record, human review và rescoring. Xem [báo cáo triển khai](report/llm-06.3.1.md).
2. **LLM-06.3.2 — Development Evaluation (hoàn thành).** Run `extract-v1.6` hoàn thành 6/6 requests và 12/12 generations. Báo cáo offline đạt `COMPLETE` sau khi người review chấp nhận các đánh giá cần xác nhận. [Báo cáo và cấu hình bàn giao](report/llm-06.3.2.md)
3. **LLM-06.3.3 — Final V4 Evaluation (đã xác minh hoàn thành).** Run đóng băng cho 20 cuộc họp hoàn thành 21/21 variants và 42/42 generations. Offline scoring đạt `COMPLETE` sau selective human adjudication, báo cáo tiếng Anh riêng và full LLM regression đạt 833 tests. Giữ N09 Action trong scope, N09 Follow-up và X13 deferred. [Báo cáo và hướng dẫn bàn giao Backend](report/llm-06.3.3.md).

Báo cáo metric, mẫu số, lỗi và mức độ đầy đủ của bằng chứng theo D04. Giữ technical invariants, historical offline coverage và backend retry policy. Bàn giao cấu hình, fixtures và bằng chứng kiểm thử cho Backend. Activation bốn module cần phê duyệt riêng. Product MVP còn phụ thuộc Human Review Level 2 ở App và kiểm tra end-to-end từ audio đến export.

## Tích hợp và production

| Mốc | Trạng thái và công việc còn lại |
| --- | --- |
| Feature development | LLM-05 hoàn thành baseline thử nghiệm. LLM-06 hoàn thành Grouped 1+3, Contract v1 và đánh giá V4. [Báo cáo LLM-06.3.3](report/llm-06.3.3.md) là nguồn kết quả cuối và cấu hình đã đo. |
| Integration readiness | Backend validators và fixtures đã được kiểm tra trên nhánh. Còn xác nhận tương thích giữa các bản triển khai Backend và LLM, gồm module mask, nullable metadata, identity/revision, nguồn, lỗi và retry. Căn chỉnh timeout provider, LLM request, App client, gateway và worker lease theo mục Backend handoff của báo cáo cuối. Chạy staging end-to-end từ audio qua lưu draft, điều hướng nguồn, Human Review Level 2 và export. |
| Production readiness | Chờ bằng chứng staging, xác nhận model/route, capacity và data handling, cùng phê duyệt kích hoạt riêng. V4 synthetic và một biến thể tiếng Anh chỉ mô tả phạm vi đã đo. |

## Follow-up chất lượng

- **Temporal resolution.** Đo riêng lỗi raw span và lỗi lịch, xử lý tuần chưa resolve và ưu tiên deadline được sửa sau cùng. Báo cáo cuối ghi một temporal resolution bị tạo sai.
- **Owner grounding.** Đối chiếu owner với nguồn Action, ưu tiên owner nêu rõ trong lời thoại và chỉ dùng participant mapping đã xác nhận khi thiếu owner. Bổ sung đánh giá self-reference, gán nhầm owner và cảnh báo khi chưa xác nhận. [Hành vi hiện tại](report/llm-06.2.md)
- **Decision Log và Open Issues.** Giảm false positives do nhầm lifecycle hoặc loại artifact. Phân biệt quyết định với status update, và issue độc lập chưa giải quyết với dependency reminder. Kiểm tra trường hợp gộp hai quyết định và metadata blocker thiếu căn cứ. [Chi tiết ca lỗi](report/llm-06.3.3.md#limitations-and-improvement-opportunities)

## Post-MVP

| Milestone | Phạm vi deferred |
| --- | --- |
| LLM-07 | Advanced token budgeting, long-transcript windowing, cross-window aggregation. |
| LLM-08 | Advanced reliability, capacity và observability platform. |
| LLM-09 | Benchmark real/gold mở rộng và evaluation rộng hơn. |

MVP vẫn yêu cầu xử lý đầy đủ input trong giới hạn hoặc từ chối rõ ràng, bounded deadlines/capacity, authentication và privacy, cancellation/error handling, notification isolation, contract integration, representative end-to-end checks và acceptance evidence. Không suy ra production SLA từ mẫu pilot.

Giữ [tài liệu và bằng chứng LLM-05](../llm-05/llm-05-overview.md), cùng tag `llm-05-experimental-baseline` tại commit `706a20962722c93841605118fc149d724872817f`. Kết quả lịch sử cần provenance tương thích trước khi dùng để so sánh. Evaluation artifacts chưa commit cần lưu riêng theo quyền truy cập và privacy hiện có.
