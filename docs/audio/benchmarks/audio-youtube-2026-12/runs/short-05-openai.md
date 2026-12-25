# Kết quả benchmark `short-05` — `openai`

- **Thời điểm chạy (UTC):** `2026-12-19T11:59:55.013480+00:00`
- **Nguồn:** [VietMed 2-speaker Vietnamese conversation (5-min gold reference)](https://huggingface.co/datasets/leduckhai/VietMed) (`youtube`, ID `vietmed-006-5m`)
- **Kênh/Show:** VietMed (HuggingFace MIT) | **Nhóm:** `short` | **Thể loại:** two-speaker-gold-dialogue
- **Định dạng upload:** `source.wav` (4,706,382 bytes, `294.144s`, codec `pcm_s16le`)
- **Trạng thái:** **`completed`**

## Thời gian xử lý & tài nguyên

| Chỉ số | Giá trị |
| --- | --- |
| `upload_sec` | 0.106s |
| `process_sec` | 109.717s |
| `export_sec` (6 định dạng) | 0.094s |
| `total_e2e_sec` | 109.929s |
| Realtime factor (`duration / process`) | 2.68x |
| `attempts` / `provider_calls` | 1 / 1 |
| RSS server (trước / đỉnh / sau) | 226.67 / 226.78 / 168.77 MiB |

- **Stage timeline:** `transcribing_diarizing@1.5s, completed@109.72s`

## Tính toàn vẹn Transcript v2 & Diarization

| Chỉ số | Giá trị |
| --- | --- |
| Model | `{'transcription_and_diarization': 'gpt-4o-transcribe-diarize'}` |
| Số từ / số segment / tốc độ nói | 1,248 / 47 / 254.6 WPM |
| Số speaker phát hiện (kỳ vọng) | **3** (2 (gold)) |
| `unknown` segments / % thời lượng | 0 / 0.0% |
| Speech coverage / Max gap | 95.6% / 1.0s |
| Segment min / avg / med / p95 / max | 0.1s / 5.983s / 3.2s / 19.55s / **25.25s** |
| Segment `> 20s` / `> 25s` | 3 / 1 |
| Timestamp OOB / inverted / unsorted | 0 / 0 / 0 |
| Text rỗng / trim whitespace / non-NFC / float noise | 0 / 0 / 0 / 0 |
| Mật độ dấu câu / 100 từ | 3.93 |

**Phân bổ speaker:**
- `speaker_1`: 24 segments, 195.1s (66.33%)
- `speaker_3`: 22 segments, 85.85s (29.19%)
- `speaker_2`: 1 segments, 0.25s (0.08%)

## Đối chiếu bản tham chiếu (`gold_human`)

| Chỉ số | Giá trị |
| --- | --- |
| Số từ tham chiếu / đầu ra | 1,238 / 1,248 (`length_ratio=1.0081`) |
| **WER** (whitespace tokens, NFC, lowercase) | **17.21%** |
| **CER** (không khoảng trắng) | **12.69%** |

**Một số đoạn lệch tiêu biểu (<= 15 từ/đoạn):**
- (insert) Sub: `sừng trên da nhạy` | ASR: `sừng trên bề mặt da nhạy`
- (delete) Sub: `thành phần thành phần là yếu` | ASR: `thành phần là yếu`
- (replace) Sub: `yếu tố giữ ẩm tự` | ASR: `yếu tố dựng tự nhiên`
- (replace) Sub: `có trong các tế bào` | ASR: `có trong cái tế bào`
- (replace) Sub: `liên kết giữa các tế` | ASR: `kết dạ nếu các bép`

## Kiểm tra 6 định dạng export

| Định dạng | Hợp lệ | Chi tiết |
| --- | --- | --- |
| `json` | OK | 20,663B |
| `txt` | OK | 8,226B |
| `srt` | OK | 9,110B, 47/47 cues |
| `md` | OK | 9,723B |
| `xlsx` | OK | 11,884B, sheets=['Transcript', 'Metadata'], rows=48/48 |
| `pdf` | OK | 23,505B, 3 pages, 5442 sample chars |
