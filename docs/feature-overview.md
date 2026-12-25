# Feature Cards & Task Breakdown: Meeting Minutes Assistant (MVP)

> **Cập nhật kiến trúc audio:** Các mô tả Whisper, timestamp theo từ và chia chunk bên dưới là kế hoạch/lịch sử cũ. Pipeline hiện tại dùng một request `gpt-4o-transcribe-diarize`, transcript v2 theo segment; xem [audio service API](audio/audio-service-api.md). Các phần App/LLM vẫn cần tích hợp và kiểm chứng riêng.

- **Document Version:** 1.2
- **Target Milestone:** Minimum Viable Product (MVP)
- **Parent Document:** [docs/product-description.md](product-description.md)
- **Repository:** `se2026-t15`

---

## Overview

> **Quyết định phạm vi 2026-12-10:** Summary, Action Items, Decision Log và Open Issues thuộc MVP; Follow-up Items và Timeline Events chuyển Post-MVP. Public LLM Contract v1 giữ sáu slots. Thiết kế LLM-05 sáu module hiện hữu phải được cập nhật và review trong Phase B trước khi triển khai. Không thay đổi LLM-04, FC1/FC2, timeline nguồn hoặc timestamps.

Dựa trên 4 nghiệp vụ MVP đã thống nhất trong [Product Description](product-description.md), hệ thống MVP được phân chia thành **4 Feature Cards (Epic/Tính năng cốt lõi)** với các Task kỹ thuật cụ thể dưới đây:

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
    - Ngày họp (`anchor_date` - bắt buộc để phân giải deadline của Action Items)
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

## Feature Card 3: Business Extraction & Temporal Resolution Engine (Trích xuất 4 Nghiệp vụ & Xử lý Thời gian)

- **Mục tiêu:** Tạo bản nháp bốn module từ transcript để người dùng review, với nguồn và trạng thái deadline cho Action Items.
- **User Story:** _"Là người dùng, tôi muốn tự động nhận được tóm tắt, việc cần làm, quyết định, vấn đề tồn đọng và deadline có căn cứ từ cuộc họp."_

Runtime mặc định hiện phục vụ Meeting Summary, Action Items và TemporalResolver cho Action Items. Grouped 1+3 là mục tiêu LLM-06.2. LLM trích xuất, Python hậu xử lý xác định và con người review, hoàn thiện biên bản. [Kiến trúc LLM-06](llm/llm-service-architecture.md)

### Danh sách Tasks kỹ thuật:

- [ ] **Task 3.1: Temporal Date Resolution Engine (Xử lý deadline Action Items)**
  - Resolver kiểm tra cụm từ gốc trong đoạn được dẫn, nguồn temporal thuộc nguồn Action cùng revision, và ngữ cảnh đủ để áp dụng quy tắc lịch. Dùng `anchor_date` và timezone khi biểu thức tham chiếu ngày họp. Các ví dụ bên dưới dùng anchor `2026-10-05` và giả định đủ điều kiện phân giải. [Contract v1 §6](llm/llm-service-contract.md#6-temporal-resolution)
    - _"Thứ Sáu demo"_ → trích nguyên văn `Thứ Sáu` → `exact_date` là `2026-10-09`.
    - _"Tuần sau deploy"_ → trích `Tuần sau` → khoảng inclusive `2026-10-12` đến `2026-10-18`.
    - _"Cuối tháng submit"_ → trích `Cuối tháng` → khoảng inclusive `2026-10-27` đến `2026-10-31`.
  - Giữ biểu thức có nguồn nhưng chưa đủ điều kiện ở trạng thái `unresolved` và gắn cảnh báo. Nếu cụm từ gốc hoặc nguồn temporal không hợp lệ, đưa các trường deadline về `null`, giữ Action còn hợp lệ và gắn cảnh báo.
- [ ] **Task 3.2: LLM Extraction Prompts & Schemas (4 Modules)**
  - Group A trích Action Items. Group B trích subset được yêu cầu của Summary, Decision Log và Open Issues. Mỗi group chạy độc lập trên transcript đầy đủ và meeting context khi có module được yêu cầu.
  - **Module 1: Meeting Summary:** Prompt trích xuất bối cảnh, đoạn tóm tắt điều hành, các trụ cột thảo luận.
  - **Module 2: Action Items:** Prompt trích xuất công việc, người phụ trách, deadline (kèm timestamp gốc).
  - **Module 3: Decision Log:** Prompt trích xuất quyết định chốt, lý do lựa chọn (rationale), phương án thay thế.
  - **Module 4: Open Issues / Questions:** Prompt trích xuất các khúc mắc, blocker chưa giải quyết được.
  - **Deferred — Post-MVP:** Module 5 (Follow-up Items) và Module 6 (Timeline / Event Extraction) giữ schema Contract v1 nhưng không thuộc runtime/acceptance MVP.
- [ ] **Task 3.3: Structured Output Parsing & Validation (JSON Schema / DTO theo stack service)**
  - Python parse candidate, chuẩn hóa nguồn, loại mục thiếu nội dung hoặc nguồn hợp lệ, loại bản trùng chính xác, gắn cảnh báo review và validate bản nháp theo Contract v1. List đã chạy thành công có thể trả `[]` sau cleanup.
  - Chỉ từ chối request khi lỗi kỹ thuật ngăn dựng response hợp lệ, chẳng hạn request không hợp lệ, group bắt buộc thất bại hoặc Summary đã yêu cầu không đủ nội dung và nguồn. [Contract v1](llm/llm-service-contract.md)
- [ ] **Task 3.4: Audio Source Timestamp Linking**
  - Giữ `source_segment_ids` và dẫn xuất `source_timestamp` cho các artifact có timestamp theo Contract v1 để phục vụ tính năng click-to-play.

---

## Feature Card 4: Meeting Document UI & Export (Giao diện Tài liệu & Xuất Báo cáo)

- **Mục tiêu:** Hiển thị tài liệu biên bản họp trực quan, hỗ trợ nghe lại audio tại đúng timestamp và xuất ra các định dạng tài liệu thông dụng.
- **User Story:** _"Là người dùng, tôi muốn xem tài liệu cuộc họp trực quan, click vào việc để nghe lại đoạn audio đó, và tải về file Markdown và copy summary (PDF để mở rộng) để chia sẻ."_

### Danh sách Tasks kỹ thuật:

- [ ] **Task 4.1: Meeting Minutes Document View**
  - Thiết kế layout hiển thị đầy đủ 4 block nghiệp vụ:
    - Block Summary (Executive Overview)
    - Block Action Items (Bảng to-do có checkbox, người phụ trách, deadline)
    - Block Decision Log (Thẻ quyết định + lý do)
    - Block Open Issues (Thẻ cảnh báo vấn đề còn tồn đọng)
- [ ] **Task 4.2: Interactive Audio Player with Click-to-Jump**
  - Trình phát audio đồng bộ: Khi người dùng click vào timestamp của một Action Item, Decision hoặc Open Issue, audio player tự động nhảy tới đúng giây đó và phát.
- [ ] **Task 4.3: Interactive Transcript Inspector**
  - Hiển thị toàn bộ transcript có gắn nhãn Speaker và timestamp.
  - Cho phép người dùng search từ khóa trong transcript hoặc click vào từng câu để nghe.
- [ ] **Task 4.4: Document Exporter (Markdown & Copy-to-Clipboard)**
  - Xuất biên bản đủ bốn module MVP thành định dạng Markdown tiêu chuẩn (`.md`) để đưa vào Notion/GitHub/Obsidian.
  - Nút Copy Quick Summary để dán nhanh vào Slack/Email.
