# Evidence: WER Sample (Đo độ chính xác nhận dạng tiếng Việt)

Tài liệu này lưu bằng chứng kiểm chứng Word Error Rate (**WER**) và Character Error Rate (**CER**) của `apps/audio` trên dữ liệu hội thoại tiếng Việt có transcript chuẩn con người (gold reference), được đo trực tiếp trên mã nguồn nhánh `main` tại commit `bf656ec` và đối chiếu với bộ benchmark công khai đã lưu trong repo.

## 1. Phạm vi và môi trường xác minh

- **Ngày đo lại trực tiếp:** 2026-12-24
- **Commit kiểm chứng:** `bf656ec` (`main`)
- **Service & cấu hình:** `apps/audio` độc lập (`AUDIO_STT_PROVIDER=assemblyai`, model `assemblyai-stt-3-7`, `language_code=vi`, `speaker_labels=true`, `punctuate=true`, `format_text=true`, đầu vào chuẩn hóa WAV PCM16 16 kHz mono lossless)
- **Nguồn dữ liệu chuẩn (công khai, giấy phép MIT):** Bộ dữ liệu `leduckhai/VietMed` (`dev` split, bản ghi `VietMed_006`, hội thoại y khoa tiếng Việt 2 người nói, 8 kHz mono PCM16, SHA-256 nguồn `ddbce77039a150053a3a6dbe7c92c8f07a7924537a4681a1a1788aa2f917b18b`). Audio và file trung gian không được commit vào Git (nằm dưới `artifacts/private/`, đã gitignore).

## 2. Phương pháp chuẩn hóa và công thức tính

Để kết quả có thể tái lập hoàn toàn và tránh lệch do dấu câu hoặc tổ hợp Unicode, cả văn bản chuẩn (`ref`) và kết quả nhận dạng (`hyp`) đều được chuẩn hóa trước khi tính khoảng cách Levenshtein:

1. Chuẩn hóa Unicode sang dạng **NFC** và chuyển toàn bộ về chữ thường (`lower()`).
2. Loại bỏ ký tự dấu câu (`[^\w\s]`), gộp khoảng trắng liên tiếp thành một dấu cách và cắt khoảng trắng hai đầu.
3. Tính số phép biến đổi tối thiểu trên dãy từ (`S` = thay thế / substitution, `D` = xóa / deletion, `I` = chèn / insertion, `N` = tổng số từ chuẩn):

$$\text{WER} = \frac{S + D + I}{N} \times 100\%, \qquad \text{CER} = \frac{S_c + D_c + I_c}{N_c} \times 100\%$$

(Với CER, chuỗi được loại bỏ khoảng trắng trước khi tính khoảng cách chỉnh sửa ở mức ký tự.)

## 3. Kết quả thực nghiệm đã xác minh

### 3.1. Lượt đo trực tiếp mới nhất trên `bf656ec` (mẫu 62,9 giây, 2 người nói)

Mẫu lấy 10 phân đoạn liên tiếp đầu tiên (`0.0s – 62.8s`) gồm 5 lượt của `VietMed_006_a` và 5 lượt của `VietMed_006_b` (`N = 288` từ chuẩn, `911` ký tự không tính khoảng trắng), tải lên `POST /api/audio`, xử lý qua `POST /api/audio/:id/process` và đọc kết quả từ `GET /api/audio/:id/transcript`.

| Chỉ số                                 | Kết quả đo (`bf656ec`, AssemblyAI `assemblyai-stt-3-7`)                         |
| -------------------------------------- | ------------------------------------------------------------------------------- |
| Trạng thái upload / job                | HTTP `201` (`0.165s`) → `completed` (`19.638s`, `1` attempt, `1` provider call) |
| Số người nói phát hiện / kỳ vọng       | `2` (`speaker_1`, `speaker_2`) / `2`                                            |
| Số segment xuất ra                     | `8` segment (0 segment rỗng, 0 lỗi mốc thời gian)                               |
| Số từ chuẩn (`N`) / dự đoán (`hyp`)    | `288` / `292`                                                                   |
| Phân rã lỗi từ (`C` / `S` / `D` / `I`) | Đúng `259` · Thay thế `24` · Xóa `5` · Chèn `9` (tổng khoảng cách `38`)         |
| **WER**                                | **`13.19%`** (`38 / 288`)                                                       |
| **CER**                                | **`10.32%`** (`94 / 911`: `C=850`, `S=41`, `D=20`, `I=33`)                      |

### 3.2. Đối chiếu trên mẫu gold đầy đủ 5 phút (`short-05`) và 10 phút (`VietMed`)

Bổ sung phân rã `S / D / I` tính bằng cùng script chuẩn hóa trên các kết quả đã ghi nhận trong [báo cáo benchmark 20 file](../audio/benchmarks/audio-youtube-2026-12/final-evaluation-report.md) và [kết quả validation Audio](../audio/audio-validation.md):

