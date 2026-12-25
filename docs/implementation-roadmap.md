# SE2026-T15 — Breakdown & Implementation Phases

> **Cập nhật kiến trúc audio:** Các mô tả Whisper, timestamp theo từ và chia chunk bên dưới là kế hoạch/lịch sử cũ. Pipeline hiện tại dùng một request `gpt-4o-transcribe-diarize`, transcript v2 theo segment; xem [audio service API](audio/audio-service-api.md). Các phần App/LLM vẫn cần tích hợp và kiểm chứng riêng.

- **Dự án:** Meeting Minutes Assistant tiếng Việt (AI-05 — AI / Speech)
- **Repository:** https://github.com/vietquang8071/se2026-t15
- **Phiên bản:** 1.3 — 25/10/2026
- **Vị trí trong repo:** `docs/implementation-roadmap.md`
- **Mục đích:** Chia đề tài thành các phase, task và phạm vi commit rõ ràng để nhóm dễ triển khai, review và theo dõi tiến độ.

---

## 1. Cách dùng breakdown

Trạng thái hiện hành và thứ tự phần App còn lại nằm trong [đối soát tích hợp](app/app-integration-reconciliation.md). Các ghi nhận ngày 25/10/2026 bên dưới mô tả baseline lịch sử.

- Đây là **kế hoạch triển khai**; danh sách task không phải bằng chứng tính năng đã được triển khai. Tại lần rà soát 25/10/2026, repo có bộ khung App và service audio độc lập tại `apps/audio`: upload, normalization, job/checkpoint, OpenAI ASR/diarization, playback/export và cleanup. Kết quả thực tế và giới hạn tại [Audio validation](audio/audio-validation.md); chưa nối App/LLM.
- Có **12 phase, 72 task gợi ý**. Phase thể hiện thứ tự phụ thuộc, **không mặc định một phase bằng một tuần**. Nhóm chốt deadline và năng lực trước khi gán lịch.
- Mỗi task hướng đến **một thay đổi có thể review và kiểm tra**, thường tương ứng một commit logic. Có thể gộp task nhỏ hoặc chia task lớn; không tạo commit chỉ để đủ số lượng.
- Mỗi phase có 2 nhóm việc, đầu vào và đầu ra cụ thể. Kiểm thử liên quan đi cùng chức năng; task test riêng dành cho kịch bản tích hợp hoặc lỗi phức tạp.
- `FE`, `BE`, `AI` là vai trò gợi ý, không phải phân công cố định. Thành viên chọn task theo năng lực và cân bằng khối lượng; không cần mỗi người đúng hai commit/phase.
- Chỉ đánh dấu hoàn thành khi đầu ra chạy được, đã kiểm tra và có commit/PR liên quan. Mock được dùng để phát triển song song, phải ghi rõ và thay bằng tích hợp thật trước nghiệm thu.
- Không tạo cả 72 Issues ngay. Mỗi lần chọn 3–6 task sẵn sàng thực hiện, ghi owner, điều kiện hoàn thành và phụ thuộc.

## 2. Phạm vi cần giữ theo đề tài

Nguồn đối chiếu: [Product Description](product-description.md) v1.2, [Feature Cards](feature-overview.md) v1.1, [CONTRIBUTING](../CONTRIBUTING.md), [README](../README.md) và source hiện tại. Các quyết định ở mục 2.1 là phạm vi đã được người phụ trách xác nhận cho đợt triển khai này; khi có khác biệt với mô tả cũ, dùng quyết định mới bên dưới cho các task tương ứng.

| Feature Card hiện có | Đầu ra cần có trong MVP | Phase chính |
|---|---|---|
| FC1 — Audio Ingestion | Tạo meeting với title, anchor date, participants; upload WAV/MP3/M4A/WebM; nghe lại audio; chia file lớn | P02, P04, P05 |
| FC2 — Transcription & Speaker Attribution | AssemblyAI STT 3.7 mặc định hoặc OpenAI theo cấu hình. Timestamp và speaker theo segment trên timeline nguồn | P03, P05, P06 |
| FC3 — Business Extraction & Temporal Resolution | Đủ 4 module, JSON có validation, ngày tương đối dựa trên ngày họp, bằng chứng nguồn | P03, P07, P08 |
| FC4 — Meeting Document UI & Export | Xem đủ 4 module; tìm transcript; click timestamp để nghe; export Markdown và copy summary | P09, P10 |

**Quyết định phạm vi MVP (2026-12-10):** Bốn module bắt buộc: Meeting Summary, Action Items, Decision Log, Open Issues / Questions. Follow-up Items và Timeline / Event Extraction chuyển Post-MVP; Public Contract v1 giữ sáu slots. Summary/actions ở P03 là mốc tích hợp đầu tiên, không thay thế Decision Log/Open Issues. Thiết kế, roadmap và technical contracts LLM-05 sáu module phải được cập nhật và review trong Phase B trước triển khai. Giữ nguyên LLM-04 và bằng chứng lịch sử.

**Các ràng buộc và lưu ý triển khai:**

