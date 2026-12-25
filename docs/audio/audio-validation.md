# Audio — kết quả kiểm tra 25/10/2026

## Chiến dịch benchmark 20 file tiếng Việt (GPT vs AssemblyAI & độ bền 16–58 phút) — 19/12/2026

- **Phạm vi:** **20 file audio tiếng Việt độc lập (9,24 giờ)**, **25 lượt chạy thật** trên nhánh `feature/audio-youtube-benchmark-eval` (mỗi lần chạy 1 file × 1 model lưu 1 commit riêng): 5 file ngắn (`< 5m`, đủ 5 định dạng `mp3`/`m4a`/`webm`/`mp4`/`wav`) chạy song song OpenAI `gpt-4o-transcribe-diarize` vs AssemblyAI `assemblyai-stt-3-7`, sau đó 15 file dài (**16,0 – 58,3 phút**) chạy bằng AssemblyAI. (Chuyển từ YouTube sang podcast RSS công khai + mẫu gold `VietMed` do YouTube chặn `yt-dlp` bằng cổng chống bot.)
- **Kết quả chính:**
  - **25/25 hoàn tất**, `1` provider call/job, **0** lỗi timestamp/whitespace/NFC/lặp hallucination, **25/25** xuất hợp lệ đủ 6 định dạng (`json`/`txt`/`srt`/`md`/`xlsx`/`pdf`).
  - **Phase 1 (5 file ngắn):** AssemblyAI nhanh hơn OpenAI **3,32x** (`132,3s` vs `438,9s`), **WER gold `short-05` đạt `12,84%` / CER `9,55%`** (so với OpenAI `17,21% / 12,69%`), tách đúng `5/5` ca speaker (OpenAI tách dư ở `short-02`, `short-05`), nhưng mật độ dấu câu của AssemblyAI thưa hơn (`4,20` vs `6,56` dấu/100 từ).
  - **Phase 2 (15 file dài 16–58,3 phút):** tốc độ đạt **21,5x – 53,34x realtime** (file dài nhất **58,3 phút / 56,0 MB** xong trong **73,65s**; đỉnh `VmRSS` **316,2 MiB**, `export` PDF 24 trang `0,11s`).
  - **Lỗi tồn đọng đáng chú ý (P2/P3):** `.webm` audio-only gửi `video/webm` bị từ chối `415 UNSUPPORTED_AUDIO_FORMAT`; micro-speaker ở intro/nhạc nền (`long-09`, `long-11`); dấu câu tiếng Việt AssemblyAI còn thưa (trung vị `2,88/100` từ); `duration_sec` giữ 6 số thập phân ở 12/25 file.
- **Báo cáo chi tiết:**
  - [So sánh OpenAI GPT vs AssemblyAI trên 5 mẫu ngắn](benchmarks/audio-youtube-2026-12/short-comparison-gpt-vs-assemblyai.md)
  - [Báo cáo đánh giá tổng thể 20 file & danh sách lỗi tồn đọng](benchmarks/audio-youtube-2026-12/final-evaluation-report.md)
  - [Kiểm tra baseline tự động](benchmarks/audio-youtube-2026-12/baseline-checks.md)

## Chuyển đổi sang AssemblyAI STT 3.7 (`assemblyai-stt-3-7`) — Đánh giá Vòng 1 (12/12/2026)

- **Thay đổi áp dụng trước Vòng 1:** Tách interface `SpeechDiarizationProvider`, đặt **AssemblyAI STT 3.7 (`assemblyai-stt-3-7`)** làm provider mặc định (giữ `AUDIO_STT_PROVIDER=openai` làm fallback tương thích), bỏ nén MP3 lossy cho nhánh AssemblyAI (gửi thẳng WAV PCM16 16 kHz mono lossless), thêm dọn bản ghi phía provider sau khi xử lý (`DELETE /v2/transcript/{id}`), chuẩn hóa Unicode NFC / cắt khoảng trắng thừa / làm tròn mốc thời gian về mức mili-giây và bổ sung structured logging không lộ secret/transcript.
- **Đối chiếu Vòng 1 với baseline OpenAI `gpt-4o-transcribe-diarize` đã lưu** (không gọi lại API OpenAI cũ; toàn bộ mẫu và kết quả lưu cục bộ tại `artifacts/private/assemblyai-r1-20261212/`):

| Mẫu kiểm thử | Thời lượng | Provider | Độ trễ job | Số speaker (thực tế) | Số segment (max) | WER (whitespace) | CER (bỏ khoảng trắng) | Speaker overlap |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| VietMed ghép 10 phút (`conversation-10min.wav`, 8 kHz) | 604,2s | OpenAI (replay cũ) | — | 2 (2) | 81 | 16,76% | 12,86% | 86,15% |
| VietMed ghép 10 phút | 604,2s | **AssemblyAI STT 3.7 (Vòng 1)** | **39,01s** | **2 (2)** | 38 (42,36s) | **12,08%** (-4,68 đ%) | **9,01%** (-3,85 đ%) | **93,27%** (+7,12 đ%) |
| YouTube CC `69mGjc54FYA` Đoạn 1 (1 nam + 2 nữ) | 150,024s | OpenAI (kết quả cũ) | 77,6s | 2 (3) | 22 | — | — | — |
| YouTube CC `69mGjc54FYA` Đoạn 1 | 150,024s | **AssemblyAI STT 3.7 (Vòng 1)** | **22,56s** | **3 (3)** | 6 (76,60s) | — | — | — |
| YouTube CC `69mGjc54FYA` Đoạn 2 (1 nam + nhạc nền nhẹ) | 150,024s | OpenAI (kết quả cũ) | 76,2s | 1 (1) | 9 (25,3s) | — | — | — |
| YouTube CC `69mGjc54FYA` Đoạn 2 | 150,024s | **AssemblyAI STT 3.7 (Vòng 1)** | **18,42s** | **1 (1)** | 1 (149,99s) | — | — | — |
| Mẫu mới YouTube CC `R55XdLVenQA` (`02:00–05:10`, 2 nữ Bắc/Nam) | 190,008s | **AssemblyAI STT 3.7 (Vòng 1)** | **24,29s** | **2 (2)** | 4 (111,23s) | — | — | — |

