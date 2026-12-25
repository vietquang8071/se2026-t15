# Audio service API — độc lập với App

Implementation: [`apps/audio`](../../apps/audio/README.md), NestJS riêng,
port 3002 mặc định. App API vẫn ở `apps/api`/3001. Audio có Prisma schema/database,
storage và worker riêng; không phụ thuộc meeting_id hoặc LLM.

## Xác thực và endpoint

`GET /health` không cần key: 200 `{ "status": "ok", "service": "audio" }`,
503 nếu mất DB/worker lock. Mọi route dưới cần header `X-API-Key: <AUDIO_API_KEY>`.
Đây là key cho service nội bộ; App phải kiểm tra quyền sở hữu của người dùng.
Không trả filesystem path, storage key, checkpoint hoặc raw provider error ra API.

| Method | Route                                            | Kết quả                                                                                 |
| ------ | ------------------------------------------------ | --------------------------------------------------------------------------------------- |
| POST   | `/api/audio`                                     | Multipart `file` + `retention_days` (30/60), 201 metadata                               |
| GET    | `/api/audio/{audio_id}`                          | Metadata, trạng thái, job_id                                                            |
| POST   | `/api/audio/{audio_id}/process`                  | 202 + job_id; hỗ trợ body JSON tùy chọn `{ prompt, keyterms, speaker_options }`; gọi lặp trả cùng ID; failed cho retry có giới hạn |
| GET    | `/api/audio/jobs/{job_id}`                       | Stage/progress/error, attempts/provider_calls                                           |
| GET    | `/api/audio/{audio_id}/transcript`               | Transcript v2 có segment timestamps và speaker; 409 nếu chưa có                       |
| PATCH  | `/api/audio/{audio_id}/speakers/{speaker_id}`    | JSON `{ "name": "Sơn" }`, trả danh sách speaker; tên 1–100 ký tự, không control/newline |
| GET    | `/api/audio/{audio_id}/media?variant=source`     | Nguồn, hỗ trợ single HTTP Range 206/416                                                 |
| GET    | `/api/audio/{audio_id}/media?variant=normalized` | WAV khi job completed; 409 nếu chưa sẵn sàng                                            |
| GET    | `/api/audio/{audio_id}/export?format=json`       | Download json/txt/srt/md/xlsx/pdf; mặc định json                                        |
| DELETE | `/api/audio/{audio_id}`                          | 204 sau khi xóa media/transcript/checkpoint/job; 404 nếu không tồn tại                  |

## Upload

WAV/MP3/M4A/WebM/MP4, tối đa 100.000.000 bytes / 3.600 giây, đúng một audio
track giải mã được. Chỉ upload, không thu âm trình duyệt. Thiếu/sai retention
bị từ chối; không mặc định. Tối đa hai upload đồng thời, stream xuống disk.
MP4 không tiếng/nhiều track bị từ chối. Nguồn không bị overwrite.

Client nội bộ có thể gửi `X-Audio-Upload-Id` với UUID v4 chữ thường. Audio
dùng UUID này làm `audio_id`. Giá trị sai trả `400 INVALID_UPLOAD_ID`.
Nếu bỏ header, Audio tự tạo ID như trước. Sau khi mất phản hồi upload,
đọc metadata theo UUID đã gửi. Header không cho phép gửi lại upload để
thay thế asset hoặc xem 404 là xác nhận từ chối.
Metadata chỉ xác nhận asset khi file nguồn mở được, là file thường và có
kích thước phù hợp. Nếu nguồn bị thiếu hoặc không đọc được, endpoint metadata
trả `404 MEDIA_NOT_FOUND` để App giữ trạng thái chờ đối soát.

Response minh họa:

```json
{
  "audio_id": "00000000-0000-0000-0000-000000000001",
  "status": "uploaded",
  "source": {
    "format": "mp4",
    "mime_type": "video/mp4",
    "size_bytes": 6041,
    "duration_sec": 0.75,
    "codec": "aac",
    "sample_rate": 16000,
    "channels": 1,
    "audio_start_sec": 0.186
  },
  "retention_days": 30,
  "created_at": "2026-10-25T09:00:00.000Z",
  "expires_at": "2026-11-24T09:00:00.000Z",
  "job_id": null,
  "process_preconditions": true
}
```

Upload chưa gọi provider. POST process trả
`{ "audio_id": "...", "job_id": "...", "status": "queued" }` và chấp nhận body JSON tùy chọn:

```json
{
  "prompt": "Cuộc họp nội bộ về sản phẩm X",
  "keyterms": ["ProductX", "OKR"],
  "speaker_options": { "min_speakers_expected": 2, "max_speakers_expected": 6 }
}
```