- **ASR:** PR #54 chuyển mặc định sang AssemblyAI STT 3.7. App dùng text, speaker và segment timestamps trong Transcript v2. OpenAI là lựa chọn cấu hình riêng.
- **Giới hạn audio:** nguồn tối đa 100 MB/60 phút. Giới hạn media dẫn xuất tùy provider, theo [Audio setup](../apps/audio/README.md).
- **Speaker:** phải có bước suy luận nhãn người nói từ audio hoặc phương án attribution được nhóm chấp thuận. `unknown` và sửa nhãn là fallback; chỉ gán tay không chứng minh tính năng tự động đã hoàn thành. Không dùng nội dung LLM suy đoán làm danh tính người nói đã xác thực.
- **Export:** MVP đã chốt Markdown và copy summary; JSON là dữ liệu cấu trúc nội bộ. Download JSON/HTML/PDF và audit history đầy đủ là phần mở rộng; không chặn phần audio hiện tại.
- **Ngày tháng:** với `anchor_date=2026-10-05`, “thứ Sáu này” là **2026-10-09**; `2026-10-08` là thứ Năm. “Tuần sau” chỉ xác định tuần nếu chưa có ngày cụ thể: giữ khoảng ngày/`needs_review`, không tự tạo deadline thứ Hai. P00 đồng bộ các ví dụ sai trong tài liệu gốc.

**Phần bổ sung, cần phân biệt với yêu cầu gốc:** sửa transcript/biên bản và cảnh báo khi tạo lại là cải thiện hữu ích, đặt tại P10. Audit history đầy đủ, xử lý xung đột nhiều người sửa và phân quyền phức tạp là phần mở rộng, không chặn MVP khi nhóm chưa đưa vào yêu cầu.

**Ngoài MVP theo đề tài:** live streaming transcription, bot tham gia Zoom/Meet/Teams, đồng bộ Calendar/Jira/Trello và voiceprint training.

### 2.1. Quyết định đã chốt ngày 25/10/2026

| Nội dung            | Phạm vi triển khai                                                                                                   |
| ------------------- | -------------------------------------------------------------------------------------------------------------------- |
| Metadata            | `title` và `anchor_date` bắt buộc; `anchor_date` có dạng `YYYY-MM-DD`                                                |
| Người tham gia      | `participants` là danh sách tên, không bắt buộc; bỏ qua thì trả `[]`; chưa có tài khoản/email                        |
| API đầu tiên        | POST `/api/meetings` và GET `/api/meetings/{id}`; list/update/delete để phase sau                                    |
| Tên trường          | API dùng `anchor_date`, `created_at`, `updated_at`; ánh xạ rõ sang `anchorDate`, `createdAt`, `updatedAt` của Prisma |
| Nghiệp vụ           | Giữ đủ bốn module MVP; thiếu thông tin thì đánh dấu cần xác nhận                                                         |
| Export/phần mở rộng | MVP: Markdown + copy summary. PDF, audit history đầy đủ và tải thêm định dạng khác để mở rộng                        |

Chi tiết request/response, validation và mã lỗi nằm trong [Meeting API Contract](api-contract.md). Create/Detail hiện chạy qua App API theo quyền sở hữu. Xem [App pilot API](app/app-pilot-api.md) cho routes và quyền tương ứng.

### 2.2. Phạm vi audio đã cập nhật

- **Nguồn vào chỉ là upload** WAV/MP3/M4A/WebM/MP4, tối đa 100 MB và 60 phút; không thu âm trực tiếp, không MediaRecorder/waveform recorder.
- Audio quản lý upload, preprocessing và API nội bộ. App đã nối audio ID với meeting và quản lý quyền đọc. Thông báo gần hạn thuộc App.
- Metadata meeting vẫn thuộc App: title và anchor_date bắt buộc (YYYY-MM-DD), participants là danh sách tên có thể bỏ trống. Quyết định upload độc lập không thay đổi contract metadata đã chốt trước đó.
- ASR và diarization dùng provider ngoài. Xem [cấu hình Audio](../apps/audio/README.md) cho provider mặc định và lựa chọn thay thế.
- Chọn retention_days **30 hoặc 60** khi upload; audio API trả expires_at UTC. Bản gốc và audio dẫn xuất cùng hạn, App quyết định thời điểm/cách thông báo. Service có cleanup media và transcript; notification vẫn thuộc App.
- Kế hoạch endpoint độc lập và ranh giới trách nhiệm: [Audio service API plan](audio/audio-service-api.md). Các phase bên dưới giữ mô tả kế hoạch. Xem baseline tích hợp để chọn việc tiếp theo.

## 3. Ghi chú triển khai tối thiểu

Luồng chính: **Meeting + audio → kiểm tra/chuẩn hóa → transcription + diarization → LLM trích xuất + xử lý ngày → giao diện + export**.

