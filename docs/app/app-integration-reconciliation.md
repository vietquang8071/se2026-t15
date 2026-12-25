# Đối soát tích hợp Application

> This handoff records the pre-LLM-06 integration baseline. See the [current runtime and integration status](../llm/report/llm-06/llm-06-implementation-roadmap.md#tích-hợp-và-production).

## Baseline và kết luận

Audit ngày 2026-12-14 theo `Asia/Ho_Chi_Minh`, từ `origin/develop` sau
`git fetch origin`. Commit `adcbe893c77467ec5d3717cfc3308809b7586a21`,
committer date `2026-12-12T22:25:42+07:00`.

- PR #43 (`844894e`) đưa upload, job phiên âm và media proxy vào App. PR #53
  (`4883b7d`) bàn giao Audio v2, fixtures và kiểm tra tương thích. PR #54
  (`adcbe89`) đổi mặc định sang AssemblyAI STT 3.7 và bổ sung revision tại App.
- PR #47 (`d276269`) chốt Meeting Summary, Action Items, Decision Log, Open
  Issues. PR #50–52 (`1e9c601`, `1d8a56e`, `e421235`) đưa grouped extraction,
  verification và publication vào LLM. Startup mặc định vẫn dùng TEMPORAL.
- App đã đọc và chỉnh transcript theo revision nhưng job vẫn dừng ở
  `running/transcription` sau khi Audio hoàn tất. APP-07 cần gắn revision vào
  handoff và dựng request v1. APP-08 cần lifecycle extraction và persistence.
  APP-10 có thể phát triển bằng fixture ngay. [Job service](../../apps/api/src/audio/processing.service.ts), [Revision service](../../apps/api/src/audio/meeting-transcript.service.ts).
- Các kết quả offline ở cuối báo cáo. Staging ingress, live ASR qua App,
  staging LLM và nghiệm thu bốn module xuyên hệ thống đều còn mở.

## Ma trận APP-01–15

**Chưa bắt đầu** nghĩa là chưa thấy hành vi production của task. **Một phần**
nghĩa là đã có một phần tiêu chí. **Đã triển khai, chưa xác minh đầy đủ** áp
dụng khi hành vi hiện có còn thiếu phép thử tương ứng. **Xác minh offline**
áp dụng cho phạm vi nêu trong hàng. **Nghiệm thu staging** cần bằng chứng triển
khai và kiểm tra qua đúng origin. Chưa có hàng nào được xếp mức staging.

| Task | Trạng thái | Đã có và bằng chứng | Phụ thuộc và tiêu chí còn mở |
| --- | --- | --- | --- |
| APP-01 | Đã triển khai, chưa xác minh đầy đủ | Agreement auth, ownership, meeting, upload, jobs, transcript, media và các route dự kiến. CI browser và App–Audio kiểm tra các route đã chạy qua rewrite. [Agreement](app-pilot-api.md), [rewrite](../../apps/web/next.config.ts) | Chốt handoff/cấu hình thực tế, staging ingress và contract cho các route còn dự kiến. |
| APP-02 | Xác minh offline | Đăng ký pilot, scrypt, login/logout, session PostgreSQL, TTL, cookie và throttle theo IP/email. HTTP kiểm tra thu hồi, hết hạn, Secure và trusted proxy. [Auth](../../apps/api/src/auth/), [HTTP](../../apps/api/test/auth.http.test.mjs) | APP-01. Xác nhận HTTPS, spoofed forwarding và IP bucket qua ingress thật. |
| APP-03 | Xác minh offline | Create/Detail/List theo owner, date-only, participants và cursor ổn định. Kiểm tra tách tài khoản và ẩn rows cũ không owner. [Service](../../apps/api/src/meetings/meetings.service.ts), [HTTP](../../apps/api/test/meetings.http.test.mjs) | APP-02. Xác minh migration và hành vi qua staging. |
| APP-04 | Xác minh offline | Form auth, workspace, history, tạo và mở lại phiên. Unit validation/API và Chromium kiểm tra reload, 360 px, cô lập tài khoản, lỗi và phân trang. [Web components](../../apps/web/src/app/_components/), [Browser suite](../../apps/web/e2e/pilot-workspace.spec.ts) | APP-02/03. Nghiệm thu qua origin staging. |
| APP-05 | Xác minh offline | Một file/meeting, multipart xuống disk, 30/60 ngày, lưu audio ID và hạn, xử lý reservation và lỗi. Tích hợp kiểm tra file hơn 10 MiB và byte nguồn. [Upload service](../../apps/api/src/audio/meeting-audio.service.ts), [HTTP](../../apps/api/test/audio-upload.test.mjs), [App–Audio](../../apps/audio/test/integration/app-audio.test.mjs) | APP-03 và handoff AUD-01 đã có. Kiểm tra giới hạn ingress và quy trình xử lý reservation mơ hồ. |
| APP-06 | Xác minh offline | Job bền vững, conditional dispatch, poll và retry có giới hạn. HTTP kiểm tra restart, concurrent start và phục hồi pending POST. [Service](../../apps/api/src/audio/processing.service.ts), [HTTP](../../apps/api/test/processing.test.mjs) | APP-05 và Audio preconditions. Staging kiểm tra job thật. APP-07/08 sở hữu phần sau mốc 59%. |
| APP-07 | Một phần | Import v2 và lưu revision bất biến, lấy latest/id, liệt kê và chỉnh speaker/text. [Controller](../../apps/api/src/meetings/meetings.controller.ts), [HTTP](../../apps/api/test/transcript-revisions.test.mjs), [App–Audio](../../apps/audio/test/integration/app-audio.test.mjs) | APP-06 và AUD-01. Còn handoff khi job hoàn tất, pin revision, xử lý no-speech và mapper Contract v1 có fixture. |
| APP-08 | Chưa bắt đầu | Có contract và fixtures LLM. Controller và schema App chưa có route minutes, client, extraction job hay minutes storage. Chưa có App tests cho extraction. [Controller](../../apps/api/src/meetings/meetings.controller.ts), [Schema](../../packages/database/prisma/schema.prisma), [LLM fixtures](../../apps/llm-service/tests/fixtures/) | APP-07, handoff config/fixtures LLM. Còn validation, retry/dedupe, persistence và staging theo profile. |
| APP-09 | Xác minh offline | Source proxy có owner/expiry, Range, backpressure và cancellation. HTTP và liên dịch vụ xác minh 200/206/416 và MP4 offset. [Proxy](../../apps/api/src/audio/meeting-media.service.ts), [HTTP](../../apps/api/test/media.test.mjs), [App–Audio](../../apps/audio/test/integration/app-audio.test.mjs) | APP-05/AUD-01. Còn ingress và thao tác seek thật ở AUD-03/APP-10. |
| APP-10 | Chưa bắt đầu | Detail có metadata và xử lý phiên. `/demo` có mẫu riêng. Browser suite hiện chỉ cover workspace metadata/auth. [Detail](../../apps/web/src/app/_components/meeting-detail.tsx), [Demo](../../apps/web/src/app/demo/page.tsx), [Browser suite](../../apps/web/e2e/pilot-workspace.spec.ts) | APP-04/06/07/08/09, AUD-03. Còn upload thật, polling, retry, transcript, bốn blocks, source seek và trạng thái rỗng/lỗi. |
| APP-11 | Chưa bắt đầu | Listing owner/cursor là nền. Query hiện chỉ hỗ trợ limit/cursor, HTTP test validation/list. [Input](../../apps/api/src/meetings/meeting-input.ts), [HTTP](../../apps/api/test/meetings.http.test.mjs) | APP-03/07/08. Còn tìm có dấu/không dấu, ngày, snippets, nguồn đúng revision và lọc expiry. |
| APP-12 | Chưa bắt đầu | History có phân trang và browser test 360 px. Chưa có UI tìm/lọc nội dung hay mở đoạn khớp. [History](../../apps/web/src/app/_components/meeting-history.tsx), [Browser suite](../../apps/web/e2e/pilot-workspace.spec.ts) | APP-10/11. Kiểm tra 360/768/1024 px, desktop, Safari iOS, Chrome Android và direct links. |
| APP-13 | Một phần | Guard App trả 410 cho tài nguyên audio đã hết hạn, metadata còn đọc được. Audio cleanup có test liên dịch vụ, App transcript có HTTP test expiry. [Guard](../../apps/api/src/audio/meeting-audio.service.ts), [Revision HTTP](../../apps/api/test/transcript-revisions.test.mjs), [App–Audio](../../apps/audio/test/integration/app-audio.test.mjs) | APP-05/07/11 và AUD-04. Còn dọn revisions/index, ẩn nội dung Web và giữ quyền đọc minutes khi hết hạn. |
| APP-14 | Chưa bắt đầu | Audio có export transcript với HTTP tests. App chưa có export minutes hoặc copy Summary đã lưu. [Audio HTTP](../../apps/audio/test/http/audio-http.test.mjs), [App routes](../../apps/api/src/meetings/meetings.controller.ts) | APP-08/10, lịch pilot sau search. Còn Markdown bốn module, ownership, UTF-8 và clipboard feedback. |
| APP-15 | Một phần | CI và runbook có App HTTP/Chromium, App–Audio và LLM offline. [CI](../../.github/workflows/ci.yml), [Backlog](../pilot-3-week-backlog.md) | APP-12/13/14, AUD-04, LLM staging handoff và activation. Còn kiểm chứng staging xuyên hệ thống và bàn giao. |

## Transcript revisions và database

- App migration chain gồm init, pilot auth, owned meetings, meeting audio,
  processing job và `20261212150000_transcript_revisions`. Hai migration
  ngày 09/12 ràng buộc một attachment/job cho mỗi meeting. Rows cũ có thể
  giữ owner null và nằm ngoài truy vấn pilot. Audio dùng schema, database
  và migration chain riêng. [App migrations](../../packages/database/prisma/migrations/),
  [Audio migrations](../../apps/audio/prisma/migrations/), [App schema](../../packages/database/prisma/schema.prisma).
- `TranscriptRevision` có ID CUID, unique `(meetingId, revisionNumber)`,
  index meeting/createdAt, FK cascade theo meeting, JSONB speakers/segments,
  source audio ID, timeline, offset, duration, language và warnings.
  SQL kiểm tra revision dương, offset không âm và duration dương.
  `parentRevisionId` và `sourceAudioId` là scalar. Tính tuyến tính và
  bất biến do service đảm bảo qua create-only và row lock. SQL cho phép
  update trực tiếp và chưa có parent FK. [Revision migration](../../packages/database/prisma/migrations/20261212150000_transcript_revisions/migration.sql).
- GET latest, GET list và POST edit có thể tạo revision 1 khi chưa có.
  Service fetch và validate v2, insert bỏ qua trùng rồi đọc row thắng.
  GET có `revision_id` tra đúng meeting, không import mới. Upstream
  chưa sẵn sàng trả 409. App không import tự động từ processing completion
  và không chuyển stage chỉ vì đã có revision. [Revision service](../../apps/api/src/audio/meeting-transcript.service.ts), [Job service](../../apps/api/src/audio/processing.service.ts).
- POST tạo snapshot con dưới khóa hàng Meeting. Có đổi nhãn speaker,
  gán segment về speaker cũ/mới hoặc `unknown`, và chỉnh text có
  NFC/trim/giới hạn. ID, thời gian và thứ tự segment được copy. `unknown`
  không nhận tên tùy chỉnh. ID base lạ trả 404, stale trả 409. Khi bỏ
  base, thao tác áp dụng lên latest tại thời điểm giữ khóa. UI editor
  tương lai cần gửi base để phát hiện ghi đè do màn hình cũ. [Input và apply](../../apps/api/src/audio/transcript-revision-input.ts), [Transaction](../../apps/api/src/audio/meeting-transcript.service.ts#L136).
- Session guard và owner check đứng trước tra revision/Audio. Attachment
  hết hạn chặn cả latest, history và edits. Cache revisions dùng hạn
  attachment do App lưu, không recheck Audio cho mỗi lần đọc. Chưa có
  cleanup App hoặc quyết định rõ về xóa sớm upstream. [Controller](../../apps/api/src/meetings/meetings.controller.ts), [Expiry](../../apps/api/src/audio/meeting-audio.service.ts#L27).
- HTTP suite kiểm tra import, revision cũ còn nguyên, đổi speaker/text,
  thời gian, stale base, ownership và expiry. App–Audio kiểm tra qua Next
  rewrite với fixture MP4 và offset. Coverage stale base hiện chạy tuần tự.
  Còn race import và hai edit đồng thời cùng base cần test riêng. Fresh
  migrations đã chạy offline. Chưa diễn tập upgrade có dữ liệu cũ hoặc
  database staging trong đợt này. [Revision HTTP](../../apps/api/test/transcript-revisions.test.mjs), [App–Audio](../../apps/audio/test/integration/app-audio.test.mjs).

## Audio contract compatibility

Đối chiếu [Audio API và handoff AUD-01](../audio/audio-service-api.md) với
[App client](../../apps/api/src/audio/audio-client.ts).

| Hạng mục | App hiện tại và độ tương thích | Handoff hoặc khoảng trống |
| --- | --- | --- |
| Upload/multipart | App nhận một file và retention 30/60, stage xuống disk, tối đa hai request mỗi process, giới hạn file 100.000.000 byte và envelope 101.000.000 byte. Audio kiểm tra loại thật, thời lượng, track và timing. [Parser](../../apps/api/src/audio/upload-input.ts), [Upload HTTP](../../apps/api/test/audio-upload.test.mjs) | Hợp với contract mặc định. Kiểm chứng giới hạn tương đương tại ingress. |
| Process options/lifecycle | POST hiện gửi body rỗng, tương thích options tùy chọn của #54. App không truyền `prompt`, `keyterms`, `speaker_options`. Audio owns queued/running/completed/failed và attempt count. [Client](../../apps/api/src/audio/audio-client.ts#L367), [Job service](../../apps/api/src/audio/processing.service.ts) | Giữ App pilot body rỗng. Đưa tùy chọn lên App cần đồng thuận scope, validation và profile provider. |
| Idempotency/retry | Audio advertises `process_preconditions`; App gửi `new` hoặc attempt cũ, đối soát snapshot khi 409. Retry chỉ provider unavailable/processing timeout và còn attempt dưới 3. Upload có reservation, không tự replay khi không rõ kết quả. [Job HTTP](../../apps/api/test/processing.test.mjs), [Upload service](../../apps/api/src/audio/meeting-audio.service.ts) | Cần đúng Audio revision ở staging. Vận hành cần quy trình đối soát reservation kẹt khi mất response. |
| Transcript v2 | Client yêu cầu schema 2, đúng audio ID, source timeline, duration/offset hợp lệ, speaker references, segment IDs duy nhất, start tăng không giảm, end trong duration và text NFC/trim. Cho overlap và empty speech. Response JSON bị giới hạn 10.000.000 byte. [Validator](../../apps/api/src/audio/audio-client.ts#L151), [Read](../../apps/api/src/audio/audio-client.ts#L422) | App từ chối Audio transcript v1, trong khi Audio vẫn đọc/export dữ liệu v1. Cần xác định staging có v1 hay không và xử lý qua handoff nếu có. Kiểm chứng ceiling với fixture dài. |
| Speakers | App lưu `speakers[].id/name` và `segments[].speaker`, giữ sentinel `unknown`. Manual reassignment có revision riêng. [Edit logic](../../apps/api/src/audio/transcript-revision-input.ts#L314) | LLM mapper phải đổi sentinel thành null và chỉ map danh tính đã xác nhận. Không suy ra participant từ ASR label. |
| MP4 offset | Audio đã cộng offset; App lưu source start/end và `source_audio_start_sec`, proxy bản source. [Client](../../apps/api/src/audio/audio-client.ts#L151), [MP4 integration](../../apps/audio/test/integration/app-audio.test.mjs) | UI dùng trực tiếp `segment.start`; chỉ normalized WAV mới trừ offset. Browser seek còn mở. |
| Range | Source proxy single range, identity encoding, 200/206 và 416 với `Content-Range`. Deadline headers và idle tách nhau, backpressure/cancellation. [Media service](../../apps/api/src/audio/meeting-media.service.ts), [Media tests](../../apps/api/test/media.test.mjs) | Kiểm tra seek WAV/MP4 thật qua deployment ingress. |
| Retention | 30/60 ngày, App chặn ngay theo expiresAt còn Audio dọn vật lý. 410 trước cleanup và upstream 404 có mapping. App revisions chưa có purge. [App guard](../../apps/api/src/audio/meeting-audio.service.ts#L27), [Audio retention](../audio/audio-service-api.md#retention-và-xóa) | APP-13/AUD-04 cần xử lý copies/index và semantics khi Audio xóa sớm. |
| HTTP errors | App giữ lỗi upload media hợp lệ; phân loại malformed multipart là pre-creation để giải phóng reservation nhưng trả 503. Audio 429 busy → App 503 với Retry-After dạng giây. 409 not-ready, 410 expired và 404 asset/media có mapping. Provider key missing → 503 an toàn. [Client maps](../../apps/api/src/audio/audio-client.ts#L5) | Mismatch 400/503 cho malformed upstream và job-not-found upstream đi generic 503. Giữ UI dựa trên App envelope, thống nhất vận hành/diagnostics trước staging. |
| Internal auth/config | App backend gửi `X-API-Key` từ `APP_AUDIO_API_KEY`, tới `APP_AUDIO_ORIGIN`. Audio dùng key trùng, DB/storage riêng, host/port nội bộ, mặc định AssemblyAI STT 3.7 và OpenAI khi chọn rõ. [Config](../../.env.example), [App config](../../apps/api/src/app.config.ts), [Audio setup](../../apps/audio/README.md) | Cần xác nhận mạng, secret, disk bền vững, FFmpeg/font và provider thật ở staging. |

## LLM Contract v1

| Hạng mục | Đã có phía LLM | Yêu cầu còn lại phía App |
| --- | --- | --- |
| Boundary | `POST /v1/extractions` v1.0, Bearer token riêng cho service. Request vượt body ceiling bị chặn. [Contract](../llm/llm-service-contract.md#2-http-api), [ASGI composition](../../apps/llm-service/app/application.py) | HTTP client nội bộ, secret/origin server-only, giới hạn kích cỡ, cancellation và timeout theo deployment. |
| Meeting context | Date-only `anchor_date`, timezone IANA, duration giây, participants có ID/display name và speaker IDs đã xác nhận. [Request schema](../llm/llm-service-contract.md#32-field-definitions) | Dùng anchor lưu ở meeting, mặc định `Asia/Ho_Chi_Minh`, giữ duration Audio. App hiện chỉ có tên participant. Chốt ID ổn định, giữ `speaker_ids: []` khi chưa xác nhận. |
| Revision và evidence | Request đòi revision ID, BCP-47, text có lời nói, segment IDs duy nhất, thứ tự và timestamp nguồn. Unknown speaker là null. [Request models](../../apps/llm-service/app/schemas/request.py) | Pin CUID của revision App, giữ nguyên segment IDs, start/end; đừng gửi raw media hay payload ASR. Xử lý empty speech trước khi dispatch. |
| Capability | TEMPORAL mặc định phục vụ Summary/Actions. LEGACY có explicit historical composition. FOUR_MODULE có factory riêng, tạo và inject vào ASGI ở test/development. Startup thông thường từ chối `four_module` dù settings nhận literal. [Settings](https://github.com/vietquang8071/se2026-t15/blob/706a20962722c93841605118fc149d724872817f/apps/llm-service/app/core/config.py), [Factory](https://github.com/vietquang8071/se2026-t15/blob/706a20962722c93841605118fc149d724872817f/apps/llm-service/app/services/factory.py), [Grouped HTTP](https://github.com/vietquang8071/se2026-t15/blob/706a20962722c93841605118fc149d724872817f/apps/llm-service/tests/integration/test_grouped_http.py) | Chọn module set theo cấu hình deployment do backend quản lý. TEMPORAL gửi hai module. Khi FOUR_MODULE được kích hoạt, gửi bốn. Giữ cả sáu keys trong response/persistence, hai deferred slots là null. Không có public profile selector. |
| Response và review | v1 trả identity và metadata, source refs/timestamps, `needs_review`, slot không yêu cầu là null, list được yêu cầu có thể là `[]` theo policy. [Response schema](../../apps/llm-service/app/schemas/response.py), [Contract §4](../llm/llm-service-contract.md#4-response-schema) | Validate envelope, request/meeting/revision, module mask và source refs đúng bản pinned trước commit. Giữ null/rỗng, review flags và chính xác link bằng segment ID/timestamp. Fail whole result nếu không hợp lệ. |
| Retry/dedupe | Stateless, `request_id` chỉ correlation. ErrorEnvelope có `retryable`, `retry_after_seconds`. [Timeout/retry](../llm/llm-service-contract.md#25-timeout-retry-và-idempotency), [Errors](../llm/llm-service-contract.md#8-error-contract) | Giữ request ID qua bounded retry có jitter, tôn trọng Retry-After. Chỉ retry transient được phép, như capacity/rate limit/timeout. Input/version/auth/config, empty, size, malformed output và unverified evidence dừng mặc định. Timeout mơ hồ có thể gọi provider hai lần. |
| Provenance/persistence | Response có model, provider, prompt/evidence version, timing và usage theo v1. [Metadata schema](../../apps/llm-service/app/schemas/response.py) | Lưu response hợp lệ và metadata quan sát cùng meeting, revision, request ID, module set và config. Dedupe logical job và commit đúng một result. Không giả định có thể fetch kết quả cũ từ LLM. |
| Activation | D14/D15, G01–G11, frozen release candidate/effective settings, live quality/provenance, independent review và phê duyệt activation riêng. [LLM-05 overview](../llm/report/llm-05/llm-05-overview.md) | Handoff origin/token/profile/timeouts đã deploy, fixtures bốn module và staging evidence. Build fixtures ngay. Không quảng bá Decision/Issue thật trên default TEMPORAL. |

## Phụ thuộc còn lại

| Có thể bắt đầu | Đầu vào | Điều kiện đóng |
| --- | --- | --- |
| APP-07 ngay | APP-03/05/06, PR #53–54, fixtures Audio v2 và schema LLM | Chốt empty speech, participant identity và quyền chọn revision với App/LLM. Offline mapping và handoff không cần stage LLM. |
| APP-08 với fixtures ngay | Contract v1, test responses/errors, APP-07 mapper và pinning trước nối thật | Hai module qua TEMPORAL staging sau readiness. Đủ bốn sau activation và kiểm chứng staging. |
| APP-10 với fixtures ngay | APP-04, 05/06/09 và shape revision hiện có. Dùng contract minutes dự kiến cho phần phụ thuộc APP-08 | Tích hợp các route thật khi sẵn sàng. Nghiệm thu MP4 seek cùng Audio/AUD-03. |
| APP-11 → APP-12 | APP-03/07/08 cho query, APP-10/11 cho mở đoạn khớp | ACL, snippets đúng revision, filter ngày/cursor và responsive/mobile. |
| APP-13 và AUD-04 | APP-05/07/11. Có thể thiết kế schema cleanup khi APP-08 chốt lifecycle | Storage App, search và UI đồng bộ expiry. Minutes vẫn mở, nguồn hết hạn chuyển sang unavailable. |
| APP-14 → APP-15 | APP-08/10 cho export. APP-12/13/14, AUD-04, LLM staging và activation cho nghiệm thu | Markdown/clipboard, luồng bốn module xuyên staging, bằng chứng và bàn giao. |

Audio sở hữu định dạng nguồn, timestamps, STT job, file và cleanup upstream.
App sở hữu ACL, revision và bản chỉnh, quyết định dispatch/retry, copies, minutes
và UI. LLM sở hữu capability, schema/evidence, temporal policy và phát hành
artifact. Ba nhóm cùng xác nhận mapping v2 → v1, giới hạn payload và timeout.
Audio/App cùng xác nhận seek, trạng thái expired và cleanup. App/LLM cùng
đối chiếu request ID, module mask, metadata và lỗi trước rollout.

## Phạm vi triển khai

### APP-07 · Chuẩn hóa transcript và handoff

- **Đầu vào.** Dùng payload AUD-01 và revision service hiện có. Chốt quy tắc
  pin latest tại thời điểm chuyển giao hoặc yêu cầu người dùng chọn nếu
  workflow review đòi hỏi. Nếu edit xảy ra sau pin, job giữ snapshot đã pin.
- **Đầu ra.** Khi Audio completed, import/tái sử dụng revision theo cơ chế
  hiện có, gắn ID ổn định với logical extraction và dựng request v1. Dựng
  payload deterministic từ meeting và revision, không dùng system clock
  làm anchor. Trả trạng thái no-speech rõ ràng, không gọi LLM cho transcript
  rỗng. Phân biệt 409 not-ready, expired, lỗi upstream và dữ liệu sai.
- **File dự kiến.** `apps/api/src/audio/meeting-transcript.service.ts`,
  `processing.service.ts`, mapper mới thuộc App extraction boundary,
  tests tương ứng. Dùng lại `TranscriptRevision`, các route và migration
  #54. Phối hợp APP-08 về nơi lưu reference của extraction job.
- **Nghiệm thu.** Fixtures v2 standard/empty/MP4 overlap và unknown, exact
  ID/time preservation, date-only/timezone/output `vi`, participant chưa map,
  reject invalid input. HTTP/integration kiểm tra import đồng thời, restart,
  hai edit cùng base và handoff ổn định khi latest đổi hoặc attachment hết
  hạn. Dùng fixture Contract v1 để parse output mapper.

### APP-08 · Extraction và lưu biên bản

- **Đầu vào.** Chốt giao tiếp APP-07, request/response fixtures hai và bốn
  module, mẫu empty/unrequested/review, lỗi tạm thời và vĩnh viễn. Handoff
  staging gồm origin, token, revision/profile, effective limits và timeout.
- **Đầu ra.** Client nội bộ và lifecycle durable với request ID, snapshot
  pin, unique logical key gồm meeting/revision/mask/config và result commit
  nguyên tử. Dùng deadline, retry có giới hạn và không dispatch lần nữa khi
  result đã commit. Giữ transcript đọc được nếu extraction fail.
  Route owner-only `GET /api/meetings/{id}/minutes`, job đạt 100 khi đã
  lưu result hợp lệ. Dùng response metadata contract cho provenance.
- **File dự kiến.** `apps/api/src/meetings/meetings.controller.ts`,
  `apps/api/src/audio/processing.service.ts`, App LLM client/job/persistence,
  `apps/api/src/app.config.ts`, `packages/database/prisma` cho storage mới
  của extraction/minutes và App HTTP fixtures. Chốt policy re-extraction,
  latest minutes và giữ nguồn lịch sử trước khi đặt constraints.
- **Nghiệm thu.** PostgreSQL + fake LLM kiểm tra concurrent dispatch,
  restart, timeout, retry giữ ID, fail-closed với mismatch/revision/source,
  owner isolation, all-six slots, requested-empty và deferred-null, dữ
  liệu lưu sau reload và không ghi trùng. Staging hai module trước, bốn
  module sau activation. Không phụ thuộc LLM-07/09 để bắt đầu.

### APP-10 · Workspace xử lý và dẫn nguồn

- **Đầu vào.** App auth/meeting và upload/process/media/revision routes.
  Dùng fixtures cho progress sau transcription và minutes khi APP-08
  chưa có. Nhãn fixture chỉ xuất hiện trong demo/test.
- **Đầu ra.** Workspace upload (file + retention), start/poll/retry, khôi
  phục khi reload, loading/empty/error/expired, transcript speakers và
  language, bốn khối minutes theo availability cùng review flags. Link
  artifact mở đúng revision/segment rồi seek player theo giây nguồn.
  Khi nguồn hết hạn, giữ minutes và hiển thị nguồn không còn khả dụng.
- **File dự kiến.** `apps/web/src/lib/app-api.ts`, `apps/web/src/app/meetings/[id]/page.tsx`,
  `apps/web/src/app/_components/meeting-detail.tsx` và các component
  workflow mới, `apps/web/e2e/pilot-workspace.spec.ts`. Xác nhận UI chỉnh
  transcript nếu đưa vào scope, dùng base revision khi ghi.
- **Nghiệm thu.** Browser tests 360 px và desktop với synthetic audio;
  poll/reload/retry, account switching, trạng thái no-speech/failed/expired,
  escaped content, focus và keyboard, review labels, null/rỗng, đúng revision
  và seek WAV/MP4 sau Range. Verify nguồn thật qua staging ingress cùng AUD-03.

## Findings và quyết định còn mở

1. **P1 · App còn giữ bản transcript sau hạn.** Guard chặn HTTP tại
   `expires_at` nhưng revision JSONB vẫn còn trong App PostgreSQL.
   Audio chỉ dọn phía Audio. APP-13 cần cleanup/App search purge và
   quy tắc link sau expiry cho minutes đã lưu. [Guard dòng 27](../../apps/api/src/audio/meeting-audio.service.ts#L27), [Schema dòng 80](../../packages/database/prisma/schema.prisma#L80).
2. **P2 · Reservation upload mơ hồ có thể chặn upload lại.** Khi Audio
   đã nhận hoặc có thể đã nhận upload nhưng App mất kết quả, unique
   reservation vẫn chiếm meeting và lần sau trả 409. Giữ cơ chế chống
   trùng và bổ sung runbook đối soát/clear an toàn trước pilot. [Upload service dòng 41](../../apps/api/src/audio/meeting-audio.service.ts#L41), [Upload agreement](app-audio-integration.md#app-05-upload).
3. **P2 · Tài sản Audio v1 đã hoàn thành có thể không import được.** Nếu
   App phải nối một asset legacy, validator v2 trả 503 dù Audio vẫn phục
   vụ transcript legacy. Kiểm tra inventory staging và thống nhất upgrade
   hoặc giới hạn phạm vi pilot. [Validator dòng 151](../../apps/api/src/audio/audio-client.ts#L151), [Audio HTTP legacy](../../apps/audio/test/http/audio-http.test.mjs).
4. **P2 · Lỗi hợp lệ từ Audio chưa luôn có mã phù hợp tại App.** Audio
   `INVALID_MULTIPART` 400 là confirmed rejection nhưng thành 503 phía App.
   `JOB_NOT_FOUND` từ job route cũng thành 503. Client khó phân biệt sửa
   request, job drift và outage. Xác nhận mapping/các ca hiện có trước khi
   đổi contract. [Client dòng 17](../../apps/api/src/audio/audio-client.ts#L17), [Client dòng 92](../../apps/api/src/audio/audio-client.ts#L92).
5. **P2 · Optional base cho edit có thể làm mất cập nhật của người dùng.**
   Hai người gửi edit cùng segment và bỏ base vẫn tạo hai snapshot tuyến
   tính, nhưng lần sau có thể ghi đè text mới. Dùng base ID trong UI,
   kiểm tra race với PostgreSQL và xác nhận policy cho callers cũ.
   [Revision transaction dòng 136](../../apps/api/src/audio/meeting-transcript.service.ts#L136).

Các quyết định cần owner xác nhận trước khi khóa hành vi gồm thời điểm pin
revision, tái trích xuất sau edit, stable participant ID, policy xóa sớm
Audio, quy trình upload reservation và timeout/size thực của staging.
Default Audio của source không chứng minh provider đang chạy trên staging.
Explicit composition của LLM không chứng minh grouped profile đã deploy.

## Thứ tự đề xuất

1. Làm APP-07 trên revision #54, chốt fixture v2 → v1 và handoff no-speech.
2. Làm APP-08 bằng fixtures, đồng thời dựng APP-10 upload/job/player bằng API
   hiện có và fixture minutes. Chạy handoff hai module với TEMPORAL khi staging
   sẵn sàng.
3. Nối APP-10 với minutes thật, kiểm tra Range/seek WAV/MP4. Chạy acceptance
   bốn module khi LLM hoàn thành gates và có activation riêng.
4. Hoàn tất search và retention, export, rồi nghiệm thu APP-15. Xử lý purge
   trước khi lưu transcript thật trong pilot.

## Validation

Dùng Node 24.19.0, pnpm 11.1.1, FFmpeg, Chromium cache sẵn có và PostgreSQL
17 Alpine trong container disposable bind loopback. `DATABASE_URL`,
`API_TEST_DATABASE_URL` và `APP_E2E_DATABASE_URL` trỏ vào `app_recon_test`.
`AUDIO_DATABASE_URL` trỏ vào `audio_recon_test`. Các suite tạo fixture Audio
dùng database phụ và provider giả. App/browser/cross-service chạy tuần tự
khi cùng dùng App DB. Python 3.12.16 cài bằng uv ở môi trường lock.

| Lệnh | Exit | Kết quả |
| --- | ---: | --- |
| `pnpm --filter @meeting-minutes/database exec prisma validate --config prisma.config.ts` | 0 | App schema hợp lệ |
| `pnpm --filter @meeting-minutes/audio exec prisma validate --config prisma.config.ts` | 0 | Audio schema hợp lệ |
| `pnpm --filter @meeting-minutes/database exec prisma migrate deploy --config prisma.config.ts` | 0 | Áp dụng 6 App migrations |
| `pnpm --filter @meeting-minutes/audio exec prisma migrate deploy --config prisma.config.ts` | 0 | Áp dụng 1 Audio migration |
| `pnpm build` | 0 | 4/4 packages |
| `pnpm lint` | 0 | 4/4 packages |
| `pnpm typecheck` | 0 | 4/4 tasks, gồm build dependency |
| `pnpm --filter @meeting-minutes/api test:http` | 0 | 26 pass, 0 fail/skip |
| `pnpm --filter @meeting-minutes/web test` | 0 | 11 pass, 0 fail/skip |
| `pnpm --filter @meeting-minutes/web test:e2e` | 0 | 6 Chromium pass |
| `pnpm --filter @meeting-minutes/audio test:audio` | 1 → 0 | 49 pass/3 fail do thiếu font ở đường dẫn DejaVu. Chạy lại với `AUDIO_PDF_FONT=/usr/share/fonts/gnu-free/FreeSans.otf`, 52 pass, 0 fail/skip |
| `pnpm --filter @meeting-minutes/audio test:http` | 1 → 0 | 17 pass/2 fail ở HTTP export với cấu hình font trên. Chạy lại với FreeSans, 19 pass, 0 fail/skip |
| `pnpm --filter @meeting-minutes/audio test:app-integration` | 0 | 1 pass xuyên Next rewrite, App, Audio và PostgreSQL |
| `uv sync --locked --extra test --python 3.12` | 0 | Từ `apps/llm-service`, 27 packages cài thành công |
| `uv run --locked --extra test pytest -q` | Không thu được exit code | Pytest kết thúc với `3286 passed in 486.94s`. Sau khi phiên công cụ khởi động lại, log còn summary nhưng thiếu dòng ghi exit của shell. |
| `uv run --locked --extra test pytest -q tests/contract` | 0 | 112 pass |
| `uv run --locked --extra test pytest -q tests/contract tests/integration/test_grouped_http.py` | 0 | 191 pass, gồm 112 contract tests ở hàng trên |
| `uv run --locked --extra test python -m evaluation.runner validate-dataset` | 0 | Dataset 1.0.0 hợp lệ, 16 cases (10 development, 6 holdout) |

Kiểm tra tài liệu đối chiếu 127 link tương đối mới hoặc thay đổi, đủ 15 task,
số cột bảng trong báo cáo và JSON fences. `git diff --check` trả 0.

Lệnh setup `docker exec app-recon-postgres createdb -U recon audio_recon_test`
trả 1 lúc socket đang khởi động. Audio Prisma deploy tiếp theo tạo database
disposable và áp dụng migration thành công. Không có thay đổi test/CI để
xử lý lỗi môi trường.

[CI](../../.github/workflows/ci.yml) tại baseline chạy Web lint/types/unit/build,
App migration/HTTP/browser, Audio tests, App–Audio và locked LLM tests/dataset.
Gap còn lại gồm browser workflow audio/minutes, App–LLM qua HTTP, edit race trực
tiếp, dữ liệu upgrade, ingress/staging/safari/mobile, provider thật và bốn
module xuyên Browser → App → Audio → LLM. Chore không chạy live provider,
activation, staging, paid evaluation, Safari/iOS/Android hay upgrade với
dữ liệu cũ. Kết quả hosted CI cho nhánh chore chưa được xác minh.