Khi bỏ trống body, endpoint giữ nguyên hành vi mặc định (tương thích ngược hoàn toàn). Tham số sai định dạng, khóa lạ, `keyterms` quá 1.000 mục hoặc cụm vượt quá 6 từ trả `400 INVALID_PROCESS_OPTIONS`.
Mỗi audio có một job; các request đồng thời được serialize bằng row lock.
Metadata có `process_preconditions: true` khi hỗ trợ header tùy chọn
`X-Audio-Process-If`. Giá trị `new` yêu cầu asset chưa có job. Giá trị
`1` hoặc `2` yêu cầu job đang failed sau đúng số attempt đó. Điều kiện
được kiểm tra trong row lock. Sai điều kiện trả `409 PROCESS_CONDITION_FAILED`.

## Job và khôi phục

GET job trả `job_id`, `audio_id`, `status`, `stage`, `progress`, `attempts`,
`provider_calls`, `error`, `created_at`, `updated_at`, `transcript_url`.
Ngày giờ UTC ISO 8601. Stages: queued/recovered → preparing →
transcribing_diarizing → building_transcript → completed hoặc failed. Progress theo stage, không phải ETA.

Một worker pool giới hạn đồng thời trong cùng instance (`AUDIO_WORKER_CONCURRENCY`, mặc định `3`, tối đa `8`; giới hạn FFmpeg qua `AUDIO_PREPARE_CONCURRENCY`, mặc định `2`, tối đa `4`) xử lý các job song song dưới một khóa phiên PostgreSQL duy nhất. DB lưu một checkpoint diarization; restart
khôi phục running thành queued. Mỗi job tối đa ba lượt chạy; từng request provider
tối đa ba attempt cho network/429/5xx, không retry auth/quota/request sai.
`provider_calls` đếm mọi attempt; crash trước persist checkpoint có thể cần gọi lại.
Không có cam kết exactly-once phía provider. Không có chế độ provider mock qua API.
Với provider mặc định AssemblyAI (`assemblyai-stt-3-7`), service tự gửi yêu cầu xóa bản ghi tạm phía provider (`DELETE /v2/transcript/{id}`) theo best-effort ngay sau khi nhận kết quả.

## Transcript và timestamp

Job mới trả transcript `schema_version: 2`, theo segment từ provider:

```json
{
  "schema_version": 2,
  "audio_id": "00000000-0000-0000-0000-000000000001",
  "language": "vi",
  "timeline": "source",
  "source_audio_start_sec": 0,
  "duration_sec": 5,
  "text": "Xin chào",
  "speakers": [{ "id": "speaker_1", "name": "speaker_1" }],
  "segments": [{ "id": "SEG-0001", "start": 1.25, "end": 2.5, "speaker": "speaker_1", "text": "Xin chào" }],
  "warnings": ["Nhãn người nói do model suy luận, không phải danh tính đã xác thực."],
  "models": { "transcription_and_diarization": "assemblyai-stt-3-7" }
}
```

Không có `words` trong v2. Timestamp giây theo **file nguồn**, đã cộng MP4 audio
start offset một lần; seek WAV normalized trừ offset. Mọi segment xuất ra trong v2
đều có `0 <= start < end <= duration_sec` (làm tròn mức mili-giây), sắp theo `start` không giảm và có `text`
đã chuẩn hóa Unicode NFC, cắt khoảng trắng thừa và không rỗng (các lượt rỗng/chỉ có khoảng trắng từ provider được bỏ qua). Với AssemblyAI, các utterance nguyên khối dài vượt `ASSEMBLYAI_MAX_SEGMENT_SEC` (mặc định `15s`) được tách theo câu/khoảng lặng thực dựa hoàn toàn trên mốc từ thực của provider. Giữ text lời nói của provider, cho phép overlap; nhãn `unknown` chỉ phản ánh
provider không xác định (`speakers` có mục `{ "id": "unknown", "name": "Chưa xác định" }`).
Nhãn không xác minh danh tính. PATCH chỉ đổi tên hiển thị.

Transcript v1 cũ vẫn được trả nguyên schema v1, rename và export được. Excel v1
có Transcript/Words/Metadata; v2 chỉ có Transcript/Metadata. PDF render từ
Markdown. Đây là bản chép lời, chưa phải biên bản LLM.

Checkpoint của job cũ chưa hoàn thành không tương thích trả lỗi job
`LEGACY_PIPELINE_CHECKPOINT`, giữ nguyên dữ liệu; upload asset mới để xử lý v2.
Job đã hoàn thành vẫn giữ transcript và lịch sử. Các file client đã tải không đổi.

