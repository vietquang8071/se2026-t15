# Báo cáo xác minh bản sửa `video/webm` MIME alias trên 5 file mới

- **Ngày thực hiện:** 2026-12-19
- **Nhánh:** `feature/audio-youtube-benchmark-eval`
- **Commit sửa lỗi:** `05a0f2d` (`fix(audio): accept video/webm mime alias for audio-only webm uploads`)
- **Phạm vi thay đổi:**
  - [`apps/audio/src/audio/audio-inspection.ts`](../../../../apps/audio/src/audio/audio-inspection.ts#L33-L36): thêm `"video/webm"` vào `formats.webm.aliases` (giữ nguyên MIME chuẩn đầu ra `"audio/webm"` và giữ nguyên toàn bộ kiểm tra FFprobe/EBML DocType `webm`, 1 audio track, cấm video track và full decode).
  - [`apps/audio/test/audio/audio-integration.test.mjs`](../../../../apps/audio/test/audio/audio-integration.test.mjs#L70-L85): thêm integration test xác nhận audio-only `.webm` gửi `"video/webm"` và `"video/webm; codecs=opus"` được chấp nhận và chuẩn hóa về `"audio/webm"`, đồng thời WebM có video hoặc không tiếng vẫn bị từ chối với `INVALID_AUDIO`.
  - [`apps/audio/scripts/youtube-benchmark.py`](../../../../apps/audio/scripts/youtube-benchmark.py): bỏ workaround ép `audio/webm`, để script gửi đúng MIME mặc định của Python/OS (`video/webm`) và ghi `uploaded_mime`, `upload_http_status`, `normalized_mime_type` vào báo cáo từng lượt chạy.

## 1. Kết quả kiểm thử tự động sau khi sửa

| Suite | Kết quả |
| --- | --- |
| `pnpm --filter @meeting-minutes/audio lint` | PASS (0 lỗi) |
| `pnpm --filter @meeting-minutes/audio typecheck` | PASS (0 lỗi) |
| `pnpm --filter @meeting-minutes/audio build` | PASS |
| `pnpm --filter @meeting-minutes/audio test:audio` | **53/53 pass** (+1 test mới) |
| `pnpm --filter @meeting-minutes/audio test:http` | **19/19 pass** |

## 2. Kết quả chạy thật trên 5 file podcast tiếng Việt mới (AssemblyAI STT 3.7)

Manifest: [`verify-manifest.json`](verify-manifest.json) (không trùng với bất kỳ file nào trong 20 file ban đầu).

| Case | Format | MIME gửi → HTTP → MIME chuẩn hóa | Thời lượng | `upload_sec` | `process_sec` (RTF) | `export_sec` | Peak RSS | Speaker | Segment (max) | WPM / Coverage | Dấu/100t | `ts`/`ws`/`nfc`/`unk` | 6 Exports |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `verify-01` | `webm` | **`video/webm` → 201 → `audio/webm`** | 172,6s | 0,42s | 27,06s (6,38x) | 0,10s | 209,6 MiB | 1 | 19 (14,71s) | 237,7 / 93,8% | 4,24 | 0/0/0/0 | OK |
| `verify-02` | `webm` | **`video/webm` → 201 → `audio/webm`** | 1.315,5s | 2,17s | 58,62s (22,44x) | 0,13s | 240,5 MiB | 2 | 110 (19,78s) | 207,2 / 95,1% | **1,39** | 0/0/0/0 | OK |
| `verify-03` | `m4a` | `audio/mp4` → 201 → `audio/mp4` | 1.030,0s | 1,10s | 49,61s (20,76x) | 0,07s | 240,8 MiB | 1 | 87 (20,35s) | 203,0 / 89,6% | 3,62 | 0/0/0/0 | OK |
| `verify-04` | `mp3` | `audio/mpeg` → 201 → `audio/mpeg` | 2.031,8s | 2,08s | 78,17s (25,99x) | 0,10s | 267,1 MiB | 2 | 182 (20,50s) | 201,3 / 93,9% | 2,19 | 0/0/0/0 | OK |
| `verify-05` | `mp4` | `video/mp4` → 201 → `video/mp4` | 1.311,5s | 0,98s | 57,12s (22,96x) | 0,12s | 267,1 MiB | 5 | 196 (19,72s) | 173,3 / 90,3% | 5,60 | 0/0/0/0 | OK |

> Toàn bộ **5/5** lượt hoàn tất với `provider_calls = 1`, `0 ERROR / 0 WARN` trong `server-assemblyai-verify.log`.

## 3. Ghi chú quan sát thêm (không phải hồi quy)

- **Xác nhận sửa triệt để lỗi `video/webm`:** Cả `verify-01` (2,9 phút) và `verify-02` (21,9 phút) gửi MIME mặc định `video/webm` đều nhận **HTTP 201** và được chuẩn hóa về `audio/webm`, thay vì bị từ chối `415 UNSUPPORTED_AUDIO_FORMAT` như trước đây.
- **Không gây hồi quy định dạng khác:** `m4a`, `mp3`, `mp4` đều pass trọn vẹn luồng upload → process → export 6 định dạng.
- **Quan sát lặp tự nhiên ở `verify-05`:** Cảnh báo lặp 4x cụm 3 từ `"lại được không"` đến từ tập *Bít Tất Nhạc — Mèow Lạc: Album Sugar Rush* (phỏng vấn ban nhạc có trích đoạn hát/điệp khúc), cùng 1 nhãn `speaker_4` (2 segment / `0,66%`).
- **Xác nhận đặc tính dấu câu thưa của AssemblyAI:** `verify-02` đạt `1,39` dấu/100 từ (phù hợp với kết luận không tự vá dấu câu trong `apps/audio`).

## 4. Kết luận

Bản sửa `05a0f2d` nhỏ gọn, an toàn, đã được xác minh cả bằng unit/integration test lẫn 5 file chạy thật qua AssemblyAI STT 3.7. Tổng cộng xuyên suốt chiến dịch đã chạy **30 lượt thật trên 25 file tiếng Việt độc lập** (100% hoàn tất, 0 lỗi P0/P1).
