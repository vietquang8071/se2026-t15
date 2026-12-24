# Evidence: Noisy-Audio Cases (Kiểm thử nhiễu, suy giảm tín hiệu và file lỗi)

Tài liệu này chứng minh khả năng chịu nhiễu, phát hiện suy giảm chất lượng và chặn sớm đầu vào hỏng của pipeline `apps/audio` và `apps/api` trên nhánh `main` tại commit `bf656ec`.

## 1. Phạm vi và môi trường xác minh

- **Ngày thực hiện:** 2026-12-24
- **Commit kiểm chứng:** `bf656ec` (`main`)
- **Kiểm thử trực tiếp (Live STT):** 9 tình huống điều khiển (âm sạch đối chứng, 4 dạng nhiễu/suy giảm tín hiệu thực tế, 1 file im lặng tuyệt đối và 3 file lỗi cấu trúc) gửi trực tiếp qua HTTP tới `apps/audio` đang chạy với AssemblyAI `assemblyai-stt-3-7`.
- **Kiểm thử tự động offline:**
  - `pnpm --filter @meeting-minutes/audio test:audio` → **53/53 pass**
  - `pnpm --filter @meeting-minutes/audio test:http` → **23/23 pass**
  - `pnpm --filter @meeting-minutes/api test:http` → **90/90 pass** (bao gồm luồng `NO_SPEECH` không gọi LLM)
- **Nguồn âm thanh gốc cho 5 ca có lời nói:** Đoạn 62,9 giây (2 người nói, `288` từ chuẩn) từ tập dữ liệu công khai `leduckhai/VietMed` (giấy phép MIT). Toàn bộ tệp nhiễu được tạo tức thời trong thư mục scratch cục bộ, dọn bằng `DELETE /api/audio/:id` và không commit vào Git.

## 2. Thiết lập 9 ca kiểm thử trực tiếp

| Mã ca                   | Mô tả tình huống                                                                  | Cách tạo tái lập                                                         |  Kích thước |
| ----------------------- | --------------------------------------------------------------------------------- | ------------------------------------------------------------------------ | ----------: |
| `case01_clean`          | Đối chứng sạch (baseline 8 kHz PCM16, 62,9s)                                      | `ffmpeg -i source.wav -t 62.9 -ac 1 -ar 8000 -c:a pcm_s16le`             | 1.006.478 B |
| `case02_snr10`          | Nhiễu trắng nền mức trung bình (**SNR chính xác `10.0 dB`**)                      | Trộn nhiễu Gaussian cố định seed `20261224`, chuẩn hóa RMS đạt `10.0 dB` | 1.006.444 B |
| `case03_snr0`           | Nhiễu trắng nặng (**SNR chính xác `0.0 dB`**, công suất nhiễu = lời nói)          | Trộn nhiễu Gaussian cố định seed `20261225`, chuẩn hóa RMS đạt `0.0 dB`  | 1.006.444 B |
| `case04_narrowband_16k` | Băng hẹp điện thoại (`300–3000 Hz`) + nén MP3 bitrate cực thấp `16 kbps`          | `ffmpeg -af highpass=f=300,lowpass=f=3000 -ac 1 -ar 8000 -b:a 16k`       |   126.405 B |
| `case05_clipped`        | Vỡ tiếng / quá tải gain micro (`+18 dB`, **`1.64%`** mẫu bị hard-clip tại ±32767) | Nhân biên độ `10^(18/20)` và kẹp cứng `[-32768, 32767]`                  | 1.006.444 B |
| `case06_silence`        | Im lặng số hoàn toàn (`5.0s` WAV PCM16)                                           | `ffmpeg -f lavfi -i anullsrc=r=16000:cl=mono -t 5 -c:a pcm_s16le`        |   160.078 B |
| `case07_corrupt_m4a`    | Container M4A bị cắt cụt 50% và đảo bit dữ liệu giữa file                         | Tạo M4A 5s AAC, cắt nửa đầu và XOR `0xFF` 2048 byte giữa payload         |    12.514 B |
| `case08_empty_wav`      | Tệp `.wav` rỗng (`0 byte`)                                                        | Ghi file 0 byte                                                          |         0 B |
| `case09_fake_mp3`       | Tệp văn bản giả mạo đuôi `.mp3`                                                   | Chuỗi UTF-8 đặt tên `.mp3`, gửi MIME `audio/mpeg`                        |        54 B |

