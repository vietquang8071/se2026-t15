# Kết quả benchmark `verify-01` — `assemblyai`

- **Thời điểm chạy (UTC):** `2026-12-19T15:33:29.843942+00:00`
- **Nguồn:** [Wealth-Being Decoded #29 | Vì sao sản phẩm “healthy” luôn đắt hơn?](https://podcasters.spotify.com/pod/show/vietsuccess-podcast9/episodes/Wealth-Being-Decoded-29--V-sao-sn-phm-healthy-lun-t-hn-e3fh8sj) (`youtube`, ID `verify-01`)
- **Kênh/Show:** Wealth-Being (VIETSUCCESS) | **Nhóm:** `verify` | **Thể loại:** finance-analysis
- **Định dạng upload:** `source.webm` (1,435,024 bytes, `172.621s`, codec `opus`) | MIME gửi: `video/webm` → chuẩn hóa: `audio/webm`
- **Trạng thái:** **`completed`**

## Thời gian xử lý & tài nguyên

| Chỉ số | Giá trị |
| --- | --- |
| `upload_sec` | 0.424s |
| `process_sec` | 27.058s |
| `export_sec` (6 định dạng) | 0.096s |
| `total_e2e_sec` | 27.588s |
| Realtime factor (`duration / process`) | 6.38x |
| `attempts` / `provider_calls` | 1 / 1 |
| RSS server (trước / đỉnh / sau) | 172.34 / 209.57 / 209.57 MiB |

- **Stage timeline:** `transcribing_diarizing@1.5s, completed@27.06s`

## Tính toàn vẹn Transcript v2 & Diarization

| Chỉ số | Giá trị |
| --- | --- |
| Model | `{'transcription_and_diarization': 'assemblyai-stt-3-7'}` |
| Số từ / số segment / tốc độ nói | 684 / 19 / 237.7 WPM |
| Số speaker phát hiện (kỳ vọng) | **1** (1 (expected)) |
| `unknown` segments / % thời lượng | 0 / 0.0% |
| Speech coverage / Max gap | 93.83% / 1.82s |
| Segment min / avg / med / p95 / max | 5.042s / 8.525s / 7.53s / 14.18s / **14.71s** |
| Segment `> 20s` / `> 25s` | 0 / 0 |
| Timestamp OOB / inverted / unsorted | 0 / 0 / 0 |
| Text rỗng / trim whitespace / non-NFC / float noise | 0 / 0 / 0 / 0 |
| Mật độ dấu câu / 100 từ | 4.24 |

**Phân bổ speaker:**
- `speaker_1`: 19 segments, 161.97s (93.83%)

## Đối chiếu phụ đề YouTube

- Không tính được: `reference_not_available`

## Kiểm tra 6 định dạng export

| Định dạng | Hợp lệ | Chi tiết |
| --- | --- | --- |
| `json` | OK | 10,833B |
| `txt` | OK | 4,465B |
| `srt` | OK | 4,817B, 19/19 cues |
| `md` | OK | 5,214B |
| `xlsx` | OK | 10,153B, sheets=['Transcript', 'Metadata'], rows=20/20 |
| `pdf` | OK | 20,721B, 2 pages, 4027 sample chars |
