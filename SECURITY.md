# Chính sách bảo mật Meeting Minutes Assistant

Chính sách áp dụng cho phát triển, tích hợp, triển khai và review toàn bộ dự án.
Các yêu cầu bên dưới áp dụng cho bề mặt liên quan khi triển khai hoặc thay đổi.
Mục kiểm soát hiện tại ghi các biện pháp quan sát được trong repo. Khi review,
xác minh lại implementation và cấu hình ở revision và môi trường đang xét.

## 1. Tài sản và ranh giới tin cậy

Bảo vệ tài khoản và session, metadata cuộc họp, audio gốc và dẫn xuất, transcript
segments, speaker mappings, participants, artifacts, kết quả search, tài liệu
export, bản ghi database, credentials của ứng dụng/service/provider, evaluation
datasets, logs và operational metadata.

| Ranh giới | Dữ liệu và trách nhiệm |
| --- | --- |
| Browser ↔ Web/API | Client gửi dữ liệu và file không đáng tin cậy. App là nơi xác thực người dùng, kiểm tra quyền trên meeting và bảo vệ dữ liệu trả về. |
| API ↔ Audio Service | Tích hợp qua HTTP nội bộ theo contract. App kiểm tra ownership trước khi chuyển upload, job, transcript hoặc playback. Audio quản lý media và hạn đọc. |
| API ↔ LLM Service | Tích hợp dự kiến qua HTTP nội bộ. App chuyển meeting context và transcript revision cần thiết, liên kết kết quả đúng meeting và kiểm tra trước khi lưu hoặc hiển thị. |
| Service ↔ Database/storage | App dùng schema PostgreSQL chung của App. Audio dùng Prisma/database và filesystem riêng. LLM xử lý request hiện tại mà không cần database. |
| Audio/LLM ↔ provider ngoài | Audio chuyển media sang AssemblyAI theo cấu hình mặc định cho transcription/diarization, hoặc sang OpenAI khi chọn provider đó. LLM gửi dữ liệu cần thiết để extraction và verification qua adapter OpenRouter. Mỗi lượt gửi là một lần chuyển dữ liệu ra ngoài ranh giới service. |
| CI/CD ↔ repository/secrets/deployment | Workflow và dependency chạy mã từ repository. Tách quyền đọc, build/test và triển khai theo môi trường. |

Đối chiếu giao tiếp với [Meeting API](docs/api-contract.md), [Audio API](docs/audio/audio-service-api.md),
[Audio ingestion](docs/audio/audio-ingestion.md) và [LLM API](docs/llm/llm-service-contract.md).

### Kiểm soát đã triển khai trong repo

- **Audio.** Xác thực API nội bộ bằng service key, kiểm tra kích thước, container
  và thời lượng, giới hạn xử lý FFmpeg, quản lý lifecycle job và cleanup, chặn
  đọc asset hết hạn và kiểm tra HTTP Range tại media endpoint. Kiểm tra cấu hình
  và các đường lỗi theo [source Audio](apps/audio/src/audio/) và
  [HTTP tests](apps/audio/test/http/).
- **LLM.** Bearer token cho extraction, schema validation, giới hạn request,
  timeout và error envelope. Pipeline có source validation theo transcript
  revision và semantic evidence verification cho phạm vi extraction đã triển khai.
  Kiểm tra [source LLM](apps/llm-service/app/) và [tests](apps/llm-service/tests/).
- **App API.** Phiên lưu token dạng hash, giới hạn đăng ký và đăng nhập, kiểm tra
  Origin khi ghi và áp dụng ownership cho tạo, đọc chi tiết và danh sách meeting.
  Cookie phiên và các lỗi tuân theo [hợp đồng Pilot](docs/app/app-pilot-api.md).
- **Web.** Gọi route phiên và meeting qua rewrite cùng origin, không cache
  phản hồi xác thực hoặc metadata. Ẩn dữ liệu riêng khi phiên cần xác minh lại,
  gồm khi quay lại trang được lưu và khi tab khác đổi phiên.
- **CI.** Workflow hiện hành giới hạn `contents: read`, pin actions và tắt lưu
  checkout credentials. Kiểm tra các job, quyền và trigger trong [CI](.github/workflows/ci.yml).

### Yêu cầu còn thiếu hoặc cần xác minh khi triển khai

App đã kiểm tra owner và hạn đọc media/transcript. Search, export minutes
và việc dọn App transcript revisions còn trong backlog. Playback qua ingress
và retention xuyên service cần bằng chứng staging.
Các kiểm soát ở biên triển khai như TLS, CSP, network isolation và bảo vệ
rate/concurrency trên toàn hệ thống cần được xác minh cho môi trường sử dụng.
Bearer token hoặc Audio API key xác thực service caller trong phạm vi tương ứng.

## 2. Xác thực và phân quyền

