# Backlog pilot 3 tuần

Người dùng pilot tự đăng ký, tải file họp, xem Summary, Action Items, Decision Log và Open Issues có dẫn nguồn, rồi tìm theo nội dung xuyên các phiên của mình. Tích hợp thật Summary/Action Items với LLM-04 là checkpoint trung gian; nghiệm thu MVP cuối yêu cầu đủ bốn module sau LLM-05 activation. Luồng chính dùng được trên điện thoại, tablet và desktop.

Baseline đồng bộ là `develop` tại `9ce7b03`. LLM-01–03 đã có models, runtime, tests và [báo cáo triển khai](llm/report/llm-03/llm-03-overview.md). Runtime mặc định dùng `TEMPORAL_PROFILE` cho Meeting Summary và Action Items. LLM-04.1–04.4 đã merge vào `develop`; Quang xác nhận hoàn thành LLM-04 theo kết quả remediation v2 đã duyệt. Thiết kế sáu module và [roadmap LLM-05 cũ](llm-05/llm-05-implementation-roadmap.md) đã merge qua PR #44, technical contracts qua PR #46; toàn bộ runtime còn pending. Quyết định phạm vi 2026-12-10: giảm MVP xuống bốn module, chuyển Follow-up Items và Timeline Events sang Post-MVP. Các thiết kế sáu module cần được cập nhật và review trong Phase B trước triển khai, ưu tiên/độ phức tạp cần rà soát. Public Contract v1 giữ sáu slots; LLM-04 và evidence lịch sử không đổi. Trạng thái luồng tích hợp và staging theo các checkpoint bên dưới. Xem [Meeting API](api-contract.md), [Audio API](audio-service-api.md), [LLM Contract v1](llm/llm-service-contract.md) và [LLM runtime](../apps/llm-service/README.md).

## Checklist phụ thuộc chung

Mỗi checkbox task chỉ được đánh dấu sau khi đạt tiêu chí nghiệm thu và có link tới kết quả kiểm tra hoặc commit. Dòng **Cần** ghi các task phải bàn giao trước khi nghiệm thu. Có thể làm trước với fixture sau khi thống nhất contract.

