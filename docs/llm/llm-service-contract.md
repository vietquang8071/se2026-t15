# Hợp đồng API của LLM Service

**Phiên bản hợp đồng:** 1.0 (không đổi) · **Trạng thái:** Models/API đã triển khai; runtime hiện tại Summary/Actions; bản sửa đổi LLM-06 là đặc tả mục tiêu · **Phạm vi:** REST/JSON giữa Web Backend và LLM Service

## Mục lục

1. [Mục đích và trạng thái hiện tại](#1-mục-đích-và-trạng-thái-hiện-tại)
2. [HTTP API](#2-http-api)
3. [Request schema](#3-request-schema)
4. [Response schema](#4-response-schema)
5. [Quy tắc sáu business modules](#5-quy-tắc-sáu-business-modules)
6. [Temporal resolution](#6-temporal-resolution)
7. [Source grounding](#7-source-grounding)
8. [Error contract](#8-error-contract)
9. [Contract examples](#9-contract-examples)
10. [Contract test cases và acceptance criteria](#10-contract-test-cases-và-acceptance-criteria)
11. [Open questions và mâu thuẫn cần thống nhất](#11-open-questions-và-mâu-thuẫn-cần-thống-nhất)

## 1. Mục đích và trạng thái hiện tại

Tài liệu này định nghĩa request và response của LLM Service v1 để Web Backend, Audio Processing Service và LLM Service có thể phát triển độc lập. Request nhận transcript đã được chuẩn hóa; service không nhận audio, không chạy ASR/diarization và không truy cập PostgreSQL.

Đây là **Contract v1 mục tiêu của LLM-06**, theo [D01–D07](../llm-06/llm-06-overview.md). Bản sửa đổi có kiểm soát giữ endpoint, `contract_version: "1.0"`, request schema, auth, error envelope và sáu module slots. Semantics của success và danh sách rỗng thay đổi, và `processing.evidence_prompt_version` nhận thêm `null`. Đồng bộ producer, Backend validators và fixtures trước khi kích hoạt. Các schema thực thi và OpenAPI trên nhánh hiện tại vẫn mô tả runtime hiện hành.

Startup mặc định hiện dùng `TEMPORAL_PROFILE` với evidence verifier cho Summary/Actions. `FOUR_MODULE_PROFILE` và grouped pipeline của LLM-05 thuộc baseline thử nghiệm với composition riêng. LLM-06.2 mới triển khai Grouped 1+3 và sửa schema. Xem [kiến trúc và trạng thái](llm-service-architecture.md) và [baseline tích hợp](../app-integration-reconciliation.md#llm-contract-v1).

| Module | Runtime mặc định hiện tại | Mục tiêu LLM-06 |
|---|---|---|
| `meeting_summary` | Có | Có |
| `action_items` | Có | Có |
| `decision_log` | Không | Có |
| `open_issues` | Không | Có |
| `follow_up_items` | Không | Post-MVP |
| `timeline_events` | Không | Post-MVP |

Capability validation tách khỏi schema parsing. Chấp nhận cả 15 tập con khác rỗng của bốn module MVP. Request hợp lệ về schema nhưng chứa bất kỳ module chưa hỗ trợ nào bị từ chối toàn bộ với `400 VALIDATION_ERROR`, `retryable: false`, trước generation. Không có public version selector hoặc automatic fallback.

Tài liệu liên quan:

- [Product Description](../product-description.md)
- [Feature Overview](../feature-overview.md)
- [Implementation Roadmap](../implementation-roadmap.md)
- [README](../../README.md)
- [AGENTS.md](../../AGENTS.md)
- [Prisma schema hiện tại](../../packages/database/prisma/schema.prisma)
- [API controller hiện tại](../../apps/api/src/app.controller.ts)
- [Kiến trúc LLM Service](./llm-service-architecture.md)

## 2. HTTP API

### 2.1 Endpoint

Các endpoint dưới đây thuộc LLM Service. Chúng có base URL và process riêng với NestJS API, dù cùng dùng đường dẫn `/health`.

| Method | Path | Mục đích | Thành công |
|---|---|---|---|
| GET | `/health` | Kiểm tra process và cấu hình cơ bản; không gọi provider | `200 OK` |
| POST | `/v1/extractions` | Trích xuất đồng bộ các module được yêu cầu | `200 OK` |
| GET | `/openapi.json` | OpenAPI schema do FastAPI sinh từ Pydantic models | `200 OK` |

`GET /health` của LLM Service không phải bằng chứng provider đang hoạt động; endpoint không gửi request thử tới LLM provider. API Nest hiện cũng có `GET /health` nhưng trả `{"status":"ok","service":"api"}` và chỉ dành cho service đó.

Response health đề xuất:

~~~json
{
  "status": "ok",
  "service": "llm-service",
  "contract_version": "1.0"
}
~~~

### 2.2 HTTP semantics và content

- Request và response sử dụng UTF-8 JSON.
- `POST /v1/extractions` yêu cầu `Content-Type: application/json`; client nên gửi `Accept: application/json`.
- Request xử lý đồng bộ tại ranh giới service: giữ kết nối HTTP cho đến khi mọi module được yêu cầu hoàn tất hoặc request thất bại.
- Thành công chỉ trả `200`; service không tạo job, queue, database record hay endpoint polling riêng. Web Backend tạo job và gọi LLM Service trong background job của Web.
- Request chỉ thành công nếu mọi module trong `requested_modules` có kết quả hợp lệ. Service không trả extraction thành công khi một module được yêu cầu bị lỗi.
- `GET /openapi.json` phản ánh schema đang triển khai. Schema này phải được kiểm tra trong contract tests trước khi Web Backend tích hợp.

### 2.3 Versioning

- Path `/v1` xác định major API version.
- `contract_version` trong body phải bằng `"1.0"` ở contract này. Trường giúp phát hiện fixture/client không tương thích; nó không thay thế version trong path.
- Thêm field optional hoặc enum value tương thích có thể giữ `/v1`, sau khi cập nhật OpenAPI và contract tests.
- LLM-06 là bản sửa đổi v1 có kiểm soát theo D01/D04. Consumer cũ cần đồng bộ cách diễn giải draft, danh sách rỗng và nullability của verifier metadata trước activation.
- `requested_modules` phải liệt kê rõ module; không có giá trị `all` hoặc mặc định ngầm.

### 2.4 Authentication giữa service

Đề xuất dùng bearer token riêng giữa Web Backend và LLM Service:

~~~http
Authorization: Bearer <LLM_SERVICE_TOKEN>
~~~

Token phải được cấp từ secret store/environment của deployment, so sánh an toàn, có quy trình rotate và không được ghi log. Production chỉ expose LLM Service trên network nội bộ có TLS tại boundary phù hợp; không public endpoint trích xuất trực tiếp. `GET /health` có thể không yêu cầu token nhưng chỉ mở trong network nội bộ/health-check path.

`401` nghĩa token thiếu hoặc sai; `403` nghĩa caller đã xác thực nhưng chưa được phép gọi. Runtime LLM kiểm tra Bearer token nội bộ tại boundary của service.

### 2.5 Timeout, retry và idempotency

Web Backend sở hữu lifecycle, retry và deduplication của job. LLM Service không giữ trạng thái giữa các request.

- Deployment phải cấu hình `provider_timeout_seconds` và `request_timeout_seconds`. Request budget bao gồm mọi call của các group được yêu cầu. LLM Service không tự retry, repair hoặc fallback.
- Giá trị khởi đầu đề xuất, chưa phải SLA được phê duyệt: provider call tối đa 60 giây; toàn request tối đa 180 giây; HTTP client của Web chờ ít nhất 190 giây. Xác nhận giới hạn với Backend, gateway và job deadlines trong LLM-06.3.
- Khi budget hết, trả `504 PROVIDER_TIMEOUT` hoặc `504 REQUEST_TIMEOUT`; không trả extraction một phần dưới dạng thành công.
- Khi provider rate-limit, ánh xạ thành `503 PROVIDER_RATE_LIMIT`, kèm `Retry-After` nếu provider có thông tin an toàn để chuyển tiếp.
- Web chỉ retry lỗi transient được đánh dấu `retryable: true`, dùng exponential backoff có jitter, giới hạn theo job policy và tôn trọng `Retry-After`. Không retry lỗi input, version, payload hoặc lỗi output được đánh dấu non-retryable.
- `request_id` do Web tạo và giữ nguyên qua các lần retry của cùng một logical extraction. Đây là correlation identifier, không phải idempotency key.
- Vì LLM Service stateless, gửi lại cùng `request_id` vẫn có thể gọi provider và phát sinh chi phí lần nữa. Web phải dedupe job theo tối thiểu `meeting.id`, `transcript.revision_id`, module set và extraction config; không chạy đồng thời hai job giống nhau; không ghi kết quả trùng sau khi đã hoàn tất.
- Nếu HTTP timeout xảy ra sau khi provider đã xử lý nhưng trước khi client nhận response, kết quả lần gọi đó không thể tra lại ở LLM Service. Web có thể retry trong job policy nhưng phải chấp nhận khả năng provider xử lý hai lần.

### 2.6 Giới hạn request và transcript dài

- Giới hạn byte của body phải cấu hình theo deployment và được công bố trong mô tả OpenAPI. Vượt ngưỡng trả `413 PAYLOAD_TOO_LARGE`; client không retry nguyên payload.
- Mỗi group nhận toàn bộ transcript trong giới hạn hỗ trợ. Model-aware token budgeting, windowing theo segment và tổng hợp xuyên cửa sổ thuộc [LLM-07](./llm-service-architecture.md#6-chiến-lược-transcript-dài).
- `413 TRANSCRIPT_TOO_LONG` áp dụng cho giới hạn xử lý transcript theo contract. Giới hạn body dùng `PAYLOAD_TOO_LARGE`. Service không tự cắt transcript hoặc fallback sang windowing.
- Contract v1 không đặt giới hạn token chung. Capacity phụ thuộc model, provider và cấu hình deployment.
- Client không tự chia transcript thành các request độc lập để thay cho LLM Service: cách đó có thể làm mất deduplication, ngữ cảnh toàn cuộc họp và tính nhất quán temporal.

## 3. Request schema

### 3.1 Request mẫu đầy đủ

Xem [request bốn module](#91-request-và-response-bốn-module) để biết đầy đủ meeting context, transcript và extraction config.

### 3.2 Field definitions

#### Request metadata

| Field | Type | Bắt buộc | Ràng buộc và ý nghĩa |
|---|---|---:|---|
| `contract_version` | string | Có | Giá trị `"1.0"`; version không hỗ trợ trả `400 UNSUPPORTED_CONTRACT_VERSION`. |
| `request_id` | string | Có | Caller-generated, 1–128 ký tự; không chứa transcript hay dữ liệu cá nhân; ổn định qua retry của cùng logical job. |

#### Meeting context

| Field | Type | Bắt buộc | Ràng buộc và ý nghĩa |
|---|---|---:|---|
| `meeting.id` | string | Có | Opaque ID do Web Backend cấp, 1–128 ký tự. Không dùng làm bằng chứng nội dung. |
| `meeting.title` | string | Có | Trimmed, 1–200 ký tự; metadata từ meeting, không để model tự viết lại. |
| `meeting.anchor_date` | string/date | Có | Ngày dân sự địa phương theo `YYYY-MM-DD`; bắt buộc để resolve thời gian tương đối. Không phải thời điểm bắt đầu audio. |
| `meeting.timezone` | string | Có | Tên IANA như `Asia/Ho_Chi_Minh`; không nhận offset mơ hồ như `UTC+7`. |
| `meeting.duration_seconds` | number | Có | Finite, lớn hơn 0; thời lượng transcript gốc theo giây. |
| `meeting.participants` | array | Có | Có thể là `[]` nếu chưa có danh sách đã xác nhận. Mỗi phần tử theo bảng participant bên dưới. |

| Participant field | Type | Bắt buộc | Ràng buộc và ý nghĩa |
|---|---|---:|---|
| `id` | string | Có | ID duy nhất trong meeting, 1–128 ký tự. |
| `display_name` | string | Có | Tên đã biết từ metadata, 1–200 ký tự; không được LLM tự suy đoán. |
| `speaker_ids` | string array | Có | Mapping đã được Web xác nhận; dùng `[]` khi chưa map. Một `speaker_id` không được map sang hai participant khác nhau. |

#### Transcript

| Field | Type | Bắt buộc | Ràng buộc và ý nghĩa |
|---|---|---:|---|
| `transcript.revision_id` | string | Có | ID bất biến cho đúng revision transcript này, 1–128 ký tự. Khi sửa transcript phải tạo revision mới. |
| `transcript.language` | string | Có | BCP-47, ví dụ `vi`, `vi-VN`, `en`, `en-US`; dùng `mul` nếu transcript trộn ngôn ngữ và không có một ngôn ngữ chính. |
| `transcript.segments` | array | Có | Tối thiểu một segment có text speech; nếu rỗng hoặc chỉ có text trắng trả `422 EMPTY_TRANSCRIPT`. |
| `segments[].id` | string | Có | ID duy nhất trong revision, 1–128 ký tự; giữ nguyên khi trích xuất. |
| `segments[].start` | number | Có | Số giây tính từ đầu audio gốc, finite và `>= 0`. |
| `segments[].end` | number | Có | Số giây tính từ đầu audio gốc, finite, lớn hơn `start` và `<= duration_seconds`. |
| `segments[].speaker_id` | string hoặc null | Có | ID opaque do Audio Processing Service cấp, ổn định trong transcript revision; `null` nghĩa chưa biết/không gán được. Không đồng nghĩa với danh tính participant. |
| `segments[].text` | string | Có | Nội dung transcript đã normalize, trim và không rỗng. Đây là text evidence; giữ nguyên ý và không gửi ASR provider payload/raw audio. |

Timestamp là giây dạng số thực trên audio gốc sau khi Audio Processing Service đã cộng offset khi stitch các chunk. Segment phải được gửi theo `start` không giảm dần. Segment overlap được chấp nhận vì hai speaker có thể nói đồng thời; overlap tự nó không phải validation error. Segment ID trùng, thời gian âm, `end <= start`, `end` vượt duration hoặc thứ tự không hợp lệ trả `400 VALIDATION_ERROR`.

Speaker thiếu được biểu diễn bằng `speaker_id: null`; không được tự tạo speaker hoặc gán participant dựa trên suy đoán ngôn ngữ. Speaker chưa map nhưng có ID vẫn hợp lệ. Nếu `speaker_id` có mapping trong participant, đó là mapping do Web Backend/Audio Processing Service xác nhận, không phải suy luận của LLM.

#### Extraction configuration

| Field | Type | Bắt buộc | Ràng buộc và ý nghĩa |
|---|---|---:|---|
| `extraction.output_language` | string | Có | MVP hỗ trợ `vi` hoặc `en`; field xác định ngôn ngữ văn bản artifact, không dịch transcript gốc. |
| `extraction.requested_modules` | string array | Có | Từ 1 đến 6 giá trị duy nhất trong enum dưới đây; không cho phép mảng rỗng hoặc giá trị `all`. |

Enum module (public schema, không phải capability): `meeting_summary`, `action_items`, `decision_log`, `open_issues`, `follow_up_items`, `timeline_events`.

### 3.3 Quy tắc validation tổng quát

- Field không được khai báo trong contract bị từ chối để tránh typo âm thầm; thay đổi tương thích phải đi kèm version/schema update.
- `request_id`, meeting ID, revision ID, participant ID và segment ID không được rỗng hoặc trùng trong phạm vi được quy định.
- `speaker_id` có thể null; segment text không thể null.
- Timestamps luôn thuộc bản ghi âm gốc, không phải thời gian tương đối trong audio chunk.
- Request hợp lệ không bảo đảm nội dung extraction thành công; provider, structured output và evidence được xử lý riêng theo error contract.
- Không nhận audio bytes, file path, diarization raw response, provider-specific ASR JSON hoặc database IDs của artifact trong request.

## 4. Response schema

### 4.1 Response thành công

`200 OK` và `status: "completed"` xác nhận service đã xây dựng được **AI-generated draft** hợp lệ từ mọi group được yêu cầu. Con người xác nhận và hoàn thiện nội dung trong Application. Xem [ví dụ đầy đủ](#91-request-và-response-bốn-module).

| Field | Type | Bắt buộc | Ý nghĩa |
|---|---|---:|---|
| `contract_version` | string | Có | `"1.0"`. |
| `request_id` | string | Có | Echo đúng ID trong request. |
| `status` | string | Có | Với HTTP 200 luôn bằng `"completed"`; không có `"partial"` hoặc `"failed"` trong success body. |
| `meeting_id` | string | Có | Echo `meeting.id`. |
| `transcript_revision_id` | string | Có | Echo đúng revision đã trích xuất. |
| `requested_modules` | string array | Có | Echo đúng tập module của request, giữ thứ tự request. |
| `modules` | object | Có | Luôn có đủ sáu key module; semantics theo mục 4.2. |
| `processing` | object | Có | Metadata giúp tái lập extraction; không chứa prompt bí mật, transcript hoặc chain-of-thought. |

`processing.provider`, `model_id` và `prompt_version` là string không rỗng, mô tả thực thi thực tế. `processing.evidence_prompt_version` là key bắt buộc, kiểu string không rỗng hoặc `null`. Grouped 1+3 luôn trả `null` vì không chạy verifier. Timestamp dùng RFC 3339 UTC, `completed_at >= started_at`. `token_usage` cộng usage của các call thực tế, với `input_tokens` và `output_tokens` là số nguyên không âm. Nếu thiếu usage ở bất kỳ call đã chạy nào, cả object là `null`.

### 4.2 Module state, empty và null

| Giá trị | Ý nghĩa |
|---|---|
| Summary object | Summary được yêu cầu và có overview sử dụng được cùng nguồn Summary hợp lệ. `key_topics` có thể là `[]`. |
| List `[]` | Group đã chạy thành công và module không còn artifact được trích xuất và giữ lại, kể cả khi tất cả artifact bị loại trong cleanup. |
| List có item | Group đã chạy thành công; mỗi item thỏa schema và quy tắc source references. |
| `null` | Module không nằm trong `requested_modules`. Hai slot Post-MVP luôn null trên success. |
| Processing failure | Trả error envelope, không dùng `[]` hoặc `null` để thay thế phần thất bại. |

`[]` không chứng minh cuộc họp không có nội dung tương ứng. Review flags theo §5.8 không chặn phát hành artifact còn sử dụng được. Lỗi request, required group, Summary bắt buộc hoặc final response được xử lý theo §8.

### 4.3 Processing IDs và thứ tự

- `ACT-001`, `DEC-001`, `ISS-001`, `FLW-001`, `EVT-001` là ID hiển thị trong một response; service gán sau validation, không để model tự chọn ID.
- ID được gán sau khi sort từng module và đánh số liên tục theo đúng thứ tự item được trả về; đây không phải durable database ID. Web Backend tạo/persist ID riêng.
- `source_timestamp` là projection để hiển thị; được tính từ `start` nhỏ nhất trong `source_segment_ids` của item, format `HH:MM:SS.mmm`. Không dùng timestamp do model tự trả.
- `source_segment_ids` là định danh evidence ổn định hơn timestamp; client nên dùng ID để tìm segment rồi seek audio bằng `segments[].start`.
- Supported list artifacts được sort theo earliest own numeric source start, sau đó original index; ID gán sau validation. Timeline date/range sorting thuộc historical Post-MVP definition, không chạy trong MVP.

## 5. Quy tắc sáu business modules

Mục 5.1–5.4 mô tả bốn module MVP. Mục 5.5–5.6 lưu định nghĩa và schema Post-MVP để tham chiếu. Xem [Product Description](../product-description.md) và [D01](../llm-06/llm-06-overview.md#3-d01--product-scope). Field nullable giữ giá trị `null` khi thông tin tương ứng chưa có căn cứ.

### 5.1 Meeting Summary

**Định nghĩa:** Tóm lược mục tiêu, chủ đề và kết quả chính để người vắng mặt hiểu cuộc họp. `title`, `date`, `duration_minutes` và `participants` lấy từ request, không do model suy ra.

| Field | Type | Bắt buộc | Quy tắc |
|---|---|---:|---|
| `title` | string | Có | **Gốc**; bằng `meeting.title`. |
| `date` | date string | Có | **Gốc**; bằng `meeting.anchor_date` theo `YYYY-MM-DD`. |
| `duration_minutes` | number | Có | **Gốc**; tính từ `duration_seconds / 60`, làm tròn 2 chữ số thập phân. |
| `participants` | string array | Có | **Gốc**; danh sách `display_name` trong request theo thứ tự; `[]` nếu không có metadata. |
| `overview` | string | Có | **Gốc**; 2–3 đoạn ngắn; mọi nhận định về thảo luận/kết quả phải có evidence ở cấp summary. |
| `key_topics` | object array | Có | **Gốc**; `[]` nếu transcript có nội dung nhưng không có topic đủ rõ. |
| `key_topics[].topic` | string | Có | **Gốc**; nhãn topic không thêm facts mới. |
| `key_topics[].brief_discussion` | string | Có | **Gốc**; tóm tắt nội dung được nói, không trình bày ý kiến như quyết định. |
| `key_topics[].source_segment_ids` | string array | Có | **Proposed extension**; segment chứng minh topic. |
| `key_topics[].needs_review` | boolean | Có | **Proposed extension**; đánh dấu mâu thuẫn hoặc diễn giải chưa chắc. |
| `key_topics[].review_reasons` | string array | Có | **Proposed extension**; mã lý do theo enum ở mục 5.8; `[]` nếu không cần review. |
| `source_segment_ids` | string array | Có | **Proposed extension**; evidence cho overview. Không dùng để dẫn nguồn metadata. |
| `needs_review` | boolean | Có | **Proposed extension**; true khi overview có claim chưa chắc nhưng vẫn hữu ích để review. |
| `review_reasons` | string array | Có | **Proposed extension**; mã lý do có kiểm soát; `[]` nếu không cần review. |

Ví dụ:

~~~json
{
  "title": "Sprint planning",
  "date": "2026-10-05",
  "duration_minutes": 31.68,
  "participants": ["Alex", "Maria"],
  "overview": "Nhóm rà soát kế hoạch demo, triển khai và chất lượng diarization. Nhóm thống nhất công nghệ được nêu trong thảo luận; thời điểm deploy vẫn chỉ được xác định trong phạm vi tuần kế tiếp.",
  "key_topics": [
    {
      "topic": "Kế hoạch demo và triển khai",
      "brief_discussion": "Nhóm dự kiến demo vào thứ Sáu và deploy bản thử nghiệm trong tuần tiếp theo.",
      "source_segment_ids": ["seg-003", "seg-007"],
      "needs_review": true,
      "review_reasons": ["claim_uncertain"]
    }
  ],
  "source_segment_ids": ["seg-001", "seg-002", "seg-003", "seg-007"],
  "needs_review": false,
  "review_reasons": []
}
~~~

### 5.2 Action Items


**Định nghĩa:** Công việc cụ thể có deliverable, được cam kết và còn cần thực hiện khi cuộc họp kết thúc. Giữ điều kiện trọng yếu của cam kết. Loại đề xuất, phát biểu chỉ nêu dependency và công việc đã hoàn thành hoặc hủy khỏi pending actions. Chỉ đưa thành Action Item khi có bằng chứng cho task. Nếu task rõ nhưng owner chưa xác định, trả `owner: null` và `needs_review: true`; không coi đó là task đã phân công. Giữ null cho owner chưa được xác nhận.

| Field | Type | Bắt buộc | Quy tắc |
|---|---|---:|---|
| `id` | string | Có | **Gốc**; ID response-local `ACT-nnn`. |
| `task` | string | Có | **Gốc**; deliverable diễn đạt rõ, không thêm scope ngoài transcript. |
| `owner` | string hoặc null | Có | **Gốc**; tên participant chỉ dùng khi mapping đã xác nhận hoặc transcript nêu rõ; role chỉ khi được nói rõ. |
| `due_date` | date string hoặc null | Có | **Gốc**; projection chỉ có ngày exact; range/unresolved/không có deadline đều là null. |
| `raw_due_expression` | string hoặc null | Có | **Proposed extension**; cụm từ gốc về hạn; null nếu không nói deadline. |
| `due_date_resolution` | TemporalResolution hoặc null | Có | **Proposed extension**; null nếu không có biểu thức thời gian; nếu có nhưng không rõ thì status `unresolved`. |
| `priority` | `High`, `Medium`, `Low` hoặc null | Có | **Gốc**; null nếu transcript không nêu hoặc không có business rule đã duyệt. |
| `source_timestamp` | string | Có | **Gốc**; tính từ segment evidence, không lấy từ model. |
| `context` | string hoặc null | Có | **Gốc**; câu giải thích ngắn, có evidence; null nếu không thêm được context. |
| `source_segment_ids` | string array | Có | **Proposed extension**; Dẫn nguồn cho task và owner nếu owner có giá trị; có thể gồm nhiều segment. |
| `needs_review` | boolean | Có | **Proposed extension**; true nếu owner, hạn hoặc evidence cần xác nhận. |
| `review_reasons` | string array | Có | **Proposed extension**; mã lý do có kiểm soát. |

Không tự suy luận owner từ người đang phát biểu trừ khi participant-speaker mapping đã được xác nhận; “tôi” chỉ ánh xạ được qua mapping đó. Không gán priority từ ngữ khí, chức danh hoặc thời hạn. Nếu không có due expression, `raw_due_expression`, `due_date` và `due_date_resolution` đều null; nếu có expression nhưng mơ hồ, raw expression và resolution vẫn được giữ.

Ví dụ:

~~~json
[
  {
    "id": "ACT-001",
    "task": "Hoàn thiện bản OpenAPI",
    "owner": "Alex",
    "due_date": "2026-10-09",
    "raw_due_expression": "thứ Sáu này",
    "due_date_resolution": {
      "status": "exact_date",
      "resolved_date": "2026-10-09",
      "start_date": null,
      "end_date": null,
      "needs_review": false,
      "source_segment_ids": ["seg-001"]
    },
    "priority": null,
    "source_timestamp": "00:14:12.000",
    "context": null,
    "source_segment_ids": ["seg-001"],
    "needs_review": false,
    "review_reasons": []
  }
]
~~~

### 5.3 Decision Log

**Định nghĩa:** Lựa chọn đã được chốt, còn hiệu lực trong phạm vi tương ứng, có bằng chứng về authority hoặc consensus. Prompt giữ điều kiện trọng yếu và loại proposal hoặc quyết định đã bị thay thế.

| Field | Type | Bắt buộc | Quy tắc |
|---|---|---:|---|
| `id` | string | Có | **Gốc**; ID response-local `DEC-nnn`. |
| `decision` | string | Có | **Gốc**; diễn đạt lựa chọn đã chốt. |
| `rationale` | string hoặc null | Có | **Gốc**; chỉ ghi lý do đã được nói; null nếu không có. |
| `alternatives_considered` | string hoặc null | Có | **Gốc**; các lựa chọn thực sự được nhắc; null nếu không có. |
| `source_timestamp` | string | Có | **Gốc**; tính từ evidence. |
| `source_segment_ids` | string array | Có | **Proposed extension**; Dẫn nguồn cho quyết định đã chốt; prompt chỉ chọn nguồn phù hợp với lifecycle của quyết định. |
| `needs_review` | boolean | Có | **Proposed extension**; Cảnh báo theo §5.8. |
| `review_reasons` | string array | Có | **Proposed extension**; mã lý do có kiểm soát. |

Ví dụ:

~~~json
[
  {
    "id": "DEC-001",
    "decision": "Dùng whisper-1 cho bản MVP",
    "rationale": "Có timestamp và nhóm cho rằng triển khai nhanh hơn.",
    "alternatives_considered": null,
    "source_timestamp": "00:14:18.000",
    "source_segment_ids": ["seg-002"],
    "needs_review": false,
    "review_reasons": []
  }
]
~~~

### 5.4 Open Issues / Unresolved Questions

**Định nghĩa:** Câu hỏi, blocker hoặc bất đồng có ý nghĩa và còn chưa giải quyết ở cuối cuộc họp. Assignment không tự đóng issue; một Action có commitment độc lập để xử lý issue có thể cùng xuất hiện với issue còn mở, nếu từng artifact có evidence riêng. Follow-up artifact không thuộc MVP.

| Field | Type | Bắt buộc | Quy tắc |
|---|---|---:|---|
| `id` | string | Có | **Gốc**; ID response-local `ISS-nnn`. |
| `issue_or_question` | string | Có | **Gốc**; nêu rõ điều chưa biết/thiếu. |
| `raised_by` | string hoặc null | Có | **Gốc**; participant/role chỉ khi mapping hoặc lời nói xác nhận; nếu không rõ là null. |
| `blocker_severity` | `High`, `Medium`, `Low` hoặc null | Có | **Gốc**; null nếu severity không có evidence rõ ràng. |
| `status` | string | Có | **Gốc**; luôn `"Unresolved"` trong module này. |
| `source_timestamp` | string | Có | **Gốc**; tính từ evidence. |
| `source_segment_ids` | string array | Có | **Proposed extension**; hỗ trợ kiểm chứng câu hỏi/bất đồng. |
| `needs_review` | boolean | Có | **Proposed extension**; Cảnh báo theo §5.8. |
| `review_reasons` | string array | Có | **Proposed extension**. |

Ví dụ:

~~~json
[
  {
    "id": "ISS-001",
    "issue_or_question": "Chưa xác định diarization xử lý hai người nói đồng thời như thế nào.",
    "raised_by": "Alex",
    "blocker_severity": null,
    "status": "Unresolved",
    "source_timestamp": "00:18:40.000",
    "source_segment_ids": ["seg-005"],
    "needs_review": false,
    "review_reasons": []
  }
]
~~~

### 5.5 Follow-up Items

> **Deferred — Post-MVP.** Public model retained for Post-MVP reference. LLM-06 rejects requests for this module.

**Định nghĩa:** Bước điều phối, kiểm tra lại hoặc checkpoint đã được xác lập và còn hiệu lực. Follow-up theo dõi tiến độ hoặc phụ thuộc; Action Item là cam kết có deliverable. Hai artifact chỉ cùng xuất hiện khi mỗi bên đủ điều kiện riêng.

| Field | Type | Bắt buộc | Quy tắc |
|---|---|---:|---|
| `id` | string | Có | **Gốc**; ID response-local `FLW-nnn`. |
| `item` | string | Có | **Gốc**; hành động theo dõi/điểm cần quay lại. |
| `responsible_party` | string hoặc null | Có | **Gốc**; chỉ nếu được xác định; nếu không là null. |
| `target_trigger_or_date` | string hoặc null | Có | **Gốc**; biểu thức/trigger gốc như “sau khi có bộ dữ liệu”; null nếu không nêu. |
| `target_temporal_resolution` | TemporalResolution hoặc null | Có | **Proposed extension**; Historical deferred definition: chỉ dùng cho expression thuộc chính checkpoint theo D06; target thiếu hoặc thuần dependency giữ resolution null. |
| `source_timestamp` | string | Có | **Gốc**; tính từ evidence. |
| `source_segment_ids` | string array | Có | **Proposed extension**. |
| `needs_review` | boolean | Có | **Proposed extension**; true khi owner, trigger hoặc ngày còn cần xác nhận. |
| `review_reasons` | string array | Có | **Proposed extension**. |

Ví dụ:

~~~json
[
  {
    "id": "FLW-001",
    "item": "Kiểm tra lại độ chính xác diarization sau khi có bộ dữ liệu.",
    "responsible_party": null,
    "target_trigger_or_date": "Tuần sau, sau khi có bộ dữ liệu",
    "target_temporal_resolution": {
      "status": "date_range",
      "resolved_date": null,
      "start_date": "2026-10-12",
      "end_date": "2026-10-18",
      "needs_review": true,
      "source_segment_ids": ["seg-006"]
    },
    "source_timestamp": "00:19:10.000",
    "source_segment_ids": ["seg-006"],
    "needs_review": true,
    "review_reasons": ["owner_unconfirmed", "date_range_needs_confirmation"]
  }
]
~~~

### 5.6 Timeline / Event Extraction

> **Deferred — Post-MVP.** Public model and historical definition/example retained. Project Timeline extraction and sorting deferred; source/transcript timeline and timestamps remain.

**Định nghĩa:** Milestone, demo, release, deadline hoặc event dự án được nói trong cuộc họp. Không phải timeline playback/runtime của audio. Không tạo event chỉ từ metadata meeting; nội dung phải được nói và có source segment hợp lệ.

| Field | Type | Bắt buộc | Quy tắc |
|---|---|---:|---|
| `id` | string | Có | **Gốc**; ID response-local `EVT-nnn`. |
| `event` | string | Có | **Gốc**; tên event ngắn, không thêm chi tiết. |
| `resolved_date` | date string hoặc null | Có | **Gốc**; chỉ có khi resolution là `exact_date`; null với range/unresolved/không dùng được. |
| `event_type` | string | Có | **Gốc**; **proposed extension** enum `milestone`, `deadline`, `demo`, `release`, `review`, `other`. |
| `raw_statement` | string | Có | **Gốc**; đoạn phát biểu nguyên văn liên quan đến event. |
| `temporal_resolution` | TemporalResolution | Có | **Proposed extension**; trạng thái ngày exact/range/unresolved. |
| `source_timestamp` | string | Có | **Gốc**; tính từ evidence. |
| `source_segment_ids` | string array | Có | **Proposed extension**. |
| `needs_review` | boolean | Có | **Proposed extension**; true với range hoặc unresolved khi event và temporal evidence bắt buộc vẫn đủ điều kiện phát hành. |
| `review_reasons` | string array | Có | **Proposed extension**. |

Ví dụ:

~~~json
[
  {
    "id": "EVT-001",
    "event": "Deploy bản thử nghiệm",
    "resolved_date": null,
    "event_type": "milestone",
    "raw_statement": "Tuần sau deploy bản thử nghiệm.",
    "temporal_resolution": {
      "status": "date_range",
      "resolved_date": null,
      "start_date": "2026-10-12",
      "end_date": "2026-10-18",
      "needs_review": true,
      "source_segment_ids": ["seg-003"]
    },
    "source_timestamp": "00:15:00.000",
    "source_segment_ids": ["seg-003"],
    "needs_review": true,
    "review_reasons": ["date_range_needs_confirmation"]
  }
]
~~~

### 5.7 TemporalResolution dùng chung

`TemporalResolution` là public schema dùng trong Action Items, Follow-ups và Timeline Events; raw fields tương ứng `raw_due_expression`, `target_trigger_or_date`, `raw_statement`. LLM-06 chỉ xử lý Action temporal. Public models của hai module deferred được giữ lại.

| Field | Type | Bắt buộc | Ý nghĩa |
|---|---|---:|---|
| `status` | string | Có | Một trong `exact_date`, `date_range`, `unresolved`. |
| `resolved_date` | date string hoặc null | Có | Ngày exact theo `YYYY-MM-DD`, chỉ có với `exact_date`. |
| `start_date` | date string hoặc null | Có | Đầu khoảng bao gồm cả ngày bắt đầu, chỉ có với `date_range`. |
| `end_date` | date string hoặc null | Có | Cuối khoảng bao gồm cả ngày kết thúc, chỉ có với `date_range`. |
| `needs_review` | boolean | Có | false chỉ khi ngày exact đã được resolve rõ; true với range/unresolved để UI không trình bày thành deadline giả. |
| `source_segment_ids` | string array | Có | Evidence của biểu thức thời gian; là subset của source IDs ở artifact. |

Invariant:

- `exact_date`: `resolved_date` có giá trị; `start_date` và `end_date` null; `needs_review` false.
- `date_range`: `resolved_date` null; cả `start_date` và `end_date` có giá trị, `start_date <= end_date`; `needs_review` true.
- `unresolved`: tất cả ngày null; `needs_review` true.
- Nếu không có biểu thức thời gian, resolution object null; không tạo object `unresolved` thay cho việc không có deadline.
- `due_date` bằng `due_date_resolution.resolved_date` chỉ ở trạng thái exact; các trạng thái khác là null.
- IDs temporal là evidence subset, không được tạo từ segment ngoài request.

### 5.8 Review flags

`needs_review` bằng `bool(review_reasons)`; reasons không trùng và giữ thứ tự nhất quán. Các artifact, Summary và key topics có thể mang cảnh báo theo field tương ứng. `needs_review: false` chỉ cho biết không phát hiện cảnh báo cụ thể. Người dùng có thể review hoặc sửa mọi artifact.

| `review_reasons` | Điều kiện |
|---|---|
| `owner_unconfirmed` | Action owner chưa xác định hoặc mapping cần thiết chưa xác nhận. |
| `date_range_needs_confirmation` | Deadline resolve thành khoảng ngày. |
| `temporal_unresolved` | Deadline expression chưa resolve được hoặc bị loại vì temporal evidence không hợp lệ. |
| `evidence_unverified` | Có lỗi source/evidence xác định được, ví dụ đã bỏ unknown source và còn nguồn hợp lệ. |
| `conflicting_statements` | Model trả internal hint `conflict`. |
| `speaker_unmapped` | Thiếu speaker mapping cần thiết cho attribution. |
| `claim_uncertain` | Model trả internal hint `uncertain`. |

`review_hints` và temporal eligibility metadata chỉ dùng nội bộ. Các quy tắc nghiệp vụ về commitment, lifecycle, factual support và ambiguity thuộc extraction prompt và evaluation. Python kiểm tra cấu trúc và thực hiện cleanup theo §7. Con người kiểm tra ngữ nghĩa ở bước review.

## 6. Temporal resolution

### 6.1 Nguồn ngày và timezone

- Khi expression tham chiếu ngày họp, dùng `meeting.anchor_date`. Không dùng clock của server, container hoặc provider để thay mốc họp.
- `anchor_date` là ngày dân sự địa phương của cuộc họp, không có giờ.
- Calendar arithmetic thực hiện trên ngày địa phương theo `meeting.timezone` (IANA). Không đổi timezone của transcript timestamps; chúng là số giây từ đầu audio.
- `timezone` bắt buộc để diễn giải mốc ngày/giờ và đổi sang datetime ở lớp khác. v1 chỉ trả ngày; không tự tạo giờ trong ngày khi transcript không nêu.
- Nếu timezone không hợp lệ hoặc thiếu anchor date, request bị từ chối trước LLM.

### 6.2 Quy tắc resolve v1

LLM trích raw deadline expression, source IDs và context/reference/orientation cần thiết. Python giữ grammar hữu hạn, raw-span checks và calendar arithmetic của [Temporal Policy v2](spec/temporal-resolution-v1.md). Eligibility ở mục này thay thế yêu cầu verified context trong tài liệu lịch sử đối với runtime LLM-06:

1. Raw expression phải xuất hiện theo raw-span policy trong text được dẫn. Temporal source IDs còn hợp lệ phải là subset của nguồn artifact trong đúng revision.
2. Ngày hoặc range tuyệt đối cần đủ thành phần theo grammar và lịch. Expression tương đối cần reference phù hợp, orientation rõ và meeting anchor/timezone đáng tin cậy khi tham chiếu cuộc họp.
3. Expression phụ thuộc context chỉ resolve khi có đủ dữ liệu và nguồn trực tiếp. Không tự điền tháng/năm, dùng clock hệ thống hoặc giả lập kết quả từ verifier.
4. Deadline có bất định hoặc mâu thuẫn chưa giải quyết, kể cả khi không thể tách chắc chắn bất định deadline khỏi bất định khác, giữ `unresolved` nếu raw expression còn có nguồn.

| Điều kiện | Kết quả |
|---|---|
| Không nêu deadline | Cả `raw_due_expression`, `due_date`, `due_date_resolution` là `null`. Không thêm `temporal_unresolved` chỉ vì thiếu deadline. |
| Đủ điều kiện calendar | `exact_date` hoặc `date_range`; range giữ cả hai đầu inclusive, `due_date: null` và cảnh báo. |
| Context thiếu, reference mơ hồ, grammar không hỗ trợ, ngày không hợp lệ, conflict hoặc dependency-only deadline trên một Action hợp lệ | Giữ raw expression có nguồn, `unresolved`, ngày null và cảnh báo. |
| Raw span không có trong cited text hoặc không còn temporal source hợp lệ | Xóa các field deadline không có căn cứ về `null`, giữ Action còn hợp lệ và gắn `temporal_unresolved`. |

Với anchor `2026-10-05` và reference hợp lệ, “thứ Sáu này” ra `2026-10-09`, “tuần sau” ra `2026-10-12`–`2026-10-18`, “cuối tháng” ra `2026-10-27`–`2026-10-31`. “Ngày 12” thiếu tháng/năm hoặc “sau khi khách hàng phản hồi” giữ unresolved nếu raw expression có nguồn. Giữ canonical temporal regression áp dụng cho Actions (gồm N09 Action); N09 Follow-up và X13 deferred.

## 7. Source grounding

### 7.1 Ràng buộc evidence

- Internal parser kiểm tra JSON, required fields, types, enums, module shape và requested mask. Chỉ nới điều kiện có cleanup xác định được, như source list trống/trùng và required content trắng ở list artifact hoặc key topic. Không coercion hoặc JSON repair.
- Index nguồn theo đúng revision. Bỏ unknown source IDs, loại ID trùng và sắp theo `start`, rồi transcript order nếu cùng thời điểm. Nếu còn nguồn sau khi bỏ unknown ID, giữ artifact sử dụng được và gắn `evidence_unverified`. Không tự gán nguồn thay thế.
- Bỏ riêng list artifact hoặc key topic có required content trắng hoặc hết nguồn hợp lệ. Summary được yêu cầu phải còn overview và nguồn Summary hợp lệ; nếu thiếu, request thất bại.
- Loại trùng chính xác trong từng module sau normalization, trước khi gán public IDs. So sánh toàn bộ dữ liệu candidate liên quan, gồm nội dung, sources, temporal context và review hints. Giữ các item khác owner, deadline, nguồn hoặc nội dung.
- Final source lists phải có ID hợp lệ, duy nhất và đúng thứ tự. Tính `source_timestamp` của artifact từ nguồn còn lại theo §4.3. Temporal source IDs là subset của artifact sources.
- Source reference xác nhận segment tồn tại. Speaker attribution cần mapping xác nhận hoặc danh tính nêu rõ trong transcript; nhãn speaker riêng lẻ chỉ là nhãn kỹ thuật.

### 7.2 Click-to-play

Web Backend lưu nguyên segments theo transcript revision. UI nhận `source_segment_ids`, tìm segment tương ứng trong đúng revision, rồi seek audio gốc tới `segments[].start`. Không seek theo timestamp do model tự tạo, không dùng offset cục bộ chunk, không dùng ID từ meeting khác. Nếu revision hiện tại khác `transcript_revision_id` trong response, Web không được gắn evidence cũ vào transcript/audio mới.

## 8. Error contract

Mọi lỗi dùng cùng envelope. `request_id` bằng ID đã parse được hoặc null nếu body không có ID hợp lệ; response nên lặp ID an toàn trong log/header correlation. `errors` chứa zero hoặc nhiều field issues; không trả raw provider body, API key, prompt nội bộ, transcript, stack trace hoặc SQL.

~~~json
{
  "statusCode": 400,
  "code": "VALIDATION_ERROR",
  "message": "Yêu cầu trích xuất không hợp lệ.",
  "request_id": "req-invalid-01",
  "retryable": false,
  "retry_after_seconds": null,
  "errors": [
    {
      "path": "meeting.anchor_date",
      "code": "FIELD_REQUIRED",
      "message": "Trường này là bắt buộc."
    }
  ]
}
~~~

| HTTP | Error code | Khi nào | Retry policy |
|---:|---|---|---|
| 400 | `VALIDATION_ERROR` | JSON/schema/type, enum, timestamp, ID, timezone, field constraint hoặc capability mask không hợp lệ. | Không retry nguyên request; caller sửa input. |
| 400 | `UNSUPPORTED_CONTRACT_VERSION` | `contract_version` không hỗ trợ. | Không retry; client phải dùng version được hỗ trợ. |
| 401 | `AUTHENTICATION_REQUIRED` | Token thiếu/sai. | Không tự retry; sửa secret/config. |
| 403 | `SERVICE_FORBIDDEN` | Caller hợp lệ nhưng không được phép. | Không retry. |
| 413 | `PAYLOAD_TOO_LARGE` | Body vượt byte limit deployment. | Không retry payload nguyên; xử lý theo giới hạn contract. |
| 413 | `TRANSCRIPT_TOO_LONG` | Token/context/request budget vượt giới hạn áp dụng. | Không retry nguyên request; Web báo lỗi hoặc yêu cầu workflow xử lý lại theo policy. |
| 422 | `EMPTY_TRANSCRIPT` | Không có segment hoặc tất cả text rỗng/whitespace; bao gồm transcript không có speech text dùng được. | Không retry; yêu cầu transcript hợp lệ. |
| 429 | `CAPACITY_LIMIT` | LLM Service đang giới hạn concurrency/rate nội bộ. | Có thể retry sau `Retry-After`; exponential backoff có jitter và giới hạn job. |
| 502 | `PROVIDER_FAILURE` | Provider lỗi hoặc trả lỗi không dùng được. | Retry chỉ khi error được phân loại transient; tối đa theo Web job policy. |
| 502 | `INVALID_STRUCTURED_OUTPUT` | Provider không tạo structured output hợp lệ. | Mặc định không tự retry; retry một lần chỉ khi job policy cho phép và chấp nhận chi phí lặp. |
| 503 | `PROVIDER_RATE_LIMIT` | Provider rate-limit; không expose quota detail/headers nhạy cảm. | Retry khi có `Retry-After`, tối đa theo Web job policy. |
| 503 | `PROVIDER_CONFIGURATION_ERROR` | Provider credential/config không hợp lệ hoặc thiếu. | Không retry cho đến khi cấu hình được sửa. |
| 504 | `PROVIDER_TIMEOUT` | Provider call vượt giới hạn. | Có thể retry có giới hạn nếu job còn active; kết quả lần gọi có thể không biết nên có thể phát sinh chi phí lặp. |
| 504 | `REQUEST_TIMEOUT` | Tổng request budget hết. | Retry có giới hạn theo Web job policy; không tự tạo background job tại LLM Service. |
| 500 | `INTERNAL_ERROR` | Lỗi nội bộ không phân loại được. | Chỉ retry có giới hạn nếu server đánh dấu `retryable: true`; không gửi stack trace. |

`retryable` và `retry_after_seconds` là các field để Web quyết định thống nhất; không thay cho HTTP status. Với lỗi provider không xác định được transient/permanent, mặc định `retryable: false`. LLM Service không trả `200` có status `failed`. Required group lỗi, candidate sai cấu trúc, Summary bắt buộc không còn hợp lệ, hoặc lỗi nội bộ/final invariant không thể xây dựng response hợp lệ đều trả error envelope. Dùng error mapping hiện có cho lỗi structured output hoặc lỗi xử lý nội bộ. `UNVERIFIED_EVIDENCE` thuộc baseline verifier lịch sử. LLM-06 không dùng lỗi đó để từ chối draft vì nội dung bất định hoặc list rỗng sau cleanup.

## 9. Contract examples

Các ví dụ synthetic minh họa contract mục tiêu. Ví dụ runtime trước revision có trong [tài liệu baseline LLM-05](../llm-05/llm-05-overview.md) và bản contract tại tag `llm-05-experimental-baseline`.

### 9.1 Request và response bốn module

~~~json
{
  "contract_version": "1.0",
  "request_id": "req-four-module-demo",
  "meeting": {
    "id": "meeting-four",
    "title": "MVP planning",
    "anchor_date": "2026-10-05",
    "timezone": "Asia/Ho_Chi_Minh",
    "duration_seconds": 60,
    "participants": [
      {
        "id": "participant-alex",
        "display_name": "Alex",
        "speaker_ids": [
          "speaker_1"
        ]
      },
      {
        "id": "participant-maria",
        "display_name": "Maria",
        "speaker_ids": [
          "speaker_2"
        ]
      }
    ]
  },
  "transcript": {
    "revision_id": "transcript-r1",
    "language": "vi-VN",
    "segments": [
      {
        "id": "seg-001",
        "start": 1,
        "end": 9,
        "speaker_id": "speaker_1",
        "text": "Tôi cam kết hoàn thành bản OpenAPI vào thứ Sáu này."
      },
      {
        "id": "seg-002",
        "start": 10,
        "end": 18,
        "speaker_id": "speaker_2",
        "text": "Cả nhóm thống nhất dùng PostgreSQL cho MVP."
      },
      {
        "id": "seg-003",
        "start": 20,
        "end": 30,
        "speaker_id": "speaker_1",
        "text": "Nguyên nhân lỗi timeout vẫn chưa được xác định."
      }
    ]
  },
  "extraction": {
    "output_language": "vi",
    "requested_modules": [
      "meeting_summary",
      "action_items",
      "decision_log",
      "open_issues"
    ]
  }
}
~~~

~~~json
{
  "contract_version": "1.0",
  "request_id": "req-four-module-demo",
  "status": "completed",
  "meeting_id": "meeting-four",
  "transcript_revision_id": "transcript-r1",
  "requested_modules": [
    "meeting_summary",
    "action_items",
    "decision_log",
    "open_issues"
  ],
  "modules": {
    "meeting_summary": {
      "title": "MVP planning",
      "date": "2026-10-05",
      "duration_minutes": 1,
      "participants": [
        "Alex",
        "Maria"
      ],
      "overview": "Alex cam kết hoàn thành bản OpenAPI vào thứ Sáu này. Nhóm thống nhất dùng PostgreSQL cho MVP; nguyên nhân lỗi timeout chưa được xác định.",
      "key_topics": [],
      "source_segment_ids": [
        "seg-001",
        "seg-002",
        "seg-003"
      ],
      "needs_review": false,
      "review_reasons": []
    },
    "action_items": [
      {
        "id": "ACT-001",
        "task": "Hoàn thành bản OpenAPI",
        "owner": "Alex",
        "due_date": "2026-10-09",
        "raw_due_expression": "thứ Sáu này",
        "due_date_resolution": {
          "status": "exact_date",
          "resolved_date": "2026-10-09",
          "start_date": null,
          "end_date": null,
          "needs_review": false,
          "source_segment_ids": [
            "seg-001"
          ]
        },
        "priority": null,
        "source_timestamp": "00:00:01.000",
        "context": null,
        "source_segment_ids": [
          "seg-001"
        ],
        "needs_review": false,
        "review_reasons": []
      }
    ],
    "decision_log": [
      {
        "id": "DEC-001",
        "decision": "Dùng PostgreSQL cho MVP",
        "rationale": null,
        "alternatives_considered": null,
        "source_timestamp": "00:00:10.000",
        "source_segment_ids": [
          "seg-002"
        ],
        "needs_review": false,
        "review_reasons": []
      }
    ],
    "open_issues": [
      {
        "id": "ISS-001",
        "issue_or_question": "Nguyên nhân lỗi timeout chưa được xác định.",
        "raised_by": "Alex",
        "blocker_severity": null,
        "status": "Unresolved",
        "source_timestamp": "00:00:20.000",
        "source_segment_ids": [
          "seg-003"
        ],
        "needs_review": false,
        "review_reasons": []
      }
    ],
    "follow_up_items": null,
    "timeline_events": null
  },
  "processing": {
    "provider": "example-provider",
    "model_id": "example-model",
    "prompt_version": "example-grouped-1plus3",
    "evidence_prompt_version": null,
    "started_at": "2026-10-05T09:00:00Z",
    "completed_at": "2026-10-05T09:00:03Z",
    "token_usage": null
  }
}
~~~

### 9.2 Danh sách rỗng

Ba list module đã chạy và không còn artifact được giữ lại. Response có cùng shape nếu một list trở thành rỗng sau cleanup nguồn hoặc required content.

~~~json
{
  "contract_version": "1.0",
  "request_id": "req-four-empty",
  "meeting": {
    "id": "meeting-44",
    "title": "Status review",
    "anchor_date": "2026-10-05",
    "timezone": "Asia/Ho_Chi_Minh",
    "duration_seconds": 20,
    "participants": []
  },
  "transcript": {
    "revision_id": "transcript-r1",
    "language": "vi",
    "segments": [
      {
        "id": "seg-e1",
        "start": 1,
        "end": 7,
        "speaker_id": null,
        "text": "Hôm nay chỉ giới thiệu mục đích buổi gặp, không giao công việc, không chốt quyết định và không nêu vấn đề cần giải quyết."
      }
    ]
  },
  "extraction": {
    "output_language": "vi",
    "requested_modules": [
      "meeting_summary",
      "action_items",
      "decision_log",
      "open_issues"
    ]
  }
}
~~~

~~~json
{
  "contract_version": "1.0",
  "request_id": "req-four-empty",
  "status": "completed",
  "meeting_id": "meeting-44",
  "transcript_revision_id": "transcript-r1",
  "requested_modules": [
    "meeting_summary",
    "action_items",
    "decision_log",
    "open_issues"
  ],
  "modules": {
    "meeting_summary": {
      "title": "Status review",
      "date": "2026-10-05",
      "duration_minutes": 0.33,
      "participants": [],
      "overview": "Buổi gặp giới thiệu mục đích cuộc họp; không giao công việc, chốt quyết định hay nêu vấn đề cần giải quyết.",
      "key_topics": [],
      "source_segment_ids": [
        "seg-e1"
      ],
      "needs_review": false,
      "review_reasons": []
    },
    "action_items": [],
    "decision_log": [],
    "open_issues": [],
    "follow_up_items": null,
    "timeline_events": null
  },
  "processing": {
    "provider": "example-provider",
    "model_id": "example-model",
    "prompt_version": "example-grouped-1plus3",
    "evidence_prompt_version": null,
    "started_at": "2026-10-05T09:00:00Z",
    "completed_at": "2026-10-05T09:00:03Z",
    "token_usage": null
  }
}
~~~

### 9.3 Capability không hỗ trợ

Thay `request_id` thành `req-four-deferred` và `extraction.requested_modules` thành `["meeting_summary", "follow_up_items"]` trong request ở §9.1. Preflight từ chối toàn bộ request trước khi gọi provider.

~~~json
{
  "statusCode": 400,
  "code": "VALIDATION_ERROR",
  "message": "Yêu cầu trích xuất không hợp lệ.",
  "request_id": "req-four-deferred",
  "retryable": false,
  "retry_after_seconds": null,
  "errors": []
}
~~~

### 9.4 Request không hợp lệ

Ví dụ request thiếu `meeting.anchor_date` phải bị từ chối trước khi gọi provider:

~~~json
{
  "statusCode": 400,
  "code": "VALIDATION_ERROR",
  "message": "Yêu cầu trích xuất không hợp lệ.",
  "request_id": "req-invalid-01",
  "retryable": false,
  "retry_after_seconds": null,
  "errors": [
    {
      "path": "meeting.anchor_date",
      "code": "FIELD_REQUIRED",
      "message": "Trường này là bắt buộc."
    }
  ]
}
~~~

### 9.5 Lỗi provider

~~~json
{
  "statusCode": 503,
  "code": "PROVIDER_RATE_LIMIT",
  "message": "LLM provider tạm thời giới hạn request.",
  "request_id": "req-20261005-001",
  "retryable": true,
  "retry_after_seconds": 15,
  "errors": []
}
~~~

## 10. Contract test cases và acceptance criteria

Dùng fixtures và fake provider để kiểm tra API/schema. Live evaluation thuộc LLM-06.3 và gồm dữ liệu, model/config, chi phí và giới hạn khi được cấp quyền.

- `GET /health` trả đúng service name/version và không gọi provider.
- `GET /openapi.json` thể hiện request, response và error schemas hiện tại.
- Kiểm tra cả 15 supported masks. Thành công dùng 1 call cho một group hoặc 2 calls cho cả hai. 48 mask còn lại của enum sáu module bị từ chối trước generation.
- Request Summary + Actions chỉ trích xuất hai module; bốn module còn lại null; kết quả rỗng hợp lệ cho list module là `[]` (§4.2).
- Kiểm tra cleanup artifact/topic, exact duplicates, list rỗng sau cleanup, review flags và nullable verifier metadata. Required group lỗi, Summary thiếu overview/nguồn, hoặc final response không hợp lệ phải trả lỗi.
- `contract_version` không hỗ trợ, module enum sai/trùng, required field thiếu, timezone sai và unknown field trả `400`.
- `segments: []`, text trắng hoặc không có text speech dùng được trả `422 EMPTY_TRANSCRIPT`.
- `segment.id` trùng, timestamp âm, `end <= start`, segment ngoài duration, hoặc start đảo thứ tự trả `400`.
- Overlap hợp lệ giữa hai segment được nhận; `speaker_id: null` được nhận và không bị tự gán.
- Participant-speaker mapping trùng một speaker sang hai người bị từ chối.
- Byte limit trả `413 PAYLOAD_TOO_LARGE`; transcript vượt token budget áp dụng trả `413 TRANSCRIPT_TOO_LONG`.
- `anchor_date=2026-10-05`: “thứ Sáu này” → `2026-10-09`; “tuần sau” → `2026-10-12` đến `2026-10-18`; “cuối tháng” → `2026-10-27` đến `2026-10-31`.
- Ngày tháng/năm, năm nhuận, timezone địa phương và biểu thức mơ hồ được test; không test nào phụ thuộc ngày hệ thống.
- Exact temporal state có đúng một `resolved_date`; range có đủ hai đầu và không có `resolved_date`; unresolved không có ngày.
- `source_segment_ids` không tồn tại/khác revision, source timestamp không khớp segment start phải được xử lý đúng §7; temporal evidence lỗi hạ cấp theo §6.
- `needs_review` phải nhất quán với `review_reasons`; provider không được ghi stack trace/API key vào envelope.
- Provider timeout/rate-limit/structured output lỗi ánh xạ đúng status, code, retry flag và `Retry-After`; không trả 200 một phần.
- Retry giữ `request_id`; test Web Backend chứng minh dedupe theo meeting/revision/module/config thay vì dựa vào LLM Service.
- Full JSON examples trong tài liệu phải parse được bằng JSON parser và khớp field tables.

Acceptance cho contract v1: ba service có thể xây fixture tương thích; mọi artifact có source IDs kiểm tra được; relative date giữ đúng độ chính xác; module chưa yêu cầu có null, module chạy không có item có []; processing failure luôn là non-2xx error envelope.

## 11. Open questions và mâu thuẫn cần thống nhất

| Vấn đề | Quan sát từ repository/tài liệu | Cách xử lý đề xuất trong contract | Cần nhóm chốt |
|---|---|---|---|
| Meeting date examples | Anchor `2026-10-05`, expression Thứ Sáu đủ điều kiện. | `2026-10-09`, theo Temporal Policy v2. | Đã chốt. |
| “Tuần sau” | Feature Overview từng gợi ý ngày đầu tuần. | ISO week thứ Hai–Chủ nhật và giữ range. | Đã chốt. |
| “Cuối tháng” | Tài liệu gốc minh họa ngày cuối tháng. | Năm ngày cuối tháng inclusive, cần review. | Đã chốt. |
| Meeting anchor trong Timeline | Anchor thuộc meeting metadata. | D05 historical Timeline definition deferred; không tạo artifact từ metadata. UI có thể hiển thị anchor riêng. | Post-MVP Timeline; source playback giữ nguyên. |
| Owner của Action Item | Task/deliverable phải có evidence. | Owner không xác nhận giữ `null` và `needs_review`. | Đã chốt. |
| Error conventions | App API và LLM Service có contract riêng. | Giữ error envelope v1; mapping client thuộc [Meeting API](../api-contract.md) và tích hợp Backend. | Mapping tích hợp kiểm tra ở App. |
| Metadata được lưu | Backend sở hữu meeting, transcript revision và persistence. | Backend cung cấp đầy đủ context; LLM xử lý revision đã gửi. | Persistence bốn module MVP thuộc Backend; đồng bộ contract trong LLM-06.2. |
| Provider, timeout và limits | Provider/model và timeout có cấu hình ở runtime; D13 có giá trị ban đầu cho evaluation LLM-05. | Giữ giới hạn theo runtime/deployment; các giá trị evaluation không phải SLA. | Capacity và cấu hình staging cần xác minh riêng. |
| Service authentication và data retention | LLM runtime kiểm tra Bearer token. | Giữ auth nội bộ; chính sách retention và region thuộc quyết định dữ liệu/deployment. | Xác nhận trước khi dùng transcript thật. |