- **Stack hiện tại:** pnpm/Turborepo và TypeScript; Next.js App Router trong `apps/web/`, NestJS trong `apps/api/`, Prisma và PostgreSQL client chung trong `packages/database/`. Tiếp tục trên stack này, dùng DTO và validation ở NestJS theo contract; không khởi tạo lại frontend/backend hoặc chuyển sang FastAPI.
- **Database/dev:** Docker Compose hiện chỉ chạy PostgreSQL; web/API chạy local theo README. Prisma đã có model `Meeting` tối thiểu. Chưa có trường participants hay migration được commit. Lưu audio trên local volume khi làm P02, chưa cần nhiều lớp storage abstraction.
- P03 xử lý nền có trạng thái để HTTP trả về sớm. P05 bổ sung độ bền khi restart/retry; chỉ chọn queue riêng khi cần, phù hợp với NestJS/TypeScript. Chưa thêm Redis hoặc Python worker vào bộ khung.
- Phần audio được đóng API độc lập và test trước khi nối App/LLM.
- Dữ liệu tối thiểu: meeting, participants, audio, job, transcript segments, speakers và artifacts của bốn module MVP. Artifact tham chiếu segment trong cùng meeting; các field chi tiết bám schema tài liệu gốc.
- Thiếu owner/deadline/rationale thì để `null` hoặc đánh dấu cần xác nhận; không tự bịa. JSON hợp lệ chưa đồng nghĩa nội dung đúng.
- API key và audio riêng tư không đưa vào Git; fixture phải có quyền sử dụng. Bản deploy công khai cần bảo vệ quyền truy cập meeting/audio phù hợp.

## 4. Các phase và task gợi ý commit

### P00 — Chốt phạm vi và đầu ra

**Đầu vào:** hai tài liệu đề tài và CONTRIBUTING. **Nhóm A:** yêu cầu (01–03). **Nhóm B:** hợp đồng và kế hoạch (04–06).

| Task | Vai trò | Phần việc / đầu ra | Commit gợi ý |
|---|---|---|---|
| P00-01 | FE | Viết user flow upload → transcript → biên bản → export; phác thảo màn hình | `docs(requirements): define meeting user flows` |
| P00-02 | BE | Chốt yêu cầu bắt buộc, giới hạn file/thời lượng, định dạng export; xác nhận deadline và ưu tiên phần mở rộng | `docs(requirements): define MVP acceptance criteria` |
| P00-03 | AI | Kiểm tra khả năng dùng model transcription và diarization, ngân sách, tài nguyên; ghi quyết định provider và rủi ro vòng đời | `docs(ai): record speech provider constraints` |
| P00-04 | BE | Thống nhất stack, schema meeting/transcript/artifacts, API và trạng thái xử lý ban đầu | `docs(api): define meeting data contracts` |
| P00-05 | AI | Chọn audio có quyền sử dụng và gold transcript/artifacts; mô tả cách đo và dự kiến tiêu chí chất lượng | `docs(test): define AI evaluation cases` |
| P00-06 | FE | Đồng bộ ví dụ ngày tháng, link tương đối, README và liên kết roadmap với tài liệu gốc | `docs: align project planning documents` |

**Hoàn thành khi:** nhóm phân biệt được yêu cầu bắt buộc và mở rộng; chốt sample kiểm thử và các hợp đồng cần cho phần code tiếp theo. Export và contract metadata đã được xác định; provider, ngân sách, deadline và benchmark vẫn cần kiểm tra, nên chưa đánh dấu toàn bộ P00 hoàn thành. Blocker provider phải được giải quyết trước P03.

### P01 — Hoàn thiện và xác minh bộ khung ứng dụng

**Phụ thuộc:** P00. **Nhóm A:** ứng dụng (01–03). **Nhóm B:** nền tảng kiểm tra (04–06).

| Task   | Vai trò | Phần việc / đầu ra                                                                                                                | Commit gợi ý                                 |
| ------ | ------- | --------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------- |
| P01-01 | BE      | NestJS, `/health`, `.env.example`, `.gitignore` đã có; kiểm tra cấu hình và bổ sung phần còn thiếu                                | `chore(api): verify backend configuration`   |
| P01-02 | FE      | Next.js đã có trang mẫu; thay nội dung mẫu bằng layout ứng dụng tối thiểu                                                         | `feat(web): add meeting application shell`   |
| P01-03 | AI      | Định nghĩa type TypeScript và hàm chuyển response ASR về schema chung; fixture segment, chưa cần nhiều provider              | `feat(asr): define transcript normalization` |
| P01-04 | BE      | Prisma client và PostgreSQL Compose đã có; xác minh kết nối và bổ sung migration khởi tạo. Participants thuộc P02-01              | `chore(db): verify initial database setup`   |
| P01-05 | FE      | API client và trạng thái loading/error; gọi `/health` thật từ web 3000 sang API 3001 qua CORS/proxy được cấu hình                 | `feat(web): connect backend health endpoint` |
| P01-06 | BE      | Chạy build/lint/typecheck có sẵn; thêm smoke test và CI tối thiểu. Đã có test:audio; chưa có CI hoặc suite tích hợp toàn ứng dụng | `ci: add application smoke checks`           |

**Hoàn thành khi:** frontend gọi được backend; database khởi tạo được; người khác chạy local theo README. Không cần tạo sẵn các thư mục chưa dùng.

### P02 — Tạo meeting và upload audio

**Phụ thuộc:** P01. **Nhóm A:** metadata (01–03). **Nhóm B:** upload (04–06).

