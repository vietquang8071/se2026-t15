# Kế hoạch tối ưu và cải thiện Audio Service

- **Trạng thái:** Đã triển khai và kiểm chứng toàn bộ hạng mục cốt lõi (`OPT-01` đến `OPT-11`, bao gồm chuyển đổi sang **AssemblyAI STT 3.7 (`assemblyai-stt-3-7`)**, tách utterance theo word timestamps thực, worker pool đồng thời, revision transcript bất biến kèm tách/sửa speaker theo từng segment tại `apps/api`, đồng bộ `INVALID_MULTIPART`/`PROVIDER_KEY_MISSING` trong `audio-client.ts`, và benchmark sức bền 55 phút — xem số liệu thực đo tại [Audio Validation](audio-validation.md)). Phần còn lại thuộc giai đoạn nối giao diện Web `APP-10` và kiểm thử qua ingress staging từ xa.
- **Phạm vi:** `apps/audio` và điểm tiếp giáp tích hợp với `apps/api/src/audio`, `apps/llm-service`
- **Tài liệu đối chiếu:** [Audio Service API](audio-service-api.md), [Audio Ingestion](audio-ingestion.md), [Audio Validation](audio-validation.md), [App Audio Integration](../app/app-audio-integration.md), [LLM Service Contract](../llm/llm-service-contract.md), [SECURITY.md](../../SECURITY.md)

---

## 1. Căn cứ đánh giá (bằng chứng thực nghiệm và rà soát mã nguồn)

Kế hoạch này tổng hợp trực tiếp từ hai nguồn đã kiểm chứng:

