# Backlog pilot 3 tuần

Người dùng pilot tự đăng ký, tải file họp, xem Summary và Action Items có dẫn nguồn, rồi tìm theo nội dung xuyên các phiên của mình. Luồng chính dùng được trên điện thoại, tablet và desktop.

Baseline là `develop` tại `c58d999`. Web có upload, biên bản và auth demo. NestJS mới có health check. Audio chạy độc lập và LLM đã triển khai hai module của pilot. Đối chiếu [Meeting API](api-contract.md), [Audio API](audio-service-api.md), [LLM contract](llm/llm-service-contract.md), [LLM runtime](../apps/llm-service/README.md) và [roadmap tổng](implementation-roadmap.md).

## Checklist phụ thuộc chung

Mỗi checkbox task chỉ được đánh dấu sau khi đạt tiêu chí nghiệm thu và có link tới kết quả kiểm tra hoặc commit. Dòng **Cần** ghi các task phải bàn giao trước khi nghiệm thu. Có thể làm trước với fixture sau khi thống nhất contract.

- [ ] **Tuần 1 mở song song:** Web Application làm `APP-01`, Audio làm `AUD-01`, LLM chuẩn bị `LLM-01` từ Audio API hiện có. `LLM-01` chỉ chốt bàn giao sau khi nhận fixture `AUD-01`.
- [ ] **Audio → LLM và App:** Bàn giao transcript v2, ID/mốc segment, offset MP4, speaker chưa rõ, mã lỗi, trạng thái job và cấu hình staging nội bộ (`AUD-01`).
- [ ] **LLM → App:** Bàn giao fixture extraction v1 cho hai module, ca action rỗng, dữ liệu cần review và mã lỗi (`LLM-01`). App kiểm tra mapping ở `APP-07` và lưu kết quả ở `APP-08`.
- [ ] **App API → Web:** Chốt contract ở `APP-01` để Web dựng màn với fixture. Nối API thật ngay khi auth, quyền sở hữu và các endpoint tương ứng sẵn sàng.
- [ ] **App ↔ Audio playback:** App hoàn thành proxy ở `APP-09`, Audio xác nhận Range/seek ở `AUD-03`, sau đó Web nghiệm thu dẫn nguồn ở `APP-10`.
- [ ] **Lưu trữ → tìm xuyên phiên:** `APP-11` cần quyền sở hữu từ `APP-03`, transcript có revision từ `APP-07` và biên bản từ `APP-08`. `APP-12` dùng contract của `APP-11` để mở đúng đoạn khớp.
- [ ] **Retention → nghiệm thu:** App thực thi hạn đọc và dọn dữ liệu ở `APP-13`, Audio kiểm tra hết hạn liên dịch vụ ở `AUD-04`. Cả hai hoàn tất trước `APP-15`.

**Đường găng** `APP-01 → APP-02 → APP-03 → APP-05 → APP-06 → APP-07 → APP-08 → APP-11 → APP-12 → APP-15`. Hai đầu vào bắt buộc là `AUD-01` trước tích hợp upload và `LLM-01` trước chuẩn hóa request. Nhánh playback và retention hội tụ khi nghiệm thu. Export `APP-14` có thể dời khi lịch trượt.

## LLM

- [ ] **LLM-01 · Tuần 1 — Bàn giao fixture extraction v1.** Cần `AUD-01`. Nghiệm thu khi fixture tiếng Việt với `meeting_summary` và `action_items` qua được schema, có action rỗng hợp lệ, `needs_review` và lỗi có/không thể retry.
- [ ] **LLM-02 · Tuần 2 — Chạy extraction thật trên staging.** Cần `LLM-01` và cấu hình OpenRouter. Nghiệm thu khi output dùng được trong App, `source_segment_ids` thuộc đúng revision và deadline mơ hồ được giữ để review.
- [ ] **LLM-03 · Tuần 3 — Kiểm tra hồi quy extraction.** Cần `LLM-02`, `APP-08`. Nghiệm thu khi có kết quả tái lập cho ca thiếu owner/deadline, action rỗng, lỗi evidence và provider timeout. Ghi model và cấu hình đã chạy.

## Audio