- [ ] **Tuần 1 mở song song:** Web Application làm `APP-01`, Audio làm `AUD-01`, LLM làm `LLM-04` và bàn giao fixture Contract v1 từ `LLM-01` đã có. Chốt mapping Audio → LLM sau khi nhận fixture `AUD-01`.
- [x] **Audio → LLM và App:** Bàn giao transcript v2, ID/mốc segment, offset MP4, speaker chưa rõ, mã lỗi, trạng thái job và hướng dẫn cấu hình staging nội bộ (`AUD-01`). Bằng chứng: [bàn giao AUD-01](audio-service-api.md#bàn-giao-tích-hợp-aud-01-cho-app-và-llm), [fixtures v2](../apps/audio/test/fixtures/contract-v2/) và [kết quả kiểm tra](audio-validation.md#cập-nhật-kiểm-chứng-contract-v2-và-tích-hợp-liên-dịch-vụ--10122026) (credential staging thật cấp riêng ngoài Git theo `SECURITY.md`).
- [ ] **LLM → App:** Bàn giao fixture `ExtractionRequest`/`ExtractionResponse` v1 cho hai module hiện có, ca Action Items rỗng, `needs_review`, source segment IDs, transcript revision và lỗi retryable/non-retryable (checkpoint bàn giao LLM). App kiểm tra mapping ở `APP-07` và lưu kết quả ở `APP-08`; không chờ LLM-05 đến LLM-09. Bổ sung fixture cho Decision Log/Open Issues theo Contract v1 trước khi phát triển APP bốn module; bàn giao runtime bốn module sau activation.
- [ ] **LLM staging → App:** Đạt checkpoint LLM Staging Readiness trong tuần 2 trước checkpoint tích hợp hai module của `APP-08` trên staging; nghiệm thu đủ bốn module cần LLM-05 acceptance/activation và kiểm chứng thật; Backend có thể bắt đầu tích hợp bằng fixture và Contract v1 trước checkpoint này.
- [ ] **Review trước merge:** Tác giả review lại nội dung PR, chạy kiểm tra phù hợp và ghi kết quả; GitHub Actions CI và việc xử lý review comments quan trọng theo [CONTRIBUTING](../CONTRIBUTING.md) vẫn bắt buộc. Có thể dùng Codex/ChatGPT để hỗ trợ review; AI không tự approve PR.
- [ ] **App API → Web:** Chốt contract ở `APP-01` để Web dựng màn với fixture. Nối API thật ngay khi auth, quyền sở hữu và các endpoint tương ứng sẵn sàng.
- [ ] **App ↔ Audio playback:** App hoàn thành proxy ở `APP-09`, Audio xác nhận Range/seek ở `AUD-03`, sau đó Web nghiệm thu dẫn nguồn ở `APP-10`.
- [ ] **Lưu trữ → tìm xuyên phiên:** `APP-11` cần quyền sở hữu từ `APP-03`, transcript có revision từ `APP-07` và biên bản từ `APP-08`. `APP-12` dùng contract của `APP-11` để mở đúng đoạn khớp.
- [ ] **Retention → nghiệm thu:** App thực thi hạn đọc và dọn dữ liệu ở `APP-13`, Audio kiểm tra hết hạn liên dịch vụ ở `AUD-04`. Cả hai hoàn tất trước `APP-15`.

**Đường găng Application Pilot** `APP-01 → APP-02 → APP-03 → APP-05 → APP-06 → APP-07 → APP-08 → APP-11 → APP-12 → APP-15`. Hai đầu vào tích hợp là `AUD-01` trước upload/mapping và checkpoint fixture LLM trước chuẩn hóa request; API hai module từ LLM-03 đủ để Backend bắt đầu trước khi LLM-04 đến LLM-09 hoàn tất. Nhánh playback và retention hội tụ khi nghiệm thu. Export `APP-14` có thể dời trong lịch pilot khi lịch trượt nhưng vẫn bắt buộc trước nghiệm thu MVP cuối. Luồng LLM Service riêng theo bốn milestone LLM-05.1–05.4; các phần còn lại của LLM-06–09 theo lịch bên dưới. Application Pilot tích hợp hai module trước, thiết kế/persistence/UI bốn module bằng fixture song song; nghiệm thu cuối đủ bốn module phụ thuộc LLM-05 activation, không bắt App chờ LLM-09 mới bắt đầu tích hợp.

## LLM Service

[Roadmap LLM-06](llm-06/llm-06-implementation-roadmap.md) và [D01–D07](llm-06/llm-06-overview.md) là căn cứ hiện hành cho kế hoạch và nghiệm thu LLM Service. Các mốc activation LLM-05 trong kế hoạch pilot cũ được thay bằng LLM-06.3 và phê duyệt kích hoạt riêng. Startup mặc định hiện phục vụ Summary và Action Items qua `TEMPORAL_PROFILE`. Mục tiêu LLM-06 là bản nháp AI gồm Meeting Summary, Action Items, Decision Log và Open Issues. Follow-up Items và Timeline Events chuyển Post-MVP. Contract v1 giữ sáu slots.

| Milestone | Trạng thái hoặc phụ thuộc | Đầu ra |
|---|---|---|
| LLM-01 | Đã hoàn thành | Contract Models & Fixtures |
| LLM-02 | Đã hoàn thành | FastAPI Runtime |
| LLM-03 | Đã hoàn thành, có evaluation ban đầu | Provider Integration, Meeting Summary và Action Items |
| LLM-04 | Baseline đã nghiệm thu theo phạm vi áp dụng | Temporal Resolution |
| LLM-05 | Baseline thử nghiệm | Giữ framework evaluation, báo cáo và tag `llm-05-experimental-baseline` |
| LLM-06.1 | Bản sửa đổi tài liệu | Architecture & Contract Revision |
| LLM-06.2 | Sau LLM-06.1 | Simplified Pipeline Implementation |
| LLM-06.3 | Sau LLM-06.2 | Evaluation & Final Acceptance |

### Tuần 1 — LLM-04 và bàn giao tích hợp

- [x] **LLM-04.1 — Temporal Rules & Test Design.** Hoàn thiện và tích hợp đặc tả 18 rules, structured verified context, semantic verification và test matrix. Nghiệm thu khi tài liệu được review và tích hợp vào develop, giữ anchor_date, evidence và Contract v1.
- [x] **LLM-04.2 — Implement TemporalResolver.** Cần LLM-04.1. Nghiệm thu khi quy tắc deterministic hỗ trợ `exact_date`, `date_range`, `unresolved`, bảo toàn raw expression/source evidence và không tự suy diễn ngày thiếu căn cứ.
- [x] **LLM-04.3 — Pipeline Integration.** Đã merge vào develop qua PR #40. Resolver dùng shared processor trong pipeline và temporal safeguards, không dùng system clock.
- [x] **LLM-04.4 — Automated Tests.** Acceptance đã merge qua PR #41: 98 Passed, N09/X13 có phần Follow-up deferred từ LLM-04.4; theo scope mới chuyển Post-MVP, không tính là đã đạt; E12 fake-provider pass. Live evaluation thuộc LLM-04.5.
- [x] **LLM-04.5 — Evaluation (Quang xác nhận hoàn thành LLM-04).** [Benchmark v1](llm-04/llm-04.5-temporal-evaluation-report.md) không đạt strict D19. [Remediation 04.5D v2](llm-04/llm-04.5D-acceptance-remediation-report.md) đạt các tiêu chí D19 áp dụng sau adjudication đã duyệt và chấm lại offline các responses đã quan sát. Không có lần live evaluation độc lập mới hoặc ca `date_range` live. Phần Follow-up của N09/X13 chuyển Post-MVP theo quyết định scope mới; giữ nguyên kết quả nghiệm thu lịch sử. Checkbox ghi nhận quyết định của chủ dự án; thủ tục đóng riêng của nhóm, nếu áp dụng, cần bằng chứng riêng.
- [ ] **Checkpoint bàn giao LLM → App · Tuần 1.** Cần `AUD-01` để chốt mapping Audio Transcript v2 → `ExtractionRequest` v1; có thể bàn giao fixtures trước. Nghiệm thu khi `ExtractionRequest`/`ExtractionResponse` v1, fixture tiếng Việt Summary/Action Items, Action Items rỗng, `needs_review`, source IDs/timestamps, transcript revision, lỗi retryable/non-retryable, model, prompt version và cấu hình staging đủ cho `APP-07`/`APP-08`. Backend có thể bắt đầu với fixture hai module. Fixtures cho bản sửa đổi Contract v1 và cấu hình bốn module được bàn giao theo LLM-06.2–06.3.

### LLM-06 — MVP của LLM Service

- [ ] **LLM-06.1 — Architecture & Contract Revision.** Đồng bộ kiến trúc Grouped 1+3 và [Contract v1](llm/llm-service-contract.md) theo D01–D07. Ghi rõ semantics của bản nháp, `[]` và `null`, review flags, temporal eligibility và key bắt buộc `processing.evidence_prompt_version` có thể null.
- [ ] **LLM-06.2 — Simplified Pipeline Implementation.** Group A trích Action Items, Group B trích các module được yêu cầu trong Summary, Decisions và Open Issues. Hai group độc lập, mỗi group chạy tối đa một generation. Python chuẩn hóa nguồn, bỏ artifact không còn nội dung hoặc nguồn hợp lệ, loại bản trùng chính xác, tính deadline đủ điều kiện và dựng response. Danh sách rỗng sau cleanup vẫn hợp lệ. Lỗi kỹ thuật khiến service không thể dựng response hợp lệ trả error envelope. Kiểm tra offline và bàn giao fixtures bốn module cho Backend, gồm draft, danh sách rỗng, review, metadata nullable và lỗi.
- [ ] **LLM-06.3 — Evaluation & Final Acceptance.** Dùng framework LLM-05 để chạy offline regression và đánh giá theo D06. Live evaluation cần phê duyệt riêng. Bàn giao cấu hình và bằng chứng về contract, source/revision, temporal, chất lượng và tích hợp. Kích hoạt bốn module sau khi đạt các tiêu chí nghiệm thu và có phê duyệt riêng.
- [ ] **Checkpoint LLM Staging Readiness · Tuần 2.** Cần API hai module LLM-03 và checkpoint bàn giao LLM → App; đây là checkpoint hai module, có thể thực hiện trước LLM-06.3. Nghiệm thu khi LLM Service chạy trên staging và Backend truy cập được `POST /v1/extractions`; Bearer Token, OpenRouter API Key, model và prompt version được cấu hình đúng; extraction thật thành công với Summary và Action Items; `ExtractionResponse` tuân thủ Contract v1, source references thuộc đúng transcript revision và timestamps khớp segment; timeout, error mapping và cờ `retryable` hoạt động đúng. Lưu bằng chứng kiểm tra và bàn giao cấu hình tích hợp cho Backend, không ghi secrets vào repository. Chỉ đánh dấu sau khi có bằng chứng thực tế.

### Post-MVP — LLM-07–09

- **LLM-07:** Token budgeting nâng cao, long-transcript windowing và tổng hợp xuyên cửa sổ.
- **LLM-08:** Reliability, capacity và nền tảng observability nâng cao.
- **LLM-09:** Benchmark real/gold mở rộng và evaluation trên phạm vi rộng hơn.

**Nghiệm thu LLM Service:** Đạt các tiêu chí kỹ thuật và chất lượng của D06. Phát hành vẫn yêu cầu xử lý toàn bộ transcript trong phạm vi hỗ trợ hoặc từ chối rõ ràng, giới hạn deadline và capacity, auth và privacy, cancellation, error handling, notification isolation, kiểm tra tích hợp contract và bằng chứng end-to-end đại diện. Human Review Level 2 thuộc Application và là điều kiện của Product MVP, cùng nghiệm thu xuyên suốt từ audio đến export biên bản đã chỉnh.

## Audio

- [x] **AUD-01 · Tuần 1 — Bàn giao contract và mẫu transcript v2.** Cần Audio Service hiện có. Nghiệm thu khi có thể chạy upload → process → job → transcript, có fixture MP4 với offset, speaker chưa rõ, hướng dẫn timeline nguồn và lỗi để App tích hợp. Bằng chứng: [hợp đồng & ánh xạ AUD-01](audio-service-api.md#bàn-giao-tích-hợp-aud-01-cho-app-và-llm), [bộ fixtures v2](../apps/audio/test/fixtures/contract-v2/), 50/50 unit & contract tests và 17/17 HTTP tests đạt local ([chi tiết](audio-validation.md#cập-nhật-kiểm-chứng-contract-v2-và-tích-hợp-liên-dịch-vụ--10122026)).
- [ ] **AUD-02 · Tuần 2 — Kiểm tra upload và job trên staging.** Cần `AUD-01`. Nghiệm thu khi WAV, MP3, M4A, WebM và MP4 đi qua pipeline, giới hạn 100 MB/60 phút được kiểm tra, file hỏng/rỗng bị từ chối, process lặp dùng cùng job và restart khôi phục theo contract.
  Đã kiểm chứng tự động local với PostgreSQL đủ 5 định dạng qua worker, biên 100 MB / >60 phút, file rỗng/hỏng/multipart lỗi, `UPLOAD_BUSY` (`Retry-After`), idempotent process và khôi phục restart (`17/17` `test:http`), kèm script `pnpm --filter @meeting-minutes/audio verify:staging`. Còn chạy nghiệm thu trên host staging thật. [Bằng chứng](audio-validation.md#cập-nhật-kiểm-chứng-contract-v2-và-tích-hợp-liên-dịch-vụ--10122026).
- [ ] **AUD-03 · Tuần 2 — Kiểm tra playback và timestamp qua App.** Cần `AUD-01`, `APP-09`. Nghiệm thu khi kiểm tra được `206`/`416` và player tua đúng mốc nguồn cho audio thường lẫn MP4 có offset.
  Đã kiểm chứng liên dịch vụ qua Next.js rewrite + App API + Audio Service (`test:app-integration`) cho `200`/`206` (bounded/open-ended/suffix Range) và `416` trên cả WAV >10 MiB lẫn MP4 có `audio_start_sec` offset khớp mốc `segments[].start` nguồn. Còn nghiệm thu tua player trên giao diện Web ở `APP-10`. [Bằng chứng](audio-validation.md#cập-nhật-kiểm-chứng-contract-v2-và-tích-hợp-liên-dịch-vụ--10122026).
- [ ] **AUD-04 · Tuần 3 — Kiểm tra retention 30/60 ngày liên dịch vụ.** Cần `AUD-02`, `APP-13`. Nghiệm thu khi asset hết hạn bị chặn đọc và được dọn, App ẩn media/transcript và bỏ kết quả tìm từ transcript hết hạn, còn biên bản vẫn mở được.
  Đã kiểm chứng liên dịch vụ hạn 30/60 ngày UTC, chặn đọc `410 AUDIO_EXPIRED`, dọn vật lý media/transcript/checkpoint/job tại Audio và giữ nguyên quyền đọc metadata meeting tại App (`test:app-integration`). Còn phần ẩn transcript/search và giữ biên bản khi `APP-13` hoàn tất. [Bằng chứng](audio-validation.md#cập-nhật-kiểm-chứng-contract-v2-và-tích-hợp-liên-dịch-vụ--10122026).

## Web Application

Nhóm này phụ trách Next.js, NestJS App API và PostgreSQL của ứng dụng. Audio và LLM tiếp tục chạy dưới dạng dịch vụ độc lập. Xem [baseline APP-01–15 và điều kiện còn mở](app-integration-reconciliation.md#ma-trận-app-0115) để phân biệt kết quả offline và nghiệm thu staging.

### Tuần 1 — Tài khoản và dữ liệu phiên

- [x] **APP-01 · API — [Cập nhật agreement và cấu hình tích hợp](app-pilot-api.md).** Cần các contract hiện có. Chốt payload, lỗi, quyền truy cập và URL mở đoạn khớp cho auth, danh sách/tìm kiếm, upload, processing/retry, transcript, biên bản, media và export. Giữ body/response Create/Detail theo agreement. Chốt Web/API cùng origin và đầu mối cấp cấu hình staging. Bằng chứng: [commit hợp đồng tích hợp](https://github.com/vietquang8071/se2026-t15/commit/98cbef09b135cd6f2891804fb913ffa07241877a).
- [x] **APP-02 · API — Đăng ký, đăng nhập và session.** Cần `APP-01`. Lưu mật khẩu dạng hash, dùng mã đăng ký pilot, session có hạn trong PostgreSQL và cookie `HttpOnly`/`Secure` trên staging. Có giới hạn thử đăng ký/đăng nhập. Đăng xuất vô hiệu hóa session cũ. Bằng chứng: [commit APP-02](https://github.com/vietquang8071/se2026-t15/commit/ec54d0229dd144898f52f502027162c616babb89), 8 test HTTP xác thực với PostgreSQL đạt local, gồm cấu hình cookie `Secure`. Kiểm tra ingress và cookie trên staging còn mở.
- [x] **APP-03 · API — Thêm quyền sở hữu và API phiên.** Cần `APP-01`, `APP-02`. Migration lưu chủ sở hữu và participants. Create/Detail/List đọc ghi PostgreSQL đúng quyền. Giữ `anchor_date` dạng ngày và ẩn bản ghi cũ chưa có chủ sở hữu khỏi pilot. Bằng chứng: [commit APP-03](https://github.com/vietquang8071/se2026-t15/commit/1642f65c49626a5502add62b8fa0095b47a8f2be), 8 test HTTP meeting với PostgreSQL đạt local, gồm phân quyền giữa hai tài khoản và ẩn bản ghi chưa có chủ sở hữu.
- [x] **APP-04 · Web — Nối form auth, lịch sử và tạo phiên.** Cần `APP-02`, `APP-03`. Người dùng tự đăng ký, tạo phiên, mở trang phiên có URL riêng và thấy lại dữ liệu sau reload. Luồng chính dùng được ở 360 px. Bằng chứng: [commit APP-04](https://github.com/vietquang8071/se2026-t15/commit/cea3edf983b7605608455d1e3c565182f2e65318), 11 Web unit tests và 6 test Chromium qua App API và PostgreSQL đạt local, gồm luồng 360 px và mở lại phiên sau reload.

### Tuần 2 — Từ file tới biên bản

- [ ] **APP-05 · API — Gắn một file vào phiên.** Cần `APP-03`, `AUD-01`. Chuyển multipart và lựa chọn retention 30/60 ngày sang Audio, lưu `audio_id` và `expires_at`, ánh xạ lỗi upload. Key nội bộ chỉ nằm ở backend.
  Đã triển khai và kiểm tra offline cả upload hơn 10 MiB qua Next.js, so SHA-256 tại Audio. AUD-01 đã bàn giao qua PR #53. Còn nghiệm thu staging. [Bằng chứng và lệnh kiểm tra](app-audio-integration.md).
- [ ] **APP-06 · API — Điều phối job và retry.** Cần `APP-05`. Trả trạng thái sau reload, khôi phục sau restart, chặn job đồng thời của cùng lượt xử lý và chỉ cho retry lỗi phù hợp.
  Đã triển khai và kiểm tra offline start/retry đồng thời, restart và mất phản hồi upstream. [Bằng chứng và lệnh kiểm tra](app-audio-integration.md).
- [ ] **APP-07 · API — Lưu và chuẩn hóa transcript.** Cần `APP-06`, `AUD-01`, checkpoint bàn giao LLM → App. Lưu revision ổn định, giữ ID/mốc segment, map speaker, `anchor_date` và timezone sang request LLM v1. Mặc định dùng `Asia/Ho_Chi_Minh` và đầu ra tiếng Việt.
  Đã triển khai và kiểm tra offline import tự động, revision pin, request identity, no-speech và mapping Contract v1. Bắt buộc base revision khi sửa (#58). Nghiệm thu staging còn mở. [Handoff APP-07](app-07-handoff.md).
- [ ] **APP-08 · API — Gọi LLM và lưu biên bản.** Cần `APP-07`, checkpoint bàn giao LLM → App; cần checkpoint LLM Staging Readiness để nghiệm thu tích hợp thật trên staging. Có thể phát triển với fixture trước checkpoint staging, không chờ LLM-04 đến LLM-09. Giai đoạn đầu yêu cầu Summary và Action Items với TEMPORAL mặc định. PR #50–52 có FOUR_MODULE qua explicit test/development composition, activation còn cần nghiệm thu riêng. Thiết kế request selection, validation và persistence cho cả bốn module bằng Contract v1 fixtures; sau LLM-05 acceptance/activation yêu cầu đủ bốn module, hai slots deferred phải `null` khi không yêu cầu. Nghiệm thu APP-08 đủ bốn module trên staging sau activation. Kiểm tra response theo revision, giữ `request_id` cho cùng logical job qua retry và chống ghi trùng. Transcript vẫn đọc được nếu extraction lỗi.
  Đã triển khai worker PostgreSQL, retry, xác minh Contract v1 và lưu biên bản theo revision. Đã xác minh offline TEMPORAL và fixture bốn module. Nghiệm thu staging còn mở. [Handoff APP-08](app-08-handoff.md).
- [ ] **APP-09 · API — Bảo vệ playback theo chủ sở hữu.** Cần `APP-05`, `AUD-01`. Proxy media nguồn và `Range`. Tài khoản khác nhận `404` ngay cả khi biết URL.
  Đã triển khai và kiểm tra offline byte range, quyền sở hữu và hết hạn. AUD-01 đã bàn giao qua PR #53. Còn nghiệm thu staging. [Bằng chứng và lệnh kiểm tra](app-audio-integration.md).
- [ ] **APP-10 · Web — Hiển thị tiến độ, transcript và biên bản.** Cần `APP-04`, `APP-06`, `APP-07`, `APP-08`, `APP-09`, `AUD-03`. Người dùng mở phiên từ workspace đã đăng nhập, tải file, theo dõi job, thử lại khi phù hợp, xem speaker và `needs_review`, hiển thị bốn business blocks (hai module thật trước, hai module fixture trong phát triển; không trình bày mock như kết quả thật), bấm dẫn nguồn để mở segment và tua audio. Có trạng thái rỗng, đang chạy và lỗi.

### Tuần 3 — Tìm xuyên phiên, responsive và bàn giao

- [ ] **APP-11 · API — Tìm xuyên phiên trong PostgreSQL.** Cần `APP-03`, `APP-07`, `APP-08`. `GET /api/meetings?q=&from=&to=&cursor=` tìm từ khóa có dấu/không dấu trong tiêu đề, transcript, Summary, Action Items, Decision Log và Open Issues thuộc tài khoản hiện tại. Mỗi phiên trả một kết quả kèm đoạn trích và segment/item nếu có, tối đa 20 phiên/trang. Sắp ngày họp mới nhất, dùng ID để ổn định thứ tự. Bỏ `q` để xem lịch sử.
- [ ] **APP-12 · Web — Tìm, lọc và mở đoạn khớp trên mobile/tablet.** Cần `APP-10`, `APP-11`. Có ô tìm, lọc ngày, phân trang và trạng thái không có kết quả. Điện thoại dùng một cột, tablet dùng hai vùng khi đủ chỗ. Kiểm tra 360/768/1024 px, desktop, Safari iOS và Chrome Android.
- [ ] **APP-13 · API + Web — Áp hạn lưu tại App.** Cần `APP-05`, `APP-07`, `APP-11`. Chặn đọc media và transcript, đồng thời loại match từ transcript ngay tại `expires_at`. Dọn bản sao và dữ liệu tìm kiếm tương ứng. Biên bản và metadata vẫn mở được.
- [ ] **APP-14 · API + Web — Tải Markdown và copy Summary.** Cần `APP-08`, `APP-10`. Xuất Markdown tiếng Việt đủ bốn module từ biên bản đã lưu, kiểm tra chủ sở hữu và hiển thị trạng thái clipboard. Làm sau khi luồng tìm kiếm đạt nghiệm thu, bắt buộc trước nghiệm thu MVP cuối.
- [ ] **APP-15 · Cả nhóm — Nghiệm thu staging và bàn giao.** Cần `APP-12`, `APP-13`, `APP-14`, `AUD-04`, checkpoint bàn giao LLM → App, LLM-05 acceptance/activation và kiểm tra hồi quy extraction bốn module trên staging. Chạy suite API với PostgreSQL và fixture, cập nhật lệnh test/setup trong README, ghi bằng chứng nghiệm thu dưới đây. Nghiệm thu LLM Service bốn module là luồng độc lập; App không cần chờ LLM-09 để tích hợp, nhưng cần bằng chứng end-to-end bốn module để đóng MVP.

## Checklist nghiệm thu theo tuần

- [ ] **Cuối tuần 1 — Application:** Hai tài khoản tự đăng ký, tạo phiên và mở lại sau đăng nhập hoặc reload. Danh sách phiên tách biệt theo tài khoản. **LLM Service:** checkpoint Contract v1/fixture/mapping được bàn giao; ghi nhận bằng chứng LLM-04 và kết quả remediation v2 theo xác nhận của Quang.
- [ ] **Cuối tuần 2 — Application:** Sau khi checkpoint LLM Staging Readiness đạt, một file họp tiếng Việt tổng hợp chạy qua Audio và LLM thật trên staging với Summary/Action Items. Biên bản còn sau reload và bấm nguồn tua tới đoạn transcript tương ứng. **LLM Service:** checkpoint staging có bằng chứng và cấu hình bàn giao cho Backend; nghiệm thu API bốn module với source validation, semantic evidence verification, temporal safeguards và tests độc lập theo roadmap LLM-05. Chỉ kích hoạt profile bốn module sau khi đạt G01–G11 theo đặc tả đã cập nhật và được phê duyệt riêng. Đây là checkpoint tích hợp hai module; App chuyển sang bốn module sau activation.
- [ ] **Cuối tuần 3 — Tìm kiếm:** Có ít nhất ba phiên với từ khóa trùng nhau. Tìm có dấu/không dấu, lọc ngày, phân trang và mở đúng đoạn khớp trên mobile/tablet.
- [ ] **Cuối tuần 3 — Bảo vệ dữ liệu:** Tài khoản khác không thấy phiên hoặc đoạn trích trong search. Truy cập trực tiếp phiên, media và export nếu đã bật nhận `404`. Session đã đăng xuất không dùng lại được.
- [ ] **Cuối tuần 3 — Khôi phục và hết hạn:** Kiểm tra retry, restart, chống ghi trùng và hết hạn. Biên bản vẫn mở được sau khi audio/transcript hết hạn.
- [ ] **Cuối tuần 3 — LLM Service:** LLM-07/08/09 có tests, báo cáo evaluation và bằng chứng API độc lập cho bốn module; chỉ ghi nhận end-to-end bốn module khi đã kiểm thử thật qua Audio–LLM–App, persistence, UI, search, nguồn và export.

**Sau MVP:** Follow-up Items và Timeline Events (gồm N09/X13 Follow-up integration và Project Timeline UI) là Post-MVP; giữ schema Contract v1. Nếu pilot chưa tích hợp đủ bốn module, mục tiêu MVP chưa đạt và cần hoàn thiện phần còn thiếu. Các chức năng mở rộng khác: sửa biên bản, chia sẻ phiên, PDF, thông báo, xác minh email và đặt lại mật khẩu.