- **Điểm cải thiện rõ rệt ở Vòng 1:**
  - Trên VietMed 10 phút: WER giảm **4,68 điểm phần trăm** (-27,9% tương đối), CER giảm **3,85 điểm phần trăm** (-29,9% tương đối), speaker overlap tăng **+7,12 điểm phần trăm** lên **93,27%** (lưu ý cùng giới hạn phương pháp đo: overlap clip ghép, không phải DER).
  - Tách đúng **3/3 người nói** ở Đoạn 1 (khắc phục lỗi gộp 2 giọng nữ của OpenAI) và tách đúng **2/2 giọng nữ** ở mẫu mới `R55XdLVenQA`, bao gồm cả lượt xen ngắn 0,55 giây (`"Wow."`).
  - Độ trễ giảm **3,4–4,1 lần** (18,4–24,3s cho clip 2,5–3,2 phút; 39,0s cho mẫu 10 phút); 0 lỗi timestamp, 0 khoảng trắng thừa đầu dòng, 1 provider call/job và xuất đủ 6 định dạng (`json`, `txt`, `srt`, `md`, `xlsx`, `pdf`).
- **Hạn chế ghi nhận để tối ưu ở Vòng 2:**
  1. *Utterance nguyên khối quá dài:* AssemblyAI gộp toàn bộ lượt nói liên tục thành 1 utterance (Đoạn 2 chỉ có **1 segment dài 149,99s**, mẫu mới có segment **111,23s**, Đoạn 1 có segment **76,60s**), làm giảm độ mịn khi tua trình phát, xuất phụ đề SRT và neo `source_timestamp` cho LLM.
  2. *Lặp từ đệm (`disfluencies`) và tên riêng OOV:* Model giữ nguyên tiếng ngập ngừng lặp từ theo mặc định và vẫn nhận lệch tên tổ chức/thuật ngữ ít phổ biến (`Spiderum`, `Reapra`, `Collège de Mỹ Tho`) khi chưa có từ điển ngữ cảnh (`keyterms_prompt`/`prompt`).
  3. *Worker tuần tự 1 job:* `AudioService` vẫn chỉ chạy 1 job tại một thời điểm dù phần lớn thời gian là chờ inference phía provider.

## Tối ưu Vòng 2 và kiểm chứng trước/sau — 12/12/2026

- **Ba cải tiến triển khai ở Vòng 2:**
  1. *Tách utterance dài bằng word-level timestamps thực:* `normalizeAssemblyAIResponse` tách các utterance vượt `ASSEMBLYAI_MAX_SEGMENT_SEC` (mặc định `15s`, trần cứng `~20s`) tại dấu kết câu, khoảng ngắt im lặng thực (`>= 450 ms` / `>= 250 ms`) và ranh giới mệnh đề dựa hoàn toàn trên mốc từ thực của AssemblyAI (không nội suy/bịa timestamp).
  2. *Hỗ trợ ngữ cảnh và từ khóa tùy chọn trên `POST /api/audio/:id/process`:* Chấp nhận body JSON tùy chọn `{ prompt, keyterms, speaker_options }` (tương thích ngược 100% khi gọi không có body; validate chặt giới hạn `<= 1.000` keyterms, tối đa 6 từ/cụm, `400 INVALID_PROCESS_OPTIONS` nếu sai) và cấu hình mặc định qua `ASSEMBLYAI_PROMPT`, `ASSEMBLYAI_KEYTERMS`, `ASSEMBLYAI_DISFLUENCIES`.
  3. *Worker pool đồng thời có giới hạn và semaphore FFmpeg:* Nâng `AudioService` sang `activeJobs = new Map()` (`AUDIO_WORKER_CONCURRENCY`, mặc định `3`) kèm giới hạn chuẩn bị FFmpeg (`AUDIO_PREPARE_CONCURRENCY`, mặc định `2`), vẫn giữ khóa phiên PostgreSQL và hủy chính xác từng job khi gọi `DELETE`.
- **Kết quả kiểm thử tự động sau Vòng 2:** `build`, `lint`, `typecheck` pass; `test:audio`: **52/52 pass**; `test:http`: **19/19 pass** (thêm ca validate/forward `prompt`/`keyterms`/`speaker_options` và chạy đồng thời 2 job + hủy riêng 1 job bằng `DELETE`).
- **Đối chiếu live Vòng 1 vs Vòng 2** (chạy đồng thời 3 mẫu với `AUDIO_WORKER_CONCURRENCY=3`, kết quả tại `artifacts/private/assemblyai-r2-20261212/`):

