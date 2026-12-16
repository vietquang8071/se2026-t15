# Kiến trúc LLM Service

## 1. Trạng thái và ranh giới

[D01–D07](../llm-06/llm-06-overview.md) quy định kiến trúc mục tiêu. LLM trích xuất thông tin, Python thực hiện hậu xử lý xác định và con người review, chỉnh sửa, hoàn thiện biên bản. Service chỉ từ chối request khi lỗi đầu vào hoặc lỗi kỹ thuật ngăn việc tạo response hợp lệ.

| Thành phần | Hiện trạng trên nhánh | Mục tiêu MVP |
|---|---|---|
| Audio Service | Quản lý ingestion, transcription/diarization, transcript và audio nguồn. | App dùng transcript và offsets theo [Audio API](../audio-service-api.md). |
| App Backend | NestJS quản lý quyền theo meeting, transcript revisions, extraction job, validation và lưu response. Request mặc định là Summary + Actions. | Đồng bộ [Contract v1](llm-service-contract.md), cấu hình bốn module sau acceptance và phê duyệt riêng. |
| LLM Service | FastAPI startup mặc định dùng `TEMPORAL_PROFILE` cho Summary + Actions, có evidence verifier và TemporalResolver cho Actions. LLM-05 có grouped composition riêng. | Một runtime Grouped 1+3, bốn module MVP, trả AI-generated draft. |
| App Web | Lịch sử, meeting metadata và luồng transcript hiện hữu. | Hoàn thiện Human Review Level 2 và export; cần nghiệm thu xuyên service. |

Xem [startup](../../apps/llm-service/app/application.py), [cấu hình request của Backend](../../apps/api/src/extraction/extraction-request.ts) và [APP-08 handoff](../app-08-handoff.md). LLM Service nhận JSON nội bộ qua HTTP, không nhận audio, xử lý ASR, truy cập database hoặc sở hữu job. Contract giữ sáu module slots. Follow-up Items và Timeline Events là Post-MVP; timeline của transcript và audio nguồn vẫn thuộc MVP.

## 2. Grouped 1+3

```mermaid
flowchart TD
    R["Backend gửi transcript revision và meeting context"] --> V["Request validation và preflight"]
    V --> A["Group A — Action Items"]
    V --> B["Group B — Summary, Decisions, Open Issues"]
    A --> P["Parse và gộp candidates"]
    B --> P
    P --> C["Python cleanup và review flags"]
    C --> T["TemporalResolver cho Actions"]
    T --> O["Python build và validate ExtractionResponse v1"]
    O --> H["App hiển thị AI draft để người dùng review, sửa, lưu và export"]
```

- Chạy mỗi group khi ít nhất một module của group được yêu cầu. Group B chỉ sinh subset được yêu cầu. Cả hai nhận đầy đủ transcript và meeting context, độc lập và không trao đổi hints. LLM-06.2 chốt scheduling tương thích với concurrency, deadline và cancellation.
- Hỗ trợ cả 15 nonempty subsets. Request thành công dùng hai generation calls nếu cần cả hai group, một call nếu chỉ cần một group. Unsupported mask hoặc preflight failure dùng zero generation calls.
- Tái sử dụng OpenRouter adapter, prompt registry/renderer, typed parser và error mapping. Version prompt, candidate schema và runtime identity theo hành vi thực tế.
- Prompts giữ quy tắc nghiệp vụ và ngôn ngữ `vi`/`en`. LLM xác định facts, commitment còn hiệu lực, lifecycle, điều kiện trọng yếu, source IDs, owner, priority và temporal expression/context. Nó báo `uncertain` hoặc `conflict` trong cùng extraction call khi phù hợp.
- Grouped 1+3 là chiến lược runtime duy nhất. Không có dedicated verifier, LLM synthesis, automatic repair, fallback hoặc in-service generation retry.

## 3. Python postprocessing và publication

