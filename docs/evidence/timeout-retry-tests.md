# Evidence: Timeout & Retry Tests (Kiểm thử giới hạn thời gian và phục hồi lỗi)

Tài liệu này chứng minh cấu hình phân tầng timeout, cơ chế retry/backoff có giới hạn, bảo toàn idempotency và khả năng phục hồi sau lỗi/khởi động lại xuyên suốt 3 ranh giới dịch vụ (`App API ↔ Audio Service`, `App API ↔ LLM Service`, `Service ↔ Provider ngoài`) trên nhánh `main` tại commit `bf656ec`.

## 1. Tổng hợp kết quả chạy kiểm thử trên `bf656ec`

Tất cả các suite dưới đây đã được chạy lại trực tiếp ngày **2026-12-24** trên commit `bf656ec`:

| Suite                               | Lệnh thực thi                                                                                                                                        | Kết quả            | Thời gian |
| ----------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------ | --------: |
| App API HTTP & worker tests         | `pnpm --filter @meeting-minutes/api test:http`                                                                                                       | **90 / 90 pass**   |    69.23s |
| Audio unit & provider retry tests   | `pnpm --filter @meeting-minutes/audio test:audio`                                                                                                    | **53 / 53 pass**   |     8.55s |
| Audio HTTP & recovery tests         | `pnpm --filter @meeting-minutes/audio test:http`                                                                                                     | **23 / 23 pass**   |    39.18s |
| LLM Service full pytest suite       | `cd apps/llm-service && uv run --locked --extra test pytest -q`                                                                                      | **836 / 836 pass** |    13.38s |
| LLM targeted timeout/retry subset   | `pytest -v tests/unit/providers/ tests/integration/test_large_input_timeout.py -k "timeout or retry or rate_limit or transient or secret or redact"` | **25 / 25 pass**   |     0.61s |
| Deployment timeout invariant checks | `bash deploy/test-scripts.sh` (bao gồm `deploy/check-llm-timeouts.py`)                                                                               | **Pass**           |      < 1s |

## 2. Phân tầng ngân sách Timeout giữa các dịch vụ

Ranh giới timeout được thiết kế theo thứ tự tăng dần từ trong ra ngoài để client phía ngoài không cắt sớm request hợp lệ ở phía trong, đồng thời không treo tài nguyên vô hạn:

| Ranh giới                      | Biến cấu hình                                                       | Mặc định / Giới hạn                            | Hành vi khi quá hạn                                                                                                                                   |
| ------------------------------ | ------------------------------------------------------------------- | ---------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| Audio FFprobe / inspect decode | `AUDIO_INSPECTION_TIMEOUT` (nội bộ `audio-inspection.ts`)           | Bounded probe `10s` / decode `60s`             | Trả `AUDIO_INSPECTION_TIMEOUT`, hủy tiến trình con, dọn file tạm                                                                                      |
| Audio FFmpeg chuẩn hóa         | `AUDIO_FFMPEG_TIMEOUT_MS` (`apps/audio/src/audio/audio-media.ts`)   | `180.000 ms` (trần `600.000 ms`)               | Trả `503 AUDIO_PROCESSING_TIMEOUT`, xóa file trung gian                                                                                               |
| Audio → AssemblyAI / OpenAI    | `ASSEMBLYAI_TIMEOUT_MS` / `OPENAI_TIMEOUT_MS` (`audio-provider.ts`) | `600.000 ms` (trần `600.000 ms`)               | Hủy `fetch` bằng `AbortSignal`, thử lại tối đa 3 lượt có backoff                                                                                      |
| App API → Audio Service        | `APP_AUDIO_TIMEOUT_MS` (`apps/api/src/audio/audio-client.ts`)       | `120.000 ms` (trần `600.000 ms`)               | Áp dụng `AbortSignal.timeout`, phân loại lỗi tạm thời `503`                                                                                           |
| LLM Service → OpenRouter       | `LLM_SERVICE_PROVIDER_TIMEOUT_SECONDS` (`app/core/config.py`)       | `60s` (prod `180s`, luôn `<= request timeout`) | Sinh `ProviderTimeoutError` (`PROVIDER_TIMEOUT`, `retryable: true`)                                                                                   |
| LLM Service tổng request HTTP  | `LLM_SERVICE_REQUEST_TIMEOUT_SECONDS` (`app/core/config.py`)        | `180s` (prod `300s`)                           | Hủy tác vụ extraction, trả `504 REQUEST_TIMEOUT`                                                                                                      |
| App API → LLM Service          | `APP_LLM_TIMEOUT_MS` (`apps/api/src/extraction/llm-client.ts`)      | `315.000 ms` (trần `600.000 ms`)               | Phải lớn hơn `LLM_SERVICE_REQUEST_TIMEOUT_SECONDS * 1000` (kiểm tra tự động bởi [`deploy/check-llm-timeouts.py`](../../deploy/check-llm-timeouts.py)) |