| Mẫu kiểm thử | Cấu hình | Số speaker | Số segment | TB / Max segment | Segment > 20s | Tên riêng mục tiêu |
| --- | --- | --- | --- | --- | --- | --- |
| YouTube CC `69mGjc54FYA` Đoạn 1 (150,0s) | Vòng 1 (chưa tách) | 3/3 | 6 | 24,32s / **76,60s** | 2 | `Reapra`: 0, `Spiderum`: 0, `Việt Anh`: 3 |
| YouTube CC `69mGjc54FYA` Đoạn 1 (150,0s) | **Vòng 2 (tách + keyterms/prompt)** | **3/3** | **17** | **8,27s / 18,23s** (-76%) | **0** | **`Reapra`: 7**, `Spiderum`: 1, **`Việt Anh`: 5** |
| YouTube CC `69mGjc54FYA` Đoạn 2 (150,0s) | Vòng 1 (chưa tách) | 1/1 | 1 | 149,99s / **149,99s** | 1 | Không gợi ý (zero-hint) |
| YouTube CC `69mGjc54FYA` Đoạn 2 (150,0s) | **Vòng 2 (chỉ tách, zero-hint)** | **1/1** | **10** | **14,74s / 20,06s** (-87%) | 1 (20,06s; 0 > 25s) | Không gợi ý (so sánh công bằng) |
| YouTube CC `R55XdLVenQA` (190,0s) | Vòng 1 (chưa tách) | 2/2 | 4 | 47,12s / **111,23s** | 2 | `Collège de Mỹ Tho`: 0 |
| YouTube CC `R55XdLVenQA` (190,0s) | **Vòng 2 (tách + keyterms/prompt)** | **2/2** | **16** | **11,41s / 16,93s** (-85%) | **0** | **`Collège de Mỹ Tho`: 1** |

- **Thông lượng đồng thời thực tế:** Tổng thời gian hoàn thành cả 3 job chạy song song giảm từ **65,27s** (tổng chạy tuần tự Vòng 1) xuống còn **29s** (**nhanh hơn 2,25 lần**).
- **Lưu ý kỹ thuật về `keyterms_prompt`:** Tăng nhận diện rõ rệt với tên riêng OOV hiếm (`Reapra` 0 → 7, `Collège de Mỹ Tho` 0 → 1), nhưng nếu đưa từ ngắn gần âm với cụm phổ thông (`Việt Anh` gần âm `"việc tại"` đọc nhanh) có thể gây thiên lệch cục bộ (1 điểm ở `SEG-0010` Đoạn 1). Khuyến nghị chỉ truyền tên riêng hiếm, tên dự án và từ viết tắt chuyên ngành vào `keyterms`.

## Đánh giá cuối cùng trên hội thoại dài >10 phút (YouTube CC `TG_bKtlvXcw`) — 12/12/2026

- **Nguồn mẫu:** Video hội thoại Creative Commons Attribution `TG_bKtlvXcw` (*TALK SHOW: Startup - Làm sao để dẫn đầu Thị Trường? (Phần 2)*), chưa từng xuất hiện ở Vòng 1 và Vòng 2; cắt đoạn liên tục **11 phút** (`00:30–11:30`, `660,024 giây`, `10,56 MB` MP3 48 kHz stereo, có nhạc nền nhẹ xuyên suốt, 3 người nói thực tế: 1 nam miền Bắc + 1 nữ miền Bắc + 1 nữ miền Nam). Lưu cục bộ tại `artifacts/private/assemblyai-final-10m-20261212/` (không commit).
- **Cấu hình chạy:** `AUDIO_STT_PROVIDER=assemblyai` (`assemblyai-stt-3-7`), tách utterance bằng word timestamps (`ASSEMBLYAI_MAX_SEGMENT_SEC=15`), truyền ngữ cảnh `prompt` cuộc trò chuyện và `keyterms` chọn lọc (`["Spiderum", "Reapra"]`).
- **Số liệu vận hành & đầu ra:**
  - Tổng thời gian end-to-end (upload + kiểm tra FFmpeg `1,56s` + chuẩn hóa WAV `1,77s` + AssemblyAI `49,36s` + xuất đủ 6 định dạng): **54 giây** (~**13,4x realtime** cho bước STT/diarization, **1 provider call**).
  - Transcript v2: **59 segments**, **3 speakers**, **2.401 từ**; độ dài segment: `min = 0,20s`, `trung bình = 10,63s`, `trung vị = 10,85s`, **`max = 19,86s`** (`> 20s: 0`, `> 25s: 0`).
  - Tính toàn vẹn: `0` lỗi timestamp, `0` segment đảo chiều, `0` khoảng trắng thừa đầu/cuối, `0` nhiễu float IEEE-754.
  - Phân bổ người nói xuyên suốt 11 phút: `speaker_1` (nam): 28 segment / `308,1s` (46,7%); `speaker_2` (nữ Bắc): 19 segment / `196,8s` (29,8%); `speaker_3` (nữ Nam): 12 segment / `122,5s` (18,6%).
  - Tên riêng mục tiêu: `Reapra` đúng **13/13** lần, `Spiderum` đúng **1/1** lần (trong khi phụ đề tự động YouTube chép `Spiderum` thành `"xa Yuri"`).
  - Cả 6 định dạng xuất (`transcript.json` 35,5 KB, `.txt` 15,2 KB, `.srt` 16,3 KB, `.md` 17,0 KB, `.xlsx` 14,3 KB gồm hai sheet `Transcript`/`Metadata`, `.pdf` 29,8 KB) đều hợp lệ.
