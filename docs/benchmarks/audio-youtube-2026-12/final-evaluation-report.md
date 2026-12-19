# Báo cáo đánh giá tổng thể chiến dịch kiểm thử 20 file audio tiếng Việt (`apps/audio`)

- **Ngày thực hiện:** 2026-12-19
- **Nhánh làm việc:** `feature/audio-youtube-benchmark-eval` (tách từ `develop` `e7fcd8d`, giữ nguyên nhánh, chưa merge)
- **Phạm vi thực nghiệm:** **20 file audio tiếng Việt độc lập** (**9,24 giờ / 554,2 phút**), tổng cộng **25 lượt chạy thật** (**9,56 giờ** audio xử lý qua API, không dùng mock):
  - **Phase 1A:** 5 file ngắn (`< 5 phút`, đủ 5 định dạng `mp3`/`m4a`/`webm`/`mp4`/`wav`) chạy bằng **OpenAI `gpt-4o-transcribe-diarize`**.
  - **Phase 1B:** cùng 5 file ngắn chạy bằng **AssemblyAI `assemblyai-stt-3-7`** để đối chiếu trực tiếp ([chi tiết so sánh Phase 1](short-comparison-gpt-vs-assemblyai.md)).
  - **Phase 2:** 15 file dài (**16,0 – 58,3 phút**, chạm **97,2%** giới hạn 60 phút) chạy bằng **AssemblyAI `assemblyai-stt-3-7`**.
- **Ghi chú chuyển nguồn dữ liệu:** Kế hoạch ban đầu dùng `yt-dlp` tải 20 video YouTube tiếng Việt có phụ đề, nhưng YouTube chặn bằng cổng chống bot (`Sign in to confirm you're not a bot`) sau bước dò metadata (commit `09ebd32` lưu manifest gốc). Theo yêu cầu tìm nguồn khác phù hợp, chiến dịch chuyển sang **RSS feed podcast tiếng Việt công khai** (Anchor/Spotify CDN — tải trực tiếp MP3 hợp lệ; `long-05` thay từ Buzzsprout HTTP 403 sang tập Anchor `Vietnam Innovators (Tiếng Việt)`) kết hợp **mẫu hội thoại 2 người nói có transcript chuẩn con người** `VietMed` (`short-05`) để đo WER/CER chính xác.

## 1. Tóm tắt kết quả điều hành

| Chỉ số tổng thể | Kết quả |
| --- | --- |
| Tỷ lệ hoàn thành end-to-end | **25 / 25 (100%)** *(lưu ý `short-03` gặp `415` ở lần upload đầu khi gửi `video/webm`, đã ghi nhận là lỗi P2)* |
| Tổng `provider_calls` > 1 / retry | **0 / 25** (1 provider call/job ở cả 25 lượt) |
| Tổng số segment / số từ | **3.393 segment** / **131.262 từ** tiếng Việt |
| Lỗi timestamp (OOB / inverted / unsorted) | **0** |
| Segment rỗng / thừa whitespace / non-NFC | **0** |
| Segment `speaker: unknown` | **0** |
| Cảnh báo lặp hallucination (n-gram >= 4 lần) | **0** |
| Kiểm tra đủ 6 định dạng export (`json`, `txt`, `srt`, `md`, `xlsx`, `pdf`) | **25 / 25 (100%)** |
| Số cảnh báo/lỗi trong server logs (`server-openai.log`, `server-assemblyai.log`) | **0 ERROR / 0 WARN** |
| Định dạng container đã kiểm chứng | `m4a` (8), `mp3` (7), `webm` (5), `mp4` (3), `wav` (2) |
| Độ chính xác gold `short-05` (2 người nói) | **AssemblyAI: WER 12,84% / CER 9,55%** vs OpenAI: WER 17,21% / CER 12,69% |
| Thời gian xử lý tối đa (file 58,3 phút / 56,0 MB) | **73,65s** (`47,50x` realtime); chậm nhất `long-12` (57,2m): **81,17s** (`42,30x`) |
| Đỉnh bộ nhớ tiến trình `apps/audio` (`VmRSS`) | **316,2 MiB** (ổn định 308–316 MiB xuyên suốt 5 file dài 53–58 phút liên tiếp) |

## 2. Kết quả chi tiết toàn bộ 25 lượt chạy