## Retention và xóa

- `expires_at = created_at + retention_days × 24 giờ` UTC, không tự gia hạn.
- Quyết định mới: xóa **cả transcript/checkpoint** cùng nguồn/WAV/MP3; không xóa
  meeting/biên bản của App/LLM. App sở hữu thông báo gần hạn.
- Hết hạn trả 410 ngay cho đọc/xử lý, dù chưa cleanup; sau khi xóa DB trả 404.
- Cleanup vật lý chạy khi startup và định kỳ mỗi ~30 giây (đọc tài nguyên hết hạn vẫn bị chặn `410` tức thì trong `get()`), retry nếu IO/DB lỗi.
- DELETE tombstone trước để cấm đọc, hủy/chờ job đang chạy rồi xóa file và DB row
  (cascade jobs). Nếu IO lỗi, không trả thành công; tombstone để cleanup thử lại.
- Restart dọn incoming và thư mục không có asset DB; xử lý lại derived files,
  tái dùng checkpoint đã persist. Service chỉ chạy một instance cho một database/storage.
- Bản client đã download nằm ngoài khả năng cleanup của server.

## Lỗi

Lỗi nghiệp vụ: `{ "error": { "code": "..." } }`. Auth/parser/framework có thể
dùng envelope NestJS. Lỗi worker nằm trong `job.error`, không đổi HTTP response
202 đã trả. Không biến lỗi provider thành kết quả thành công giả.

| HTTP | Code tiêu biểu                                                                                                                                                                                       |
| ---- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 400  | FILE_REQUIRED, INVALID_MULTIPART, INVALID_RETENTION_DAYS, INVALID_PROCESS_CONDITION, INVALID_PROCESS_OPTIONS, INVALID_SPEAKER_NAME, INVALID_EXPORT_FORMAT, INVALID_MEDIA_VARIANT, INVALID_AUDIO_PATH, EMPTY_AUDIO, LIMIT_* (multer) |
| 401  | Thiếu/sai service key                                                                                                                                                                                |
| 404  | AUDIO_NOT_FOUND, JOB_NOT_FOUND, SPEAKER_NOT_FOUND, MEDIA_NOT_FOUND                                                                                                                                   |
| 409  | PROCESS_CONDITION_FAILED, TRANSCRIPT_NOT_READY, MEDIA_NOT_READY, JOB_RETRY_LIMIT, JOB_CONFIGURATION_CHANGED, LEGACY_PIPELINE_CHECKPOINT                                                              |
| 410  | AUDIO_EXPIRED                                                                                                                                                                                        |
| 413  | AUDIO_TOO_LARGE                                                                                                                                                                                      |
| 415  | UNSUPPORTED_AUDIO_FORMAT                                                                                                                                                                             |
| 416  | Range không hợp lệ (`Content-Range: bytes */{size}`, body rỗng)                                                                                                                                      |
| 422  | INVALID_AUDIO, AUDIO_TOO_LONG, PROVIDER_FILE_TOO_LARGE, INVALID_PROCESSED_DURATION, INVALID_SOURCE_TIMELINE                                                                                          |
| 429  | UPLOAD_BUSY (kèm header `Retry-After: 2`)                                                                                                                                                            |
| 502  | PROVIDER_AUTH_FAILED, PROVIDER_REQUEST_REJECTED, PROVIDER_INVALID_RESPONSE, PROVIDER_INVALID_DIARIZATION |
| 503  | PROVIDER_KEY_MISSING, OPENAI_KEY_MISSING, PROVIDER_QUOTA_EXHAUSTED, PROVIDER_UNAVAILABLE, AUDIO_TOOL_UNAVAILABLE, AUDIO_INSPECTION_TIMEOUT, AUDIO_PROCESSING_TIMEOUT, AUDIO_PROCESSING_FAILED, PDF_FONT_UNAVAILABLE |

Ngoài các mã trên, `job.error` trong worker còn có thể ghi `JOB_CANCELLED` (khi job bị hủy do xóa/hết hạn) hoặc `AUDIO_JOB_FAILED` (lỗi bất ngờ khi thực thi job). Query lạ ngoài `format` trên `/export` và ngoài `variant` trên `/media` bị từ chối `400` tương ứng với `INVALID_EXPORT_FORMAT` và `INVALID_MEDIA_VARIANT`.

## Bàn giao tích hợp AUD-01 cho App và LLM

