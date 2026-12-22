# So sánh OpenAI `gpt-4o-transcribe-diarize` vs AssemblyAI `assemblyai-stt-3-7` (5 mẫu ngắn < 5 phút)

- **Ngày thực hiện:** 2026-12-19
- **Nhánh:** `feature/audio-youtube-benchmark-eval`
- **Nguồn mẫu:** 4 tập podcast tiếng Việt ngắn tải trực tiếp từ RSS công khai (`Wealth-Being`, `Lê Mạnh Tuân`, `HIEU.TV`) + 1 mẫu hội thoại 2 người nói có transcript chuẩn con người (`VietMed`, `short-05`), bao phủ đủ **5 định dạng container** mà `apps/audio` hỗ trợ (`mp3`, `m4a`, `webm`, `mp4`, `wav`).
- **Lưu ý phương pháp:** Tất cả 10 lượt chạy đều gọi qua HTTP API thật của `apps/audio` (PostgreSQL 17 local, xuất đủ 6 định dạng `json`/`txt`/`srt`/`md`/`xlsx`/`pdf`, không dùng mock). Trên `short-01..short-04` không có phụ đề người gõ sẵn nên báo cáo dùng **tỉ lệ khác biệt từ vựng giữa 2 model** kèm trích đoạn lệch ngắn (<= 15 từ/đoạn) để đánh giá chéo; riêng `short-05` chấm trực tiếp **WER/CER so với gold transcript** của VietMed.

## 1. Bảng đối chiếu trực tiếp 5 cặp chạy

| Case | Định dạng | Thời lượng | Provider | `process_sec` | Speedup (AAI vs GPT) | Realtime | Speaker (kỳ vọng) | Segment (avg / max) | `>20s` / `>25s` | Số từ (WPM) | Dấu câu / 100 từ | Gold WER / CER | Lệch token chéo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `short-01` | `mp3` | 175,9s | OpenAI GPT | 82,68s | — | 2,13x | 1 (1) | 44 (3,45s / 11,10s) | 0 / 0 | 724 (246,9) | **7,46** | — | — |
| `short-01` | `mp3` | 175,9s | **AssemblyAI** | **24,06s** | **3,44x** | **7,31x** | 1 (1) | 16 (10,31s / 20,01s) | 1 / 0 | 720 (245,5) | 4,44 | — | 5,25% |
| `short-02` | `m4a` | 178,9s | OpenAI GPT | 66,14s | — | 2,70x | **2 (1)** *(dư)* | 53 (2,88s / 10,90s) | 0 / 0 | 662 (222,0) | **8,61** | — | — |
| `short-02` | `m4a` | 178,9s | **AssemblyAI** | **27,06s** | **2,44x** | **6,61x** | **1 (1)** | 21 (7,92s / 12,00s) | 0 / 0 | 661 (221,7) | 6,66 | — | 5,89% |
| `short-03` | `webm` | 218,6s | OpenAI GPT | 76,66s | — | 2,85x | 1 (1) | 44 (4,30s / **23,20s**) | 1 / 0 | 718 (197,1) | **7,94** | — | — |
| `short-03` | `webm` | 218,6s | **AssemblyAI** | **25,56s** | **3,00x** | **8,55x** | 1 (1) | 21 (10,02s / 19,10s) | 0 / 0 | 721 (197,9) | 4,72 | — | 1,25% |
| `short-04` | `mp4` | 285,0s | OpenAI GPT | 103,71s | — | 2,75x | 1 (1) | 45 (5,31s / 15,20s) | 0 / 0 | 1.013 (213,3) | **4,84** | — | — |
| `short-04` | `mp4` | 285,0s | **AssemblyAI** | **25,57s** | **4,06x** | **11,15x** | 1 (1) | 24 (10,76s / 18,76s) | 0 / 0 | 1.024 (215,6) | 3,03 | — | 2,07% |
| `short-05` | `wav` | 294,1s | OpenAI GPT | 109,72s | — | 2,68x | **3 (2)** *(dư)* | 47 (5,98s / **25,25s**) | 3 / **1** | 1.248 (254,6) | **3,93** | 17,21% / 12,69% | — |
| `short-05` | `wav` | 294,1s | **AssemblyAI** | **30,07s** | **3,65x** | **9,78x** | **2 (2)** | 31 (9,07s / 17,10s) | 0 / 0 | 1.260 (257,0) | 2,14 | **12,84% / 9,55%** | 11,86% |

> Cả 10/10 lượt chạy hoàn tất với **`provider_calls = 1`**, `0` lỗi timestamp, `0` text rỗng, `0` khoảng trắng thừa, `0` lỗi NFC, `0` cảnh báo lặp hallucination và **xuất hợp lệ đủ 6/6 định dạng** (`json`, `txt`, `srt`, `md`, `xlsx`, `pdf`).

## 2. Tổng hợp chỉ số chính