- **Kiểm chứng bằng nghe trực tiếp 3 mốc 30 giây (`00:45–01:15`, `05:05–05:35`, `07:25–07:55`):**
  - *Diarization:* Chính xác ở cả 3 mốc, kể cả lượt chuyển trực tiếp **nữ Nam → nữ Bắc không có khoảng lặng** tại `451,49s` (`speaker_3 → speaker_2`), lượt chuyển về nam tại `466,92s`, và lượt xen ngắn **0,20 giây** (`SEG-0029: "Ngoài"`) tại `317,20s` khi hai người nói chồng nhau nhẹ trên nền nhạc.
  - *Nhược điểm ASR còn tồn tại:* Cụm nói xen tiếng Anh có trọng âm Việt (`"limited resources"` → `"limit vì sụt"`), đoạn nói nhanh có tiếng cười (`"mặt bằng chung"` → `"mặt quần chúng"`, `"chị Hiền nói cụ thể"` → `"thực hiện cái tự thế"`), tên người không đưa vào `keyterms` (`"Việt Anh"` → `"vì anh"` ở vài vị trí), và mật độ dấu câu ở lượt nói dài tiếng Việt vẫn còn thưa.
- **Đánh giá chung và hướng cải thiện tiếp theo:**
  - Pipeline `apps/audio` với AssemblyAI STT 3.7 và các tối ưu Vòng 2 đã cải thiện rõ rệt so với baseline OpenAI trước đó trên mọi trục chính: độ chính xác (WER VietMed 16,76% → 12,08%), tách người nói cùng giới tính (3/3 trên cả clip ngắn lẫn hội thoại 11 phút có nhạc nền), độ trễ (nhanh hơn 3,4–4,1 lần; chạy đồng thời 3 job nhanh hơn 2,25 lần), độ mịn segment (`max <= 20s` bằng word timestamps thực) và loại bỏ rủi ro ngừng hỗ trợ model vào 26/02/2027.

## Benchmark sức bền 55 phút (gần trần 60 phút) và sửa revision tầng App — 12/12/2026

- **Nguồn mẫu sức bền:** Video Creative Commons `R55XdLVenQA`, cắt liên tục **55 phút** (`00:30–55:30`, `3.300,024s` — 91,7% giới hạn 60 phút, `52,80 MB` MP3 → `105,60 MB` WAV 16 kHz PCM16 mono lossless). Lưu cục bộ tại `artifacts/private/assemblyai-endurance-55m-20261212/` (không commit).
- **Thời gian từng bước và biên an toàn timeout:**
  - Upload + kiểm tra full decode FFmpeg/FFprobe (`52,80 MB`): **4,06s** (inspect `3,85s`, chỉ dùng **6,4%** trần decode `60s`).
  - Chuẩn hóa WAV lossless (`105,60 MB`): **5,21s** (chỉ dùng **2,9%** trần `AUDIO_FFMPEG_TIMEOUT_MS=180s`).
  - AssemblyAI STT 3.7 (`assemblyai-stt-3-7`, **1 provider call**, upload WAV `105,60 MB` bằng stream `openAsBlob`): **70,27s** (**~47,0x realtime**, chỉ dùng **11,7%** trần `ASSEMBLYAI_TIMEOUT_MS=600s`).
  - Tổng thời gian end-to-end (upload + job + xuất đủ 6 định dạng): **80,71 giây**.
- **Bộ nhớ tiến trình `apps/audio` (lấy mẫu `/proc/<pid>/status` mỗi 1 giây, 80 mẫu):**
  - `VmRSS` nhàn rỗi: `168,3 MiB`; trung bình: `228,7 MiB`; **đỉnh `VmRSS`: `266,0 MiB`** (**đỉnh `VmHWM`: `285,1 MiB`**) — xác nhận stream đĩa và `openAsBlob` giữ bộ nhớ dưới `300 MiB` kể cả khi xử lý WAV >105 MB.
- **Tốc độ xuất 6 định dạng trên 289 segment (12.449 từ tiếng Việt):**
  - `JSON`: `21 ms` (`177,3 KB`), `TXT`: `14 ms` (`77,2 KB`), `SRT`: `11 ms` (`82,9 KB`), `MD`: `11 ms` (`84,8 KB`), `XLSX`: `55 ms` (`38,2 KB`, 2 sheet `Transcript`/`Metadata`), **`PDF`: `144 ms` (`75,9 KB`, 20 trang nhúng font tiếng Việt)**.
- **Tính toàn vẹn Transcript v2 (55 phút):** **289 segments**, **2 speakers** nữ tách ổn định xuyên suốt 55 phút (`speaker_1`: 86,2%, `speaker_2`: 10,3%); độ dài segment `avg = 11,02s`, `p95 = 18,33s`, `max = 20,40s`, `> 25s: 0`; `0` lỗi timestamp, `0` segment đảo chiều, `0` khoảng trắng thừa, `0` nhiễu float.
- **Cập nhật liên dịch vụ App API (`APP-07` & đồng bộ lỗi):**
  - Bổ sung bảng `TranscriptRevision` (migration cộng thêm `20261212150000_transcript_revisions`) và các route `GET /api/meetings/:id/transcript`, `GET /api/meetings/:id/transcript/revisions`, `POST /api/meetings/:id/transcript/revisions`: giữ bản gốc Audio (Revision 1) hoàn toàn bất biến, cho phép tách/gán lại speaker theo từng segment, đổi tên speaker và chỉnh nhẹ text (giữ nguyên `id`/`start`/`end`), chặn ghi đè đồng thời bằng `409 REVISION_CONFLICT`, kiểm tra chủ sở hữu (`404`) và hạn lưu (`410 AUDIO_EXPIRED`).
  - Đồng bộ `INVALID_MULTIPART` (400 pre-creation rejection) và nhận diện `PROVIDER_KEY_MISSING`/`OPENAI_KEY_MISSING` (503) trong `apps/api/src/audio/audio-client.ts`.
  - Giới hạn môi trường: benchmark 55 phút chạy trên instance Audio độc lập ở local với PostgreSQL 17 và AssemblyAI API thật (chưa đo qua ingress/reverse proxy staging từ xa).

