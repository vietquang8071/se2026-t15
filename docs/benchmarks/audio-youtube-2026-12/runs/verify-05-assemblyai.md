# Kết quả benchmark `verify-05` — `assemblyai`

- **Thời điểm chạy (UTC):** `2026-12-19T15:38:32.224276+00:00`
- **Nguồn:** [Mèow Lạc: Album Sugar Rush - Bít Tất Nhạc #275](https://podcasters.spotify.com/pod/show/vietcetera83/episodes/Mow-Lc-Album-Sugar-Rush---Bt-Tt-Nhc-275-e316spj) (`youtube`, ID `verify-05`)
- **Kênh/Show:** Bít Tất (Vietcetera) | **Nhóm:** `verify` | **Thể loại:** podcast-interview
- **Định dạng upload:** `source.mp4` (16,476,295 bytes, `1311.53s`, codec `aac`) | MIME gửi: `video/mp4` → chuẩn hóa: `video/mp4`
- **Trạng thái:** **`completed`**

## Thời gian xử lý & tài nguyên

| Chỉ số | Giá trị |
| --- | --- |
| `upload_sec` | 0.979s |
| `process_sec` | 57.12s |
| `export_sec` (6 định dạng) | 0.12s |
| `total_e2e_sec` | 58.239s |
| Realtime factor (`duration / process`) | 22.96x |
| `attempts` / `provider_calls` | 1 / 1 |
| RSS server (trước / đỉnh / sau) | 267.0 / 267.14 / 243.16 MiB |

- **Stage timeline:** `transcribing_diarizing@1.5s, completed@57.12s`

## Tính toàn vẹn Transcript v2 & Diarization

| Chỉ số | Giá trị |
| --- | --- |
| Model | `{'transcription_and_diarization': 'assemblyai-stt-3-7'}` |
| Số từ / số segment / tốc độ nói | 3,789 / 196 / 173.3 WPM |
| Số speaker phát hiện (kỳ vọng) | **5** (2+ (expected)) |
| `unknown` segments / % thời lượng | 0 / 0.0% |
| Speech coverage / Max gap | 90.26% / 19.51s |
| Segment min / avg / med / p95 / max | 0.02s / 6.04s / 4.45s / 14.89s / **19.72s** |
| Segment `> 20s` / `> 25s` | 0 / 0 |
| Timestamp OOB / inverted / unsorted | 0 / 0 / 0 |
| Text rỗng / trim whitespace / non-NFC / float noise | 0 / 0 / 0 / 0 |
| Mật độ dấu câu / 100 từ | 5.6 |

**Phân bổ speaker:**
- `speaker_2`: 107 segments, 776.72s (59.22%)
- `speaker_5`: 26 segments, 171.5s (13.08%)
- `speaker_1`: 39 segments, 159.35s (12.15%)
- `speaker_3`: 22 segments, 67.52s (5.15%)
- `speaker_4`: 2 segments, 8.67s (0.66%)

**Cảnh báo lặp n-gram (nghi vấn hallucination):**
- Lặp 4x (3 từ): `lại được không`

## Đối chiếu phụ đề YouTube

- Không tính được: `reference_not_available`

## Kiểm tra 6 định dạng export

| Định dạng | Hợp lệ | Chi tiết |
| --- | --- | --- |
| `json` | OK | 68,508B |
| `txt` | OK | 26,444B |
| `srt` | OK | 30,256B, 196/196 cues |
| `md` | OK | 31,714B |
| `xlsx` | OK | 21,972B, sheets=['Transcript', 'Metadata'], rows=197/197 |
| `pdf` | OK | 42,548B, 10 pages, 3630 sample chars |