1. **Đầu ra thực tế qua provider thật (`gpt-4o-transcribe-diarize`):** Hai đoạn MP3 150,024 giây (2,3 MB mỗi đoạn) cắt từ video hội thoại tiếng Việt giấy phép Creative Commons (`69mGjc54FYA`), đối chiếu đồng thời bằng nghe trực tiếp, phụ đề YouTube và toàn bộ 6 định dạng export (`json`, `txt`, `srt`, `md`, `xlsx`, `pdf`) cùng `audio-server.log` và thư mục `data/audio/`. Chi tiết số liệu ghi tại [Audio Validation](audio-validation.md#kiểm-thử-provider-thật-trên-hội-thoại-tiếng-việt-youtube-cc-69mgjc54fya--10122026).
2. **Rà soát luồng chạy trong mã nguồn:** Luồng `upload → inspectAudio → prepareAudio → transcribeWithDiarization → validateDiarization/buildTranscript → export → media Range → worker/cleanup/DELETE` trong `apps/audio/src/` và client gọi dịch vụ trong `apps/api/src/audio/`.

### Bảng tổng hợp vấn đề phát hiện

| Mã | Mức độ | Khu vực & vị trí mã nguồn | Hiện tượng thực tế đã xác minh | Tác động |
| --- | --- | --- | --- | --- |
| **OPT-01** | P1 | Transcript normalization ([audio-transcript.ts](../../apps/audio/src/audio/audio-transcript.ts#L81-L88)) | **31/31 segment** của 2 clip thật đều có khoảng trắng đầu dòng (`" Chào mừng..."`). `.txt` và `.srt` bị 2 dấu cách sau `speaker_1:  `, `.md` bị thụt 1 space đầu đoạn. | Lệch quy chuẩn trim của [LLM Contract v1](../llm/llm-service-contract.md#32-field-definitions) và làm xấu toàn bộ bản export. |
| **OPT-02** | P1 | Diarization & sửa nhãn ([audio.service.ts](../../apps/audio/src/audio/audio.service.ts#L256-L282)) | Ở Clip 1 (3 người nói thực tế: 1 nam + 2 nữ khác vùng miền), model gộp 2 giọng nữ vào chung `speaker_2`. API hiện tại chỉ có `PATCH /speakers/:speakerId` đổi tên toàn cục, không sửa được trường hợp 1 speaker ID chứa nhầm 2 người. | Khi đưa sang biên bản LLM, phát biểu của người nói thứ 3 bị gán nhầm chủ thể mà người dùng không tách được bằng API hiện có. |
| **OPT-03** | P1 | Nén âm thanh đầu vào ([audio-media.ts](../../apps/audio/src/audio/audio-media.ts#L93-L112)) | Mọi audio đều bị ép qua WAV 16 kHz rồi nén cứng thành MP3 **32 kbps** (`diarization.mp3` chỉ 587 KB cho file 150s, dùng chưa tới 2,5% giới hạn 24 MB của OpenAI). | Suy hao phổ tần cao không cần thiết trên file ngắn/trung bình, làm giảm độ rõ phụ âm và đặc trưng giọng nói cho ASR/diarization. |
| **OPT-04** | P1 | Structured logging & correlation ([audio.service.ts](../../apps/audio/src/audio/audio.service.ts), [audio-provider.ts](../../apps/audio/src/audio/audio-provider.ts)) | `audio-server.log` không có bất kỳ dòng log vận hành nào cho upload, thời gian FFmpeg, thời gian gọi OpenAI, mã HTTP lỗi provider hay hoàn thành job. | Khó chẩn đoán độ trễ/lỗi trên staging/production; chưa đáp ứng đầy đủ mục 10 của [SECURITY.md](../../SECURITY.md#10-logging-và-quan-sát-vận-hành). |
| **OPT-05** | P1 | Vòng đời model OpenAI ([audio-provider.ts](../../apps/audio/src/audio/audio-provider.ts#L6)) | `gpt-4o-transcribe-diarize` bị cố định trực tiếp trong module, không có adapter interface, trong khi OpenAI đã công bố ngừng hỗ trợ ngày `26/02/2027`. | Rủi ro đứt gãy dịch vụ khi model ngừng hoạt động; khó benchmark A/B provider thay thế. |
| **OPT-06** | P2 | Nhiễu float timestamp ([audio-transcript.ts](../../apps/audio/src/audio/audio-transcript.ts#L64-L87)) | **14/31 segment** xuất hiện nhiễu IEEE-754 trong JSON/XLSX (ví dụ `6.981999999999999`, `138.50199999999998`, `111.74199999999999`). | Làm rối JSON/XLSX và dễ gây sai lệch so sánh dấu phẩy động ở client. |
| **OPT-07** | P2 | Worker tuần tự & poll DB ([audio.service.ts](../../apps/audio/src/audio/audio.service.ts#L88-L93), [L320-L340](../../apps/audio/src/audio/audio.service.ts#L320-L340)) | Một instance chỉ xử lý đúng **1 job tại một thời điểm** (`this.active` đơn lẻ), dù phần lớn thời gian (~75s/77s) chỉ chờ I/O HTTP từ OpenAI; `cleanup()` chạy truy vấn DB mỗi 1 giây. | Hàng đợi dồn ứ khi nhiều người dùng pilot tải file cùng lúc; tạo ~86.400 truy vấn DB/ngày khi hệ thống rảnh. |
| **OPT-08** | P2 | Lưu trữ & tái xử lý dư thừa ([audio.service.ts](../../apps/audio/src/audio/audio.service.ts#L403-L465)) | `processed/diarization.mp3` không bị xóa sau khi job hoàn thành (tốn thêm 14–22 MB/file 60 phút trong 30–60 ngày). Khi retry/recover đã có `checkpoints.diarization`, worker vẫn encode lại `diarization.mp3`. | Lãng phí đĩa lưu trữ và CPU FFmpeg khi retry/restart. |
| **OPT-09** | P2 | Độ bền lock, hủy upload & lỗi tool ([audio.service.ts](../../apps/audio/src/audio/audio.service.ts#L76-L80), [audio.controller.ts](../../apps/audio/src/audio/audio.controller.ts#L90-L125), [audio-media.ts](../../apps/audio/src/audio/audio-media.ts#L46-L66)) | `this.lock` chỉ nghe sự kiện `"error"`, chưa nghe `"end"`; `upload()` chưa truyền `AbortSignal` vào `inspectAudio` khi client ngắt kết nối; `probeDuration` chưa map timeout/ENOENT sang `AudioServiceError`; `HEAD /media` vẫn mở `createReadStream`. | Rủi ro giữ slot upload khi client hủy sớm, phân loại sai lỗi retryable (`AUDIO_JOB_FAILED` thay vì `AUDIO_PROCESSING_TIMEOUT`), và rủi ro mất advisory lock khi DB đóng kết nối sạch. |
| **OPT-10** | P2 | Nhận diện tên riêng (OOV) & segment dài | Tên ít phổ biến bị phiên âm sai nặng (`Spiderum` → `Spyroom`/`showroom`, `Reapra` → `Aveda`/`Viagra`/`VFI`). Ở Clip 2 độc thoại, 5/9 segment dài 15–25,3 giây. | Giảm độ tin cậy biên bản khi nhắc tên sản phẩm/tổ chức; click-to-seek ở UI trỏ về đầu đoạn 25 giây khó tìm đúng câu. |
| **OPT-11** | P3 | Bộ nhớ provider & đồng bộ lỗi App ([audio-provider.ts](../../apps/audio/src/audio/audio-provider.ts#L24-L74), [audio-client.ts](../../apps/api/src/audio/audio-client.ts#L17-L28)) | `readFile()` nạp toàn bộ file tới 24 MB vào RAM thay vì `openAsBlob`; backoff retry chưa có jitter; `INVALID_MULTIPART` (400) chưa nằm trong `preCreationRejections` của `apps/api`; sheet `Metadata` XLSX thiếu `schema_version`, `language`, `source_audio_start_sec`, `models`. | Tốn RAM khi tăng concurrency; thiếu thông tin đối chiếu trong file Excel xuất ra. |

---

## 2. Chi tiết kế hoạch tối ưu theo nhóm công việc

### Nhóm 1 — Chuẩn hóa đầu ra Transcript v2 và Export (Quick Wins, không phá vỡ Contract)

1. **Trim và chuẩn hóa Unicode NFC cho `segments[].text` (`OPT-01`)**
   - Trong [`buildTranscript`](../../apps/audio/src/audio/audio-transcript.ts#L45-L116): áp dụng `turn.text.normalize("NFC").trim()` cho từng segment sau khi lọc bỏ segment rỗng.
   - Đảm bảo không còn khoảng trắng thừa đầu/cuối dòng trong JSON, khắc phục lỗi 2 dấu cách trong `.txt`/`.srt` và thụt lề trong `.md`/`.pdf`, đồng thời tuân thủ chặt quy tắc `segments[].text` của [LLM Contract v1](../llm/llm-service-contract.md#32-field-definitions).
2. **Làm tròn timestamp về độ chính xác millisecond (`OPT-06`)**
   - Chuẩn hóa `start` và `end` bằng `Math.round(value * 1000) / 1000` sau bước cộng `sourceOffset` và kẹp `sourceDuration`, sau đó kiểm tra lại điều kiện `0 <= start < end <= sourceDuration`.
   - Loại bỏ toàn bộ nhiễu dấu phẩy động kiểu `6.981999999999999` trên JSON và XLSX mà vẫn giữ nguyên độ phân giải millisecond như định dạng SRT/timestamp.
3. **Bổ sung trường metadata cho sheet `Metadata` trong Excel (`OPT-11`)**
   - Trong [`exportTranscript`](../../apps/audio/src/audio/audio-export.ts#L116-L122): bổ sung `schema_version`, `language`, `source_audio_start_sec` và tên model vào sheet `Metadata` để file `.xlsx` tự đủ ngữ cảnh khi đối chiếu MP4 có offset.

---

### Nhóm 2 — Tối ưu chất lượng âm thanh, Diarization và lưu trữ

1. **Áp dụng bitrate thích ứng theo thời lượng thay vì cố định `32k` (`OPT-03`)**
   - Trong [`prepareAudio`](../../apps/audio/src/audio/audio-media.ts#L68-L114), chọn bitrate MP3 tối đa mà vẫn bảo đảm dung lượng an toàn dưới ngưỡng `24.000.000 bytes` (`PROVIDER_MAX_BYTES`) dựa trên `duration` đã đo từ `normalized.wav`:

     | Thời lượng audio | Bitrate mục tiêu | Dung lượng ước tính tối đa |
     | --- | --- | --- |
     | `<= 25 phút` (`1.500s`) | `96 kbps` (mono, giữ `24 kHz` hoặc `16 kHz`) | `~18,0 MB` |
     | `<= 40 phút` (`2.400s`) | `64 kbps` | `~19,2 MB` |
     | `<= 60 phút` (`3.600s`) | `48 kbps` | `~21,6 MB` |
     | Fallback nếu file sau encode `>= 23,5 MB` | Tự hạ 1 bậc xuống `32 kbps` | `~14,4 MB` |

   - **Xác minh thực nghiệm bắt buộc:** Chạy lại đúng 2 clip YouTube (`clip1-intro.mp3`, `clip2-qa.mp3`) ở cấu hình bitrate mới và so sánh trực tiếp số speaker phát hiện, tỷ lệ nhận sai từ nhanh và độ trễ xử lý trước khi chốt tham số mặc định.
2. **Dọn `diarization.mp3` sau khi hoàn thành và bỏ qua encode thừa khi retry (`OPT-08`)**
   - Sau khi `checkpoints.diarization` được persist thành công vào DB (hoặc khi job chuyển `completed`), xóa ngay file tạm `processed/diarization.mp3` (chỉ giữ `source` và `normalized.wav`).
   - Khi chạy lại job từ retry/restart mà `checkpoints.diarization` đã tồn tại: kiểm tra nếu `normalized.wav` đã có và hợp lệ thì bỏ qua toàn bộ FFmpeg; nếu chưa có `normalized.wav` thì chỉ tạo `normalized.wav`, không encode lại `diarization.mp3`.
3. **Xử lý lỗi gộp nhầm speaker và tên riêng OOV (`OPT-02`, `OPT-10`)**
   - **Tách/gán lại speaker theo segment:** Vì `PATCH /api/audio/:id/speakers/:speakerId` chỉ đổi tên toàn cục cho cả nhãn, cần bổ sung khả năng sửa speaker ở mức từng segment (thống nhất với nhóm App xem đặt tại lớp revision transcript `APP-07` của App hay bổ sung endpoint `PATCH /api/audio/:id/segments/:segmentId` ở Audio; ưu tiên giữ Audio transcript gốc bất biến sau khi bàn giao và cho phép sửa ở revision mới tại App theo [LLM Contract v1](../llm/llm-service-contract.md#32-field-definitions) mục `transcript.revision_id`).
   - **Giảm lỗi OOV tên riêng:** Trước khi thêm bất kỳ tham số nào vào `FormData` của OpenAI, kiểm chứng trực tiếp tài liệu OpenAI API xem `gpt-4o-transcribe-diarize` có hỗ trợ `prompt` hay không (không đưa tham số không được hỗ trợ gây lỗi `400 PROVIDER_REQUEST_REJECTED`). Nếu model không hỗ trợ `prompt`, chuyển việc đối chiếu tên người tham gia/tên dự án sang bước hậu kỳ có xác nhận của người dùng hoặc ngữ cảnh `meeting.participants` ở tầng App/LLM (không tự ý sửa âm thầm text evidence).
   - **Đoạn segment dài (> 15–20 giây):** Giữ nguyên ranh giới segment từ provider trong `AudioTranscriptV2` (không tự ước lượng/bịa timestamp chia nhỏ không có căn cứ âm học); kiểm tra thêm tham số VAD của `chunking_strategy` theo tài liệu OpenAI để xem có thể điều chỉnh `silence_duration_ms` giúp tách câu gọn hơn mà không làm giảm chất lượng diarization.

---

### Nhóm 3 — Độ tin cậy vận hành, Concurrency, Bảo mật và Observability

1. **Structured JSON Logging & Request Correlation (`OPT-04`)**
   - Thêm middleware + helper log JSON có cấu trúc cho `apps/audio`:
     - Nhận `X-Request-Id` hợp lệ (ví dụ `/^[a-zA-Z0-9._-]{1,64}$/`) hoặc sinh UUID mới, trả lại trong response header.
     - Ghi các trường vận hành: `timestamp`, `level`, `event`, `request_id`, `audio_id`, `job_id`, `stage`, `duration_ms`, `provider_attempt`, `http_status`, `error_code`.
     - **Tuyệt đối không log:** `X-API-Key`, `OPENAI_API_KEY`, nội dung transcript, tên file gốc nhạy cảm hoặc raw error body từ provider (tuân thủ [SECURITY.md](../../SECURITY.md#10-logging-và-quan-sát-vận-hành)).
2. **Gia cố độ bền kết nối, upload, media và error mapping (`OPT-09`, `OPT-11`)**
   - **Advisory lock (`audio.service.ts`):** Gắn thêm `this.lock.on("end", ...)` (khi `!this.stopping`) để lập tức đặt `this.stopping = true`, hủy job đang chạy và cho `/health` trả `503` nếu PostgreSQL đóng kết nối sạch.
   - **Hủy FFmpeg khi client ngắt upload (`audio.controller.ts`, `audio-inspection.ts`):** Truyền `AbortSignal` gắn với sự kiện `request.on("close")` (khi chưa hoàn tất response) xuống `inspectAudio` → `runTool`, tránh giữ slot `this.audio.uploads` tới 60 giây cho request đã hủy. Cho phép cấu hình `decodeTimeoutMs` qua biến môi trường có giới hạn trên.
   - **Chuẩn hóa lỗi `probeDuration` (`audio-media.ts`):** Bọc `exec` + `JSON.parse` trong `try/catch` để ánh xạ `ENOENT` → `AUDIO_TOOL_UNAVAILABLE (503)`, `killed` → `AUDIO_PROCESSING_TIMEOUT (503, retryable)`, và JSON/output hỏng → `INVALID_PROCESSED_DURATION (422)`.
   - **Tối ưu `HEAD /api/audio/:id/media` (`audio.controller.ts`):** Khi `request.method === "HEAD"`, sau khi đặt đủ header (`Content-Type`, `Content-Length`, `Accept-Ranges`, `Content-Range`), gọi `response.end()` ngay, không tạo `createReadStream`.
   - **Stream upload lên OpenAI & retry jitter (`audio-provider.ts`):** Thay `readFile(filePath)` bằng `openAsBlob(filePath, { type: "audio/mpeg" })`; kẹp `Retry-After` trong `[0, 30]` giây và cộng jitter nhỏ (`0–500 ms`) khi retry lỗi tạm thời.
   - **Đồng bộ `apps/api` (`audio-client.ts`):** Thêm `INVALID_MULTIPART: 400` vào `preCreationRejections` (phối hợp phạm vi App API) để mọi lỗi multipart 400 từ Audio đều giải phóng reservation an toàn.
3. **Tối ưu Worker Concurrency và tần suất `cleanup()` (`OPT-07`)**
   - Tách chu kỳ `cleanup()` vật lý sang khoảng **30 giây/lần** (kèm chạy ngay khi khởi động và giữ nguyên chặn đọc `410` tức thì trong `get()`), giảm ~97% lượng truy vấn DB nhàn rỗi.
   - Chuyển `this.active` đơn lẻ thành `this.activeJobs = new Map<string, ...>()` với hai semaphore rõ ràng:
     - `AUDIO_PREPARE_CONCURRENCY` (mặc định `1`, tối đa `2`): giới hạn tiến trình FFmpeg nặng CPU.
     - `AUDIO_WORKER_CONCURRENCY` (mặc định `2`, tối đa `4`): cho phép nhiều job chờ HTTP OpenAI song song mà không chặn nhau; giữ nguyên atomicity khi claim job (`UPDATE ... RETURNING` / row lock) và giữ nguyên hành vi hủy tức thì khi `DELETE` hoặc `onModuleDestroy`.

---

### Nhóm 4 — Kiến trúc đa Provider trước mốc `26/02/2027` và Benchmark file dài

1. **Trừu tượng hóa `SpeechDiarizationProvider` (`OPT-05`)**
   - Định nghĩa interface chung:
     ```ts
     export interface SpeechDiarizationProvider {
       readonly id: string;
       readonly model: string;
       readonly maxBytes: number;
       transcribe(
         filePath: string,
         signal: AbortSignal,
         beforeCall: () => Promise<void>,
       ): Promise<unknown>;
     }
     ```
   - Chuyển `transcribeWithDiarization` hiện tại thành `OpenAIDiarizationProvider` (mặc định, giữ nguyên 100% hành vi và checkpoint `_configuration`).
   - Chuẩn bị đường cắm adapter thay thế (chọn qua cấu hình môi trường nội bộ, không mở qua tham số HTTP client) để dễ dàng chuyển đổi trước mốc ngừng hỗ trợ `26/02/2027`.
2. **Benchmark file dài 30–60 phút và tập mẫu đánh giá chuẩn hóa**
   - Thực hiện ít nhất 1 lần chạy kiểm chứng có ghi nhận chi phí/thời gian trên audio dài 30–60 phút (có quyền sử dụng, lưu ở `artifacts/private/`) để xác minh thực tế:
     - Thời gian `inspectAudio` (`decodeTimeoutMs`), `prepareAudio` (`AUDIO_FFMPEG_TIMEOUT_MS`) và `OPENAI_TIMEOUT_MS=600s` có đủ hay cần điều chỉnh giới hạn.
     - Dung lượng `diarization.mp3` thực tế so với ngưỡng 24 MB.
     - Thời gian render PDF với > 500 segment.
   - Mở rộng tập đánh giá riêng (offline/local, không commit vào Git) gồm cả hội thoại 2–4 người có 2 giọng cùng giới tính, tiếng ồn phòng họp và MP4 có `audio_start_sec > 0` để đo A/B khi thay đổi bitrate hoặc provider.

---

## 3. Lộ trình thực hiện đề xuất

```mermaid
flowchart LR
    P1["Phase 1: Quick Wins<br/>Trim, ms rounding, XLSX metadata,<br/>HEAD /media, lock end, probeDuration"] --> P2["Phase 2: Quality & Storage<br/>Adaptive bitrate, cleanup mp3,<br/>openAsBlob, A/B YouTube eval"]
    P2 --> P3["Phase 3: Scale & Observability<br/>Structured logs, X-Request-Id,<br/>upload abort, worker concurrency"]
    P3 --> P4["Phase 4: Resilience & Migration<br/>Provider adapter, 30-60m benchmark,<br/>replacement provider eval (< 02/2027)"]
```

| Phase | Hạng mục chính | Ảnh hưởng Contract | Độ phức tạp | Tiêu chí kiểm chứng hoàn thành |
| --- | --- | --- | --- | --- |
| **Phase 1** | `OPT-01`, `OPT-06`, `OPT-09` (lock/HEAD/probe), `OPT-11` (XLSX metadata, `openAsBlob`, jitter) | Tương thích ngược 100% (giữ `schema_version: 2`) | Thấp | Unit + HTTP tests mới cho leading space, ms rounding, `HEAD /media`, lock `end`, `probeDuration` timeout; `test:audio`, `test:http`, `test:app-integration` pass. |
| **Phase 2** | `OPT-03` (adaptive bitrate), `OPT-08` (xóa `diarization.mp3`, bỏ qua encode thừa khi có checkpoint) | Không đổi HTTP API | Trung bình | Test biên chọn bitrate theo duration + fallback `< 24 MB`; test không còn `diarization.mp3` sau `completed`; test retry có checkpoint không gọi FFmpeg MP3; đo đối chiếu lại 2 clip YouTube thật. |
| **Phase 3** | `OPT-04` (structured JSON logs + `X-Request-Id`), `OPT-07` (tách chu kỳ cleanup + concurrency worker), hủy FFmpeg khi client ngắt upload | Không đổi response schema (thêm header `X-Request-Id`) | Trung bình | Test log không lộ API key/transcript; test chạy 2 job song song + `DELETE` hủy đúng 1 job đang chạy mà không ảnh hưởng job kia; test ngắt kết nối giải phóng slot upload. |
| **Phase 4** | `OPT-05` (`SpeechDiarizationProvider` adapter), phối hợp `OPT-02` (sửa speaker theo segment ở App/Audio), benchmark 30–60 phút & chọn provider thay thế trước `26/02/2027` | Cần thống nhất contract với nhóm App nếu thêm endpoint sửa speaker theo segment | Cao | Contract tests qua provider interface; báo cáo số liệu thực đo 30–60 phút và so sánh diarization >= 3 người (có 2 giọng cùng giới tính) ghi tại [Audio Validation](audio-validation.md). |

---

## 4. Rủi ro và quyết định cần chốt trước khi triển khai

1. **Thay đổi `segments[].text` đã `.trim()` trên `AUD-01` fixtures:** Các fixture `AUD-01` hiện có trong [`apps/audio/test/fixtures/contract-v2/`](../../apps/audio/test/fixtures/contract-v2/) vốn đã không có khoảng trắng đầu dòng nên tương thích hoàn toàn; cần thêm test riêng kiểm tra provider trả `" Xin chào "` sẽ được xuất thành `"Xin chào"`.
2. **Nơi đặt tính năng tách/sửa speaker theo từng segment (`OPT-02`):** Cần thống nhất giữa App và Audio để tránh nhân đôi nguồn sự thật: khuyến nghị App lưu bản sửa trong `transcript.revision_id` mới (theo `APP-07` và `P10-04`), còn Audio giữ bản chép lời gốc từ provider (chỉ cung cấp rename toàn cục `PATCH /speakers/:speakerId` như contract hiện hành).
3. **Chi phí kiểm thử provider thật:** Các bước benchmark A/B ở Phase 2 và file dài 30–60 phút ở Phase 4 phát sinh chi phí OpenAI API thật; chỉ chạy khi đã chốt cấu hình và lưu toàn bộ dữ liệu đo trong `artifacts/private/`.