1. Parse JSON và kiểm tra required fields, types, enums, module shape và requested mask. Cho phép defects có thể cleanup theo contract, gồm source IDs trùng/unknown, source list rỗng và required text trắng của list artifact hoặc key topic.
2. Index segment IDs của revision đã gửi. Bỏ unknown IDs, loại source IDs trùng, sort theo timestamp và transcript order nếu bằng nhau. Bỏ riêng list artifact hoặc key topic thiếu required content hoặc hết nguồn. Summary được yêu cầu phải còn overview và nguồn Summary hợp lệ.
3. Loại exact duplicates trong cùng module sau normalization và trước khi sinh public IDs. So sánh toàn bộ dữ liệu candidate liên quan, gồm nguồn, temporal context và review hints. Python không kiểm tra entailment, suy luận lifecycle, gộp theo semantic similarity hoặc giải quyết conflict.
4. Ánh xạ hints và lỗi xác định được thành các review reasons theo [Contract §5.8](llm-service-contract.md#58-review-flags). Giữ Action có owner chưa xác nhận với `owner: null`. Đưa temporal states vào review flags theo kết quả resolver.
5. Tạo response bằng candidates đã cleanup và trusted metadata. Sinh artifact IDs và source timestamps, giữ ordered mask và identity, validate schema và invariants. `processing.evidence_prompt_version` là key bắt buộc với giá trị `null`; nếu thiếu usage của bất kỳ call đã chạy nào thì `token_usage: null`.

`200`/`completed` xác nhận draft hợp lệ về kỹ thuật. `[]` nghĩa là không còn artifact được trích xuất và giữ lại sau khi group hoàn tất, kể cả sau cleanup. Slot không được yêu cầu là `null`. Review flags chỉ cảnh báo các vấn đề cụ thể; source ID tồn tại chỉ xác nhận khả năng truy nguồn. Khi required group thất bại, candidate sai cấu trúc, Summary bắt buộc không dùng được hoặc không thể tạo response thỏa invariants, trả error envelope hiện có. Không trả partial success.

## 4. TemporalResolver cho Action Items

Tái sử dụng finite grammar, raw-span validation và calendar arithmetic của [Temporal Policy v2](spec/temporal-resolution-v1.md). D04 và [Contract §6](llm-service-contract.md#6-temporal-resolution) thay eligibility phụ thuộc verifier cho runtime mục tiêu. LLM trích raw expression, temporal source IDs, reference/orientation và context cần thiết. Python kiểm tra raw span trong nguồn được dẫn, temporal sources thuộc nguồn Action, và dữ liệu ngày đủ điều kiện. Dùng meeting `anchor_date` và IANA timezone khi tham chiếu ngày họp. Context-dependent expression cần nguồn trực tiếp và đủ dữ liệu, không điền tháng/năm theo suy đoán.

- Không nêu hạn thì các trường deadline đều null.
- Đủ dữ kiện thì trả `exact_date` hoặc `date_range`. Range giữ hai đầu inclusive và cần xác nhận; `due_date` chỉ có giá trị với exact date.
- Expression có nguồn nhưng thiếu context, dependency-only, mơ hồ hoặc conflict thì giữ raw và `unresolved`. Nếu không còn temporal evidence hợp lệ, xóa deadline fields, giữ Action hợp lệ và gắn cảnh báo.

Giữ canonical temporal regression áp dụng cho Actions, gồm N09 Action. N09 Follow-up và X13 deferred.

## 5. Human Review Level 2 và tích hợp

App hiển thị đủ bốn module với nhãn AI-generated draft, review flags, temporal states và nguồn. Người dùng mở transcript đúng revision, seek audio từ source segment, chỉnh sửa hoặc thêm/xóa artifact, lưu và export nội dung đã chỉnh. Mọi artifact đều có thể được review, kể cả khi không có warning. App giữ nguyên provenance của AI output và lưu nội dung người dùng riêng về mặt logic; nội dung thêm hoặc sửa không được gán evidence AI giả. Editing API, persistence và UI thuộc Application. Multi-level approval, reviewer management và full version history/audit trail là Post-MVP.

LLM-06.2 phối hợp cập nhật Pydantic, JSON Schema, Backend AJV/types/semantic validators và fixtures. Backend tiếp tục kiểm tra ownership, request/meeting/revision identity, fencing, lưu job và retry. Bốn module cần handoff cấu hình, nghiệm thu và phê duyệt riêng trước activation. Hoàn thành LLM Service và nghiệm thu Product MVP là hai mốc riêng; Product MVP cần Human Review Level 2 và end-to-end verification.

## 6. Chiến lược transcript dài

Mỗi group xử lý toàn bộ transcript trong giới hạn hỗ trợ. Kiểm tra byte, model capability, context và budget; trả lỗi rõ ràng nếu vượt giới hạn. Không cắt ngầm, tự tăng budget/gọi lại, windowing hoặc cross-window aggregation. Model-aware budgeting và long-transcript windowing nâng cao thuộc Post-MVP LLM-07.

## 7. Reliability, privacy và evaluation

- Giữ per-stage timeout, overall deadline, bounded capacity, cancellation, error mapping và notification isolation. Khi required group lỗi, kết thúc hoặc hủy công việc còn lại an toàn. Backend sở hữu bounded job retries, dedupe và deadline alignment.
- Giữ auth nội bộ, quyền ở App, secrets và provider controls. Transcript và provider output là dữ liệu không đáng tin cậy. Không ghi transcript, prompt, credential hoặc raw provider error vào logs. Xác minh data handling trước khi gửi transcript thật.
- Giữ correlation, processing provenance, per-group/end-to-end latency, token usage và cost khi có dữ liệu. Đo capacity và xác nhận giới hạn với Backend/gateway/job. Advanced observability và capacity tooling thuộc Post-MVP LLM-08.
- D06 giữ technical hard gates và semantic quality gates trong evaluation. Bản draft hợp lệ có thể chứa lỗi ngữ nghĩa; lỗi đó vẫn tính vào quality metrics. Dùng framework LLM-05, offline fake providers, development evaluation có quyền riêng và final acceptance trên cấu hình cùng rubric đã freeze. Benchmark real/gold mở rộng thuộc Post-MVP LLM-09.

<a id="10-implementation-roadmap-cho-llm-service"></a>

## 8. Implementation roadmap cho LLM Service

[Roadmap LLM-06](../llm-06/llm-06-implementation-roadmap.md) quy định ba task từ documentation, implementation đến acceptance. LLM-01–04 cung cấp nền tảng contract, runtime, provider và temporal. [LLM-05](../llm-05/llm-05-overview.md) và tag `llm-05-experimental-baseline` lưu kiến trúc verifier, evaluation và bằng chứng lịch sử. LLM-06.2 kiểm tra replacement offline trước khi gỡ các paths, selectors, verifier và safeguards phụ thuộc verifier. LLM-06.3 giữ acceptance và các release safeguards thiết yếu trong MVP.
