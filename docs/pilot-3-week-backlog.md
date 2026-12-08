# Backlog pilot 3 tuần

Người dùng pilot tự đăng ký, tải file họp, xem Summary và Action Items có dẫn nguồn, rồi tìm theo nội dung xuyên các phiên của mình. Luồng chính dùng được trên điện thoại, tablet và desktop.

Baseline LLM là `develop` tại `e7f6e34`: LLM-01 (Contract Models & Fixtures), LLM-02 (FastAPI Runtime) và LLM-03 (Provider Integration, Meeting Summary, Action Items) đã có source, tests và [báo cáo triển khai](llm/report/llm-03/llm-03-overview.md); LLM-03 cũng có [evaluation ban đầu](llm/report/llm-03/llm-03.7.2-deepseek-smoke-and-development-evaluation-report.md). LLM-04.1 đã merge vào `develop` qua PR #34; LLM-04.2 qua PR #38; LLM-04.3 qua PR #40; LLM-04.4 đã merge qua PR #41 (`68c6b25`). LLM-04.5A infrastructure và 04.5B live evaluation đã thực hiện trên feature branch; 04.5C đã có báo cáo. Strict D19 chưa đạt và LLM-04 chưa hoàn thành. Các safeguards và evidence checks hiện có chỉ phục vụ hai module đầu. Web có upload, biên bản và auth demo; NestJS mới có health check; Audio chạy độc lập. Ba tuần tiếp theo đặt mục tiêu hoàn thiện LLM-04 đến LLM-09, không xem lịch mục tiêu là bằng chứng triển khai. Đối chiếu [Meeting API](api-contract.md), [Audio API](audio-service-api.md), [LLM Contract v1](llm/llm-service-contract.md), [LLM Architecture §10](llm/llm-service-architecture.md#10-implementation-roadmap-cho-llm-service), [LLM runtime](../apps/llm-service/README.md) và [roadmap tổng](implementation-roadmap.md).

## Checklist phụ thuộc chung

Mỗi checkbox task chỉ được đánh dấu sau khi đạt tiêu chí nghiệm thu và có link tới kết quả kiểm tra hoặc commit. Dòng **Cần** ghi các task phải bàn giao trước khi nghiệm thu. Có thể làm trước với fixture sau khi thống nhất contract.

- [ ] **Tuần 1 mở song song:** Web Application làm `APP-01`, Audio làm `AUD-01`, LLM làm `LLM-04` và bàn giao fixture Contract v1 từ `LLM-01` đã có. Chốt mapping Audio → LLM sau khi nhận fixture `AUD-01`.
- [ ] **Audio → LLM và App:** Bàn giao transcript v2, ID/mốc segment, offset MP4, speaker chưa rõ, mã lỗi, trạng thái job và cấu hình staging nội bộ (`AUD-01`).
- [ ] **LLM → App:** Bàn giao fixture `ExtractionRequest`/`ExtractionResponse` v1 cho hai module, ca Action Items rỗng, `needs_review`, source segment IDs, transcript revision và lỗi retryable/non-retryable (checkpoint bàn giao LLM). App kiểm tra mapping ở `APP-07` và lưu kết quả ở `APP-08`; không chờ LLM-04 đến LLM-09.
- [ ] **LLM staging → App:** Đạt checkpoint LLM Staging Readiness trong tuần 2 trước khi nghiệm thu `APP-08` trên staging; Backend có thể bắt đầu tích hợp bằng fixture và Contract v1 trước checkpoint này.
- [ ] **Review trước merge:** Tác giả review lại nội dung PR, chạy kiểm tra phù hợp và ghi kết quả; GitHub Actions CI và việc xử lý review comments quan trọng theo [CONTRIBUTING](../CONTRIBUTING.md) vẫn bắt buộc. Có thể dùng Codex/ChatGPT để hỗ trợ review; AI không tự approve PR.
- [ ] **App API → Web:** Chốt contract ở `APP-01` để Web dựng màn với fixture. Nối API thật ngay khi auth, quyền sở hữu và các endpoint tương ứng sẵn sàng.
- [ ] **App ↔ Audio playback:** App hoàn thành proxy ở `APP-09`, Audio xác nhận Range/seek ở `AUD-03`, sau đó Web nghiệm thu dẫn nguồn ở `APP-10`.
- [ ] **Lưu trữ → tìm xuyên phiên:** `APP-11` cần quyền sở hữu từ `APP-03`, transcript có revision từ `APP-07` và biên bản từ `APP-08`. `APP-12` dùng contract của `APP-11` để mở đúng đoạn khớp.
- [ ] **Retention → nghiệm thu:** App thực thi hạn đọc và dọn dữ liệu ở `APP-13`, Audio kiểm tra hết hạn liên dịch vụ ở `AUD-04`. Cả hai hoàn tất trước `APP-15`.

