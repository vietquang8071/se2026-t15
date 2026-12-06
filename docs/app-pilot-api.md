# Hợp đồng tích hợp Application Pilot

APP-01 định nghĩa giao tiếp Browser → App API cho APP-02 đến APP-14 trong
[backlog pilot](pilot-3-week-backlog.md). Tại revision cơ sở `d73256f`,
[App API](../apps/api/src/app.controller.ts) chỉ phục vụ `GET /health`.
Các endpoint dưới đây là hợp đồng để triển khai và làm fixture.

## 1. Giao tiếp chung

Browser dùng URL tương đối `/api/...` trên origin của Web. Next.js rewrite
`/api/:path*` tới `${API_ORIGIN}/api/:path*`, giữ method, body, cookie,
`Origin`, status và `Set-Cookie`. Cấu hình `API_ORIGIN` chỉ có ở server
Next.js. Các request xác thực và theo chủ sở hữu trả
`Cache-Control: private, no-store`. Web lấy trạng thái phiên từ API sau reload.
`GET /health` của API vẫn nằm ngoài tiền tố này.

Mọi lỗi App dùng [envelope lỗi Meeting API](api-contract.md#4-lỗi-cho-hai-endpoint-meeting)
với `statusCode`, `code`, `message` và `errors`. Web phân nhánh bằng status,
code và field. Request JSON sử dụng `Content-Type: application/json`. Request
có JSON lỗi cú pháp trả `400 INVALID_JSON`. Body sai cấu trúc hoặc có field
ngoài hợp đồng trả `400 VALIDATION_ERROR`. Sai media type trả
`415 UNSUPPORTED_MEDIA_TYPE`. Lỗi nội bộ trả `500 INTERNAL_ERROR`.

API xác minh `Origin` của mọi request ghi trên browser-facing API, kể cả
register và login. Header phải bằng chính xác origin cấu hình trong
`WEB_ORIGIN` (scheme, host và port nếu có). Thiếu, `null`, nhiều giá trị hoặc
khác origin trả `403 CSRF_ORIGIN_MISMATCH` trước khi ghi. GET chỉ đọc.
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
lưu phiên thành công. Register và login cấp token opaque ngẫu nhiên với ít
nhất 256 bit entropy. PostgreSQL lưu SHA-256 của token, user ID, thời điểm hết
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
| 429 | `RATE_LIMITED` | Hết lượt register/login, có `Retry-After` theo giây |

Mặc định register tối đa 5 lượt và login tối đa 10 lượt từ cùng địa chỉ IP
cho mỗi cửa sổ 15 phút, tính mọi request đã qua kiểm tra Origin và validation
trước khi kiểm tra mã pilot hoặc password. Hai route có bộ đếm riêng trong
PostgreSQL, cập nhật nguyên tử và giữ được qua restart/replica. Khi triển khai
qua proxy, chỉ dùng địa chỉ chuyển tiếp từ proxy đã cấu hình tin cậy, có xóa
header do client gửi tại ingress. Giữ password, mã pilot và token ngoài log,
response JSON và storage phía Web.

## 3. Danh sách và quyền sở hữu cuộc họp

`POST /api/meetings` và `GET /api/meetings/{id}` giữ nguyên payload, validation,
date-only `anchor_date`, status thành công và `Location` của
[Create/Detail](api-contract.md). POST lấy chủ sở hữu từ phiên. GET detail
chỉ truy vấn trong tập bản ghi của chủ sở hữu hiện tại. Meeting không có,
thuộc tài khoản khác hoặc chưa có chủ sở hữu đều trả
`404 MEETING_NOT_FOUND`. Migration giữ meeting cũ với chủ sở hữu null và
`participants: []` mặc định. Các route yêu cầu phiên hợp lệ.

`GET /api/meetings?limit=20&cursor=...` trả `200` với tối đa 20 meeting thuộc
chủ sở hữu hiện tại. `limit` mặc định 20, nhận số nguyên thập phân từ 1 đến
20. Sắp xếp `anchor_date DESC, id DESC`. Cursor opaque do API cấp, encoding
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
`{"items":[],"next_cursor":null}`. `q`, `from` và `to` được bổ sung tại APP-11.

## 4. Cấu hình local và staging

| Biến | Nơi cấu hình | Development và staging |
| --- | --- | --- |
| `API_ORIGIN` | Next.js server | Local `http://localhost:3001`. Staging dùng origin của App API do đầu mối triển khai App cung cấp |
| `WEB_ORIGIN` | NestJS App API | Local `http://localhost:3000`. Staging bắt buộc origin HTTPS công khai của Web |
| `PILOT_REGISTRATION_CODE` | Secret của NestJS App API | Cấp rõ cho từng môi trường. Đầu mối App phân phối mã staging cho người tham gia pilot |
| `SESSION_TTL_SECONDS` | NestJS App API | Số nguyên dương, mặc định `604800` |
| `DATABASE_URL` | NestJS App API và Prisma migrations | Theo [README](../README.md), credential riêng theo môi trường |

Staging từ chối khởi động App API khi thiếu cấu hình bắt buộc, mã pilot trống
hoặc Web origin sai định dạng. Đầu mối triển khai App cấp cấu hình proxy và
database, chạy migrations, và xác minh cookie Secure cùng kiểm tra Origin
trên origin staging. Đầu mối Audio/LLM bàn giao địa chỉ nội bộ và credential
riêng cho backend qua secret store theo contract của từng service. Không dùng
biến `NEXT_PUBLIC_*` cho các cấu hình trong bảng.
