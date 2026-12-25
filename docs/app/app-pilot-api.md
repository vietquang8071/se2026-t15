# Hợp đồng tích hợp Application Pilot

APP-01 định nghĩa giao tiếp Browser → App API cho APP-02 đến APP-14 trong
[backlog pilot](../pilot-3-week-backlog.md). Tại revision cơ sở `d73256f`,
[App API](../../apps/api/src/app.controller.ts) chỉ phục vụ `GET /health`.
APP-02 triển khai xác thực ở mục 2 và APP-03 triển khai các route meeting ở mục 3.
APP-04 nối các route ở mục 2 và 3 với Web. Mục 5 ghi rõ route đã có và
route dự kiến. Xem [baseline tích hợp](app-integration-reconciliation.md).

## 1. Giao tiếp chung

Browser dùng URL tương đối `/api/...` trên origin của Web. Next.js rewrite
`/api/:path*` tới `${API_ORIGIN}/api/:path*`, giữ method, body, cookie,
`Origin`, status và `Set-Cookie`. Cấu hình `API_ORIGIN` chỉ có ở server
Next.js. Các request xác thực và theo chủ sở hữu trả
`Cache-Control: private, no-store`. Web lấy trạng thái phiên từ API sau reload.
`GET /health` của API vẫn nằm ngoài tiền tố này.

