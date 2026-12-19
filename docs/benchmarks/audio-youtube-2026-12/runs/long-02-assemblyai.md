# Kết quả benchmark `long-02` — `assemblyai`

- **Thời điểm chạy (UTC):** `2026-12-19T12:06:45.739583+00:00`
- **Nguồn:** [172. 3 góc nhìn quan trọng trong tài chính và đầu tư](https://podcasters.spotify.com/pod/show/hieutv/episodes/172--3-gc-nhn-quan-trng-trong-ti-chnh-v-u-t-e2lfoqg) (`youtube`, ID `rss-long-02`)
- **Kênh/Show:** HIEU.TV | **Nhóm:** `long` | **Thể loại:** podcast-sharing
- **Định dạng upload:** `source.mp3` (23,134,010 bytes, `960.024s`, codec `mp3`)
- **Trạng thái:** **`completed`**

## Thời gian xử lý & tài nguyên

| Chỉ số | Giá trị |
| --- | --- |
| `upload_sec` | 1.381s |
| `process_sec` | 37.581s |
| `export_sec` (6 định dạng) | 0.085s |
| `total_e2e_sec` | 39.072s |
| Realtime factor (`duration / process`) | 25.55x |
| `attempts` / `provider_calls` | 1 / 1 |
| RSS server (trước / đỉnh / sau) | 242.65 / 242.98 / 242.98 MiB |

- **Stage timeline:** `transcribing_diarizing@1.5s, completed@37.58s`

## Tính toàn vẹn Transcript v2 & Diarization

| Chỉ số | Giá trị |
| --- | --- |
| Model | `{'transcription_and_diarization': 'assemblyai-stt-3-7'}` |
| Số từ / số segment / tốc độ nói | 3,397 / 78 / 212.3 WPM |
| Số speaker phát hiện (kỳ vọng) | **1** (1 (expected)) |
| `unknown` segments / % thời lượng | 0 / 0.0% |
| Speech coverage / Max gap | 90.46% / 1.87s |
| Segment min / avg / med / p95 / max | 4.98s / 11.134s / 10.565s / 18.86s / **20.28s** |
| Segment `> 20s` / `> 25s` | 2 / 0 |
| Timestamp OOB / inverted / unsorted | 0 / 0 / 0 |
| Text rỗng / trim whitespace / non-NFC / float noise | 0 / 0 / 0 / 0 |
| Mật độ dấu câu / 100 từ | 2.71 |

**Phân bổ speaker:**
- `speaker_1`: 78 segments, 868.42s (90.46%)

## Đối chiếu phụ đề YouTube

- Không tính được: `reference_not_available`

## Kiểm tra 6 định dạng export

| Định dạng | Hợp lệ | Chi tiết |
| --- | --- | --- |
| `json` | OK | 48,440B |
| `txt` | OK | 21,031B |
| `srt` | OK | 22,504B, 78/78 cues |
| `md` | OK | 23,255B |
| `xlsx` | OK | 16,027B, sheets=['Transcript', 'Metadata'], rows=79/79 |
| `pdf` | OK | 32,610B, 6 pages, 6145 sample chars |