- [ ] **AUD-01 · Tuần 1 — Bàn giao contract và mẫu transcript v2.** Cần Audio Service hiện có. Nghiệm thu khi có thể chạy upload → process → job → transcript, có fixture MP4 với offset, speaker chưa rõ, hướng dẫn timeline nguồn và lỗi để App tích hợp.
- [ ] **AUD-02 · Tuần 2 — Kiểm tra upload và job trên staging.** Cần `AUD-01`. Nghiệm thu khi WAV, MP3, M4A, WebM và MP4 đi qua pipeline, giới hạn 100 MB/60 phút được kiểm tra, file hỏng/rỗng bị từ chối, process lặp dùng cùng job và restart khôi phục theo contract.
- [ ] **AUD-03 · Tuần 2 — Kiểm tra playback và timestamp qua App.** Cần `AUD-01`, `APP-09`. Nghiệm thu khi kiểm tra được `206`/`416` và player tua đúng mốc nguồn cho audio thường lẫn MP4 có offset.
- [ ] **AUD-04 · Tuần 3 — Kiểm tra retention 30/60 ngày liên dịch vụ.** Cần `AUD-02`, `APP-13`. Nghiệm thu khi asset hết hạn bị chặn đọc và được dọn, App ẩn media/transcript và bỏ kết quả tìm từ transcript hết hạn, còn biên bản vẫn mở được.

## Web Application

Nhóm này phụ trách Next.js, NestJS App API và PostgreSQL của ứng dụng. Audio và LLM tiếp tục chạy dưới dạng dịch vụ độc lập.

### Tuần 1 — Tài khoản và dữ liệu phiên

- [ ] **APP-01 · API — Cập nhật agreement và cấu hình tích hợp.** Cần các contract hiện có. Chốt payload, lỗi, quyền truy cập và URL mở đoạn khớp cho auth, danh sách/tìm kiếm, upload, processing/retry, transcript, biên bản, media và export. Giữ body/response Create/Detail theo agreement. Chốt Web/API cùng origin và đầu mối cấp cấu hình staging.
- [ ] **APP-02 · API — Đăng ký, đăng nhập và session.** Cần `APP-01`. Lưu mật khẩu dạng hash, dùng mã đăng ký pilot, session có hạn trong PostgreSQL và cookie `HttpOnly`/`Secure` trên staging. Có giới hạn thử đăng ký/đăng nhập. Đăng xuất vô hiệu hóa session cũ.
- [ ] **APP-03 · API — Thêm quyền sở hữu và API phiên.** Cần `APP-01`, `APP-02`. Migration lưu chủ sở hữu và participants. Create/Detail/List đọc ghi PostgreSQL đúng quyền. Giữ `anchor_date` dạng ngày và ẩn bản ghi cũ chưa có chủ sở hữu khỏi pilot.
- [ ] **APP-04 · Web — Nối form auth, lịch sử và tạo phiên.** Cần `APP-02`, `APP-03`. Người dùng tự đăng ký, tạo phiên, mở trang phiên có URL riêng và thấy lại dữ liệu sau reload. Luồng chính dùng được ở 360 px.

### Tuần 2 — Từ file tới biên bản

- [ ] **APP-05 · API — Gắn một file vào phiên.** Cần `APP-03`, `AUD-01`. Chuyển multipart và lựa chọn retention 30/60 ngày sang Audio, lưu `audio_id` và `expires_at`, ánh xạ lỗi upload. Key nội bộ chỉ nằm ở backend.
- [ ] **APP-06 · API — Điều phối job và retry.** Cần `APP-05`. Trả trạng thái sau reload, khôi phục sau restart, chặn job đồng thời của cùng lượt xử lý và chỉ cho retry lỗi phù hợp.
- [ ] **APP-07 · API — Lưu và chuẩn hóa transcript.** Cần `APP-06`, `AUD-01`, `LLM-01`. Lưu revision ổn định, giữ ID/mốc segment, map speaker, `anchor_date` và timezone sang request LLM v1. Mặc định dùng `Asia/Ho_Chi_Minh` và đầu ra tiếng Việt.
- [ ] **APP-08 · API — Gọi LLM và lưu biên bản.** Cần `APP-07`, `LLM-01`. Chỉ yêu cầu Summary và Action Items. Kiểm tra response theo revision, giữ `request_id` cho cùng logical job qua retry và chống ghi trùng. Transcript vẫn đọc được nếu extraction lỗi.
- [ ] **APP-09 · API — Bảo vệ playback theo chủ sở hữu.** Cần `APP-05`, `AUD-01`. Proxy media nguồn và `Range`. Tài khoản khác nhận `404` ngay cả khi biết URL.
- [ ] **APP-10 · Web — Hiển thị tiến độ, transcript và biên bản.** Cần `APP-04`, `APP-06`, `APP-07`, `APP-08`, `APP-09`, `AUD-03`. Người dùng mở phiên từ workspace đã đăng nhập, tải file, theo dõi job, thử lại khi phù hợp, xem speaker và `needs_review`, bấm dẫn nguồn để mở segment và tua audio. Có trạng thái rỗng, đang chạy và lỗi.