## 3. Kết quả đo trực tiếp trên `apps/audio` (`bf656ec`)

| Mã ca                   | Upload HTTP (`s`)  | Trạng thái Job (`s`)  | Provider calls | Speaker                      | Segment |        WER (`Δ` vs sạch) |    CER | Mã lỗi / Cảnh báo hệ thống                                   |
| ----------------------- | ------------------ | --------------------- | -------------: | ---------------------------- | ------: | -----------------------: | -----: | ------------------------------------------------------------ |
| `case01_clean`          | `201` (0.165s)     | `completed` (19.638s) |              1 | 2 (`speaker_1`, `speaker_2`) |       8 |         **13.19%** (gốc) | 10.32% | Cảnh báo nhãn speaker suy luận                               |
| `case05_clipped`        | `201` (0.325s)     | `completed` (13.568s) |              1 | 2 (`speaker_1`, `speaker_2`) |       8 |  **13.19%** (`+0.00 đ%`) | 10.32% | Ổn định; `S=25, D=4, I=9`                                    |
| `case04_narrowband_16k` | `201` (0.345s)     | `completed` (16.590s) |              1 | 2 (`speaker_1`, `speaker_2`) |       8 |  **14.58%** (`+1.39 đ%`) | 11.09% | Ổn định; `S=29, D=5, I=8`                                    |
| `case02_snr10`          | `201` (0.365s)     | `completed` (13.565s) |              1 | 2 (`speaker_1`, `speaker_2`) |       6 |  **19.79%** (`+6.60 đ%`) | 15.81% | Tăng thay thế từ (`S: 24→45`)                                |
| `case03_snr0`           | `201` (0.666s)     | `completed` (16.586s) |              1 | 2 (`speaker_1`, `speaker_2`) |       6 | **36.11%** (`+22.92 đ%`) | 30.63% | Suy giảm mạnh (`S=78, D=23`), không crash                    |
| `case06_silence`        | `201` (0.142s)     | `completed` (7.531s)  |              1 | `0` (`[]`)                   |     `0` |             N/A (`0` từ) |    N/A | `"Không phát hiện lời nói; chưa có transcript để đánh giá."` |
| `case07_corrupt_m4a`    | **`422`** (0.088s) | Chặn trước job        |          **0** | —                            |       — |                        — |      — | `INVALID_AUDIO` (chặn tại full-decode FFmpeg)                |
| `case08_empty_wav`      | **`400`** (0.002s) | Chặn trước FFmpeg     |          **0** | —                            |       — |                        — |      — | `EMPTY_AUDIO`                                                |
| `case09_fake_mp3`       | **`422`** (0.050s) | Chặn trước job        |          **0** | —                            |       — |                        — |      — | `INVALID_AUDIO` (chặn bằng magic/probe nội dung)             |

**Kiểm tra log server trong toàn bộ 9 ca chạy:** `0` dòng `error`/`warn` không mong đợi, `0` rò rỉ API key, `0` ghi nội dung transcript vào log.

### Phân tích hành vi suy giảm chất lượng