Lỗi App dùng [envelope lỗi Meeting API](../api-contract.md#4-lỗi-cho-hai-endpoint-meeting)
với `statusCode`, `code`, `message` và `errors`. Web phân nhánh bằng status,
code và field. Request JSON sử dụng `Content-Type: application/json` với body
tối đa 128 KiB. Vượt giới hạn trả `413 PAYLOAD_TOO_LARGE`. JSON lỗi cú pháp
trả `400 INVALID_JSON`. Body sai cấu trúc hoặc có field
ngoài hợp đồng trả `400 VALIDATION_ERROR`. Sai media type trả
`415 UNSUPPORTED_MEDIA_TYPE`. Lỗi nội bộ trả `500 INTERNAL_ERROR`. Playback có ngoại lệ `416` với body
rỗng và `Content-Range` theo mục 5.

API xác minh `Origin` của mọi request ghi từ trình duyệt, kể cả
register và login. Header phải bằng chính xác origin cấu hình trong
`WEB_ORIGIN` (scheme, host và port nếu có). Thiếu, `null`, nhiều giá trị hoặc
khác origin trả `403 CSRF_ORIGIN_MISMATCH` trước khi ghi. GET xử lý
có thể lưu snapshot trạng thái Audio. GET transcript hiện hành có thể lưu
bản import đầu tiên.
SameSite trên cookie là lớp bảo vệ bổ sung.

## 2. Tài khoản và phiên

| Method | Route | Body | Thành công |
| --- | --- | --- | --- |
| POST | `/api/auth/register` | `name`, `email`, `password`, `pilot_code` | `201`, user và cookie phiên mới |
| POST | `/api/auth/login` | `email`, `password` | `200`, user và cookie phiên mới |
| GET | `/api/auth/session` | — | `200`, user của phiên hiện tại |
| POST | `/api/auth/logout` | — | `204`, xóa cookie và thu hồi phiên nếu có |

Register và login nhận JSON object với tất cả field trong bảng tương ứng là
string bắt buộc. Logout gửi POST không body và vẫn phải có `Origin` hợp lệ.
Ba response có user trả trực tiếp cùng cấu trúc dưới đây.

```json
{
  "id": "cmh00000000000000000000001",
  "name": "Thành viên A",
  "email": "thanh-vien-a@example.test"
}
```

| Field | Quy tắc |
| --- | --- |
| `name` | Trim hai đầu, còn 1–100 Unicode code point |
| `email` | Trim và lowercase trước khi kiểm tra, tra cứu và lưu, tối đa 254 ký tự, dạng địa chỉ email có domain, không khoảng trắng |
| `password` | Register tối thiểu 8 Unicode code point, register và login tối đa 256 byte UTF-8, login chấp nhận chuỗi không rỗng trong giới hạn byte, giữ nguyên ký tự và khoảng trắng |
| `pilot_code` | So sánh chính xác với mã do API cấu hình, 1–128 byte UTF-8 |

Email chuẩn hóa có unique constraint trong PostgreSQL. Register hợp lệ tạo
user và phiên trong một giao dịch. Password được hash bằng Node scrypt bất
đồng bộ với salt ngẫu nhiên riêng cho mỗi password. API chỉ trả cookie sau khi
lưu phiên thành công. Register và login cấp token opaque ngẫu nhiên với 32 byte ngẫu nhiên, mã hóa hex. PostgreSQL lưu SHA-256 của token, user ID, thời điểm hết
hạn và trạng thái thu hồi. API kiểm tra phiên mỗi lần truy cập dữ liệu riêng.
Hạn phiên tính từ lúc cấp, mặc định 7 ngày (604800 giây), và không gia hạn khi
đọc. Logout trả `204` cả khi cookie thiếu, không hợp lệ hoặc đã bị thu hồi.

Cookie `mm_session` có `HttpOnly`, `SameSite=Lax`, `Path=/`,
`Max-Age` bằng hạn phiên và phạm vi host hiện tại. Staging/production dùng
HTTPS với `Secure`; chỉ development HTTP local được bỏ `Secure`. Logout
xóa cookie với cùng thuộc tính phạm vi và `Max-Age=0`.

| HTTP | Code | Điều kiện |
| --- | --- | --- |
| 401 | `INVALID_CREDENTIALS` | Login với email chưa đăng ký hoặc password sai |
| 401 | `AUTH_REQUIRED` | GET session hoặc route cần xác thực nhận cookie thiếu, sai, hết hạn hoặc đã thu hồi |
| 403 | `INVALID_PILOT_CODE` | Mã pilot không khớp |
| 409 | `EMAIL_ALREADY_EXISTS` | Register với mã pilot hợp lệ và email đã tồn tại |
| 429 | `RATE_LIMITED` | Hết lượt register/login hoặc App đã đủ số thao tác scrypt đồng thời, có `Retry-After` theo giây |

Mỗi cửa sổ cố định 15 phút cho phép tối đa 30 lượt theo IP và 10 lượt theo
email chuẩn hóa. Register và login dùng chung hai bộ đếm. Request qua kiểm tra
Origin và validation được tính vào bộ đếm IP. Request còn lượt IP được tính
tiếp vào bộ đếm email trước khi App kiểm tra mã pilot hoặc password.
PostgreSQL cập nhật nguyên tử và lưu khóa hash của IP/email. App tính bucket
IP từ địa chỉ client đã xác minh theo cấu hình proxy ở mục 4.
Mỗi tiến trình App nhận tối đa 8 thao tác scrypt đồng thời. Khi đủ 8 thao tác,
App trả `429 RATE_LIMITED` với `Retry-After: 1`.
Giữ password, mã pilot và token ngoài log, response JSON và storage phía Web.

## 3. Danh sách và quyền sở hữu cuộc họp

`POST /api/meetings` và `GET /api/meetings/{id}` giữ nguyên payload, validation,
date-only `anchor_date`, status thành công và `Location` của
[Create/Detail](../api-contract.md). POST lấy chủ sở hữu từ phiên. GET detail
chỉ truy vấn trong tập bản ghi của chủ sở hữu hiện tại. Meeting không có,
thuộc tài khoản khác hoặc chưa có chủ sở hữu đều trả
`404 MEETING_NOT_FOUND`. Migration giữ meeting cũ với chủ sở hữu null và
`participants: []` mặc định. Các route yêu cầu phiên hợp lệ.

`GET /api/meetings?limit=20&cursor=...` trả `200` với tối đa 20 meeting thuộc
chủ sở hữu hiện tại. `limit` mặc định 20, nhận số nguyên thập phân từ 1 đến
20. Sắp xếp `anchor_date DESC, id DESC`. Cursor lịch sử không lọc do API cấp, encoding
base64url của UTF-8 JSON với khóa `anchor_date` và `id` của phần tử cuối
trang. Trang sau lấy các khóa đứng sau cặp đó theo cùng thứ tự và áp dụng
lại điều kiện chủ sở hữu. Chỉ trả cursor khi còn dữ liệu. Cursor sai định
dạng hoặc giá trị, query field lạ hoặc lặp, và `limit` ngoài giới hạn trả
`400 VALIDATION_ERROR` với field tương ứng. Bỏ cursor khi bắt đầu lại danh sách.

```json
{
  "items": [
    {
      "id": "cmh00000000000000000000001",
      "title": "Họp demo MVP",
      "anchor_date": "2026-10-25",
      "participants": [],
      "created_at": "2026-10-25T09:00:00.000Z",
      "updated_at": "2026-10-25T09:00:00.000Z"
    }
  ],
  "next_cursor": null
}
```

Mỗi item dùng đúng metadata Create/Detail. Danh sách rỗng trả
`{"items":[],"next_cursor":null}`. Xem [tìm kiếm và bộ lọc APP-11](app-11-handoff.md#api-contract).

## 4. Cấu hình local và staging

| Biến | Nơi cấu hình | Development và staging |
| --- | --- | --- |
| `API_ORIGIN` | Next.js server | Local `http://localhost:3001`. Staging dùng origin của App API do đầu mối triển khai App cung cấp |
| `WEB_ORIGIN` | NestJS App API | Local `http://localhost:3000`. Staging bắt buộc origin HTTPS công khai của Web |
| `PILOT_REGISTRATION_CODE` | Secret của NestJS App API | Cấp rõ cho từng môi trường. Đầu mối App phân phối mã staging cho người tham gia pilot |
| `SESSION_TTL_SECONDS` | NestJS App API | Số nguyên dương, mặc định `604800` |
| `TRUSTED_PROXY_CIDRS` | NestJS App API | Danh sách IP/CIDR của proxy tin cậy, phân cách bằng dấu phẩy. Bắt buộc khi chạy staging/production qua rewrite cùng origin |
| `DATABASE_URL` | NestJS App API và Prisma migrations | Theo [README](../../README.md), credential riêng theo môi trường |

Next.js dùng `API_ORIGIN` ở thời điểm build để sinh đích rewrite cho bản
production. Khi đổi origin, build lại Web với giá trị mới. Xem
[hướng dẫn Web](../../apps/web/README.md) để cấu hình.

App API từ chối khởi động nếu thiếu mã pilot hợp lệ. Staging yêu cầu cấu hình
đầy đủ và Web origin HTTPS hợp lệ. Đầu mối triển khai App cấp cấu hình proxy và
database, chạy migrations, và xác minh cookie Secure cùng kiểm tra Origin
trên origin staging. Đầu mối Audio/LLM bàn giao địa chỉ nội bộ và credential
riêng cho backend qua secret store theo contract của từng service. Không dùng
biến `NEXT_PUBLIC_*` cho các cấu hình trong bảng.

Mọi cấu hình proxy tin cậy, kể cả local, yêu cầu ingress đầu tiên bỏ
`Forwarded` và `X-Forwarded-For` do client gửi và khởi tạo
`X-Forwarded-For` từ địa chỉ kết nối. Các proxy nội bộ giữ chuỗi đã làm sạch
và thêm địa chỉ peer của mình. App API chỉ duyệt chuỗi từ phải sang trái
khi socket peer thuộc `TRUSTED_PROXY_CIDRS` và dừng tại địa chỉ đầu tiên
ngoài danh sách tin cậy. Cấu hình chỉ chứa IP hoặc mạng dành riêng cho proxy,
không dùng wildcard hoặc số hop cố định. Tại staging/production, mạng chỉ
cho client truy cập Next.js và App API qua ingress đã làm sạch header.

Để `TRUSTED_PROXY_CIDRS` trống khi dùng Next.js rewrite local mặc định.
Rewrite có thể chuyển tiếp `X-Forwarded-For` do client cung cấp, kể cả khi
kết nối Next.js → API dùng loopback. App tính bucket từ địa chỉ socket
peer trong cấu hình này và các request qua Next.js dùng chung bucket IP
trong development.

Nghiệm thu qua đúng đường staging. Hai client có IP khác nhau đi qua cùng một
proxy phải nhận bucket IP riêng. Client gửi chuỗi IP tự chọn phải vẫn nhận
bucket theo kết nối thật và header chuyển tiếp từ kết nối trực tiếp không
tin cậy phải bị bỏ qua.

### Giới hạn upload qua rewrite

Đặt `experimental.proxyClientMaxBodySize` của Next.js và giới hạn multipart
tại ingress đủ cho tổng request tối đa 101.000.000 byte. App trả
`413 AUDIO_TOO_LARGE` theo envelope chung khi request đến App và vượt mức đó.
Nếu proxy hoặc ingress chặn request trước App, tầng chặn trả HTTP `413`
và chỉ có envelope App khi tầng đó được cấu hình ánh xạ lỗi tương ứng.
Web xử lý `413` theo HTTP status kể cả khi body thiếu envelope. Audio vẫn
kiểm tra giới hạn file 100.000.000 byte theo contract. Nếu hạ tầng không hỗ trợ proxy với giới hạn
này, ingress có thể định tuyến URL upload cùng origin trực tiếp tới App API
và stream toàn bộ request với giới hạn tương đương. Kiểm tra trước khi bật
APP-05 bằng upload hợp lệ lớn hơn 10 MiB, so sánh số byte file nhận ở Audio
với file gửi và xác minh request quá giới hạn nhận 413.

## 5. Xử lý nội dung và tìm kiếm

App API đã có audio upload, processing, transcript revisions và media.
App API hỗ trợ biên bản đã lưu, tìm kiếm và tải Markdown. Các route dùng
session và kiểm tra chủ sở hữu như GET detail trước khi tra hoặc gọi bất kỳ
dịch vụ nội bộ nào. Tiền tố `M` trong bảng là `/api/meetings/{id}`.

| Task | App route | Request và response |
| --- | --- | --- |
| APP-05 | POST `M/audio` | Multipart `file` và `retention_days` (30 hoặc 60). Một file mỗi meeting. Trả `201` với `audio_id`, `retention_days`, `expires_at` |
| APP-10 | GET `M/audio` | Trả `200` với `status` là `absent`, `reserved`, `attached`, `expired`. Hai trạng thái cuối có thêm `expires_at`, `expires_in_ms` và `retention_days`. `expires_in_ms` là thời gian còn lại theo đồng hồ App khi đọc, bằng 0 khi đã hết hạn. |
| APP-06 | POST `M/processing` | Body rỗng. Trả `202` với cùng cấu trúc job như GET. Lặp khi job đã tồn tại trả lại job đó |
| APP-06 | GET `M/processing` | Trả `200` với `job_id`, `status`, `stage`, `progress` và `error`. Có thêm `recovery_available: true` khi App vẫn giữ ý định gửi đã được cấp quyền |
| APP-06 | POST `M/processing/retry` | Body rỗng. Trả `202` với cùng cấu trúc job như GET khi retry được phép |
| APP-07 | GET `M/transcript?revision_id=...` | Trả `200` với `revision_id`, `language`, `timeline`, `speakers`, `segments`. Bỏ revision để lấy bản hiện hành |
| APP-07 | GET/POST `M/transcript/revisions` | GET `200` liệt kê metadata theo thứ tự revision. POST `201` tạo revision mới từ speaker/text edits với `base_revision_id` bắt buộc. Chi tiết trong [App–Audio](app-audio-integration.md#app-07-immutable-transcript-revisions) |
| APP-08 | GET `M/minutes` | Trả `200` với biên bản dựa trên envelope LLM v1, `minutes_id`, `edit_version` và `persisted_at`. Phiên thuộc caller chưa có biên bản trả `409 MINUTES_NOT_READY`. Biên bản vẫn đọc được sau khi nguồn hết hạn. |
| Biên bản | PATCH `M/minutes` | Lưu các thay đổi trong một giao dịch. Trả `200` cùng cấu trúc GET và tăng `edit_version` một lần. |
| APP-09 | GET `M/media` | Stream media nguồn. Chuyển tiếp single `Range`, status `200` hoặc `206` và các header media. Khi Audio trả `416`, giữ `Content-Range: bytes */{size}` và body rỗng |
| APP-14 | GET `M/minutes/export` | Trả `200` với Markdown UTF-8 từ biên bản đã lưu, `Content-Type: text/markdown; charset=utf-8`, `Content-Disposition: attachment` và `Cache-Control: private, no-store`. Tên tệp có `filename` ASCII và `filename*` UTF-8. |

`PATCH M/minutes` yêu cầu `base_minutes_id` và `base_version` khớp với
`minutes_id` và `edit_version` hiện tại. Sai phiên bản trả `409 MINUTES_CONFLICT`.
Chỉ sửa được văn bản `meeting_summary.overview`. Trong các mảng
`meeting_summary.key_topics`, `action_items`, `decision_log` và `open_issues`,
mỗi phần tử của yêu cầu mô tả một thao tác.

- Bỏ `op` để sửa các trường được gửi. Dùng `index` tính từ 0 trong bản gốc
  cho chủ đề và `id` cho ba loại còn lại. Xóa dùng cùng định danh và
  `op: "delete"`, không gửi thêm nội dung.
- Thêm dùng `op: "create"` và `id` mới dạng `M-` ghép UUID v4 chữ thường.
  Bắt buộc có `topic` và `brief_discussion` cho chủ đề hoặc trường tương ứng
  `task`, `decision`, `issue_or_question`. Các trường tùy chọn dùng quy tắc
  như khi sửa, gồm `due_date` theo `YYYY-MM-DD` hoặc `null`.
- Mục thủ công có `origin: "manual"`, `source_segment_ids: []` và không có
  `source_timestamp`. App giữ ID chủ đề cũ khi xóa làm thay đổi vị trí.
  Các trường này thuộc biên bản App. Contract extraction giữ nguyên.
- Module `null`, ID trùng, nhiều thao tác trên cùng một mục hoặc nội dung
  không hợp lệ trả `400 VALIDATION_ERROR` và không lưu thay đổi nào.

Route tải Markdown dùng cùng biên bản hoàn tất hiện hành và lỗi như
`GET M/minutes`. Thiếu session trả `401 AUTH_REQUIRED`. Meeting thiếu
hoặc thuộc tài khoản khác trả `404 MEETING_NOT_FOUND`. Nếu chưa có biên bản,
trả `409 MINUTES_NOT_READY`. Nguồn đã hết hạn hoặc bị dọn vẫn cho phép tải
biên bản đã lưu. Markdown chỉ ghi revision, mốc và ID đoạn nguồn dưới dạng
văn bản. Web sao chép Summary đã lưu bằng Clipboard API.

Start, poll và retry dùng chung object job. Khi Audio hoàn tất, APP-07
lưu hoặc tái sử dụng transcript, cố định revision rồi trả
`running/extraction` ở 60. Transcript rỗng trả
`failed/transcription` ở 59 với `NO_SPEECH` và `retryable: false`.
Worker APP-08 chạy nền sau transcript handoff. Cửa sổ retry 15 phút bắt
đầu ở lần worker nhận job đầu tiên. Job đã pin nhưng nguồn hết hạn trước
enqueue chuyển sang lỗi `EXTRACTION_SOURCE_EXPIRED`. App chỉ trả 100 khi
commit biên bản. HTTP 410 từ processing hoặc transcript vẫn cho phép đọc
biên bản đã lưu qua minutes endpoint. Xem [APP-08](app-08-handoff.md).
Transcript sai cấu trúc trả HTTP `502 INVALID_AUDIO_TRANSCRIPT` ở request
ghi nhận lỗi. Poll tiếp trả HTTP 200 với job `failed/transcription` ở 59 và
`retryable: false`. Lỗi tạm thời hoặc chưa sẵn sàng được thử lại khi poll,
tối đa ba lần lỗi được ghi nhận, với thời gian chờ ít nhất một giây hoặc
`Retry-After` nếu dài hơn. Hết lượt trả job terminal
`TRANSCRIPT_RECOVERY_EXHAUSTED`. Audio retry endpoint giữ quy tắc riêng
cho lỗi phiên âm. Xem [handoff và lỗi](app-07-handoff.md).

```json
{
  "job_id": "cmh00000000000000000000002",
  "status": "failed",
  "stage": "extraction",
  "progress": 60,
  "error": {
    "code": "LLM_RETRY_EXHAUSTED",
    "message": "Không thể tạo biên bản.",
    "retryable": false
  }
}
```

| Field | Quy tắc |
| --- | --- |
| `job_id` | ID opaque của lượt xử lý App, ổn định qua polling, restart và retry |
| `status` | `queued`, `running`, `completed` hoặc `failed` |
| `stage` | `transcription` cho tới khi App lưu revision transcript hợp lệ. Sau đó là `extraction` cho tới khi lưu biên bản. Job lỗi giữ stage xảy ra lỗi |
| `progress` | Số nguyên 0–100 biểu thị tiến độ toàn job. 100 chỉ khi hoàn thành |
| `error` | `null` trừ khi có lỗi hoặc đang chờ retry extraction. `EXTRACTION_RETRY_SCHEDULED` đi cùng `running`, 60%, và `retryable: false` cho thao tác retry thủ công. Khi failed có code ổn định, message an toàn và retryable boolean |

Job khởi tạo ở `queued/transcription`, vào `running/transcription` khi bắt
đầu lượt xử lý Audio, và chỉ sang extraction khi revision transcript đã
được lưu. App giữ `completed/extraction` khi biên bản hợp lệ đã được lưu cho
đúng revision. Nếu extraction lỗi, transcript đã lưu vẫn đọc được theo hạn
lưu. App lưu trạng thái đủ để polling sau reload và khôi phục đúng stage
sau restart.

Endpoint retry chỉ áp dụng cho lỗi phiên âm còn ngân sách và audio còn hạn.
Retry extraction do worker thực hiện theo mốc lưu trong PostgreSQL, giữ
nguyên revision và request ID. GET processing đối soát Audio và trả snapshot
job, với xử lý transcript theo APP-07. Nếu lần
gửi bị gián đoạn, client có thể gọi lại POST processing với session và
Origin hợp lệ để tiếp tục ý định start hoặc retry đã lưu. POST processing
không tạo ý định retry mới cho job failed. Audio kiểm tra điều kiện attempt
trước khi nhận việc.

Ngoài lỗi chung ở mục 1 và lỗi session/ownership, App dùng `404 AUDIO_NOT_FOUND`
khi phiên chưa có file, `404 JOB_NOT_FOUND` khi chưa tạo lượt xử lý,
`502 AUDIO_JOB_NOT_FOUND` khi Audio báo mất job đã được App tham chiếu,
`409 AUDIO_ALREADY_ATTACHED` khi phiên đã có file,
`409 RETRY_NOT_ALLOWED` khi lỗi hoặc trạng thái hiện tại không cho retry,
và `409 TRANSCRIPT_NOT_READY` hoặc `409 MINUTES_NOT_READY` cho kết quả
chưa sẵn sàng. Revision không thuộc phiên trả `404 TRANSCRIPT_NOT_FOUND`.
Chuyển lỗi upload an toàn theo status/code của Audio như `400 FILE_REQUIRED`,
`413 AUDIO_TOO_LARGE`, `415 UNSUPPORTED_AUDIO_FORMAT` và
`422 AUDIO_TOO_LONG`. Lỗi upstream tạm thời dùng `503 SERVICE_UNAVAILABLE`
và tôn trọng `Retry-After` nếu có. Với POST upload, `upload_rejected: true`
trong lỗi 503 xác nhận lần gọi này bị từ chối trước khi tạo asset và không giữ
reservation của lần gọi. Web đối soát GET audio, đợi hết `Retry-After` và chỉ
cho gửi lại khi chủ động chọn tải lên và trạng thái là `absent`. Thiếu cờ này,
một lần đọc `absent` chưa xác nhận kết quả của upload bị gián đoạn. App trả `410 AUDIO_EXPIRED` khi truy cập
media, transcript, lịch sử revision hoặc xử lý tại/sau `expires_at`. App
cũng ghi nhận nguồn mất khi Audio xác nhận asset đã hết hạn hoặc bị xóa.
Sau đó GET audio trả `expired` và `expires_in_ms: 0`, giữ nguyên
`expires_at`. Metadata và biên bản vẫn mở được, nhưng tìm kiếm và điều
hướng không mở đoạn nguồn. App dọn revision hết hạn định kỳ và giữ ID
nguồn lịch sử trong biên bản. Xem [APP-13](app-13-handoff.md).

APP-11 mở rộng `GET /api/meetings?q=&from=&to=&cursor=&limit=`. Từ khóa
có tối đa 200 Unicode code point sau trim. Tìm theo cụm ký tự liên tiếp, có
dấu hoặc không dấu, trong tiêu đề, transcript hiện hành còn hạn và bốn module
biên bản đã lưu. Các dấu như `%` và `_` được tìm theo nghĩa ký tự. Bỏ `q` hoặc
để rỗng để xem lịch sử. `from` và `to` độc lập, nhận ngày lịch `YYYY-MM-DD`
và gồm cả hai ngày biên. Khoảng đảo ngược hoặc cursor sai bộ lọc trả
`400 VALIDATION_ERROR`. Giữ thứ tự và envelope phân trang của mục 3.

Khi có từ khóa, mỗi meeting có đúng một `match` theo thứ tự ưu tiên
`title`, `transcript`, `summary`, `action_items`, `decision_log`, `open_issues`.
`match` chứa snippet văn bản, ID biên bản và item nếu áp dụng, revision đã
ghim, segment, mốc giây và trạng thái nguồn. Khi nguồn không mở được, API
giữ revision để truy vết biên bản và không trả segment hoặc mốc giây để mở
nguồn. Bắt đầu lại từ trang đầu khi đổi từ khóa hoặc bộ lọc. Xem
[kiểu dữ liệu, ví dụ và hướng dẫn APP-12](app-11-handoff.md#api-contract).

### Ranh giới và bàn giao nội bộ

App giữ liên kết meeting → audio/job, transcript revision và kết quả extraction.
Audio quản lý file, worker, trạng thái transcription và timeline nguồn.
App proxy tới Audio với `X-API-Key`, dùng các route và validation trong
[Audio API](../audio/audio-service-api.md). Giữ ID segment, speaker chưa xác định
và số giây theo file nguồn, bao gồm offset MP4 đã được Audio tính.

APP-07 chuẩn bị request và APP-08 gửi request đến `POST /v1/extractions` theo
[LLM Contract v1](../llm/llm-service-contract.md), với timezone mặc định
`Asia/Ho_Chi_Minh` và đầu ra tiếng Việt. App mặc định yêu cầu Summary và Action Items từ Grouped 1+3. Tích hợp staging cho Decision Log và Open Issues cùng phê duyệt kích hoạt vẫn đang chờ. Follow-up
Items và Timeline Events là Post-MVP, giữ slot `null` khi không yêu cầu. App
kiểm tra revision/evidence, dedupe theo meeting, revision, module set và
extraction config, giữ `request_id` qua retry của cùng logical job. Kiểm tra
mapping với fixture AUD-01 và LLM, rồi xác nhận trên staging các mã lỗi
retryable, chuyển Range/seek, timeout và cơ chế cấp token LLM của revision
triển khai. Endpoint nội bộ và service credentials chỉ có ở backend.