### Tuần 3 — Tìm xuyên phiên, responsive và bàn giao

- [ ] **APP-11 · API — Tìm xuyên phiên trong PostgreSQL.** Cần `APP-03`, `APP-07`, `APP-08`. `GET /api/meetings?q=&from=&to=&cursor=` tìm từ khóa có dấu/không dấu trong tiêu đề, transcript, Summary và Action Items thuộc tài khoản hiện tại. Mỗi phiên trả một kết quả kèm đoạn trích và segment/item nếu có, tối đa 20 phiên/trang. Sắp ngày họp mới nhất, dùng ID để ổn định thứ tự. Bỏ `q` để xem lịch sử.
- [ ] **APP-12 · Web — Tìm, lọc và mở đoạn khớp trên mobile/tablet.** Cần `APP-10`, `APP-11`. Có ô tìm, lọc ngày, phân trang và trạng thái không có kết quả. Điện thoại dùng một cột, tablet dùng hai vùng khi đủ chỗ. Kiểm tra 360/768/1024 px, desktop, Safari iOS và Chrome Android.
- [ ] **APP-13 · API + Web — Áp hạn lưu tại App.** Cần `APP-05`, `APP-07`, `APP-11`. Chặn đọc media và transcript, đồng thời loại match từ transcript ngay tại `expires_at`. Dọn bản sao và dữ liệu tìm kiếm tương ứng. Biên bản và metadata vẫn mở được.
- [ ] **APP-14 · API + Web — Tải Markdown và copy Summary.** Cần `APP-08`, `APP-10`. Xuất Markdown tiếng Việt từ biên bản đã lưu, kiểm tra chủ sở hữu và hiển thị trạng thái clipboard. Làm sau khi luồng tìm kiếm đạt nghiệm thu.
- [ ] **APP-15 · Cả nhóm — Nghiệm thu staging và bàn giao.** Cần `APP-12`, `APP-13`, `AUD-04`, `LLM-03`. Chạy suite API với PostgreSQL và fixture, cập nhật lệnh test/setup trong README, ghi bằng chứng nghiệm thu dưới đây.

## Checklist nghiệm thu theo tuần

- [ ] **Cuối tuần 1:** Hai tài khoản tự đăng ký, tạo phiên và mở lại sau đăng nhập hoặc reload. Danh sách phiên tách biệt theo tài khoản.
- [ ] **Cuối tuần 2:** Một file họp tiếng Việt tổng hợp chạy qua Audio và LLM thật trên staging. Biên bản còn sau reload và bấm nguồn tua tới đoạn transcript tương ứng.
- [ ] **Cuối tuần 3 — Tìm kiếm:** Có ít nhất ba phiên với từ khóa trùng nhau. Tìm có dấu/không dấu, lọc ngày, phân trang và mở đúng đoạn khớp trên mobile/tablet.
- [ ] **Cuối tuần 3 — Bảo vệ dữ liệu:** Tài khoản khác không thấy phiên hoặc đoạn trích trong search. Truy cập trực tiếp phiên, media và export nếu đã bật nhận `404`. Session đã đăng xuất không dùng lại được.
- [ ] **Cuối tuần 3 — Khôi phục và hết hạn:** Kiểm tra retry, restart, chống ghi trùng và hết hạn. Biên bản vẫn mở được sau khi audio/transcript hết hạn.

**Sau pilot:** bốn module LLM còn lại, phân giải thời gian đầy đủ, sửa biên bản, chia sẻ phiên, PDF, thông báo, xác minh email và đặt lại mật khẩu.
