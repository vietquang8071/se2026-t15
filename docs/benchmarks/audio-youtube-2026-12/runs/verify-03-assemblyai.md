# Kết quả benchmark `verify-03` — `assemblyai`

- **Thời điểm chạy (UTC):** `2026-12-19T15:35:39.469365+00:00`
- **Nguồn:** [171. Chuyện tiền bạc trong tình yêu](https://podcasters.spotify.com/pod/show/hieutv/episodes/171--Chuyn-tin-bc-trong-tnh-yu-e2l70vp) (`youtube`, ID `verify-03`)
- **Kênh/Show:** HIEU.TV | **Nhóm:** `verify` | **Thể loại:** finance-podcast
- **Định dạng upload:** `source.m4a` (12,971,207 bytes, `1030.0s`, codec `aac`) | MIME gửi: `audio/mp4` → chuẩn hóa: `audio/mp4`
- **Trạng thái:** **`completed`**

## Thời gian xử lý & tài nguyên

| Chỉ số | Giá trị |
| --- | --- |
| `upload_sec` | 1.099s |
| `process_sec` | 49.607s |
| `export_sec` (6 định dạng) | 0.072s |
| `total_e2e_sec` | 50.794s |
| Realtime factor (`duration / process`) | 20.76x |
| `attempts` / `provider_calls` | 1 / 1 |
| RSS server (trước / đỉnh / sau) | 240.46 / 240.81 / 233.09 MiB |

- **Stage timeline:** `preparing@1.5s, transcribing_diarizing@3.01s, completed@49.61s`

## Tính toàn vẹn Transcript v2 & Diarization

| Chỉ số | Giá trị |
| --- | --- |
| Model | `{'transcription_and_diarization': 'assemblyai-stt-3-7'}` |
| Số từ / số segment / tốc độ nói | 3,484 / 87 / 203.0 WPM |
| Số speaker phát hiện (kỳ vọng) | **1** (1 (expected)) |
| `unknown` segments / % thời lượng | 0 / 0.0% |
| Speech coverage / Max gap | 89.59% / 1.97s |
| Segment min / avg / med / p95 / max | 4.17s / 10.607s / 10.17s / 17.54s / **20.35s** |
| Segment `> 20s` / `> 25s` | 1 / 0 |
| Timestamp OOB / inverted / unsorted | 0 / 0 / 0 |
| Text rỗng / trim whitespace / non-NFC / float noise | 0 / 0 / 0 / 0 |
| Mật độ dấu câu / 100 từ | 3.62 |

**Phân bổ speaker:**
- `speaker_1`: 87 segments, 922.78s (89.59%)

## Đối chiếu phụ đề YouTube

- Không tính được: `reference_not_available`

## Kiểm tra 6 định dạng export

| Định dạng | Hợp lệ | Chi tiết |
| --- | --- | --- |
| `json` | OK | 50,991B |
| `txt` | OK | 21,968B |
| `srt` | OK | 23,612B, 87/87 cues |
| `md` | OK | 24,417B |
| `xlsx` | OK | 16,366B, sheets=['Transcript', 'Metadata'], rows=88/88 |
| `pdf` | OK | 32,742B, 6 pages, 6052 sample chars |
