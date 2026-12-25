# Kết quả benchmark `short-05` — `assemblyai`

- **Thời điểm chạy (UTC):** `2026-12-19T12:03:54.014187+00:00`
- **Nguồn:** [VietMed 2-speaker Vietnamese conversation (5-min gold reference)](https://huggingface.co/datasets/leduckhai/VietMed) (`youtube`, ID `vietmed-006-5m`)
- **Kênh/Show:** VietMed (HuggingFace MIT) | **Nhóm:** `short` | **Thể loại:** two-speaker-gold-dialogue
- **Định dạng upload:** `source.wav` (4,706,382 bytes, `294.144s`, codec `pcm_s16le`)
- **Trạng thái:** **`completed`**

## Thời gian xử lý & tài nguyên

| Chỉ số | Giá trị |
| --- | --- |
| `upload_sec` | 0.105s |
| `process_sec` | 30.066s |
| `export_sec` (6 định dạng) | 0.051s |
| `total_e2e_sec` | 30.232s |
| Realtime factor (`duration / process`) | 9.78x |
| `attempts` / `provider_calls` | 1 / 1 |
| RSS server (trước / đỉnh / sau) | 212.73 / 213.13 / 213.13 MiB |

- **Stage timeline:** `transcribing_diarizing@1.5s, completed@30.07s`

## Tính toàn vẹn Transcript v2 & Diarization

| Chỉ số | Giá trị |
| --- | --- |
| Model | `{'transcription_and_diarization': 'assemblyai-stt-3-7'}` |
| Số từ / số segment / tốc độ nói | 1,260 / 31 / 257.0 WPM |
| Số speaker phát hiện (kỳ vọng) | **2** (2 (gold)) |
| `unknown` segments / % thời lượng | 0 / 0.0% |
| Speech coverage / Max gap | 95.58% / 1.82s |
| Segment min / avg / med / p95 / max | 0.58s / 9.069s / 9.92s / 16.18s / **17.1s** |
| Segment `> 20s` / `> 25s` | 0 / 0 |
| Timestamp OOB / inverted / unsorted | 0 / 0 / 0 |
| Text rỗng / trim whitespace / non-NFC / float noise | 0 / 0 / 0 / 0 |
| Mật độ dấu câu / 100 từ | 2.14 |

**Phân bổ speaker:**
- `speaker_1`: 18 segments, 166.79s (56.7%)
- `speaker_2`: 13 segments, 114.35s (38.88%)

## Đối chiếu bản tham chiếu (`gold_human`)

| Chỉ số | Giá trị |
| --- | --- |
| Số từ tham chiếu / đầu ra | 1,238 / 1,260 (`length_ratio=1.0178`) |
| **WER** (whitespace tokens, NFC, lowercase) | **12.84%** |
| **CER** (không khoảng trắng) | **9.55%** |

**Một số đoạn lệch tiêu biểu (<= 15 từ/đoạn):**
- (insert) Sub: `sừng trên da nhạy` | ASR: `sừng trên bề mặt da nhạy`
- (delete) Sub: `thành phần thành phần là yếu` | ASR: `thành phần là yếu`
- (replace) Sub: `yếu tố giữ ẩm tự` | ASR: `yếu tố dưỡng ẩm tự`
- (replace) Sub: `có trong các tế bào` | ASR: `có trong cái tế bào`
- (replace) Sub: `bào sừng đó cũng giảm` | ASR: `bào sừng nó cũng giảm`

## Kiểm tra 6 định dạng export

| Định dạng | Hợp lệ | Chi tiết |
| --- | --- | --- |
| `json` | OK | 18,585B |
| `txt` | OK | 7,861B |
| `srt` | OK | 8,441B, 31/31 cues |
| `md` | OK | 8,934B |
| `xlsx` | OK | 11,278B, sheets=['Transcript', 'Metadata'], rows=32/32 |
| `pdf` | OK | 22,409B, 3 pages, 5886 sample chars |