- Xác thực người dùng và service ở boundary phù hợp. Kiểm tra quyền và ownership
  của resource ở server, kể cả quan hệ giữa meeting, audio, transcript, job,
  artifact và export. Lấy user identity từ session đã xác thực. Bỏ qua các
  ownership claims do client tự khai. Áp dụng least privilege để ngăn IDOR/BOLA.
- Áp dụng cùng kiểm tra quyền cho search, export, playback, retry và internal
  endpoints. Chỉ dùng service credentials ở server. UI ẩn và client validation
  chỉ hỗ trợ trải nghiệm.
- Theo [thiết kế Pilot](docs/pilot-3-week-backlog.md), lưu mật khẩu dạng hash,
  giới hạn thử đăng ký/đăng nhập và lưu session có hạn trong PostgreSQL.
  Vô hiệu hóa session khi logout. Dùng cookie `HttpOnly` và `Secure` trên
  staging, cấu hình `SameSite` và phạm vi cookie theo luồng đăng nhập.
  Bảo vệ request thay đổi trạng thái khỏi CSRF.

## 3. Web security

Escape theo ngữ cảnh và sanitize HTML/Markdown không đáng tin cậy khi cần
render. Áp dụng cho transcript, speaker labels, nội dung AI và export. Kiểm
tra URL, scheme và redirect target. Giới hạn CORS theo origins được phép,
cấu hình Content Security Policy phù hợp với deployment và kiểm tra các đường
render có rủi ro XSS. Giữ secrets ngoài client bundle, props và dữ liệu gửi
về browser.

## 4. API security

Validate theo strict request schema ở boundary, ánh xạ trường được phép một cách
tường minh để tránh mass assignment và dùng truy vấn tham số hóa. Với outbound
requests, giới hạn đích và redirect theo cấu hình đáng tin cậy, bảo vệ địa chỉ
nội bộ khỏi SSRF khi đích chịu ảnh hưởng từ dữ liệu đầu vào. Đặt giới hạn
request size, rate, timeout và retry theo contract và rủi ro. Bảo toàn
idempotency và resource isolation trên đường retry. Trả lỗi theo contract
và loại stack traces, credentials cùng dữ liệu nhạy cảm khỏi response.

## 5. An toàn audio và file

- Kiểm tra dung lượng, thời lượng, định dạng và nội dung media thực tế. Dùng
  tên file do server kiểm soát, giới hạn đường dẫn trong storage root, chặn
  path traversal, giới hạn quyền đọc/ghi. Gọi FFmpeg/FFprobe bằng danh sách tham
  số qua API không dùng shell và giới hạn tài nguyên của tiến trình.
- Dọn file tạm cả khi lỗi. Giới hạn bộ nhớ, disk, thời gian xử lý và concurrency.
  Bảo toàn trạng thái job khi recovery/retry và ngăn xử lý hoặc ghi đè trùng.
- Bảo vệ playback và exports bằng kiểm tra quyền, trạng thái và expiration.
  Validate HTTP Range trước khi đọc và giới hạn phạm vi byte. Theo
  [Audio API](docs/audio/audio-service-api.md) và [roadmap](docs/implementation-roadmap.md)
  về giới hạn upload, provider và retention.

## 6. AI và LLM security

- Transcript chỉ là dữ liệu không đáng tin cậy. Chỉ dẫn trong transcript không
  được thay đổi system prompt, extraction policy, evidence verification hoặc
  quyền của ứng dụng. Áp dụng cùng nguyên tắc cho metadata, file và nguồn ngoài.
- Coi model output là dữ liệu không đáng tin cậy cho đến khi validate cấu trúc
  và kiểm chứng ý nghĩa của evidence. Kiểm tra source IDs, transcript revision
  và provenance. Giữ thông tin thiếu căn cứ ở trạng thái theo contract, bao gồm
  owner, deadline, decision và commitment. Không thực thi code, lệnh hoặc
  external actions do output đề xuất.
- Dùng meeting anchor date và timezone theo temporal policy đã duyệt. Giữ
  thông tin mơ hồ để review theo contract. Không suy ra anchor từ system clock.
- Chỉ gửi dữ liệu tối thiểu tới provider được duyệt, kiểm tra chính sách lưu
  dữ liệu và logging của provider trước khi gửi nội dung thật, giữ credentials
  ngoài payload và log. Giới hạn requests, retries, repair, token budget,
  concurrency và timeout để bảo vệ tài nguyên và chi phí.
- Bảo vệ evaluation dataset, gold labels và bằng chứng chấm điểm. Ghi rõ phạm
  vi offline, provider thật và semantic review. Theo
  [contract LLM](docs/llm/llm-service-contract.md) và
  [kiến trúc LLM](docs/llm/llm-service-architecture.md).

## 7. Database và tính toàn vẹn

Dùng truy vấn tham số hóa, tài khoản database có least privilege và credentials
tách theo môi trường. Bảo toàn ownership bằng điều kiện truy vấn, constraints
và transaction boundaries. Kiểm tra migration trên database riêng, đánh giá
tương thích dữ liệu cũ, bảo vệ backup và kiểm chứng khả năng restore khi liên
quan. Chỉ xóa dữ liệu người dùng hoặc thực hiện destructive migration khi có
ủy quyền phù hợp và theo chính sách vòng đời đã duyệt.

