# Kết quả benchmark `long-14` — `assemblyai`

- **Thời điểm chạy (UTC):** `2026-12-19T12:28:16.080686+00:00`
- **Nguồn:** [SS3E8 Làm bạn với chính mình: Một hành trình dài](https://podcasters.spotify.com/pod/show/thepresentwriter/episodes/SS3E8-Lm-bn-vi-chnh-mnh-Mt-hnh-trnh-di-e253pfu) (`youtube`, ID `rss-long-14`)
- **Kênh/Show:** The Present Writer | **Nhóm:** `long` | **Thể loại:** podcast-sharing
- **Định dạng upload:** `source.m4a` (38,917,120 bytes, `3208.49s`, codec `aac`)
- **Trạng thái:** **`completed`**

## Thời gian xử lý & tài nguyên

| Chỉ số | Giá trị |
| --- | --- |
| `upload_sec` | 2.693s |
| `process_sec` | 60.151s |
| `export_sec` (6 định dạng) | 0.129s |
| `total_e2e_sec` | 63.008s |
| Realtime factor (`duration / process`) | 53.34x |
| `attempts` / `provider_calls` | 1 / 1 |
| RSS server (trước / đỉnh / sau) | 311.29 / 311.31 / 304.68 MiB |

- **Stage timeline:** `preparing@1.5s, transcribing_diarizing@3.02s, completed@60.15s`

## Tính toàn vẹn Transcript v2 & Diarization

| Chỉ số | Giá trị |
| --- | --- |
| Model | `{'transcription_and_diarization': 'assemblyai-stt-3-7'}` |
| Số từ / số segment / tốc độ nói | 11,463 / 242 / 214.4 WPM |
| Số speaker phát hiện (kỳ vọng) | **1** (1 (expected)) |
| `unknown` segments / % thời lượng | 0 / 0.0% |
| Speech coverage / Max gap | 94.44% / 11.5s |
| Segment min / avg / med / p95 / max | 4.03s / 12.521s / 12.89s / 19.13s / **20.66s** |
| Segment `> 20s` / `> 25s` | 3 / 0 |
| Timestamp OOB / inverted / unsorted | 0 / 0 / 0 |
| Text rỗng / trim whitespace / non-NFC / float noise | 0 / 0 / 0 / 0 |
| Mật độ dấu câu / 100 từ | 2.02 |

**Phân bổ speaker:**
- `speaker_1`: 242 segments, 3030.0s (94.44%)

## Đối chiếu phụ đề YouTube

- Không tính được: `reference_not_available`

## Kiểm tra 6 định dạng export

| Định dạng | Hợp lệ | Chi tiết |
| --- | --- | --- |
| `json` | OK | 162,583B |
| `txt` | OK | 71,735B |
| `srt` | OK | 76,467B, 242/242 cues |
| `md` | OK | 78,059B |
| `xlsx` | OK | 33,403B, sheets=['Transcript', 'Metadata'], rows=243/243 |
| `pdf` | OK | 69,739B, 18 pages, 6452 sample chars |