1. **Cắt đỉnh nhẹ (`+18 dB`, `1.64%` clip) và nén băng hẹp (`16 kbps` MP3):** Hệ thống chịu đựng rất tốt — WER giữ nguyên (`13.19%`) hoặc chỉ tăng nhẹ `+1.39 đ%` (`14.58%`), tách đủ `2/2` người nói và giữ nguyên `8` segment.
2. **Nhiễu nền liên tục (`10 dB` → `0 dB` SNR):** WER tăng tuyến tính mạnh từ `13.19%` lên `19.79%` (+6,60 đ%) và `36.11%` (+22,92 đ%). Ở mức `0 dB SNR`, thuật ngữ chuyên môn bị biến âm rõ rệt (ví dụ `"làn da nhạy cảm"` → `"trong một khoảng"`, `"lớp sừng"` → `"lớp sườn"`), và số từ bị xóa tăng từ `5` lên `23`. Dù vậy, dịch vụ không treo, không phát sinh hallucination lặp vô hạn, vẫn trả về đủ 2 nhãn người nói.
3. **Im lặng hoàn toàn (`case06_silence`):** Trả `segments: []`, `speakers: []`, `text: ""` (0 từ bịa đặt) kèm cảnh báo không phát hiện lời nói. Ở tầng App API (`apps/api/test/extraction-lifecycle.test.mjs`), luồng `NO_SPEECH` sẽ dừng tại đây và **không bao giờ gọi LLM**, tránh tốn chi phí và tránh biên bản ảo.
4. **Đầu vào hỏng/giả mạo (`case07` – `case09`):** Bị từ chối ngay tại cổng kiểm tra (`apps/audio/src/audio/audio-inspection.ts`) trong `< 90 ms` với `0` lượt gọi provider trả phí và dọn sạch tệp tạm trong `incoming/`.

## 4. Ma trận ca biên âm thanh được kiểm chứng tự động (Offline CI)

Ngoài 9 ca chạy thật ở trên, các suite tự động vừa chạy pass 100% trên `bf656ec` bao phủ thêm các ca biên tài nguyên và định dạng:

| Suite & tệp test                                   | Tình huống được kiểm chứng                                                                                                                                                                     | Kết quả (`bf656ec`)            |
| -------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------ |
| `apps/audio/test/audio/audio-inspection.test.mjs`  | Từ chối file rỗng, vượt `100 MB`, vượt `60 phút`, M4A hỏng payload AAC giữa container, WAV đổi đuôi, MKV/Opus giả dạng WebM, video WebM, nhiều audio track, file ngoài upload root / symlink   | Pass (`test:audio`: **53/53**) |
| `apps/audio/test/audio/mp4-extraction.test.mjs`    | MP4 có video + 1 audio track (bảo toàn `source_audio_start_sec`), MP4 không có audio track, nhiều audio track, dọn file tạm khi extraction lỗi/timeout                                         | Pass (`test:audio`: **53/53**) |
| `apps/audio/test/audio/transcript-export.test.mjs` | Transcript rỗng không tự bịa speaker, lọc segment chỉ có khoảng trắng, kẹp mốc thời gian an toàn, chống công thức Excel injection                                                              | Pass (`test:audio`: **53/53**) |
| `apps/audio/test/http/audio-http.test.mjs`         | Upload & xử lý đủ 5 định dạng (`wav`, `mp3`, `m4a`, `webm`, `mp4`), biên đúng `100 MB` và từ chối vượt `100 MB` / `> 60 phút`, `429 UPLOAD_BUSY` kèm `Retry-After: 2`, `400 INVALID_MULTIPART` | Pass (`test:http`: **23/23**)  |
| `apps/api/test/extraction-lifecycle.test.mjs`      | Ca `NO_SPEECH` (`no speech and terminal handoff never dispatch LLM`) dừng đúng contract và không gọi LLM                                                                                       | Pass (`test:http`: **90/90**)  |

## 5. Giới hạn xác minh và khuyến nghị vận hành

- 4 ca nhiễu (`case02`–`case05`) dùng nhiễu tổng hợp (white noise, băng hẹp MP3, hard-clipping) trên nền nguồn 8 kHz; chưa đo riêng nhiễu không dừng thực tế như tiếng nói chồng chéo đông người (babble noise) hoặc vang phòng hội trường lớn (high RT60).
- Kết quả `0 dB SNR` (WER `36.11%`) cho thấy với bản ghi chất lượng kém, người dùng nên giữ bật chế độ **tạm dừng rà soát transcript trước khi tạo biên bản AI** (`pause_before_extraction: true`, mặc định trên UI) để sửa từ khóa quan trọng và nhãn người nói trước khi gửi sang LLM.