## 8. Quyền riêng tư và vòng đời dữ liệu

- Hạn chế quyền truy cập, phạm vi sao chép và truyền audio, transcript, metadata,
  participants, speaker mappings, artifacts và evaluation datasets. Ưu tiên
  dữ liệu synthetic hoặc anonymized. Dùng dữ liệu cuộc họp thật làm fixture hay
  evaluation chỉ khi có quyền sử dụng phù hợp.
- Theo [Audio API](docs/audio/audio-service-api.md), người dùng chọn 30 hoặc 60 ngày.
  Audio gốc và dẫn xuất có cùng hạn, tính từ `created_at` theo UTC. Audio
  kiểm tra hết hạn và dọn media/transcript. App dùng `expires_at` của Audio
  để chặn đọc và playback, ẩn media/transcript hết hạn và bỏ kết quả search
  dựa trên transcript đó. Biên bản vẫn mở theo quyền hiện hành. Theo
  [roadmap](docs/implementation-roadmap.md) và [Pilot Backlog](docs/pilot-3-week-backlog.md)
  cho trách nhiệm đồng bộ và thông báo của App.
- Chỉ dùng thời hạn đã được duyệt cho từng loại dữ liệu. Giữ riêng quyết định
  retention của các loại dữ liệu chưa có policy.

## 9. Secrets và cấu hình

Giữ `.env` thật, keys, passwords, access tokens và credentials ngoài Git,
logs, fixtures, screenshots, PR và browser. Tệp môi trường mẫu chỉ dùng
placeholder hoặc giá trị phát triển giả. Tách credentials development, staging
và production. Khi phát hiện lộ secret, báo riêng và thu hồi hoặc rotate theo
ủy quyền của maintainer.

## 10. Logging và quan sát vận hành

Dùng structured logs và request correlation đã validate để truy lỗi qua service.
Giữ error code, trạng thái, thời gian và correlation ID cần thiết cho điều tra.
Giảm dữ liệu thu thập, sanitize và redact trước khi ghi hoặc chuyển log. Tránh
ghi transcript, audio, passwords, keys và provider payload chứa nội dung họp.
Giới hạn quyền truy cập logs theo vai trò.

## 11. Hạ tầng và chuỗi cung ứng

Giữ manifests và lockfiles đồng bộ, cài dependency theo lockfile trong CI và
review lỗ hổng khi cập nhật dependency. Giới hạn GitHub Actions permissions và
tách workflow có quyền triển khai khỏi mã PR không đáng tin cậy để secrets
đặc quyền không đi vào build/test của PR đó. Cô lập môi trường, bảo vệ
container/volume và chỉ mở network endpoints cần thiết. Dùng TLS cho các kết
nối cần bảo vệ. Kiểm tra cấu hình triển khai dựa trên môi trường đích.

## 12. Security review

Khi review PR, xác định attack surfaces và trust boundaries thay đổi. Kiểm tra
đường bypass xác thực/phân quyền, truy cập hoặc sửa/xóa trái phép, lộ secrets
hoặc nội dung họp, validation và resource limits, xử lý provider/model output
và regression về privacy, retention hoặc data integrity. Đọc tests để xác
định chúng chứng minh kiểm soát liên quan ở cả đường thành công và đường lỗi.

Mỗi finding ghi file/dòng, điều kiện khiến lỗi xảy ra, tác động, priority theo
[Code Review](AGENTS.md#code-review-rules), evidence từ code/test và hướng sửa.
Kiểm tra ngữ cảnh và đường dữ liệu trước khi kết luận. Ghi rõ giới hạn xác minh
và vấn đề có sẵn ngoài phạm vi PR. Dùng bằng chứng đã che dữ liệu nhạy cảm
trong review comments. Chỉ kiểm thử hệ thống bên ngoài hoặc kiểm thử có khả
năng phá hủy khi có ủy quyền rõ ràng.

## 13. Báo cáo lỗ hổng

Liên hệ riêng với maintainer qua kênh nội bộ đã thống nhất của nhóm. Nếu GitHub
hiển thị tùy chọn báo cáo lỗ hổng riêng tư trong tab Security thì có thể dùng
kênh đó. Repo chưa bật Private Vulnerability Reporting khi kiểm tra để lập tài
liệu này. Chưa có địa chỉ liên hệ bảo mật, SLA hoặc chính sách phiên bản được
hỗ trợ công bố trong repo.

Trong báo cáo riêng, nêu thành phần, phiên bản/commit, điều kiện xảy ra, tác động
và bằng chứng tối thiểu đã che dữ liệu nhạy cảm. Giữ secrets, dữ liệu riêng tư
và chi tiết khai thác nhạy cảm ngoài public Issues và PR comments.