## Cập nhật kiểm chứng contract v2 và tích hợp liên dịch vụ — 10/12/2026

- **Gia cố validation & ranh giới Transcript v2 (`AUD-01`):**
  - Chặn tra cứu prototype key và query parameter lạ trên `/export` (`INVALID_EXPORT_FORMAT`) và `/media` (`INVALID_MEDIA_VARIANT`); chuẩn hóa lỗi Busboy multipart thành `400 INVALID_MULTIPART` kèm dọn sạch file tạm trong `incoming/`; trả `Retry-After: 2` khi `429 UPLOAD_BUSY`; thống nhất `410 AUDIO_EXPIRED` trong giao dịch `renameSpeaker`.
  - Bảo đảm mọi segment trong Transcript v2 có `0 <= start < end <= duration_sec` (kể cả khi kẹp biên dung sai `0.05s`) và `text` không rỗng khoảng trắng, tương thích trực tiếp với `ExtractionRequest` v1 của LLM Service.
  - Bổ sung bộ fixtures chuẩn `AUD-01` tại [`apps/audio/test/fixtures/contract-v2/`](../../apps/audio/test/fixtures/contract-v2/) (audio nhiều speaker có overlap, MP4 có `source_audio_start_sec: 0.25` và speaker `unknown`, ca không phát hiện lời nói, metadata và job/error).
- **Kết quả chạy kiểm thử tự động offline/local:**
  - `pnpm --filter @meeting-minutes/audio exec prisma validate --config prisma.config.ts`, `lint`, `typecheck`, `build`: **Pass**.
  - `pnpm --filter @meeting-minutes/audio test:audio`: **50/50 pass**, 0 fail, 0 skip.
  - `pnpm --filter @meeting-minutes/audio test:http` (PostgreSQL 17 riêng, provider giả): **17/17 pass**, 0 fail, 0 skip — bao phủ đủ 5 định dạng (`wav`, `mp3`, `m4a`, `webm`, `mp4`) đi xuyên qua worker `upload → process → job → transcript`, biên 100 MB / >60 phút (`AUDIO_TOO_LONG`), file rỗng/hỏng, multipart lỗi, `UPLOAD_BUSY` (`Retry-After: 2`), `X-Audio-Process-If`, Range `206` (bounded/open-ended/suffix) và `416`, khôi phục sau restart và hết hạn/xóa vật lý.
  - `pnpm --filter @meeting-minutes/audio test:app-integration` (Next.js production rewrite + App API + Audio Service + 2 database PostgreSQL 17): **1/1 pass** — bao phủ WAV >10 MiB và MP4 có `audio_start_sec` offset (retention 30/60 ngày), đối chiếu SHA-256, Range `206`/`416`, mốc `segments[0].start` theo timeline nguồn, chặn quyền tài khoản khác (`404`) và chặn đọc/dọn vật lý khi hết hạn (`410`/`404`) trong khi metadata meeting vẫn đọc được.
  - `pnpm --filter @meeting-minutes/audio verify:staging` chạy thử với instance Audio độc lập trên PostgreSQL 17: **Pass** cho đủ 5 định dạng, Range `206`/`416`, kiểm tra lỗi đầu vào và `DELETE`.
- **Giới hạn xác minh:** Các suite tự động ở trên dùng provider giả để kiểm tra contract, bảo mật biên và độ bền hệ thống; không thay thế nghiệm thu ASR live trên host staging hoặc nghiệm thu UI tua trình phát của `APP-10`.

## Kiểm thử provider thật trên hội thoại tiếng Việt (YouTube CC `69mGjc54FYA`) — 10/12/2026

- **Nguồn mẫu:** Video hội thoại Creative Commons Attribution `69mGjc54FYA` (*TALK SHOW: Startup - gọi vốn và những điều cần lưu ý (Phần 1)*), cắt hai đoạn MP3 150,024 giây (2,3 MB mỗi đoạn) chạy qua `apps/audio` với provider thật `gpt-4o-transcribe-diarize` (`language=vi`, `response_format=diarized_json`, `chunking_strategy=auto`). Toàn bộ audio, phụ đề và kết quả xuất lưu cục bộ tại `artifacts/private/youtube-eval-20261210/` (đã gitignore, không đưa vào Git).
- **Số liệu vận hành:**
  - Đoạn 1 (`00:10–02:40`, 3 người nói thực tế: 1 nam + 2 nữ): `completed`, 1 attempt, **1 provider call**, **77,6 giây**, **22 segments**, `0` lỗi timestamp, xuất đủ 6 định dạng (`json`, `txt`, `srt`, `md`, `xlsx`, `pdf`). Model phát hiện **2 speaker** (`speaker_1`, `speaker_2`).
  - Đoạn 2 (`11:20–13:50`, 1 người nói chính, có nhạc nền nhẹ): `completed`, 1 attempt, **1 provider call**, **76,2 giây**, **9 segments**, `0` lỗi timestamp, xuất đủ 6 định dạng. Model giữ đúng **1 speaker** (`speaker_1`).
