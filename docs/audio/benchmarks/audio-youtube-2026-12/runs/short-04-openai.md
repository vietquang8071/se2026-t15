# Kết quả benchmark `short-04` — `openai`

- **Thời điểm chạy (UTC):** `2026-12-19T11:58:10.515206+00:00`
- **Nguồn:** [154. Hành trình xuyên Việt 2024](https://podcasters.spotify.com/pod/show/hieutv/episodes/154--Hnh-trnh-xuyn-Vit-2024-e2g8arp) (`youtube`, ID `short-04`)
- **Kênh/Show:** HIEU.TV | **Nhóm:** `short` | **Thể loại:** personal-podcast
- **Định dạng upload:** `source.mp4` (3,635,413 bytes, `285.0s`, codec `aac`)
- **Trạng thái:** **`completed`**

## Thời gian xử lý & tài nguyên

| Chỉ số | Giá trị |
| --- | --- |
| `upload_sec` | 0.363s |
| `process_sec` | 103.713s |
| `export_sec` (6 định dạng) | 0.064s |
| `total_e2e_sec` | 104.147s |
| Realtime factor (`duration / process`) | 2.75x |
| `attempts` / `provider_calls` | 1 / 1 |
| RSS server (trước / đỉnh / sau) | 220.92 / 226.67 / 226.67 MiB |

- **Stage timeline:** `transcribing_diarizing@1.5s, completed@103.71s`

## Tính toàn vẹn Transcript v2 & Diarization

| Chỉ số | Giá trị |
| --- | --- |
| Model | `{'transcription_and_diarization': 'gpt-4o-transcribe-diarize'}` |
| Số từ / số segment / tốc độ nói | 1,013 / 45 / 213.3 WPM |
| Số speaker phát hiện (kỳ vọng) | **1** (1 (expected)) |
| `unknown` segments / % thời lượng | 0 / 0.0% |
| Speech coverage / Max gap | 83.79% / 1.45s |
| Segment min / avg / med / p95 / max | 1.25s / 5.307s / 5.3s / 8.9s / **15.2s** |
| Segment `> 20s` / `> 25s` | 0 / 0 |
| Timestamp OOB / inverted / unsorted | 0 / 0 / 0 |
| Text rỗng / trim whitespace / non-NFC / float noise | 0 / 0 / 0 / 0 |
| Mật độ dấu câu / 100 từ | 4.84 |

**Phân bổ speaker:**
- `speaker_1`: 45 segments, 238.8s (83.79%)

## Đối chiếu phụ đề YouTube

- Không tính được: `reference_not_available`

## Kiểm tra 6 định dạng export

| Định dạng | Hợp lệ | Chi tiết |
| --- | --- | --- |
| `json` | OK | 17,801B |
| `txt` | OK | 6,922B |
| `srt` | OK | 7,768B, 45/45 cues |
| `md` | OK | 8,321B |
| `xlsx` | OK | 11,399B, sheets=['Transcript', 'Metadata'], rows=46/46 |
| `pdf` | OK | 22,436B, 3 pages, 4989 sample chars |
