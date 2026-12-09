# Feature Cards & Task Breakdown: Meeting Minutes Assistant (MVP)

> **Cập nhật kiến trúc audio:** Các mô tả Whisper, timestamp theo từ và chia chunk bên dưới là kế hoạch/lịch sử cũ. Pipeline hiện tại dùng một request `gpt-4o-transcribe-diarize`, transcript v2 theo segment; xem [audio service API](audio-service-api.md). Các phần App/LLM vẫn cần tích hợp và kiểm chứng riêng.

- **Document Version:** 1.1
- **Target Milestone:** Minimum Viable Product (MVP)
- **Parent Document:** [docs/product-description.md](product-description.md)
- **Repository:** `se2026-t15`

---

## Overview

Dựa trên 6 nghiệp vụ kinh doanh đã thống nhất trong [Product Description](product-description.md), hệ thống MVP được phân chia thành **4 Feature Cards (Epic/Tính năng cốt lõi)** với các Task kỹ thuật cụ thể dưới đây:

```mermaid
flowchart TD
    FC1["Feature Card 1:<br/>Audio Ingestion & Input Capture"] --> FC2["Feature Card 2:<br/>Transcription & Speaker Diarization"]
    FC2 --> FC3["Feature Card 3:<br/>Business Extraction & Temporal Resolution"]
    FC3 --> FC4["Feature Card 4:<br/>Meeting Document UI & Export"]
```

---

## Feature Card 1: Audio Upload & Ingestion (Tải lên & Tiền xử lý Audio)

* **Mục tiêu:** Cho phép người dùng tải file audio cuộc họp đã có lên hệ thống và nhập ngày họp (Anchor Date) làm mốc thời gian.
* **User Story:** *"Là người dùng, tôi muốn tải file audio cuộc họp và nhập ngày họp để hệ thống tạo transcript và biên bản."*

### Danh sách Tasks kỹ thuật:

- [ ] **Task 1.1: Audio Upload Component & Validation**
  - Hỗ trợ các định dạng phổ biến: `.mp3`, `.m4a`, `.wav`, `.webm`.
  - Giới hạn mỗi file ở 100 MB; validate định dạng, hiển thị dung lượng file và độ dài (duration).
- [ ] **Task 1.2: Meeting Metadata Capture Form**
  - Thu thập thông tin bối cảnh cuộc họp:
    - Tiêu đề cuộc họp (`title`)
    - Ngày họp (`anchor_date` - bắt buộc để tính toán Timeline)
    - Danh sách người tham gia (`participants` - hỗ trợ gán nhãn người nói).
- [ ] **Task 1.3: Audio Pre-processing**
  - Chuẩn hóa WAV và nén toàn bộ nguồn thành MP3; từ chối file provider từ 24 MB.
  - Không chia thành nhiều request diarization độc lập.

---

## Feature Card 2: Transcription & Speaker Diarization Pipeline (Chuyển giọng nói & Phân đoạn Người nói)

- **Mục tiêu:** Chuyển đổi toàn bộ audio thành văn bản có kèm nhãn người nói (Speaker Labels) và mốc thời gian chính xác (Timestamps).
- **User Story:** _"Là người dùng, tôi muốn transcript thể hiện rõ ai đang nói ở giây thứ mấy, để dễ dàng tra cứu nguồn gốc thông tin."_

### Danh sách Tasks kỹ thuật:

- [ ] **Task 2.1: OpenAI Transcription & Diarization**
  - Gọi `gpt-4o-transcribe-diarize` với `diarized_json` và retry có giới hạn.
- [ ] **Task 2.2: Speaker Labels**
  - Chuẩn hóa nhãn theo thứ tự xuất hiện; không coi nhãn model là danh tính xác thực.
- [ ] **Task 2.3: Source Timeline**
  - Giữ ranh giới segment provider và cộng audio start offset cho file MP4.
- [ ] **Task 2.4: Transcript Structured Storage**
  - Lưu trữ transcript dạng cấu trúc:
    ```json
    {
      "segments": [
        {
          "start": 12.5,
          "end": 18.2,
          "speaker": "Speaker 1",
          "text": "Thứ 6 này team mình sẽ demo bản MVP cho sếp."
        }
      ]
    }
    ```

---

## Feature Card 3: Business Extraction & Temporal Resolution Engine (Trích xuất 6 Nghiệp vụ & Xử lý Thời gian)

- **Mục tiêu:** Sử dụng LLM để trích xuất chuẩn xác 6 module nghiệp vụ từ transcript và chuẩn hóa mốc thời gian thành ngày cụ thể, khoảng ngày hoặc trạng thái chưa phân giải.
- **User Story:** _"Là người dùng, tôi muốn tự động nhận được tóm tắt, việc cần làm, quyết định, vấn đề tồn đọng, việc theo dõi và lộ trình ngày tháng cụ thể từ cuộc họp."_