- **Đánh giá chất lượng khi nghe đối chiếu:**
  - Nhận diện tiếng Việt tự nhiên, dấu câu và nhiều thuật ngữ tiếng Anh phổ biến (`founder`, `CEO`, `Product Manager`, `Investment Team`, `NGO`) tốt hơn rõ rệt so với auto-caption của YouTube.
  - **Hạn chế ghi nhận:**
    1. *Gộp nhầm người nói cùng giới tính (Đoạn 1):* hai người nói nữ có chất giọng/vùng miền khác nhau bị gộp chung vào cùng nhãn `speaker_2`.
    2. *Lỗi tên riêng / OOV:* các tên tổ chức/thương hiệu ít phổ biến bị phiên âm lệch (`Spiderum` → `Spyroom`/`showroom`/`Fireroom`, `Reapra` → `Aveda`/`Viagra`/`VFI`/`Ria Pha`).
    3. *Segment dài ở đoạn độc thoại:* Đoạn 2 có segment dài 20–26 giây, làm hạn chế độ chính xác khi tua theo segment.
    4. *Nén cố định MP3 32 kbps:* `prepareAudio` đang ép `32k` cho mọi độ dài, ngay cả file ngắn 2,3 MB.
- **Hướng cải thiện đề xuất:**
  1. Áp dụng bitrate thích ứng (giữ `64k–96k` cho file ngắn/trung bình khi vẫn dưới ngưỡng 24 MB của provider, chỉ hạ `32k` cho file dài).
  2. Nghiên cứu truyền danh sách tên riêng/từ khóa cuộc họp vào prompt/context nếu provider hỗ trợ và cân nhắc chia sub-segment theo câu cho UI seek.
  3. Nối luồng sửa/gán nhãn speaker (`PATCH /api/audio/{id}/speakers/{speaker_id}`) lên UI `APP-10` trước khi chạy LLM và chuẩn bị phương án thay thế provider trước mốc `26/02/2027`.

## Pipeline một model — kiểm tra 27/10/2026

- Kiểm tra thật riêng với 60 giây đầu của mẫu VietMed ghép bên dưới: một job,
  một attempt, **1 provider call**, hoàn thành trong khoảng 35 giây. JSON v2
  có 14 segment; text và timestamp từng segment khớp response provider. Đã
  tải JSON/TXT/SRT/Markdown/Excel/PDF; Excel có Transcript/Metadata, PDF một
  trang. Trên 55,25 giây overlap với nhãn clip, 40,026 giây khớp (72,45%) sau
  mapping tối ưu; không phải DER. Không tính WER/CER vì file 60 giây cắt giữa
  một clip tham chiếu. File riêng tại `artifacts/private/audio-single-model-result`.
- Đánh giá offline lại checkpoint diarization thật của lần 604,2 giây cũ bằng
  normalizer v2, không gọi provider thêm: 81 segment; WER token cách dấu cách
  16,76%, CER bỏ dấu cách 12,86%; 0 timestamp segment ngoài giới hạn. So khớp
  duration với metadata clip: 484,52/562,44 giây, 86,15%, mapping speaker chọn
  tối ưu trên chính mẫu. Đây là **replay dữ liệu cũ**, không phải một lần chạy
  provider mới và không phải DER.
- Scoring duration có thể đếm trùng nếu segment provider overlap, không chấm
  đầy đủ khoảng im lặng, thiếu speech hoặc speech chồng; nhãn tham chiếu là
  nhãn clip thay vì VAD liên tục. Mẫu là các clip ghép, không phải họp tự nhiên.
- Test tự động và HTTP dùng provider giả, tách biệt khỏi lần chạy thật; không
  chứng minh chất lượng tổng quát hoặc khả năng xử lý file dài 60 phút.

> Các số đo và mô tả bên dưới thuộc pipeline hai model cũ; không đại diện cho chất lượng pipeline v2.

## Nối khe hở speaker — kiểm tra 27/10/2026

- Quy tắc mới chỉ nối khe hở tối đa 0,75 giây giữa hai lượt cùng nhãn khi
  không có lượt khác chồng vào. JSON đánh dấu từng từ `bridged_gap`; PDF và
  Markdown đánh dấu đoạn có từ suy ra. Nhãn này vẫn cần nghe kiểm tra.
- Chạy một job với 300 giây đầu của mẫu VietMed ghép bên dưới, một attempt,
  2 provider calls, thời gian từ tạo job đến hoàn thành khoảng 222 giây. So
  sánh trước/sau dùng **cùng checkpoint**, không gọi lại provider.
- Đối chiếu tại midpoint từ với metadata clip: 1.161 từ có tham chiếu, số
  `unknown` giảm 29 → 19. Trong 10 từ được gán mới, 8 khớp và 2 không khớp
  nhãn clip. Số từ khớp tổng thể tăng 842 → 850; mapping speaker được chọn từ
  kết quả trước sửa và giữ nguyên khi so sánh. Đây không phải DER: phép đo bỏ
  qua từ ASR bỏ sót, không dùng nhãn hoạt động giọng nói liên tục, và mapping
  được tối ưu trên cùng mẫu.
- Không đổi nội dung hoặc timestamp của 1.193 từ; không có timestamp nằm ngoài
  300 giây. So với transcript đối chiếu, WER theo token cách bởi dấu cách là
  18,98% trên 294 giây đầu và 1.238 token tham chiếu. Dừng ở ranh giới clip
  hoàn chỉnh vì clip kế tiếp bị cắt tại giây 300; thước đo này gần mức âm tiết
  tiếng Việt, không phải tách từ ngôn ngữ học.