| Case | Provider | Format | Thời lượng | Dung lượng | Upload | Process | RTF | Export (6 fmt) | Peak RSS | Speaker (kỳ vọng) | Segment (max) | `>20s`/`>25s` | Từ (WPM) | Coverage | Max gap | Dấu/100t |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `short-01` | OpenAI | `mp3` | 175,9s | 2,82 MB | 0,28s | 82,68s | 2,13x | 0,09s | 202,7 MiB | 1 (1) | 44 (11,10s) | 0/0 | 724 (246,9) | 86,2% | 0,70s | 7,46 |
| `short-01` | AssemblyAI | `mp3` | 175,9s | 2,82 MB | 0,26s | 24,06s | 7,31x | 0,09s | 207,5 MiB | 1 (1) | 16 (20,01s) | 1/0 | 720 (245,5) | 93,8% | 1,82s | 4,44 |
| `short-02` | OpenAI | `m4a` | 178,9s | 2,24 MB | — | 66,14s | 2,70x | 0,08s | 221,2 MiB | **2 (1)** | 53 (10,90s) | 0/0 | 662 (222,0) | — | — | 8,61 |
| `short-02` | AssemblyAI | `m4a` | 178,9s | 2,24 MB | 0,22s | 27,06s | 6,61x | 0,08s | 212,6 MiB | 1 (1) | 21 (12,00s) | 0/0 | 661 (221,7) | — | — | 6,66 |
| `short-03` | OpenAI | `webm` | 218,6s | 1,58 MB | — | 76,66s | 2,85x | 0,06s | 221,3 MiB | 1 (1) | 44 (23,20s) | 1/0 | 718 (197,1) | — | — | 7,94 |
| `short-03` | AssemblyAI | `webm` | 218,6s | 1,58 MB | — | 25,56s | 8,55x | 0,06s | 212,8 MiB | 1 (1) | 21 (19,10s) | 0/0 | 721 (197,9) | — | — | 4,72 |
| `short-04` | OpenAI | `mp4` | 285,0s | 3,64 MB | — | 103,71s | 2,75x | 0,06s | 226,7 MiB | 1 (1) | 45 (15,20s) | 0/0 | 1.013 (213,3) | — | — | 4,84 |
| `short-04` | AssemblyAI | `mp4` | 285,0s | 3,64 MB | — | 25,57s | 11,15x | 0,05s | 212,8 MiB | 1 (1) | 24 (18,76s) | 0/0 | 1.024 (215,6) | — | — | 3,03 |
| `short-05` | OpenAI | `wav` | 294,1s | 4,71 MB | — | 109,72s | 2,68x | 0,09s | 226,8 MiB | **3 (2)** | 47 (25,25s) | 3/1 | 1.248 (254,6) | — | — | 3,93 |
| `short-05` | AssemblyAI | `wav` | 294,1s | 4,71 MB | — | 30,07s | 9,78x | 0,05s | 213,1 MiB | 2 (2) | 31 (17,10s) | 0/0 | 1.260 (257,0) | — | — | 2,14 |
| `long-01` | AssemblyAI | `m4a` | 1.362,0s | 16,54 MB | 1,31s | 40,59s | 33,56x | 0,11s | 243,1 MiB | 2 (2+) | 143 (19,81s) | 0/0 | 3.863 (170,2) | 96,4% | 11,33s | **14,96** |
| `long-02` | AssemblyAI | `mp3` | 960,0s | 23,13 MB | 1,38s | 37,58s | 25,55x | 0,09s | 243,0 MiB | 1 (1) | 78 (20,28s) | 2/0 | 3.397 (212,3) | 90,5% | 1,87s | 2,71 |
| `long-03` | AssemblyAI | `webm` | 1.077,1s | 8,46 MB | 1,82s | 40,59s | 26,54x | 0,09s | 243,0 MiB | 1 (1) | 80 (19,74s) | 0/0 | 4.036 (224,8) | 92,8% | 7,51s | 1,98 |
| `long-04` | AssemblyAI | `mp4` | 1.227,9s | 15,50 MB | 1,16s | 57,12s | 21,50x | 0,10s | 239,1 MiB | 1 (1) | 118 (20,11s) | 2/0 | 5.048 (246,7) | 94,7% | 5,82s | 4,79 |
| `long-05` | AssemblyAI | `m4a` | 1.416,2s | 22,90 MB | 1,34s | 45,10s | 31,40x | 0,14s | 212,9 MiB | 3 (2+) | 124 (20,34s) | 1/0 | 5.138 (217,7) | 94,1% | 17,98s | 1,69 |
| `long-06` | AssemblyAI | `m4a` | 1.724,9s | 27,90 MB | 1,75s | 49,61s | 34,77x | 0,10s | 229,0 MiB | 3 (2+) | 150 (20,27s) | 1/0 | 6.589 (229,2) | 95,1% | 10,76s | 2,08 |
| `long-07` | AssemblyAI | `mp3` | 1.522,3s | 24,36 MB | 1,62s | 48,10s | 31,65x | 0,14s | 255,2 MiB | 2 (2+) | 155 (17,86s) | 0/0 | 7.093 (279,6) | 92,6% | 17,87s | 4,22 |
| `long-08` | AssemblyAI | `webm` | 1.553,2s | 10,84 MB | 2,59s | 48,10s | 32,29x | 0,10s | 255,3 MiB | 2 (2+) | 140 (20,34s) | 1/0 | 5.978 (230,9) | 94,6% | 15,03s | 3,03 |
| `long-09` | AssemblyAI | `m4a` | 2.079,3s | 26,11 MB | 1,67s | 52,61s | 39,52x | 0,12s | 263,9 MiB | **7** *(xem #2)* | 197 (20,55s) | 1/0 | 6.657 (192,1) | 90,2% | 25,69s | 2,91 |
| `long-10` | AssemblyAI | `mp3` | 2.272,9s | 36,37 MB | 2,27s | 58,64s | 38,76x | 0,11s | 273,7 MiB | 2 (1) | 199 (20,04s) | 1/0 | 9.285 (245,1) | 95,7% | 11,09s | 2,20 |
| `long-11` | AssemblyAI | `m4a` | 3.331,8s | 41,74 MB | 2,44s | 75,15s | 44,33x | 0,17s | 308,2 MiB | **4** *(2+)* | 372 (20,09s) | 1/0 | 13.564 (244,3) | 95,8% | 8,88s | 2,49 |
| `long-12` | AssemblyAI | `webm` | 3.433,7s | 28,53 MB | 5,82s | 81,17s | 42,30x | 0,15s | 312,5 MiB | 3 (2+) | 428 (20,22s) | 1/0 | 13.185 (230,4) | 93,4% | **36,21s** | 2,84 |
| `long-13` | AssemblyAI | `mp3` | 3.430,1s | 54,88 MB | 2,88s | 70,65s | 48,55x | 0,14s | 312,2 MiB | 2 (2+) | 290 (20,08s) | 2/0 | 12.839 (224,6) | 94,6% | 10,88s | 2,25 |
| `long-14` | AssemblyAI | `m4a` | 3.208,5s | 38,92 MB | 2,69s | 60,15s | **53,34x** | 0,13s | 311,3 MiB | 1 (1) | 242 (20,66s) | 3/0 | 11.463 (214,4) | 94,4% | 11,50s | 2,02 |
| `long-15` | AssemblyAI | `mp3` | **3.498,6s** | **55,98 MB** | 3,21s | 73,65s | 47,50x | 0,16s | **316,2 MiB** | 1 (1) | 331 (20,35s) | 1/0 | 14.376 (246,5) | 94,7% | 7,64s | 3,80 |

*(Ghi chú: chi tiết từng lượt chạy kèm JSON đầy đủ nằm tại thư mục [`runs/`](runs/).)*

## 3. Phân tích mở rộng theo thời lượng & biên an toàn timeout (AssemblyAI)

| Nhóm thời lượng | Số file | Biên thời lượng | `process_sec` TB (max) | RTF TB | `upload_sec` TB (max) | `export_sec` TB (6 fmt) | Peak RSS |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `< 5m` (short) | 5 | 176 – 294s | 26,5s (30,1s) | 8,68x | ~0,2–0,4s | 0,07s | 213,1 MiB |
| `15 – 25m` | 5 | 960 – 1.416s | 44,2s (57,1s) | 27,71x | 1,40s (1,82s) | 0,11s | 243,1 MiB |
| `25 – 40m` | 5 | 1.522 – 2.273s | 51,4s (58,6s) | 35,40x | 1,98s (2,59s) | 0,11s | 273,7 MiB |
| `40 – 58,3m` | 5 | 3.208 – 3.499s | 72,2s (81,2s) | **47,20x** | 3,41s (5,82s) | 0,15s | **316,2 MiB** |

**Số liệu từng công đoạn từ structured server logs (`server-assemblyai.log` & `server-openai.log`):**

| Công đoạn | OpenAI (n=5, `< 5m`) | AssemblyAI (n=20, `2,9m – 58,3m`) | Tỷ lệ dùng trần timeout |
| --- | --- | --- | --- |
| `audio_uploaded` (kiểm tra FFmpeg/FFprobe full decode) | min `95ms`, TB `276ms`, max `442ms` | min `93ms`, TB `1.736ms`, max **`5.772ms`** | ~9,6% trần decode `60s` (`long-12` `.webm`) |
| `job_stage_prepared` (chuẩn hóa WAV/MP3) | min `622ms`, TB `751ms`, max `941ms` | min `94ms`, TB `2.042ms`, max **`6.684ms`** | **3,7%** trần `AUDIO_FFMPEG_TIMEOUT_MS=180s` |
| `job_stage_transcribed` (inference provider) | min `63,9s`, TB `85,8s`, max `106,9s` | min `22,3s`, TB `45,4s`, max **`72,6s`** | **12,1%** trần `ASSEMBLYAI_TIMEOUT_MS=600s` |
| Export `xlsx` / `pdf` (trên 14.376 từ, PDF 24 trang) | max `0,026s` / `0,054s` | max **`0,029s` / `0,110s`** | Rất nhanh, tuyến tính mượt |

**Đánh giá khả năng mở rộng:**
- RTF tăng đều từ **8,68x** (file < 5 phút) lên **47,20x** (file 53–58 phút), tức chi phí cố định khởi tạo job chỉ ~18–20s; thời gian xử lý thực tế tăng rất chậm khi thời lượng tăng gấp 20 lần.
- Bộ nhớ `VmRSS` đi ngang quanh **308–316 MiB** qua 5 file dài 53–58 phút liên tiếp (và có GC thu hồi xuống 212,9 MiB giữa `long-04` và `long-05`), không có dấu hiệu rò rỉ bộ nhớ nghiêm trọng.
- Đáng chú ý file `.webm` (`long-12`, 57,2m, 28,5 MB Opus) có `upload_sec = 5,82s` (gấp đôi file MP3 `55,98 MB` cùng độ dài ở `long-13` là `2,88s`) do chi phí full decode Opus bằng FFmpeg. Vẫn còn dư biên rất lớn so với timeout decode `60s`.

## 4. Phân tích chất lượng transcript & các hiện tượng bất thường đã xác minh

- **`long-01` (14,96 dấu câu / 100 từ):** Kiểm tra cho thấy có `336` dấu phẩy, `163` dấu chấm, **`77` dấu hỏi chấm** và `2` dấu hai chấm (`0` dấu ba chấm `...`) — phản ánh đúng dạng talkshow hỏi-đáp tương tác (*InnoEx Talks #3*), không phải lỗi sinh dấu lặp.
- **`long-12` (`max_gap_sec = 36,21s`):** Nằm tại mốc `[22,24s → 58,45s]` ngay sau đoạn cold-open teaser — tương ứng đoạn nhạc mở đầu tiêu chuẩn của *Have A Sip*, không mất lời thoại giữa tập.
- **`long-09` (`7 speaker` phát hiện):** Tập *Bít Tất — Orange ft Hiển Bùi* có **4 người nói chính** (`speaker_6`: 91 seg / 45,1%; `speaker_4`: 63 seg / 28,5%; `speaker_5`: 24 seg / 9,3%; `speaker_1`: 16 seg / 6,2%), nhưng sinh thêm **3 nhãn micro-speaker chỉ xuất hiện 1 segment** (`speaker_2`: 11,2s lúc 15,7s; `speaker_3`: 6,8s lúc 31,5s; `speaker_7`: 4,3s lúc 20m09s) — dấu hiệu thực tế của **tách dư cục bộ ở đoạn intro/nhạc nền/xen ngắn**.
- **Tốc độ nói (WPM) & Speech Coverage (AssemblyAI):** Toàn bộ 20 file có WPM từ `170,2` đến `279,6` (trung vị **`227,0 WPM`**) và speech coverage từ **`90,2%` đến `96,4%`** (TB **`93,9%`**) — nhất quán, không có file nào bị rớt nội dung hay hallucination lặp.

## 5. Danh sách lỗi tồn đọng & vấn đề cần theo dõi (P0 – P3)

> Không phát hiện lỗi **P0 (Critical)** hoặc **P1 (High)** chặn phát hành trong phạm vi kiểm thử 25 lượt chạy này.

| Mức | Vấn đề | Bằng chứng / Vị trí | Điều kiện xảy ra & Tác động | Hướng sửa khuyến nghị |
| --- | --- | --- | --- | --- |
| **P2 (Đã sửa)** | File `.webm` audio-only bị từ chối **`415 UNSUPPORTED_AUDIO_FORMAT`** khi client gửi MIME `video/webm` | `apps/audio/src/audio/audio-inspection.ts` (dòng 32–36 trước đây chỉ cho `aliases: ["audio/webm"]`); reproducer ở lần upload đầu `short-03` | Python `mimetypes.guess_type("*.webm")`, một số trình duyệt và HTTP client mặc định gán `video/webm` kể cả cho file WebM/Opus chỉ có audio. Ngược lại `.mp4` đã chấp nhận cả `video/mp4`, `audio/mp4`, `application/mp4`. Gây ma sát/lỗi giả khi tích hợp client. | **Đã khắc phục (`05a0f2d`) & xác minh:** thêm `"video/webm"` vào `formats.webm.aliases`, giữ nguyên FFprobe/EBML DocType `webm`, cấm video và full decode; pass `53/53 test:audio`, `19/19 test:http` và 5 file chạy thật mới ([chi tiết xác minh](verify-webm-fix-report.md)). |
| **P2** | **Diarization tách dư micro-speaker** ở cả 2 model khi không có `speaker_options` | OpenAI: `short-02` (`2/1`), `short-05` (`3/2`). AssemblyAI: `long-09` (3 nhãn 1-segment chiếm 0,21%–0,54%), `long-11` (`speaker_4`: 2 seg / 0,71%) | Podcast có nhạc intro/outro, quảng cáo, đoạn trích hoặc đổi cao độ nhanh dễ sinh thêm nhãn người nói rác, làm tăng công sửa tay cho người dùng trên UI. | Khi App/Web biết trước số người họp, truyền `speaker_options` (`min/max_speakers_expected`); cân nhắc thêm cảnh báo/gợi ý gộp trên UI cho các speaker chiếm `< 1%` thời lượng. |
| **P2** | **Mật độ dấu câu tiếng Việt của AssemblyAI còn thưa và chưa đồng đều** | 20 lượt AssemblyAI: min `1,69`, trung vị **`2,88`**, TB `3,75` dấu/100 từ (`long-05`: `1,69`, `long-03`: `1,98`, `long-14`: `2,02`, `short-05`: `2,14`), thấp hơn rõ rệt so với OpenAI (`3,93–8,61`, TB `6,56`) | Câu dài thiếu dấu phẩy/chấm làm giảm khả năng đọc lướt trên biên bản và có thể làm khó bước chia đoạn của LLM khi gặp monologue dài. | Theo dõi chất lượng tách câu của LLM từ transcript AssemblyAI; thử nghiệm tùy chọn `prompt`/cấu hình mới khi AssemblyAI nâng cấp model tiếng Việt. |
| **P2** | **Chưa nhất quán tên riêng OOV / từ tiếng Anh xen kẽ** khi không truyền `keyterms` | `short-02` (`Evergrande` ↔ `Everender` trong cùng 3 phút), `short-03` (`Success Daily` ↔ `sắc xét đây ly`), `short-04` (`măng đen` ↔ `mang đen`) | Gây sai tên công ty, dự án hoặc thuật ngữ chuyên ngành nếu người dùng không khai báo từ điển ngữ cảnh. | Mở ô nhập `keyterms` / `prompt` tùy chọn trên UI tạo/chạy job của App (chỉ khuyến nghị truyền tên riêng hiếm, tên dự án, từ viết tắt). |
| **P2** | **Nhánh fallback OpenAI `gpt-4o-transcribe-diarize` chậm, tách dư và sắp ngừng hỗ trợ** | Phase 1: chậm hơn AssemblyAI **3,32x** (132s vs 439s), WER gold cao hơn **+4,37 đ%** (`17,21%` vs `12,84%`), segment `25,25s`, mốc EOL OpenAI **26/02/2027** | Nếu cấu hình nhầm `AUDIO_STT_PROVIDER=openai` trong production, latency file 60 phút có nguy cơ vượt biên timeout và sẽ gãy dịch vụ sau 26/02/2027. | Giữ `assemblyai` làm mặc định và lên kế hoạch gỡ/thay nhánh OpenAI cũ trước 26/02/2027. |
| **P3** | **`duration_sec` giữ 6 chữ số thập phân** trong khi `start`/`end` làm tròn 3 chữ số (mili-giây) | Xuất hiện ở **12/25** file `transcript.json` (vd: `1362.048005`, `3498.605714`) | Không gây lỗi contract, nhưng thiếu nhất quán định dạng JSON giữa thời lượng tổng và mốc segment. | Làm tròn `duration_sec` về mức mili-giây (`Math.round(v * 1000) / 1000`) trong normalizer v2. |
| **P3** | **Trần mềm tách utterance của AssemblyAI nhích nhẹ qua 20s** | **13/20** lượt AssemblyAI có 1–3 segment dài `20,01s – 20,66s` (tổng 18/3.160 segment, **`0` segment `> 25s`**) | Không vi phạm contract nhưng hơi vượt mốc `~20s` khi hiển thị/tua đoạn dài. | Chấp nhận được hiện tại; nếu cần chặt hơn, giảm `ASSEMBLYAI_MAX_SEGMENT_SEC` hoặc tinh chỉnh ngưỡng cắt cứng ở `splitWordsIntoSegments`. |
| **P3** | **Ngôn ngữ bị hardcode `"vi"` ở cả hai provider** | `apps/audio/src/audio/audio-provider.ts` (`language_code: "vi"` / `language: "vi"`) | Cuộc họp đa ngôn ngữ hoặc thuần tiếng Anh không thể đổi ngôn ngữ per-job. | Đưa `language` thành trường tùy chọn trong `POST /api/audio/:id/process` (mặc định `"vi"`). |
| **P3** | **Cần kiểm tra soak dài hạn bộ nhớ `VmRSS` và thông lượng đồng thời** | `VmRSS` dao động `207–316 MiB` trong 20 job tuần tự (ổn định 308–316 MiB qua 5 file cuối) | Chưa kiểm chứng đồng thời 3 job 55–60 phút song song (dự kiến RAM đỉnh ~500–800 MiB). | Bổ sung bài đo soak 3 job dài chạy đồng thời trước khi deploy production/staging. |

## 6. Giới hạn xác minh

- Toàn bộ 25 lượt chạy thực hiện trên **instance Audio Service độc lập ở local** (Node `v24.22.3`, FFmpeg `6.1.1`, PostgreSQL `17.11`) với API OpenAI và AssemblyAI thật; **chưa chạy qua reverse proxy/ingress staging từ xa** hoặc luồng đầy đủ `Browser → App → Audio → LLM`.
- Chỉ có `short-05` (VietMed 2 người nói, 8 kHz) có **transcript chuẩn con người (gold)** để tính WER/CER tuyệt đối; 19 tập podcast còn lại không có phụ đề gốc kèm theo nên đánh giá chất lượng qua WPM, speech coverage, kiểm tra bất thường lặp, kiểm tra tính toàn vẹn Transcript v2 và đối chiếu chéo 2 model ở Phase 1.
- Không có nhãn DER liên tục theo thời gian cho 15 file podcast dài; nhận định về micro-speaker dựa trên phân bổ thời lượng/số segment từng nhãn.
- Do YouTube chặn `yt-dlp` bằng cổng chống bot (`Sign in to confirm you're not a bot`), chiến dịch đã không vượt cổng mà chuyển hợp lệ sang nguồn podcast RSS công khai + VietMed gold. Ngoài ra `long-05` gốc trên Buzzsprout trả HTTP 403 nên được thay bằng tập tương đương trên Anchor CDN.