## 3. Chính sách Retry, Backoff và Lease/Recovery đã xác minh

### 3.1. App API ↔ LLM Service (`ExtractionExecutionService` & `LlmClient`)

- **Giới hạn thử lại:** Tối đa **`3` lần** (`maxAttempts = 3`), cửa sổ phục hồi tổng **`15 phút`** tính từ lần claim đầu tiên (`recoveryWindowMs = 15 * 60_000`), cộng biên lease `30s` (`leaseMarginMs = 30_000`).
- **Backoff & tôn trọng `Retry-After`:** Công thức `backoff = min(30_000, 1000 * 2^(attempts - 1))` nhân jitter `[0.5, 1.0]`, lấy `max(retryAfterMs, jitteredBackoff)`. Hỗ trợ cả `Retry-After` dạng giây nguyên và HTTP-date (`parseRetryAfter`).
- **Phân loại lỗi retryable vs terminal:**
  - _Retryable:_ `LLM_TIMEOUT`, `LLM_INTERRUPTED_RESPONSE`, `LLM_CONNECTION_FAILURE`, `LLM_PROVIDER_RATE_LIMIT` (`503` + `Retry-After`), `PROVIDER_TRANSIENT_FAILURE`.
  - _Terminal (không retry):_ `LLM_UNEXPECTED_REDIRECT` (chặn `302` không follow), `LLM_INVALID_RESPONSE`, `LLM_RESPONSE_TOO_LARGE` (`> 4 MiB`), `LLM_AUTHENTICATION_REQUIRED` (`401`), `400` schema/validation error, hoặc hết cửa sổ 15 phút / quá 3 lượt.
- **Bảo vệ ghi trùng & crash recovery:** Dùng `request_id` cố định trên bản ghi `ExtractionExecution` kết hợp lease ownership (`status = "running" AND attempts = N AND leaseUntil > now`) để timeout mơ hồ retry lại đúng request cũ và chỉ commit tối đa 1 kết quả.

**Các test xác minh đã pass (`apps/api/test/`):**

- `llm-client.test.mjs`: `bounds LLM HTTP exchange and sanitizes upstream failures`, `rejects partial, path-bearing and invalid timeout configuration without echoing secrets`
- `extraction-lifecycle.test.mjs`:
  - `retry schedules cooldown, survives restart and reuses pinned request and configuration`
  - `ambiguous HTTP timeout retries the same request with only one committed result`
  - `three failed attempts terminate without more dispatch`
  - `queue age leaves a full recovery window; concurrent claims establish one origin`
  - `expired recovery window prevents redispatch but permits an active result`
  - `durable dedupe and fencing protect both commit orders after abandoned work`
  - `publication exceptions roll back the artifact and abandoned claims recover the same request`
  - `retry delay is bounded and respects upstream deadline`

### 3.2. App API ↔ Audio Service (`ProcessingService`, `AudioClient` & `AudioService`)