- PDF 3 trang có dấu tiếng Việt, các đoạn suy ra được đánh dấu; câu “hay không
  ạ” không còn tách ở ví dụ đầu. Vẫn còn từ chưa rõ người nói, lỗi nhận dạng,
  và câu bị cắt ở biên trang/giới hạn 20 giây. Mẫu đã ghép, không phải cuộc họp
  tự nhiên; chưa đủ kết luận chất lượng tổng quát hoặc xác thực danh tính.
- File chạy và số liệu riêng nằm trong `artifacts/private/audio-gap-check-result`;
  đây là dữ liệu local không commit. Các file kết quả 10 phút cũ không bị ghi đè.

## Kiểm tra sau khi chuyển vào apps — 27/10/2026

- Audio service được chuyển từ `services/audio` vào `apps/audio`; API, database
  và storage vẫn độc lập, chưa nối frontend hoặc LLM.
- Build, lint, typecheck, 40 test audio và 12 test HTTP đều pass. Test HTTP dùng
  PostgreSQL thật và provider giả; không coi đó là kiểm tra provider thật.
- Kiểm tra riêng với provider thật trên 60 giây đầu của mẫu VietMed ghép mô tả
  bên dưới: job hoàn thành trong khoảng 47 giây, 2 provider calls; transcript
  có 17 segment, 261 word timestamps và không có word timestamp ngoài khoảng
  audio. Một số từ có speaker `unknown`.
- Đã tải được JSON, TXT, SRT, Markdown, XLSX và PDF; đọc lại các sheet Excel và
  trích được chữ từ PDF. Kết quả là transcript, không phải biên bản LLM.
- Đây là một lần chạy trên một mẫu ghép, không chứng minh độ ổn định hoặc chất
  lượng tổng quát. Kết quả riêng lưu tại `artifacts/private/audio-move-check-result`,
  không đưa transcript vào Git.

## Phạm vi đã triển khai

Service độc lập `apps/audio`, port 3002, database `meeting_minutes_audio`,
schema/migration và storage riêng. App API không chứa endpoint audio.

Đã có upload 5 định dạng, kiểm tra metadata/decode, chuẩn hóa/chunking, job có
checkpoint và retry/restart, OpenAI Whisper + diarization, transcript theo từ/
segment/speaker, sửa tên speaker, media Range, export JSON/TXT/SRT/MD/XLSX/PDF,
DELETE và expiry 30/60 ngày **xóa cả transcript/checkpoint**.

App/LLM, thông báo, auth người dùng và biên bản sáu module vẫn thuộc đợt tích hợp
sau. Đây là hoàn thành phạm vi service audio, không phải nghiệm thu toàn sản phẩm.

## Kiểm tra chức năng

| Nhóm                                                    | Kết quả                                                           |
| ------------------------------------------------------- | ----------------------------------------------------------------- |
| Helper/FFmpeg/chunk/provider contract/transcript/export | **40/40 pass**, không skip                                        |
| HTTP với PostgreSQL riêng, provider giả                 | **12/12 pass**, không skip                                        |
| Lint/build/typecheck toàn workspace                     | Pass                                                              |
| Docker build độc lập                                    | Pass                                                              |
| Docker health/upload/source Range/delete                | Pass trên cổng kiểm tra 3003                                      |
| Provider thật                                           | Hoàn thành mẫu tiếng Việt 604,2 giây                              |
| File xuất thật                                          | Đủ 6 định dạng; XLSX đọc lại được, PDF trích xuất được tiếng Việt |

Test HTTP gồm: auth, năm format, UTC 30/60 ngày, file thiếu/sai, path không lộ,
đúng biên 100 MB và vượt biên, process đồng thời/idempotent, sửa speaker,
download/export, Range, persist qua restart, retry tái dùng checkpoint,
expiry xóa transcript, DELETE khi provider đang chạy, khôi phục running job,
chặn đổi cấu hình checkpoint, giới hạn retry và singleton worker lock.

Môi trường local: Node 25.8.2, FFmpeg/FFprobe 6.1.1, PostgreSQL 17.
Docker: Node 24, FFmpeg 5.1.x từ Debian, PostgreSQL 17. Không yêu cầu GPU local.
Test provider contract dùng stub có kiểm soát, không được tính là provider thật.

## Dữ liệu kiểm thử thật

