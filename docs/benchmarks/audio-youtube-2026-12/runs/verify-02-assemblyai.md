# Kết quả benchmark `verify-02` — `assemblyai`

- **Thời điểm chạy (UTC):** `2026-12-19T15:34:11.667969+00:00`
- **Nguồn:** [Làm gì khi gần 15 triệu người Việt mắc ít nhất một rối loạn tâm thần? | Dr. Thảo Trần | EP 104](https://podcasters.spotify.com/pod/show/vietcetera03/episodes/Lm-g-khi-gn-15-triu-ngi-Vit-mc-t-nht-mt-ri-lon-tm-thn---Dr--Tho-Trn--EP-104-e3bcl28) (`youtube`, ID `verify-02`)
- **Kênh/Show:** Vietnam Innovators (Tiếng Việt) | **Nhóm:** `verify` | **Thể loại:** podcast-interview
- **Định dạng upload:** `source.webm` (11,769,764 bytes, `1315.464s`, codec `opus`) | MIME gửi: `video/webm` → chuẩn hóa: `audio/webm`
- **Trạng thái:** **`completed`**

## Thời gian xử lý & tài nguyên

| Chỉ số | Giá trị |
| --- | --- |
| `upload_sec` | 2.174s |
| `process_sec` | 58.623s |
| `export_sec` (6 định dạng) | 0.125s |
| `total_e2e_sec` | 60.936s |
| Realtime factor (`duration / process`) | 22.44x |
| `attempts` / `provider_calls` | 1 / 1 |
| RSS server (trước / đỉnh / sau) | 210.49 / 240.45 / 240.45 MiB |

- **Stage timeline:** `preparing@1.5s, transcribing_diarizing@3.01s, completed@58.62s`

## Tính toàn vẹn Transcript v2 & Diarization

| Chỉ số | Giá trị |
| --- | --- |
| Model | `{'transcription_and_diarization': 'assemblyai-stt-3-7'}` |
| Số từ / số segment / tốc độ nói | 4,542 / 110 / 207.2 WPM |
| Số speaker phát hiện (kỳ vọng) | **2** (2+ (expected)) |
| `unknown` segments / % thời lượng | 0 / 0.0% |
| Speech coverage / Max gap | 95.07% / 3.02s |
| Segment min / avg / med / p95 / max | 2.26s / 11.369s / 11.255s / 17.6s / **19.78s** |
| Segment `> 20s` / `> 25s` | 0 / 0 |
| Timestamp OOB / inverted / unsorted | 0 / 0 / 0 |
| Text rỗng / trim whitespace / non-NFC / float noise | 0 / 0 / 0 / 0 |
| Mật độ dấu câu / 100 từ | 1.39 |

**Phân bổ speaker:**
- `speaker_2`: 81 segments, 938.71s (71.36%)
- `speaker_1`: 29 segments, 311.86s (23.71%)

## Đối chiếu phụ đề YouTube

- Không tính được: `reference_not_available`

## Kiểm tra 6 định dạng export

| Định dạng | Hợp lệ | Chi tiết |
| --- | --- | --- |
| `json` | OK | 65,873B |
| `txt` | OK | 28,481B |
| `srt` | OK | 30,573B, 110/110 cues |
| `md` | OK | 31,529B |
| `xlsx` | OK | 18,664B, sheets=['Transcript', 'Metadata'], rows=111/111 |
| `pdf` | OK | 38,033B, 8 pages, 6147 sample chars |