| Task | Vai trò | Phần việc / đầu ra | Commit gợi ý |
|---|---|---|---|
| P02-01 | BE | API tạo/lấy meeting, title, anchor date và participants; validation | `feat(meetings): add meeting metadata API` |
| P02-02 | FE | Form tạo meeting, validate và điều hướng tới trang chi tiết | `feat(meetings): add meeting creation form` |
| P02-03 | AI | Dùng FFprobe/FFmpeg đọc duration, codec và kiểm tra audio giải mã được | `feat(audio): inspect audio metadata` |
| P02-04 | BE | Upload multipart WAV/MP3/M4A/WebM tối đa 100 MB, kiểm tra file rỗng/MIME/dung lượng và storage path | `feat(audio): implement validated audio upload` |
| P02-05 | FE | Chọn/kéo thả file tối đa 100 MB, hiển thị metadata và lỗi upload | `feat(audio): add meeting audio uploader` |
| P02-06 | BE | Kiểm tra tạo meeting → upload → reload; file lỗi và ID không hợp lệ | `test(audio): cover meeting upload integration` |

**Hoàn thành khi:** tạo meeting và upload cả bốn định dạng tới 100 MB; reload còn metadata/audio; file quá cỡ hoặc hỏng bị từ chối rõ lý do. Storage không cho phép đọc/ghi ra ngoài thư mục audio.

### P03 — Luồng AI đầu tiên chạy thật

**Phụ thuộc:** P02. **Nhóm A:** transcription (01–03). **Nhóm B:** biên bản ban đầu (04–06).

| Task   | Vai trò | Phần việc / đầu ra                                                                           | Commit gợi ý                                          |
| ------ | ------- | -------------------------------------------------------------------------------------------- | ----------------------------------------------------- |
| P03-01 | BE      | API bắt đầu xử lý nền, lấy job status, lưu trạng thái và lỗi; chặn chạy trùng đang active    | `feat(jobs): add background processing status`        |
| P03-02 | AI      | Tích hợp diarization cho audio ngắn; lấy segment timestamps, timeout và mã lỗi provider     | `feat(asr): transcribe audio with segment timestamps`    |
| P03-03 | BE      | Lưu và trả transcript segments, kiểm tra timestamp trong duration                      | `feat(transcript): persist timestamped transcription` |
| P03-04 | AI      | LLM tạo Summary và Action Items tối giản; validate JSON, giữ source segment và field chưa rõ | `feat(extraction): add initial summary and actions`   |
| P03-05 | FE      | Hiển thị job status, transcript và summary/actions đơn giản; xử lý empty/error               | `feat(web): display initial meeting results`          |
| P03-06 | BE      | Nối pipeline thật, lưu artifacts và kiểm tra upload → ASR → LLM → reload kết quả             | `test(pipeline): verify initial live meeting flow`    |

**Hoàn thành khi — M1:** một audio ngắn đi qua **provider ASR và LLM thật**, xem được transcript cùng summary/actions. Lưu model/config, lỗi và kết quả kiểm tra; không dùng mock để kết luận tích hợp thật thành công. Speaker tự động và biên bản đủ bốn module hoàn thiện ở phase sau.

### P04 — Phát lại audio và chuẩn hóa

**Phụ thuộc:** P02; có thể làm song song P03. Audio chỉ được đưa vào qua upload file có sẵn. **Nhóm A:** playback (01–03). **Nhóm B:** chuẩn hóa và kiểm tra (04–06).

| Task | Vai trò | Phần việc / đầu ra | Commit gợi ý |
|---|---|---|---|
| P04-01 | BE | Phục vụ audio đã upload đúng meeting, content type và byte-range để seek trên trình duyệt | `feat(audio): support meeting audio playback` |
| P04-02 | FE | Thêm audio player và seek tới nguồn khi người dùng chọn timestamp trong transcript | `feat(transcript): add timestamp audio playback` |
| P04-03 | FE | Hiển thị trạng thái tải, file không phát được và lỗi audio player | `feat(audio): handle playback states and errors` |
| P04-04 | AI | Chuẩn hóa audio đã upload khi cần; giữ thời lượng/mốc thời gian và dọn file tạm | `feat(audio): normalize uploaded audio safely` |
| P04-05 | BE | Kiểm tra quyền truy cập audio theo meeting và hỗ trợ seek/range ổn định | `test(audio): verify protected playback and seeking` |
| P04-06 | FE | Kiểm tra upload → xử lý → phát lại và seek từ transcript trên trình duyệt mục tiêu | `test(audio): verify uploaded audio playback workflow` |

**Hoàn thành khi:** audio đã upload nghe lại được trong meeting, timestamp transcript seek đúng vị trí và định dạng cần chuẩn hóa vẫn giữ được mốc thời gian.

### P05 — File dài và job ổn định

**Phụ thuộc:** P03; kiểm tra playback sau P04. **Nhóm A:** audio dài (01–03). **Nhóm B:** lỗi/retry (04–06).

| Task | Vai trò | Phần việc / đầu ra | Commit gợi ý |
|---|---|---|---|
| P05-01 | AI | Encode toàn bộ audio thành MP3; kiểm tra giới hạn provider sau encode | `feat(asr): split oversized audio uploads` |
| P05-02 | AI | Ánh xạ timestamp segment về audio gốc, kiểm tra offset MP4 | `feat(asr): stitch chunk transcripts and timestamps` |
| P05-03 | BE | Gắn tiến độ theo stage vào job; lưu checkpoint response an toàn | `feat(jobs): track chunk processing progress` |
| P05-04 | BE | Retry/backoff có giới hạn, idempotency và trạng thái job khi worker restart; chọn queue riêng nếu cần | `feat(jobs): handle retries and interrupted workers` |
| P05-05 | FE | Hiển thị tiến độ/lỗi, cho retry phù hợp và tránh bấm xử lý liên tục | `feat(web): add processing recovery controls` |
| P05-06 | AI | Kiểm tra thời lượng, giới hạn bytes, offset segment và seek | `test(asr): verify long audio stitching` |