Nguồn người dùng đưa: [Twine Vietnamese General Conversation](https://www.twine.net/dataset/vietnamese-general-conversation-data).
Trang này chỉ có request sample/quote, link download trỏ `#`. Sau khi người dùng
đồng ý nguồn công khai khác, dùng [VietMed của tác giả](https://huggingface.co/datasets/leduckhai/VietMed),
split dev, dataset card khai báo MIT; [repo tác giả](https://github.com/leduckhai/MultiMed/tree/master/VietMed).

- Tạo mẫu **604,2 giây** từ **96 clip**, hai người `VietMed_006_a`/`VietMed_006_b`.
- Giữ thứ tự số clip riêng từng speaker, luân phiên block 5 clip, gap 0,2 giây;
  không lặp utterance, không chèn lời TTS.
- Đây là **mẫu ghép hai người nói**, không phải hội thoại liên tục nguyên bản;
  domain y tế, một recording gốc, audio điện thoại 8 kHz.
- SHA256 parquet nguồn: `ddbce77039a150053a3a6dbe7c92c8f07a7924537a4681a1a1788aa2f917b18b`.
- Manifest từng clip, gold text/speaker/timeline và toàn bộ kết quả ở
  `artifacts/private`, đã gitignore. Không commit recording/transcript thật.

Script tái tạo: `apps/audio/scripts/prepare-vietmed.py` (Python với
numpy/pyarrow/soundfile). Đánh giá: `apps/audio/scripts/evaluate-vietmed.py`.
Đường dẫn mặc định chạy từ root repo:

```sh
python3 apps/audio/scripts/prepare-vietmed.py
pnpm audio:file artifacts/private/vietmed/conversation-10min.wav artifacts/private/audio-result
python3 apps/audio/scripts/evaluate-vietmed.py
```

## Kết quả chất lượng mẫu này

| Chỉ số                                                   | Kết quả                     |
| -------------------------------------------------------- | --------------------------- |
| Model transcription                                      | `whisper-1`                 |
| Model diarization                                        | `gpt-4o-transcribe-diarize` |
| Gold whitespace tokens                                   | 2.583                       |
| Output whitespace tokens / word entries                  | 2.397                       |
| WER theo token cách nhau bằng khoảng trắng               | **19,28%**                  |
| CER (không tính khoảng trắng)                            | **14,89%**                  |
| Nhãn speaker được model phát hiện                        | 2                           |
| Speaker agreement tại midpoint từ có gold clip tương ứng | **84,10%** trên 2.340 từ    |
| Từ chưa rõ speaker trong 2.340 từ đối chiếu              | 48                          |
| Word timestamp ngoài `[0, duration]` hoặc đảo chiều      | 0                           |
| Segment sau ghép                                         | 101                         |

Chuẩn hóa WER/CER: Unicode NFC, lowercase, punctuation → spaces, gộp khoảng
trắng, giữ dấu tiếng Việt; CER bỏ khoảng trắng. Whitespace-token WER tiếng Việt
thường gần mức âm tiết, không phải word segmentation ngôn ngữ học.

Speaker mapping tối ưu sau inference để bỏ khác biệt tên nhãn. Điểm speaker dùng
metadata clip tại midpoint **từ đã nhận dạng**, bỏ qua gap; không có gold VAD/turn
liên tục, không phạt từ bị ASR bỏ mất. Vì vậy **84,10% không phải DER hoặc độ
chính xác speaker tổng quát**. Không dùng phép so sánh này để suy ra chất lượng
cuộc họp tự nhiên/chồng tiếng hoặc nhận diện danh tính.

Trước khi sửa xử lý từ có timestamp start=end, speaker score cùng dữ liệu là
77,74%, 228 từ unknown. Bản cuối giữ timestamp, dùng point containment với một
turn duy nhất; vùng nhiều turn vẫn unknown. Không thay đổi gold, audio hoặc
Whisper text/timing. Đây là sửa quy tắc hợp lệ cho zero-duration words, được test
riêng; mẫu này đã được dùng debug nên cần một tập holdout khác trước nghiệm thu.

**Kết luận chất lượng:** pipeline chạy đầy đủ nhưng transcript vẫn cần nghe/sửa;
WER 19,28% chưa phù hợp để coi văn bản tự động là hoàn toàn chính xác. Chưa có
ngưỡng chất lượng được chốt trước test. Chưa đo DER/WER trên tập holdout hoặc
benchmark đủ nhiều vùng miền, tiếng ồn và họp tự nhiên.

## Latency, retry và bằng chứng provider

- Audio ID: `90b47720-e48e-441b-92dd-44dbc6e1d07f`.
- Job ID: `bdd17939-a344-4c3e-8f8a-0fcabea010d9`.
- Queue lúc `2026-10-25T11:39:42.262Z`, hoàn thành provider lần đầu
  `2026-10-25T11:51:24.321Z`: khoảng **11 phút 42 giây**, gồm timeout/retry và
  restart chủ động; không phải baseline inference latency ổn định.
- Job ghi nhận **6 provider attempts**: hai request Whisper cho hai chunk,
  bốn attempt diarization (có timeout/hủy trước khi thành công).
- Timeout diarization 180 giây không đủ trong lần chạy này; bản cuối mặc định
  diarization 600 giây, Whisper 180 giây, override tối đa 600 giây.
- Hai lượt chạy job để hoàn thành provider; lượt thứ ba chỉ rebuild từ checkpoint
  sau sửa zero-duration mapping, **không gọi provider thêm**, count vẫn 6.
- Có thêm **một diagnostic diarization 30 giây** ngoài job: HTTP 200, 15,506 giây,
  request ID `req_7571bcd4fd7d42efb7afea5826fbc743`. Tổng thí nghiệm gồm 7 attempt,
  không được báo chỉ có các request thành công.
- Chưa có số tiền billing xác nhận; không suy ra chi phí thực tế từ test count.

Không tự retry lại toàn bộ mẫu thật để cải thiện số đo latency. Checkpoint nằm
trong DB và sẽ bị xóa cùng audio; các bản download/manifest local là artifact
kiểm thử riêng, server không tự xóa được bản client đã tải.

## Giới hạn bàn giao

- Chỉ một instance worker/database/storage, phù hợp demo/dev nội bộ; không scale
  ngang hoặc cam kết exactly-once provider.
- Biên chunk, từ zero-duration, tiếng nói chồng và nhãn unknown cần review.
- API key service không thay thế auth/ownership của App và HTTPS khi public.
- File nguồn tối đa 100 MB/60 phút; chưa benchmark thực tế file dài 60 phút qua
  provider. Biên duration/bytes và multi-chunk đã có test local.
- OpenAI thông báo vòng đời hai model hiện dùng đến 26/02/2027; cần kế hoạch
  thay provider contract trước mốc đó. [Tài liệu OpenAI](https://developers.openai.com/api/docs/guides/speech-to-text).
