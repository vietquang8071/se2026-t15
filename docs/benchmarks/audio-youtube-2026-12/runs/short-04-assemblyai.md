# Kết quả benchmark `short-04` — `assemblyai`

- **Thời điểm chạy (UTC):** `2026-12-19T12:03:27.668191+00:00`
- **Nguồn:** [154. Hành trình xuyên Việt 2024](https://podcasters.spotify.com/pod/show/hieutv/episodes/154--Hnh-trnh-xuyn-Vit-2024-e2g8arp) (`youtube`, ID `short-04`)
- **Kênh/Show:** HIEU.TV | **Nhóm:** `short` | **Thể loại:** personal-podcast
- **Định dạng upload:** `source.mp4` (3,635,413 bytes, `285.0s`, codec `aac`)
- **Trạng thái:** **`completed`**

## Thời gian xử lý & tài nguyên

| Chỉ số | Giá trị |
| --- | --- |
| `upload_sec` | 0.364s |
| `process_sec` | 25.566s |
| `export_sec` (6 định dạng) | 0.051s |
| `total_e2e_sec` | 25.988s |
| Realtime factor (`duration / process`) | 11.15x |
| `attempts` / `provider_calls` | 1 / 1 |
| RSS server (trước / đỉnh / sau) | 212.41 / 212.75 / 212.75 MiB |

- **Stage timeline:** `transcribing_diarizing@1.5s, completed@25.57s`

## Tính toàn vẹn Transcript v2 & Diarization

| Chỉ số | Giá trị |
| --- | --- |
| Model | `{'transcription_and_diarization': 'assemblyai-stt-3-7'}` |
| Số từ / số segment / tốc độ nói | 1,024 / 24 / 215.6 WPM |
| Số speaker phát hiện (kỳ vọng) | **1** (1 (expected)) |
| `unknown` segments / % thời lượng | 0 / 0.0% |
| Speech coverage / Max gap | 90.58% / 1.43s |
| Segment min / avg / med / p95 / max | 4.14s / 10.757s / 10.055s / 16.07s / **18.76s** |
| Segment `> 20s` / `> 25s` | 0 / 0 |
| Timestamp OOB / inverted / unsorted | 0 / 0 / 0 |
| Text rỗng / trim whitespace / non-NFC / float noise | 0 / 0 / 0 / 0 |
| Mật độ dấu câu / 100 từ | 3.03 |

**Phân bổ speaker:**
- `speaker_1`: 24 segments, 258.16s (90.58%)

## Đối chiếu phụ đề YouTube

- Không tính được: `reference_not_available`

## Kiểm tra 6 định dạng export

| Định dạng | Hợp lệ | Chi tiết |
| --- | --- | --- |
| `json` | OK | 15,107B |
| `txt` | OK | 6,411B |
| `srt` | OK | 6,858B, 24/24 cues |
| `md` | OK | 7,285B |
| `xlsx` | OK | 10,615B, sheets=['Transcript', 'Metadata'], rows=25/25 |
| `pdf` | OK | 20,757B, 2 pages, 5609 sample chars |