**Hoàn thành khi:** file nguồn lớn được nén thành một request trong giới hạn provider hoặc trả lỗi rõ; retry dùng checkpoint. Phân biệt lỗi quota/provider với lỗi hệ thống, không báo thành công khi thiếu response.

### P06 — Speaker attribution và sửa nhãn

**Phụ thuộc:** P03; dùng output P05 khi audio dài. **Nhóm A:** suy luận nhãn (01–03). **Nhóm B:** hiển thị/sửa nhãn (04–06).

| Task   | Vai trò | Phần việc / đầu ra                                                                        | Commit gợi ý                                            |
| ------ | ------- | ----------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| P06-01 | AI      | Tích hợp phương án speaker attribution đã chốt, ví dụ diarization dựa trên audio          | `feat(diarization): detect speaker turns`               |
| P06-02 | AI      | Align speaker turns với transcript; speaker ID nhất quán qua chunk, xử lý overlap/unknown | `feat(diarization): align transcript speaker labels`    |
| P06-03 | BE      | Lưu speaker và mapping participant; API validate speaker thuộc meeting                    | `feat(speakers): persist meeting speaker mapping`       |
| P06-04 | FE      | Hiển thị speaker trên transcript, màu và nhãn unknown nhất quán                           | `feat(transcript): display attributed speakers`         |
| P06-05 | FE      | Đổi tên/gán Speaker 1 sang participant, lưu qua API và reload                             | `feat(speakers): add speaker mapping editor`            |
| P06-06 | AI      | Kiểm tra audio 2–3 người, overlap và audio dài; ghi lỗi gán nhãn trước/sau sửa thủ công | `test(diarization): evaluate speaker attribution cases` |

**Hoàn thành khi:** có output attribution tự động trên audio kiểm thử, có thể sửa nhãn; báo riêng lỗi tự động và kết quả sau sửa. Chưa đủ chất lượng thì ghi giới hạn/blocker, không đổi nhãn “fallback thủ công” thành tính năng tự động hoàn thành.

### P07 — Hoàn thiện trích xuất bốn module

**Phụ thuộc:** P03; chạy lại với speaker sau P06. **Nhóm công việc A:** schema/nội dung (01–03). **Nhóm công việc B:** validation/bằng chứng (04–06). LLM-06.2 phụ thuộc bản sửa đổi kiến trúc và Contract v1 ở LLM-06.1. [Roadmap LLM-06](llm/report/llm-06/llm-06-implementation-roadmap.md)

| Task   | Vai trò | Phần việc / đầu ra                                                                            | Commit gợi ý                                              |
| ------ | ------- | --------------------------------------------------------------------------------------------- | --------------------------------------------------------- |
| P07-01 | BE      | Hoàn thiện schema/persistence Backend cho bốn module và API đọc artifacts theo Contract v1 | `feat(minutes): complete four module schemas`              |
| P07-02 | AI      | LLM-06.2 thực hiện Grouped 1+3. Group A trích Action Items. Group B trích subset được yêu cầu của Summary, Decision Log và Open Issues. | `feat(extraction): implement grouped extraction` |
| P07-03 | AI      | LLM-06.2 chuẩn hóa nguồn, bỏ mục thiếu nội dung hoặc nguồn hợp lệ, loại bản trùng chính xác, gắn cảnh báo review và dựng draft theo Contract v1. | `feat(extraction): build draft from cleaned candidates` |
| P07-04 | AI      | Deferred — Post-MVP: Follow-ups và Timeline, giữ raw temporal expression và nguồn | `feat(extraction): add followups and timeline events`     |
| P07-05 | BE      | Backend validate response Contract v1, ràng buộc meeting/revision và evidence refs trước khi lưu, và thực hiện bounded job retry theo error/retryability policy của Contract v1. Backend không tự sửa artifact hoặc tạo dữ liệu thiếu căn cứ. | `feat(minutes): validate extracted artifacts and sources` |
| P07-06 | AI      | LLM-06.3 đã hoàn tất báo cáo kỹ thuật và chất lượng V4 theo D06. [Báo cáo cuối](llm/report/llm-06/report/llm-06.3.3.md). Tích hợp staging và phê duyệt kích hoạt còn chờ. | `test(extraction): verify four module business outputs` |

**Hoàn thành khi — M2.** API hỗ trợ đủ bốn module MVP theo Contract v1 đã sửa đổi. Slot không được yêu cầu giữ `null`, gồm hai slot Post-MVP. Preflight từ chối capability chưa hỗ trợ. List đã chạy thành công có thể trả `[]` sau cleanup. LLM trích xuất, Python hậu xử lý xác định và dựng bản nháp có nguồn, con người review và hoàn thiện biên bản. Cảnh báo review đi cùng mục còn hợp lệ. Chỉ từ chối request khi lỗi kỹ thuật ngăn dựng response hợp lệ, gồm lỗi group bắt buộc hoặc không dựng được Summary đã yêu cầu. Nghiệm thu LLM-06.3 và phê duyệt riêng là điều kiện kích hoạt bốn module. [Contract v1](llm/llm-service-contract.md)