Runtime hiện có Meeting Summary, Action Items và TemporalResolver cho Action Items. Phần còn lại của FC3 theo [thiết kế LLM-05](llm-05/llm-05-overview.md) và [roadmap đã duyệt](llm-05/llm-05-implementation-roadmap.md), đang chờ triển khai.

### Danh sách Tasks kỹ thuật:

- [ ] **Task 3.1: Temporal Date Resolution Engine (Xử lý Ngày tháng Timeline)**
  - Dùng ngày họp `anchor_date` và timezone theo [Temporal Policy v2](llm/spec/temporal-resolution-v1.md). Các ví dụ dùng anchor `2026-10-05` và giả định evidence, mốc tham chiếu, hướng thời gian và điều kiện phân giải đều hợp lệ:
    - _"Thứ Sáu demo"_ → trích nguyên văn `Thứ Sáu` → `exact_date` là `2026-10-09`.
    - _"Tuần sau deploy"_ → trích `Tuần sau` → khoảng inclusive `2026-10-12` đến `2026-10-18`.
    - _"Cuối tháng submit"_ → trích `Cuối tháng` → khoảng inclusive `2026-10-27` đến `2026-10-31`.
  - Giữ cụm từ gốc và nguồn. Cụm mơ hồ hoặc chưa đủ điều kiện resolve có thể giữ `unresolved` và yêu cầu review khi publication safeguards cho phép. Loại claim thiếu evidence bắt buộc.
- [ ] **Task 3.2: LLM Extraction Prompts & Schemas (6 Modules)**
  - **Module 1: Meeting Summary:** Prompt trích xuất bối cảnh, đoạn tóm tắt điều hành, các trụ cột thảo luận.
  - **Module 2: Action Items:** Prompt trích xuất công việc, người phụ trách, deadline (kèm timestamp gốc).
  - **Module 3: Decision Log:** Prompt trích xuất quyết định chốt, lý do lựa chọn (rationale), phương án thay thế.
  - **Module 4: Open Issues / Questions:** Prompt trích xuất các khúc mắc, blocker chưa giải quyết được.
  - **Module 5: Follow-up Items:** Prompt trích xuất điểm cần kiểm tra lại, phụ thuộc bên thứ 3, lịch họp kế tiếp.
  - **Module 6: Timeline / Event Extraction:** Trích xuất mốc dự án có biểu thức thời gian và evidence phù hợp.
- [ ] **Task 3.3: Structured Output Parsing & Validation (JSON Schema / DTO theo stack service)**
  - Parse JSON nghiêm ngặt, validate schema và xác minh ngữ nghĩa của evidence từ transcript. Trả lỗi khi module được yêu cầu không có kết quả hợp lệ. LLM-05 không tự retry hoặc repair structured output.
- [ ] **Task 3.4: Audio Source Timestamp Linking**
  - Giữ `source_segment_ids` và dẫn xuất `source_timestamp` cho các artifact có timestamp theo Contract v1 để phục vụ tính năng click-to-play.

---

## Feature Card 4: Meeting Document UI & Export (Giao diện Tài liệu & Xuất Báo cáo)

- **Mục tiêu:** Hiển thị tài liệu biên bản họp trực quan, hỗ trợ nghe lại audio tại đúng timestamp và xuất ra các định dạng tài liệu thông dụng.
- **User Story:** _"Là người dùng, tôi muốn xem tài liệu cuộc họp trực quan, click vào việc để nghe lại đoạn audio đó, và tải về file Markdown và copy summary (PDF để mở rộng) để chia sẻ."_

### Danh sách Tasks kỹ thuật:

- [ ] **Task 4.1: Meeting Minutes Document View**
  - Thiết kế layout hiển thị đầy đủ 6 block nghiệp vụ:
    - Block Summary (Executive Overview)
    - Block Action Items (Bảng to-do có checkbox, người phụ trách, deadline)
    - Block Decision Log (Thẻ quyết định + lý do)
    - Block Open Issues (Thẻ cảnh báo vấn đề còn tồn đọng)
    - Block Follow-up Items (Danh sách việc cần kiểm tra tiếp)
    - Block Project Timeline (Giao diện timeline trực quan hiển thị các mốc `05/10`, `08/10`, `12/10`...)
- [ ] **Task 4.2: Interactive Audio Player with Click-to-Jump**
  - Trình phát audio đồng bộ: Khi người dùng click vào timestamp của một Action Item, Decision, hoặc Timeline Event, audio player tự động nhảy tới đúng giây đó và phát.
- [ ] **Task 4.3: Interactive Transcript Inspector**
  - Hiển thị toàn bộ transcript có gắn nhãn Speaker và timestamp.
  - Cho phép người dùng search từ khóa trong transcript hoặc click vào từng câu để nghe.
- [ ] **Task 4.4: Document Exporter (Markdown & Copy-to-Clipboard)**
  - Xuất toàn bộ biên bản cuộc họp thành định dạng Markdown tiêu chuẩn (`.md`) để đưa vào Notion/GitHub/Obsidian.
  - Nút Copy Quick Summary để dán nhanh vào Slack/Email.