**Đường găng Application Pilot** `APP-01 → APP-02 → APP-03 → APP-05 → APP-06 → APP-07 → APP-08 → APP-11 → APP-12 → APP-15`. Hai đầu vào tích hợp là `AUD-01` trước upload/mapping và checkpoint fixture LLM trước chuẩn hóa request; API hai module từ LLM-03 đủ để Backend bắt đầu trước khi LLM-04 đến LLM-09 hoàn tất. Nhánh playback và retention hội tụ khi nghiệm thu. Export `APP-14` có thể dời khi lịch trượt. Đường triển khai LLM Service riêng: LLM-04 → LLM-05/06 → LLM-07, với LLM-08 và LLM-09 xuyên suốt; không đặt LLM-09 làm điều kiện để App bắt đầu tích hợp.

## LLM Service

Task ID và yêu cầu kỹ thuật lấy từ [LLM Architecture §10](llm/llm-service-architecture.md#10-implementation-roadmap-cho-llm-service); các dòng dưới đây là lịch và checkpoint, không thay acceptance criteria của roadmap. Sáu module bắt buộc là Meeting Summary, Action Items, Decision Log, Open Issues / Questions, Follow-up Items và Timeline / Event Extraction. Contract v1 giữ nguyên trừ khi thay đổi được phê duyệt.

| Milestone | Thời gian mục tiêu | Đầu ra |
|---|---|---|
| LLM-01 | Đã hoàn thành | Contract Models & Fixtures |
| LLM-02 | Đã hoàn thành | FastAPI Runtime |
| LLM-03 | Đã hoàn thành, có evaluation ban đầu | Provider Integration, Meeting Summary và Action Items |
| LLM-04 | Tuần 1 | Temporal Resolution |
| LLM-05 | Tuần 2 | Sáu module nghiệp vụ |
| LLM-06 | Tuần 2 | Evidence Verification và Output Validation đầy đủ |
| LLM-07 | Tuần 3 | Token Budget và Long Transcript Processing |
| LLM-08 | Tuần 1–3 | Reliability, Privacy & Observability |
| LLM-09 | Tuần 1–3 | Gold Evaluation & Acceptance |

### Tuần 1 — LLM-04 và bàn giao tích hợp

- [x] **LLM-04.1 — Temporal Rules & Test Design.** Hoàn thiện và tích hợp đặc tả 18 rules, structured verified context, semantic verification và test matrix. Nghiệm thu khi tài liệu được review và tích hợp vào develop, giữ anchor_date, evidence và Contract v1.
- [x] **LLM-04.2 — Implement TemporalResolver.** Cần LLM-04.1. Nghiệm thu khi quy tắc deterministic hỗ trợ `exact_date`, `date_range`, `unresolved`, bảo toàn raw expression/source evidence và không tự suy diễn ngày thiếu căn cứ.
- [x] **LLM-04.3 — Pipeline Integration.** Đã merge vào develop qua PR #40. Resolver dùng shared processor trong pipeline và temporal safeguards, không dùng system clock.
- [x] **LLM-04.4 — Automated Tests.** Acceptance đã merge qua PR #41: 98 Passed, N09/X13 có phần Follow-up deferred LLM-05; E12 fake-provider pass. Live evaluation thuộc LLM-04.5.
- [ ] **LLM-04.5 — Evaluation.** LLM-04.5A infrastructure, 04.5B execution/review và 04.5C báo cáo đã thực hiện; benchmark v1 chưa đạt strict D19. [Remediation 04.5D](llm-04/llm-04.5D-acceptance-remediation-report.md) chấm lại offline theo v2 và adjudication Quang phê duyệt, đề xuất nghiệm thu; quyết định đóng LLM-04 thuộc nhóm.
- [ ] **Checkpoint bàn giao LLM → App · Tuần 1.** Cần `AUD-01` để chốt mapping Audio Transcript v2 → `ExtractionRequest` v1; có thể bàn giao fixtures trước. Nghiệm thu khi `ExtractionRequest`/`ExtractionResponse` v1, fixture tiếng Việt Summary/Action Items, Action Items rỗng, `needs_review`, source IDs/timestamps, transcript revision, lỗi retryable/non-retryable, model, prompt version và cấu hình staging đủ cho `APP-07`/`APP-08`. Không cần chờ LLM-04 xong để Backend bắt đầu.

### Tuần 2 — LLM-05 và LLM-06

- [ ] **LLM-05 — Decision Log, Open Issues / Questions, Follow-up Items, Timeline / Event Extraction.** Cần LLM-01/02/03; tích hợp temporal của LLM-04 và triển khai cùng LLM-06. Mở rộng prompt, candidate schemas/parsing, projection, source validation, semantic verification, temporal safeguards và response building. Nghiệm thu khi `POST /v1/extractions` chạy đủ sáu module, chỉ thực thi module được yêu cầu, phân biệt module không yêu cầu (`null`) với kết quả rỗng (`[]`), không trả thành công giả; phân biệt Action Item/Decision/Open Issue/Follow-up/Timeline Event; có unit, integration và contract tests phù hợp.
- [ ] **LLM-06 — Evidence Verifier & Output Validation.** Cần LLM-03 và từng module LLM-05; tái sử dụng verifier, validation và safeguards hiện có. Nghiệm thu khi cả sáu module có source validation, semantic evidence verification, timestamp derivation, chính sách loại claim không được hỗ trợ/`needs_review`, module-specific validation và tối đa một structured-output repair cho schema theo roadmap; tests bắt hallucination, source references sai/khác revision. Module không có output dùng được trả `UNVERIFIED_EVIDENCE` thay vì HTTP 200 một phần. Mỗi module mới đi kèm validation/evidence tương ứng; cuối tuần API sáu module phải có kiểm thử độc lập.
- [ ] **Checkpoint LLM Staging Readiness · Tuần 2.** Cần API hai module LLM-03 và checkpoint bàn giao LLM → App; không phụ thuộc hoàn thành LLM-04 đến LLM-09. Nghiệm thu khi LLM Service chạy trên staging và Backend truy cập được `POST /v1/extractions`; Bearer Token, OpenRouter API Key, model và prompt version được cấu hình đúng; extraction thật thành công với Summary và Action Items; `ExtractionResponse` tuân thủ Contract v1, source references thuộc đúng transcript revision và timestamps khớp segment; timeout, error mapping và cờ `retryable` hoạt động đúng. Lưu bằng chứng kiểm tra và bàn giao cấu hình tích hợp cho Backend, không ghi secrets vào repository. Chỉ đánh dấu sau khi có bằng chứng thực tế.

### Tuần 3 — LLM-07; tiếp tục LLM-08/09

- [ ] **LLM-07 — Token Budget & Long Transcript Processing.** Cần LLM-03/05/06. Nghiệm thu khi có ước lượng token và context limit, chia text theo segment boundaries với overlap có giới hạn, aggregate/deduplicate artifacts, global summary synthesis, xử lý mâu thuẫn xuyên windows, giữ IDs/timestamps; vượt hard limit trả `TRANSCRIPT_TOO_LONG`, không âm thầm cắt transcript. Có tests transcript dài và ca biên. Đây là text windowing của LLM, không phải audio chunking của Audio Service.
- [ ] **LLM-08 — Reliability, Privacy & Observability · Tuần 1–3.** Cần LLM-02/03; đánh giá lại timeout, auth, error mapping đã có. Trước dữ liệu người dùng thật trên staging, phải có kiểm soát concurrency, request/provider timeout, per-request token budget/cost, secrets và bảo vệ transcript. Nghiệm thu cuối kỳ khi quá tải trả `429`, provider error mapping, bounded repair, structured logs không lộ dữ liệu, latency/token metrics, kiểm tra tải đồng thời và cấu hình staging/deployment tái lập có tests/báo cáo. Không dồn các biện pháp staging, chi phí, privacy đến cuối tuần 3.
- [ ] **LLM-09 — Gold Evaluation & Acceptance · Tuần 1–3.** Cần framework/benchmark LLM-03.7; chuẩn bị gold dataset, split và ghi chú consent/anonymization từ tuần 1, đánh giá hồi quy khi LLM-04/05/06/07/08 sẵn sàng. Nghiệm thu khi có metrics theo sáu module, temporal accuracy, evidence grounding/hallucination, owner/deadline, empty modules, ASR lỗi, transcript dài và phát biểu mâu thuẫn; báo cáo regression theo dataset version, model/prompt/config, số lần retry, latency/token usage và giới hạn thực tế. Đánh giá transcript thực chỉ khi có quyền sử dụng; có bằng chứng test API độc lập và chỉ ghi end-to-end khi các service liên quan đã sẵn sàng. Không tự đặt ngưỡng chất lượng hay bịa benchmark.

**Nghiệm thu LLM Service:** API sáu module, Temporal Resolution, Evidence Verification/Output Validation, long transcript, Reliability/Privacy/Observability, Gold Evaluation và kiểm thử độc lập. **Nghiệm thu Application Pilot:** luồng tích hợp Summary và Action Items theo cam kết App hiện tại. Hoàn thành API sáu module không chứng minh Backend/Frontend đã tích hợp sáu module; phần mở rộng Application cần nhóm phê duyệt phạm vi và tiến độ, không gán thêm việc cho Audio, Backend hoặc Frontend trong backlog này.

## Audio

- [ ] **AUD-01 · Tuần 1 — Bàn giao contract và mẫu transcript v2.** Cần Audio Service hiện có. Nghiệm thu khi có thể chạy upload → process → job → transcript, có fixture MP4 với offset, speaker chưa rõ, hướng dẫn timeline nguồn và lỗi để App tích hợp.
- [ ] **AUD-02 · Tuần 2 — Kiểm tra upload và job trên staging.** Cần `AUD-01`. Nghiệm thu khi WAV, MP3, M4A, WebM và MP4 đi qua pipeline, giới hạn 100 MB/60 phút được kiểm tra, file hỏng/rỗng bị từ chối, process lặp dùng cùng job và restart khôi phục theo contract.
- [ ] **AUD-03 · Tuần 2 — Kiểm tra playback và timestamp qua App.** Cần `AUD-01`, `APP-09`. Nghiệm thu khi kiểm tra được `206`/`416` và player tua đúng mốc nguồn cho audio thường lẫn MP4 có offset.
- [ ] **AUD-04 · Tuần 3 — Kiểm tra retention 30/60 ngày liên dịch vụ.** Cần `AUD-02`, `APP-13`. Nghiệm thu khi asset hết hạn bị chặn đọc và được dọn, App ẩn media/transcript và bỏ kết quả tìm từ transcript hết hạn, còn biên bản vẫn mở được.

## Web Application

Nhóm này phụ trách Next.js, NestJS App API và PostgreSQL của ứng dụng. Audio và LLM tiếp tục chạy dưới dạng dịch vụ độc lập.

### Tuần 1 — Tài khoản và dữ liệu phiên

- [x] **APP-01 · API — [Cập nhật agreement và cấu hình tích hợp](app-pilot-api.md).** Cần các contract hiện có. Chốt payload, lỗi, quyền truy cập và URL mở đoạn khớp cho auth, danh sách/tìm kiếm, upload, processing/retry, transcript, biên bản, media và export. Giữ body/response Create/Detail theo agreement. Chốt Web/API cùng origin và đầu mối cấp cấu hình staging. Bằng chứng: [commit hợp đồng tích hợp](https://github.com/vietquang8071/se2026-t15/commit/98cbef09b135cd6f2891804fb913ffa07241877a).
- [x] **APP-02 · API — Đăng ký, đăng nhập và session.** Cần `APP-01`. Lưu mật khẩu dạng hash, dùng mã đăng ký pilot, session có hạn trong PostgreSQL và cookie `HttpOnly`/`Secure` trên staging. Có giới hạn thử đăng ký/đăng nhập. Đăng xuất vô hiệu hóa session cũ. Bằng chứng: [commit APP-02](https://github.com/vietquang8071/se2026-t15/commit/ec54d0229dd144898f52f502027162c616babb89), 8 test HTTP xác thực với PostgreSQL đạt local, gồm cấu hình cookie `Secure`. Kiểm tra ingress và cookie trên staging còn mở.
- [x] **APP-03 · API — Thêm quyền sở hữu và API phiên.** Cần `APP-01`, `APP-02`. Migration lưu chủ sở hữu và participants. Create/Detail/List đọc ghi PostgreSQL đúng quyền. Giữ `anchor_date` dạng ngày và ẩn bản ghi cũ chưa có chủ sở hữu khỏi pilot. Bằng chứng: [commit APP-03](https://github.com/vietquang8071/se2026-t15/commit/1642f65c49626a5502add62b8fa0095b47a8f2be), 8 test HTTP meeting với PostgreSQL đạt local, gồm phân quyền giữa hai tài khoản và ẩn bản ghi chưa có chủ sở hữu.
- [x] **APP-04 · Web — Nối form auth, lịch sử và tạo phiên.** Cần `APP-02`, `APP-03`. Người dùng tự đăng ký, tạo phiên, mở trang phiên có URL riêng và thấy lại dữ liệu sau reload. Luồng chính dùng được ở 360 px. Bằng chứng: [commit APP-04](https://github.com/vietquang8071/se2026-t15/commit/cea3edf983b7605608455d1e3c565182f2e65318), 11 Web unit tests và 6 test Chromium qua App API và PostgreSQL đạt local, gồm luồng 360 px và mở lại phiên sau reload.

### Tuần 2 — Từ file tới biên bản

- [ ] **APP-05 · API — Gắn một file vào phiên.** Cần `APP-03`, `AUD-01`. Chuyển multipart và lựa chọn retention 30/60 ngày sang Audio, lưu `audio_id` và `expires_at`, ánh xạ lỗi upload. Key nội bộ chỉ nằm ở backend.
  Đã triển khai và kiểm tra offline cả upload hơn 10 MiB qua Next.js, so SHA-256 tại Audio. Còn bàn giao AUD-01. [Bằng chứng và lệnh kiểm tra](app-audio-integration.md).
- [ ] **APP-06 · API — Điều phối job và retry.** Cần `APP-05`. Trả trạng thái sau reload, khôi phục sau restart, chặn job đồng thời của cùng lượt xử lý và chỉ cho retry lỗi phù hợp.
  Đã triển khai và kiểm tra offline start/retry đồng thời, restart và mất phản hồi upstream. [Bằng chứng và lệnh kiểm tra](app-audio-integration.md).
- [ ] **APP-07 · API — Lưu và chuẩn hóa transcript.** Cần `APP-06`, `AUD-01`, checkpoint bàn giao LLM → App. Lưu revision ổn định, giữ ID/mốc segment, map speaker, `anchor_date` và timezone sang request LLM v1. Mặc định dùng `Asia/Ho_Chi_Minh` và đầu ra tiếng Việt.
- [ ] **APP-08 · API — Gọi LLM và lưu biên bản.** Cần `APP-07`, checkpoint bàn giao LLM → App; cần checkpoint LLM Staging Readiness để nghiệm thu tích hợp thật trên staging. Có thể phát triển với fixture trước checkpoint staging, không chờ LLM-04 đến LLM-09. Chỉ yêu cầu Summary và Action Items. Kiểm tra response theo revision, giữ `request_id` cho cùng logical job qua retry và chống ghi trùng. Transcript vẫn đọc được nếu extraction lỗi.
- [ ] **APP-09 · API — Bảo vệ playback theo chủ sở hữu.** Cần `APP-05`, `AUD-01`. Proxy media nguồn và `Range`. Tài khoản khác nhận `404` ngay cả khi biết URL.
  Đã triển khai và kiểm tra offline byte range, quyền sở hữu và hết hạn. Còn bàn giao AUD-01. [Bằng chứng và lệnh kiểm tra](app-audio-integration.md).
- [ ] **APP-10 · Web — Hiển thị tiến độ, transcript và biên bản.** Cần `APP-04`, `APP-06`, `APP-07`, `APP-08`, `APP-09`, `AUD-03`. Người dùng mở phiên từ workspace đã đăng nhập, tải file, theo dõi job, thử lại khi phù hợp, xem speaker và `needs_review`, bấm dẫn nguồn để mở segment và tua audio. Có trạng thái rỗng, đang chạy và lỗi.

### Tuần 3 — Tìm xuyên phiên, responsive và bàn giao

- [ ] **APP-11 · API — Tìm xuyên phiên trong PostgreSQL.** Cần `APP-03`, `APP-07`, `APP-08`. `GET /api/meetings?q=&from=&to=&cursor=` tìm từ khóa có dấu/không dấu trong tiêu đề, transcript, Summary và Action Items thuộc tài khoản hiện tại. Mỗi phiên trả một kết quả kèm đoạn trích và segment/item nếu có, tối đa 20 phiên/trang. Sắp ngày họp mới nhất, dùng ID để ổn định thứ tự. Bỏ `q` để xem lịch sử.
- [ ] **APP-12 · Web — Tìm, lọc và mở đoạn khớp trên mobile/tablet.** Cần `APP-10`, `APP-11`. Có ô tìm, lọc ngày, phân trang và trạng thái không có kết quả. Điện thoại dùng một cột, tablet dùng hai vùng khi đủ chỗ. Kiểm tra 360/768/1024 px, desktop, Safari iOS và Chrome Android.
- [ ] **APP-13 · API + Web — Áp hạn lưu tại App.** Cần `APP-05`, `APP-07`, `APP-11`. Chặn đọc media và transcript, đồng thời loại match từ transcript ngay tại `expires_at`. Dọn bản sao và dữ liệu tìm kiếm tương ứng. Biên bản và metadata vẫn mở được.
- [ ] **APP-14 · API + Web — Tải Markdown và copy Summary.** Cần `APP-08`, `APP-10`. Xuất Markdown tiếng Việt từ biên bản đã lưu, kiểm tra chủ sở hữu và hiển thị trạng thái clipboard. Làm sau khi luồng tìm kiếm đạt nghiệm thu.
- [ ] **APP-15 · Cả nhóm — Nghiệm thu staging và bàn giao.** Cần `APP-12`, `APP-13`, `AUD-04`, checkpoint bàn giao LLM → App và kiểm tra hồi quy extraction hai module trên staging. Chạy suite API với PostgreSQL và fixture, cập nhật lệnh test/setup trong README, ghi bằng chứng nghiệm thu dưới đây. Nghiệm thu LLM Service sáu module là luồng độc lập, không bắt App chờ LLM-09.

## Checklist nghiệm thu theo tuần

- [ ] **Cuối tuần 1 — Application:** Hai tài khoản tự đăng ký, tạo phiên và mở lại sau đăng nhập hoặc reload. Danh sách phiên tách biệt theo tài khoản. **LLM Service:** checkpoint Contract v1/fixture/mapping được bàn giao; LLM-04.1–04.5 có thiết kế đã phê duyệt, tests và evaluation trước khi đánh dấu LLM-04 hoàn thành.
- [ ] **Cuối tuần 2 — Application:** Sau khi checkpoint LLM Staging Readiness đạt, một file họp tiếng Việt tổng hợp chạy qua Audio và LLM thật trên staging với Summary/Action Items. Biên bản còn sau reload và bấm nguồn tua tới đoạn transcript tương ứng. **LLM Service:** checkpoint staging có bằng chứng và cấu hình bàn giao cho Backend; API sáu module LLM-05/06 có source validation, evidence verification và tests độc lập; chưa suy ra App đã tích hợp bốn module mới.
- [ ] **Cuối tuần 3 — Tìm kiếm:** Có ít nhất ba phiên với từ khóa trùng nhau. Tìm có dấu/không dấu, lọc ngày, phân trang và mở đúng đoạn khớp trên mobile/tablet.
- [ ] **Cuối tuần 3 — Bảo vệ dữ liệu:** Tài khoản khác không thấy phiên hoặc đoạn trích trong search. Truy cập trực tiếp phiên, media và export nếu đã bật nhận `404`. Session đã đăng xuất không dùng lại được.
- [ ] **Cuối tuần 3 — Khôi phục và hết hạn:** Kiểm tra retry, restart, chống ghi trùng và hết hạn. Biên bản vẫn mở được sau khi audio/transcript hết hạn.
- [ ] **Cuối tuần 3 — LLM Service:** LLM-07/08/09 có tests, báo cáo evaluation và bằng chứng API độc lập cho sáu module; chỉ ghi nhận end-to-end sáu module nếu phạm vi Application mở rộng đã được nhóm duyệt và kiểm thử thật.

**Sau pilot:** Nếu Application chưa tích hợp đủ sáu module, đây là phần tích hợp Application cần nhóm chốt phạm vi/tiến độ; bốn module LLM còn lại và Temporal Resolution thuộc mục tiêu LLM Service trong ba tuần. Các chức năng mở rộng khác: sửa biên bản, chia sẻ phiên, PDF, thông báo, xác minh email và đặt lại mật khẩu.
