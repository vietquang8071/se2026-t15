# Kết quả benchmark `short-03` — `openai`

- **Thời điểm chạy (UTC):** `2026-12-19T11:56:52.969718+00:00`
- **Nguồn:** [Điều duy nhất bạn cần biết để thành công!](https://podcasters.spotify.com/pod/show/lemanhtuan/episodes/iu-duy-nht-bn-cn-bit--thnh-cng-enr1fc) (`youtube`, ID `short-03`)
- **Kênh/Show:** Lê Mạnh Tuân - Kinh Doanh | **Nhóm:** `short` | **Thể loại:** business-marketing
- **Định dạng upload:** `source.webm` (1,578,994 bytes, `218.623s`, codec `opus`)
- **Trạng thái:** **`completed`**

## Thời gian xử lý & tài nguyên

| Chỉ số | Giá trị |
| --- | --- |
| `upload_sec` | 0.448s |
| `process_sec` | 76.663s |
| `export_sec` (6 định dạng) | 0.057s |
| `total_e2e_sec` | 77.173s |
| Realtime factor (`duration / process`) | 2.85x |
| `attempts` / `provider_calls` | 1 / 1 |
| RSS server (trước / đỉnh / sau) | 221.2 / 221.31 / 220.91 MiB |

- **Stage timeline:** `transcribing_diarizing@1.5s, completed@76.66s`

## Tính toàn vẹn Transcript v2 & Diarization

| Chỉ số | Giá trị |
| --- | --- |
| Model | `{'transcription_and_diarization': 'gpt-4o-transcribe-diarize'}` |
| Số từ / số segment / tốc độ nói | 718 / 44 / 197.1 WPM |
| Số speaker phát hiện (kỳ vọng) | **1** (1 (expected)) |
| `unknown` segments / % thời lượng | 0 / 0.0% |
| Speech coverage / Max gap | 86.56% / 2.25s |
| Segment min / avg / med / p95 / max | 0.95s / 4.301s / 3.15s / 8.1s / **23.2s** |
| Segment `> 20s` / `> 25s` | 1 / 0 |
| Timestamp OOB / inverted / unsorted | 0 / 0 / 0 |
| Text rỗng / trim whitespace / non-NFC / float noise | 0 / 0 / 0 / 0 |
| Mật độ dấu câu / 100 từ | 7.94 |

**Phân bổ speaker:**
- `speaker_1`: 44 segments, 189.25s (86.56%)

## Đối chiếu phụ đề YouTube

- Không tính được: `reference_not_available`

## Kiểm tra 6 định dạng export

| Định dạng | Hợp lệ | Chi tiết |
| --- | --- | --- |
| `json` | OK | 14,452B |
| `txt` | OK | 5,307B |
| `srt` | OK | 6,134B, 44/44 cues |
| `md` | OK | 6,682B |
| `xlsx` | OK | 10,667B, sheets=['Transcript', 'Metadata'], rows=45/45 |
| `pdf` | OK | 20,919B, 3 pages, 4585 sample chars |