| Mẫu gold VietMed                                                                               | Thời lượng | Provider / Model                   | `N` (từ chuẩn) |   `C` | `S` | `D` | `I` |    **WER** |    **CER** | Tách speaker    |
| ---------------------------------------------------------------------------------------------- | ---------- | ---------------------------------- | -------------: | ----: | --: | --: | --: | ---------: | ---------: | --------------- |
| Đoạn 62,9s (`bf656ec`, đo lại 24/12)                                                           | 62,9s      | AssemblyAI `assemblyai-stt-3-7`    |            288 |   259 |  24 |   5 |   9 | **13.19%** | **10.32%** | 2 / 2           |
| `short-05` (5 phút, [JSON](../audio/benchmarks/audio-youtube-2026-12/runs/short-05-assemblyai.json)) | 294,1s     | AssemblyAI `assemblyai-stt-3-7`    |          1.238 | 1.125 |  89 |  24 |  46 | **12.84%** |  **9.55%** | 2 / 2           |
| `short-05` (5 phút, [JSON](../audio/benchmarks/audio-youtube-2026-12/runs/short-05-openai.json))     | 294,1s     | OpenAI `gpt-4o-transcribe-diarize` |          1.238 | 1.080 | 113 |  45 |  55 |     17.21% |     12.69% | 3 / 2 (tách dư) |
| VietMed ghép 10 phút ([Audio validation](../audio/audio-validation.md))                              | 604,2s     | AssemblyAI `assemblyai-stt-3-7`    |              — |     — |   — |   — |   — | **12.08%** |  **9.01%** | 2 / 2           |

**Nhận xét nhất quán:** Trên cả ba độ dài (1 phút, 5 phút, 10 phút) của nguồn 8 kHz điện thoại/hội thoại y khoa, AssemblyAI `assemblyai-stt-3-7` đạt WER ổn định quanh **`12.1% – 13.2%`** và CER **`9.0% – 10.3%`**, thấp hơn nhánh fallback OpenAI **4,37 điểm phần trăm** WER đồng thời tách đúng `2/2` người nói.

## 4. Phân tích mẫu lỗi tiêu biểu (Reference vs Hypothesis)

Các đoạn trích công khai dưới đây lấy từ mẫu `VietMed_006` (giấy phép MIT) trong lượt chạy `bf656ec`:

| Loại lỗi                      | Reference (gold)              | Hypothesis (`assemblyai-stt-3-7`)  | Nguyên nhân kỹ thuật                                                               |
| ----------------------------- | ----------------------------- | ---------------------------------- | ---------------------------------------------------------------------------------- |
| Xóa từ ngập ngừng (`del`)     | `thành phần thành phần là`    | `thành phần là`                    | Model tự làm sạch từ lặp (disfluency), tăng điểm phạt WER nhưng văn bản dễ đọc hơn |
| Chèn cụm hợp ngữ cảnh (`ins`) | `lớp sừng trên da nhạy cảm`   | `lớp sừng trên bề mặt da nhạy cảm` | Chèn cụm theo mô hình ngôn ngữ y khoa                                              |
| Thay thế cận âm (`sub`)       | `yếu tố giữ ẩm tự nhiên`      | `yếu tố dưỡng ẩm tự nhiên`         | Đồng âm/cận nghĩa tiếng Việt ở băng thông 8 kHz                                    |
| Thay thế cận âm (`sub`)       | `cô người yêu nũng nịu`       | `cô người yêu mà đũng điệu gì`     | Nói nhanh + giọng vùng miền trên audio 8 kHz                                       |
| Thay thế từ chức năng (`sub`) | `có trong các tế bào sừng đó` | `có trong cái tế bào sừng nó`      | Khẩu ngữ miền Nam phát âm lướt `các`/`cái`, `đó`/`nó`                              |

## 5. Cách tái lập kiểm thử

1. Chuẩn bị `apps/audio` theo [README gốc](../../README.md#quick-start--full-system) với `AUDIO_STT_PROVIDER=assemblyai` và `ASSEMBLYAI_API_KEY` trong `.env` cục bộ.
2. Kiểm tra suite chuẩn hóa transcript & provider offline (không tốn chi phí gọi API ngoài):
   ```sh
   pnpm --filter @meeting-minutes/audio test:audio
   ```
   (Kết quả xác minh trên `bf656ec`: **53/53 pass**.)
3. Với mẫu âm thanh có transcript gold công khai (ví dụ cắt `62.9s` đầu từ `VietMed_006`), gửi `POST /api/audio`, gọi `POST /api/audio/:id/process`, lấy `GET /api/audio/:id/transcript`, áp dụng quy trình chuẩn hóa NFC + bỏ dấu câu ở Mục 2 và tính khoảng cách Levenshtein theo từ/ký tự. Sau khi đo, gọi `DELETE /api/audio/:id` để dọn dữ liệu tạm.

## 6. Giới hạn xác minh

- Nguồn gold `VietMed` có tần số lấy mẫu gốc `8 kHz` (hẹp hơn mic họp trực tuyến 16–48 kHz thông thường) và thuộc miền y khoa, nên WER có thể khác trên phòng họp doanh nghiệp hoặc hội thoại nhiều thuật ngữ tiếng Anh xen kẽ (OOV).
- Lượt đo mới nhất chạy trên `apps/audio` local kết nối trực tiếp tới AssemblyAI API thật, không qua reverse proxy staging từ xa.
- Khi có tên riêng dự án hoặc thuật ngữ chuyên ngành, nên tận dụng cơ chế chỉnh sửa transcript trước khi chạy LLM ([Edit Audit](edit-audit.md)) hoặc truyền `keyterms` cho `POST /api/audio/:id/process`.