- **Upload & Process Idempotency:** Upload có `X-Audio-Upload-Id` (UUIDv4) ngăn ghi đè hoặc mất source khi DB commit xong nhưng mất ACK; `X-Audio-Process-If` ngăn chạy lại job đã xử lý.
- **Handoff & Retry có trần:** `ProcessingService` chỉ cho `retry` khi job ở trạng thái `failed`, mã lỗi tạm thời (`SERVICE_UNAVAILABLE` từ `PROVIDER_UNAVAILABLE` / `AUDIO_PROCESSING_TIMEOUT`) và `attempts < 3`; lỗi handoff giới hạn `maxHandoffFailures = 3` kèm cooldown bền vững qua restart.
- **Audio Provider Retry & Checkpoint:** Cả nhánh AssemblyAI và OpenAI đều thử lại tối đa 3 lần cho lỗi 5xx/mạng với `backoffWithJitter(attempt, retryAfter)` (`1000 * 2^attempt + jitter`), fail ngay không retry cho lỗi auth (`401`/`403`) hoặc quota (`402`/terminal error), và lưu checkpoint diarization để retry không gọi lại provider trả phí.
- **Retention Cleanup Retry:** `RetentionCleanupService` ghi nhận `retentionLastFailedAt` ngoài transaction rollback để một lỗi xóa kéo dài không thể chặn toàn bộ hàng đợi dọn dữ liệu.

**Các test xác minh đã pass (`apps/api/test/` & `apps/audio/test/`):**

- `apps/api/test/processing.test.mjs`: `processing reconciles accepted requests, retries once and survives restart`
- `apps/api/test/handoff-failures.test.mjs`: `completed Audio jobs classify and bound handoff failures durably` (`malformed payload is terminal across restart`, `recovery budget and cooldown survive restart`)
- `apps/api/test/retention.http.test.mjs`: `failed cleanup rolls back, then startup recovers without a browser request`, `one persistent delete failure cannot block a backlog, and retry preserves provenance`
- `apps/audio/test/audio/media-provider.test.mjs`: `AssemblyAI auth/quota/error statuses fail without retries and 5xx retries three times`, `OpenAI fallback adapter preserves multipart fields, size cap, auth/quota errors and retries`
- `apps/audio/test/http/audio-http.test.mjs`: `retry reuses a persisted diarization checkpoint without another provider call`, `startup recovers an interrupted v2 job using its checkpoint`, `job retry cap stops repeated paid processing`, `conditional process cannot replay an initial or retry attempt`

### 3.3. LLM Service (`apps/llm-service`)

- **Single-attempt provider call & HTTP 503 + `Retry-After`:** OpenRouter client không tự retry ngầm lặp vô hạn trên 5xx (để App API điều phối retry có lease & budget), truyền nguyên `Retry-After` hợp lệ (kể cả HTTP-date) và loại bỏ giá trị không an toàn (`0`, `-1`, `inf`, `NaN`, chuỗi tràn).
- **Large payload & overall deadline:** Request hợp lệ gần sát trần `max_request_bytes` vẫn đi qua extractor và bị hủy sạch khi chạm `llm_service_request_timeout_seconds`, trả `504 REQUEST_TIMEOUT` mà không gửi completion notification giả.

**Các test xác minh đã pass (`apps/llm-service/tests/`):**

- `tests/unit/providers/test_openrouter.py`: `test_http_errors_make_one_attempt_without_leaking_body[500/502/503/504]`, `test_unsafe_retry_after_is_ignored`, `test_retry_after_http_date_is_preserved`, `test_provider_timeout`, `test_total_timeout_cancels_slow_transport`
- `tests/integration/test_draft_extraction.py`: `test_generation_limits_and_cancellation[provider/overall/external]`, `test_http_sets_retry_after_header_and_marks_transient_provider_errors_retryable`
- `tests/integration/test_large_input_timeout.py`: `test_large_valid_request_reaches_extractor_then_returns_request_timeout`

## 4. Giới hạn xác minh

- Các bài test timeout và retry trên sử dụng fake HTTP upstreams / mock transports để kiểm soát chính xác độ trễ, mã lỗi 5xx, `Retry-After` và tình huống mất kết nối/khởi động lại mà không phụ thuộc sự cố ngẫu nhiên của nhà cung cấp ngoài.
- Chưa thực hiện chaos test tải cao đồng thời trên môi trường staging/production qua reverse proxy (Caddy/Cloudflare).