Bộ mẫu JSON chuẩn đã được kiểm thử tự động tại [`apps/audio/test/fixtures/contract-v2/`](../../apps/audio/test/fixtures/contract-v2/) và kiểm chứng trong [`contract-v2-fixtures.test.mjs`](../../apps/audio/test/audio/contract-v2-fixtures.test.mjs):

- `transcript-v2-standard.json`: transcript v2 chuẩn nhiều người nói, có đoạn nói chồng (`overlap`) vẫn giữ thứ tự `start` không giảm.
- `transcript-v2-mp4-offset-unknown.json`: transcript v2 từ file MP4 có `source_audio_start_sec: 0.25` và đoạn có `speaker: "unknown"`.
- `transcript-v2-empty-speech.json`: ca không phát hiện lời nói (`segments: []`, `speakers: []`).
- `audio-upload-mp4-offset.json`: metadata upload/tra cứu asset MP4 có `process_preconditions: true`.
- `job-and-error-examples.json`: các trạng thái job (`queued`, `running`, `completed`, `failed`) và envelope lỗi HTTP.

### Quy tắc ánh xạ Transcript v2 sang App (`APP-07`) và LLM Contract v1

| Trường tại Audio Transcript v2 | Đích tại App / LLM `ExtractionRequest` v1 | Quy tắc bắt buộc |
| --- | --- | --- |
| `duration_sec` | `meeting.duration_seconds` | Số thực dương theo container nguồn; mọi segment thỏa `end <= duration_sec`. |
| `language` (`"vi"`) | `transcript.language` | Mã BCP-47 hợp lệ (`"vi"`). |
| `segments[].id` (`SEG-0001`...) | `transcript.segments[].id` | Giữ nguyên ID segment trong cùng `revision_id` để truy ngược nguồn. |
| `segments[].start`, `segments[].end` | `transcript.segments[].start`, `end` | Đã ở timeline nguồn (`timeline: "source"`), đã cộng `source_audio_start_sec` đúng một lần; không cộng thêm lần hai ở App hay Web. |
| `segments[].speaker` | `transcript.segments[].speaker_id` | Nếu bằng `"unknown"` phải chuyển thành `null` khi gọi LLM; các ID `"speaker_1"`, `"speaker_2"` giữ nguyên string. Không đưa `"unknown"` vào `meeting.participants[].speaker_ids`. |
| `segments[].text` | `transcript.segments[].text` | Luôn có ký tự lời nói khác khoảng trắng. |
| `segments: []` | Trạng thái không có lời nói | Không gửi sang `POST /v1/extractions` như transcript có lời nói (LLM trả `422 EMPTY_TRANSCRIPT`, non-retryable). |

### Quy tắc tua playback, phân loại retry và cấu hình staging nội bộ

- **Playback & seek (`APP-09`, `APP-10`, `AUD-03`):** Khi phát bản gốc (`variant=source` qua `/api/meetings/{id}/media`), trình phát tua trực tiếp tới `segment.start` (kể cả MP4 có `audio_start_sec > 0`). Chỉ khi phát trực tiếp WAV chuẩn hóa (`variant=normalized`) mới dùng `Math.max(0, segment.start - source_audio_start_sec)`.
- **Retry job (`APP-06`):** Chỉ hai mã `job.error` là tạm thời và cho phép retry khi `attempts < 3`: `PROVIDER_UNAVAILABLE` và `AUDIO_PROCESSING_TIMEOUT` (gửi kèm `X-Audio-Process-If: <attempts_hiện_tại>`). Các mã lỗi job khác là lỗi cố định, không retry tự động.
- **Cấu hình staging nội bộ (`AUD-01`/`AUD-02`):** Đặt `AUDIO_HOST`, `AUDIO_PORT`, `AUDIO_DATABASE_URL` (tách riêng khỏi `DATABASE_URL` của App), `AUDIO_STORAGE_DIR` bền vững, `AUDIO_API_KEY` (>= 24 ký tự, khớp với `APP_AUDIO_API_KEY` ở App backend), `AUDIO_STT_PROVIDER` (`assemblyai` mặc định hoặc `openai`), `ASSEMBLYAI_API_KEY` (hoặc `OPENAI_API_KEY` nếu dùng fallback) và `AUDIO_PDF_FONT`. Có thể kiểm tra nhanh endpoint staging bằng `AUDIO_BASE_URL=<origin> pnpm --filter @meeting-minutes/audio verify:staging` (thêm `-- --with-process` khi muốn kiểm tra cả một job thật qua provider).

Xem [README service](../../apps/audio/README.md) về cấu hình, giới hạn chất lượng,
model/provider lifecycle, chạy Docker và kiểm thử thực tế.
