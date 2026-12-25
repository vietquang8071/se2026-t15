# Kết quả benchmark `long-06` — `assemblyai`

- **Thời điểm chạy (UTC):** `2026-12-19T12:14:50.538351+00:00`
- **Nguồn:** [Làm sao để đưa A.I vào workflow và tạo ra giá trị thực sự? | Nguyễn Minh Đức - Tổng Giám đốc HP Việt Nam | EP 120](https://podcasters.spotify.com/pod/show/vietcetera03/episodes/Lm-sao--a-A-I-vo-workflow-v-to-ra-gi-tr-thc-s---Nguyn-Minh-c---Tng-Gim-c-HP-Vit-Nam--EP-120-e3nv133) (`youtube`, ID `rss-long-06`)
- **Kênh/Show:** Vietnam Innovators (Tiếng Việt) | **Nhóm:** `long` | **Thể loại:** podcast-interview
- **Định dạng upload:** `source.m4a` (27,897,747 bytes, `1724.917s`, codec `aac`)
- **Trạng thái:** **`completed`**

## Thời gian xử lý & tài nguyên

| Chỉ số | Giá trị |
| --- | --- |
| `upload_sec` | 1.749s |
| `process_sec` | 49.609s |
| `export_sec` (6 định dạng) | 0.104s |
| `total_e2e_sec` | 51.493s |
| Realtime factor (`duration / process`) | 34.77x |
| `attempts` / `provider_calls` | 1 / 1 |
| RSS server (trước / đỉnh / sau) | 213.02 / 228.97 / 228.97 MiB |

- **Stage timeline:** `preparing@1.5s, transcribing_diarizing@3.01s, completed@49.61s`

## Tính toàn vẹn Transcript v2 & Diarization

| Chỉ số | Giá trị |
| --- | --- |
| Model | `{'transcription_and_diarization': 'assemblyai-stt-3-7'}` |
| Số từ / số segment / tốc độ nói | 6,589 / 150 / 229.2 WPM |
| Số speaker phát hiện (kỳ vọng) | **3** (2+ (expected)) |
| `unknown` segments / % thời lượng | 0 / 0.0% |
| Speech coverage / Max gap | 95.14% / 10.76s |
| Segment min / avg / med / p95 / max | 0.22s / 10.941s / 11.14s / 19.08s / **20.27s** |
| Segment `> 20s` / `> 25s` | 1 / 0 |
| Timestamp OOB / inverted / unsorted | 0 / 0 / 0 |
| Text rỗng / trim whitespace / non-NFC / float noise | 0 / 0 / 0 / 1 |
| Mật độ dấu câu / 100 từ | 2.08 |

**Phân bổ speaker:**
- `speaker_2`: 108 segments, 1258.11s (72.94%)
- `speaker_1`: 31 segments, 299.1s (17.34%)
- `speaker_3`: 11 segments, 83.94s (4.87%)

## Đối chiếu phụ đề YouTube

- Không tính được: `reference_not_available`

## Kiểm tra 6 định dạng export

| Định dạng | Hợp lệ | Chi tiết |
| --- | --- | --- |
| `json` | OK | 94,175B |
| `txt` | OK | 41,044B |
| `srt` | OK | 43,936B, 150/150 cues |
| `md` | OK | 45,116B |
| `xlsx` | OK | 23,034B, sheets=['Transcript', 'Metadata'], rows=151/151 |
| `pdf` | OK | 48,547B, 11 pages, 5964 sample chars |