### P08 — Chuẩn hóa deadline Action Items

**Phụ thuộc:** P07. **Nhóm A:** quy tắc thời gian (01–03). **Nhóm B:** kiểm tra/tích hợp (04–06). [Temporal Policy v2](llm/spec/temporal-resolution-v1.md) là nguồn quy tắc lịch; tích hợp LLM theo [roadmap LLM-05.3](llm/report/llm-05/llm-05-implementation-roadmap.md#7-llm-053--complete-group-b--shared-temporal-integration).

| Task   | Vai trò | Phần việc / đầu ra                                                                                     | Commit gợi ý                                               |
| ------ | ------- | ------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------- |
| P08-01 | AI      | Quy tắc anchor date/timezone, thứ trong tuần, tuần sau và cuối tháng; phân biệt ngày với khoảng ngày   | `feat(temporal): define relative date resolution rules`    |
| P08-02 | AI      | LLM-05.3: tích hợp/kiểm tra TemporalResolver v2 cho Action Items; adapter Follow-ups/Timeline deferred Post-MVP | `feat(temporal): resolve meeting relative dates`           |
| P08-03 | BE      | Lưu kết quả temporal của Action Items theo schema đã thống nhất              | `feat(temporal): persist resolved action deadlines`             |
| P08-04 | AI      | Giữ canonical temporal regression theo Temporal Policy v2; kiểm tra Action integration; phần Follow-up N09/X13 deferred Post-MVP, không tính là đã đạt | `test(temporal): cover calendar boundaries and ambiguity`  |
| P08-05 | FE      | Deferred — Post-MVP: Project Timeline theo thứ tự ngày; không ảnh hưởng transcript/source timeline                        | `feat(timeline): display resolved meeting milestones`      |
| P08-06 | BE      | Kiểm tra thay anchor date phải yêu cầu tính lại/kết quả cũ được đánh dấu; đảm bảo kết quả deadline Action Items nhất quán với anchor date/revision | `test(temporal): verify action deadline consistency` |

**Hoàn thành khi:** ngày rõ ràng được tính đúng từ ngày họp; không dùng ngày chạy máy thay anchor date. Mốc mơ hồ giữ nguyên thông tin để người dùng xác nhận.

### P09 — Giao diện biên bản và truy nguồn

**Phụ thuộc:** P04, P06, P07, P08; UI có thể dựng trước bằng fixture. **Nhóm A:** bốn block (01–03). **Nhóm B:** tra cứu nguồn (04–06).

| Task   | Vai trò | Phần việc / đầu ra                                                                     | Commit gợi ý                                           |
| ------ | ------- | -------------------------------------------------------------------------------------- | ------------------------------------------------------ |
| P09-01 | FE      | Meeting summary và Action Items: task, checkbox/trạng thái, owner, deadline            | `feat(minutes): render summary and action items`       |
| P09-02 | FE      | Decision Log và Open Issues cards; rationale, source, empty states          | `feat(minutes): render decisions and issues` |
| P09-03 | FE      | Tích hợp bốn block biên bản và thống nhất loading/error/needs_review; Project Timeline deferred Post-MVP | `feat(minutes): assemble complete meeting document`    |
| P09-04 | FE      | Transcript inspector có speaker, tìm kiếm/highlight và click segment để nghe           | `feat(transcript): add searchable audio transcript`    |
| P09-05 | FE      | Click evidence của artifact → seek audio gốc và highlight segment nguồn                | `feat(minutes): link artifacts to source audio`        |
| P09-06 | BE      | Kiểm tra response nguồn, ID sai/khác meeting và nội dung frontend đọc đúng schema      | `test(minutes): verify document source navigation`     |

**Hoàn thành khi — M3:** xem đủ bốn block trên dữ liệu thật; từ action/decision/issue nghe lại đúng nguồn. Click-to-play trỏ vào timestamp của file nguồn.

### P10 — Export và review cơ bản

**Phụ thuộc:** P09. **Nhóm A:** export bắt buộc (01–03). **Nhóm B:** cải thiện review (04–06, phần bổ sung).

| Task   | Vai trò | Phần việc / đầu ra                                                                                              | Commit gợi ý                                          |
| ------ | ------- | --------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------- |
| P10-01 | BE      | Sinh Markdown đủ bốn module từ dữ liệu đang hiển thị; download JSON/HTML/PDF là task mở rộng khi nhóm chọn thêm | `feat(export): generate meeting document downloads`   |
| P10-02 | FE      | Download Markdown và copy quick summary; lỗi download/clipboard rõ ràng                                         | `feat(export): add download and summary copy actions` |
| P10-03 | BE      | Kiểm tra export tiếng Việt, ngày tháng, speaker/source, module rỗng và nội dung mới nhất                        | `test(export): verify meeting document content`       |
| P10-04 | BE      | API sửa text/speaker và artifacts cơ bản; giữ bản gốc, đánh dấu kết quả phụ thuộc cũ khi sửa transcript         | `feat(review): save corrected meeting content`        |
| P10-05 | FE      | Form edit/save/cancel, yêu cầu xác nhận trước khi regenerate nội dung đã sửa                                    | `feat(review): add meeting correction controls`       |
| P10-06 | FE      | Kiểm tra sửa → reload → export; không ghi đè âm thầm, timestamp từ gốc không giả lập alignment sau sửa text     | `test(review): verify corrected content persistence`  |

**Hoàn thành khi — M4:** Markdown/copy hoạt động; nếu triển khai review thì export đúng phiên bản đã lưu. PDF, audit history và chỉnh sửa đồng thời chỉ thêm sau khi nhóm nhận task riêng; không chặn MVP đã chốt.

### P11 — Kiểm thử tổng thể và bàn giao

**Phụ thuộc:** P03–P10; review bổ sung được ghi rõ nếu chưa làm. **Nhóm A:** chất lượng (01–03). **Nhóm B:** tái lập/demo (04–06).

| Task | Vai trò | Phần việc / đầu ra | Commit gợi ý |
|---|---|---|---|
| P11-01 | AI | Báo cáo WER/CER, lỗi speaker, kết quả trích xuất bốn module và temporal trên bộ kiểm thử đã chốt | `docs(ai): report meeting pipeline evaluation` |
| P11-02 | BE | Test file hỏng, ID sai, provider timeout/quota, JSON lỗi, retry và dọn file tạm | `test(api): cover processing failure scenarios` |
| P11-03 | FE | E2E tự động dùng mock ổn định cho UI; ghi rõ phần mock trong kết quả | `test(e2e): cover meeting UI workflow` |
| P11-04 | BE | Tài liệu/lệnh setup từ môi trường sạch, biến môi trường, database/worker; Compose nếu stack cần | `chore(dev): finalize reproducible local setup` |
| P11-05 | AI | Chạy E2E provider thật: upload → ASR → speaker → bốn module → source playback → export; lưu bằng chứng | `docs(test): record live pipeline acceptance results` |
| P11-06 | FE | README, ảnh/video, demo script, giới hạn và release checklist; tổng hợp commit/PR liên quan | `docs: prepare meeting assistant handoff` |

**Hoàn thành khi — M5:** người khác setup và chạy lại được; có bằng chứng provider thật và đủ tính năng bắt buộc. Test mock xanh không thay thế nghiệm thu thật. Chỉ tạo release sau review nhóm; roadmap không xác nhận dự án đã hoàn thành.

## 5. Thứ tự triển khai và chia PR

```mermaid
flowchart LR
    P00["P00 Scope"] --> P01["P01 Skeleton"]
    P01 --> P02["P02 Upload"]
    P02 --> P03["P03 Live AI flow"]
    P02 --> P04["P04 Audio Playback"]
    P03 --> P05["P05 Long audio and jobs"]
    P05 --> P06["P06 Speakers"]
    P03 --> P07["P07 Four modules"]
    P07 --> P08["P08 Dates"]
    P04 --> P09["P09 UI and sources"]
    P06 --> P09
    P08 --> P09
    P09 --> P10["P10 Export and review"]
    P10 --> P11["P11 Acceptance"]
```

- P04 có thể song song P03; P06 có thể thử trên audio ngắn từ P03, rồi kiểm tra file dài sau P05; P07 có thể dùng transcript chuẩn trước khi diarization xong.
- FE dùng fixture theo contract trong lúc BE/AI đang làm. Đến checkpoint tích hợp phải thay fixture bằng API thật và kiểm tra lại.
- Mỗi PR nên gom task cùng đầu ra. Ví dụ `P02-01 + P02-02` cho tạo meeting; `P02-03 + P02-04 + P02-05 + P02-06` có thể chia thành PR upload backend và PR upload UI theo độ lớn thực tế.
- Không mở một PR quá lớn cho cả phase nếu nhiều phần độc lập; cũng không tách riêng code và test cần thiết chỉ để tăng commit.
- Khi deadline ngắn, ưu tiên hoàn thành yêu cầu gốc; dời review/audit mở rộng và hiệu ứng UI trước. Bản chỉ có upload, summary/actions hoặc gán speaker hoàn toàn thủ công là **demo từng phần**, chưa phải MVP đầy đủ. Không mặc định có bản 8 tuần đạt tất cả yêu cầu.

## 6. Issue → Branch → Commit → PR

Workflow thông thường theo `CONTRIBUTING.md`: tạo branch từ `develop`, PR về `develop`, áp dụng Code Review Rules và Squash and Merge. Release dùng PR `develop → main` theo đồng thuận của nhóm. Không push trực tiếp lên `main`/`develop`.

Ví dụ task P02-04, nếu chưa có Issue:

```bash
git switch develop
git pull --ff-only origin develop
git switch -c feature/audio-upload-api

# Hoàn thành upload và test liên quan
git add apps/api/src
git diff --cached
git commit -m "feat(audio): implement validated audio upload"
git push -u origin feature/audio-upload-api

# Mở PR vào develop, ghi task P02-04 và kết quả kiểm tra
```

Nếu có Issue thật, branch phải chứa số Issue theo quy định repo, ví dụ `feature/12-audio-upload-api` khi Issue #12 tồn tại. Không dùng số task P02-04 thay cho số Issue GitHub. Commit bằng tiếng Anh theo Conventional Commits.

**Mẫu Issue ngắn:**

```md
Task: Pxx-yy — [tên task]
Owner: [thành viên]
Depends on: [task/PR cần có trước]
Output: [API, màn hình hoặc artifact cụ thể]
Acceptance: [cách kiểm tra và kết quả mong đợi]
Commit/PR: [link khi có]
```

**Trước khi merge:** kiểm tra đúng scope, test liên quan, docs/schema đồng bộ, không có secrets/audio riêng tư. Theo [Code Review Rules](../CONTRIBUTING.md#6-code-review-rules), tác giả phải self-review, xử lý comment quan trọng, giải quyết merge conflicts và bảo đảm required CI checks đã pass nếu có cấu hình CI. Nếu chưa có CI, tác giả phải chạy tests liên quan và ghi kết quả trong PR. Approval từ thành viên khác là tùy chọn. Tác giả không được tự approve. AI có thể hỗ trợ review, còn trách nhiệm self-review thuộc về tác giả. AI không tự approve. Không cần tạo Issue cho từng commit nếu một Issue bao trùm một đầu ra logic.

Squash merge có thể gộp nhiều commit thành một commit trên `develop`; lưu link PR và commit của task để theo dõi tiến độ, không đánh giá tiến độ chỉ bằng số commit trên nhánh đích.

## 7. Kiểm tra tối thiểu trước khi đánh dấu hoàn thành

| Phần | Cách kiểm tra | Phase |
|---|---|---|
| Metadata/upload | Thiếu ngày/title, đủ bốn định dạng, file rỗng/MIME sai, reload | P02 |
| ASR | Segment timestamp có thứ tự, trong duration; lỗi provider rõ ràng | P03 |
| Audio playback | Audio đã upload phát được, transcript seek đúng timestamp và có lỗi trạng thái rõ | P04 |
| Audio/job | Dung lượng MP3, source offset, retry/restart, không lưu trùng | P05 |
| Speaker | 2–3 người, overlap, ID speaker trong file, unknown; tách kết quả tự động và sửa tay | P06 |
| Extraction | Đủ bốn module MVP theo Contract v1 sáu slots; decision khác proposal; issue còn tồn đọng; owner/deadline không bị bịa | P07 |
| Temporal | Ngày đúng từ anchor, qua tháng/năm; câu mơ hồ không bị ép thành ngày | P08 |
| Nguồn | Item tham chiếu đúng segment cùng meeting và seek đúng audio gốc | P09 |
| Export/review | Đủ module, đúng tiếng Việt/ngày và dữ liệu mới nhất; sửa được lưu nếu có review | P10 |
| Nghiệm thu | UI E2E mock và E2E provider thật có kết quả tách biệt; chạy lại từ setup sạch | P11 |

Đánh giá AI dùng audio/transcript/artifacts có đáp án đối chiếu; ghi model/config, cách chuẩn hóa tiếng Việt, thời gian xử lý và số lần lỗi/retry. Báo WER/CER cho ASR; tỷ lệ gán speaker đúng trên đoạn gán nhãn; precision/recall item trích xuất và độ đúng owner/deadline/nguồn; độ đúng ngày trên case có ngày rõ. Chốt ngưỡng sau baseline với nhóm, giữ bộ nghiệm thu riêng với mẫu dùng chỉnh prompt; không lấy một audio demo làm kết luận chất lượng chung.

## 8. Theo dõi tiến độ và bước tiếp theo

| Milestone | Kết quả kiểm chứng                                           | Phase |
| --------- | ------------------------------------------------------------ | ----- |
| M1        | Audio ngắn → transcript + summary/actions bằng provider thật | P03   |
| M2        | API trả bản nháp bốn module theo Contract v1, có validation, nguồn và review flags. Kích hoạt sau LLM-06.3 và phê duyệt riêng. | P07 |
| M3        | Biên bản đủ bốn block, speaker, ngày và click-to-play        | P09   |
| M4        | Export đủ phạm vi; review cơ bản nếu nhóm nhận triển khai    | P10   |
| M5        | Setup lại được, kiểm thử tổng thể và demo có bằng chứng      | P11   |

Trước mỗi đợt làm việc: chọn phase/task sẵn sàng, gán owner và hạn dự kiến, tạo Issues cần thiết. Cuối đợt: ghi task đã xong, link commit/PR, kết quả kiểm tra và blocker; chọn đầu ra tiếp theo. Không đánh dấu task đã xong chỉ vì đã push file hoặc có scaffold.

**Việc tiếp theo của audio:** review kết quả/giới hạn tại [Audio validation](audio/audio-validation.md), bàn giao HTTP contract từ service độc lập `apps/audio` cho App/LLM. Không đánh dấu milestone M1/M3 toàn hệ thống hoàn thành khi chưa tích hợp App/LLM và kiểm tra seek/UI thật.

**App khi tích hợp:** dùng contract create/detail đã chốt để làm P02-01 sau khi xác minh setup và các phần P01 còn thiếu. Song song hoàn tất deadline/nhân lực, khả năng sử dụng model transcription/diarization và bộ audio kiểm thử của P00. Giữ mục tiêu P03 chạy thật sớm; chưa mở rộng sang list/update/delete meeting, PDF hoặc audit.