| Tiêu chí | OpenAI `gpt-4o-transcribe-diarize` | AssemblyAI `assemblyai-stt-3-7` | Nhận xét |
| --- | --- | --- | --- |
| Tổng thời gian xử lý 5 file (19,2 phút audio) | 438,91s (~7,3 phút) | **132,30s (~2,2 phút)** | AssemblyAI nhanh hơn **3,32x** tổng thể (2,44x–4,06x từng file) |
| Realtime factor trung bình | 2,62x | **8,68x** | Biên an toàn tốt hơn hẳn cho file dài 15–60 phút |
| Khớp số speaker kỳ vọng | **3/5** (tách dư ở `short-02`, `short-05`) | **5/5** | AssemblyAI ổn định hơn cả trên độc thoại lẫn 2 người nói |
| WER / CER trên gold `short-05` (2 người nói) | 17,21% / 12,69% | **12,84% / 9,55%** | AssemblyAI giảm **4,37 đ% WER** (-25,4% tương đối) |
| Segment dài nhất / số segment `> 25s` | 25,25s / **1** | **20,01s / 0** | Cơ chế tách theo word timestamp của AssemblyAI bám chặt trần ~20s |
| Độ dài segment TB | **4,38s** (mịn hơn) | 9,62s | GPT cắt ngắn hơn; AssemblyAI cân bằng cho đọc biên bản & neo LLM |
| Mật độ dấu câu TB (/100 từ) | **6,56** | 4,20 | GPT đặt dấu câu dày và tự nhiên hơn rõ rệt |
| Peak RSS server `apps/audio` | 202,7 – 226,8 MiB | **207,5 – 213,1 MiB** | Cả hai đều gọn nhẹ (< 230 MiB) |

## 3. Phân tích định tính từ trích đoạn đối chiếu

- **`short-01` (lệch 5,25%):** AssemblyAI nhận diện chuẩn ngữ nghĩa hơn ở nhiều từ quan trọng (`"chiếc bánh táo"` vs `"chút bánh táo"`, `"chi tiền"` vs `"tri tiền"`, `"30 phần trăm"` vs `"30"`, `"thâu tóm"` vs `"thông tóm"`), nhưng bị nhầm 1 chỗ (`"khoai tây riêng"` vs GPT `"khoai tây chiên"`).
- **`short-02` (lệch 5,89%):** Với tên riêng tiếng Anh `China Evergrande Group`, AssemblyAI viết đúng `"evergrande"` ở 2 lần đầu (GPT viết `"everender"`), nhưng lần sau lại trôi thành `"everender"` (thiếu tính nhất quán OOV khi không truyền `keyterms`).
- **`short-03` (lệch 1,25%):** Hai model gần như đồng nhất trên giọng đọc rõ. Đáng chú ý cả hai đều phiên âm lẫn lộn tên chương trình tiếng Anh `"Success Daily"` ↔ `"sắc xét đây ly"` ở đoạn kết.
- **`short-04` (lệch 2,07%):** AssemblyAI đúng tên kênh `"Hiếu TV"` và từ `"hùng hục"` (GPT: `"hiu tv"`, `"hùng hụt"`), nhưng sai dấu nhẹ ở `"máy ai"` (GPT: `"mấy ai"`) và `"mang đen"` (GPT: `"măng đen"`).
- **`short-05` (lệch chéo 11,86% — gold 2 người nói):** Chênh lệch lớn nhất nằm ở từ vựng chuyên môn y khoa và giọng nói nhanh 8 kHz: AssemblyAI chép đúng `"dưỡng ẩm tự nhiên"`, `"liên kết giữa các tế bào sừng"`, `"giảm sút"` trong khi GPT chép thành `"dựng tự nhiên"`, `"dạ nếu các bép bào sừng"`, `"dạng rút"`.

## 4. Lỗi và điểm bất thường phát hiện trong Phase 1

1. **`415 UNSUPPORTED_AUDIO_FORMAT` với `.webm` gửi `Content-Type: video/webm`:** Ở lần chạy đầu `short-03`, Python `mimetypes.guess_type("source.webm")` trả `video/webm` (chuẩn hệ điều hành/nhiều HTTP client cho file `.webm`), nhưng `apps/audio/src/audio/audio-inspection.ts` chỉ chấp nhận alias `["audio/webm"]` nên từ chối upload ngay lập tức (dù file chỉ có 1 audio track Opus hợp lệ). Đã tạm gửi `audio/webm` trong script benchmark để hoàn tất kiểm thử audio, đồng thời ghi nhận đây là lỗi/ma sát tích hợp thực tế cho báo cáo tổng thể.
2. **Độ chính xác làm tròn `duration_sec` chưa đồng nhất với `start`/`end`:** Trong `transcript.json` của `short-01` và `short-02`, các mốc segment được làm tròn về 3 chữ số thập phân (mili-giây), nhưng `duration_sec` giữ nguyên 6 chữ số từ FFprobe (`175.934694`, `178.886009`).
3. **OpenAI tách dư người nói (over-splitting):** Trên `short-02` (độc thoại) ra 2 speaker và trên `short-05` (2 speaker gold) ra 3 speaker.
4. **Mật độ dấu câu AssemblyAI còn thưa:** Đặc biệt trên hội thoại nhanh `short-05` (`2,14` dấu câu / 100 từ so với GPT `3,93`), làm giảm độ dễ đọc của văn bản dài tiếng Việt.

## 5. Kết luận & quyết định chuyển Phase 2

**AssemblyAI STT 3.7 (`assemblyai-stt-3-7`) vượt trội rõ rệt so với OpenAI `gpt-4o-transcribe-diarize`** trên cả 4 trục cốt lõi của hệ thống:
- **Nhanh hơn 3,32x** (132s vs 439s cho 19,2 phút audio).
- **Chính xác hơn 4,37 đ% WER** trên mẫu chuẩn 2 người nói (`12,84%` vs `17,21%`).
- **Diarization đúng 5/5 ca** (so với 3/5 của OpenAI).
- **Không còn segment `> 25s`** và không chịu rủi ro ngừng hỗ trợ model ngày 26/02/2027.

→ **Quyết định:** Tiếp tục chạy kiểm thử quy mô lớn trên **15 file dài (16,0 – 58,3 phút)** bằng **AssemblyAI STT 3.7** ở Phase 2 để đo khả năng mở rộng, thời gian trả về, bộ nhớ và phát hiện thêm các lỗi tồn đọng.
