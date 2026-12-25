# LLM Service — Meeting Minutes Assistant

LLM Service là dịch vụ Python/FastAPI trong dự án **SE2026-T15 — Meeting Minutes Assistant**, chịu trách nhiệm sử dụng mô hình ngôn ngữ lớn (LLM) để trích xuất thông tin có cấu trúc từ transcript cuộc họp.

## 1. Pipeline LLM-06.2

FastAPI dùng Grouped 1+3 trên nhánh này. Group A trích Action Items. Group B trích các module được yêu cầu trong Meeting Summary, Decision Log và Open Issues. Mỗi group nhận transcript đầy đủ và meeting context. Service từ chối yêu cầu Follow-up/Timeline ở preflight. Contract v1 giữ sáu slot.

Python kiểm tra candidate, chuẩn hóa nguồn, loại mục không dùng được và bản trùng chính xác, gắn cảnh báo và tính deadline đủ điều kiện. `completed` là bản nháp hợp lệ và `processing.evidence_prompt_version` là `null`. Người dùng review và hoàn thiện biên bản. Đánh giá V4 đã hoàn tất. Xác minh tích hợp Backend và phê duyệt kích hoạt bốn module vẫn đang chờ. [Roadmap LLM-06](../../docs/llm/report/llm-06/llm-06-implementation-roadmap.md#tích-hợp-và-production) [Kiến trúc](../../docs/llm/llm-service-architecture.md) · [Contract v1](../../docs/llm/llm-service-contract.md)

## 2. Yêu cầu môi trường

- Python 3.12 trở lên.
- [uv](https://docs.astral.sh/uv/) để quản lý dependencies.
- OpenRouter API key (cần khi thực hiện extraction qua provider thật).
- Docker (tùy chọn).

## 3. Cài đặt và chạy local

### Bước 1: Di chuyển vào thư mục service

Từ thư mục gốc repository:

```bash
cd apps/llm-service
```

### Bước 2: Cài đặt dependencies

```bash
uv sync --locked --extra test
```

### Bước 3: Cấu hình môi trường

Dùng chung file `.env` ở thư mục gốc theo [hướng dẫn cấu hình](../../README.md#environment-configuration). Từ `apps/llm-service`, đường dẫn đến file này là `../../.env`.

Nếu đã có file riêng tại `apps/llm-service/.env`, chuyển các biến `LLM_SERVICE_*` và `OPENROUTER_*` sang file chung. Giữ nguyên các giá trị đã cấu hình và tránh khai báo trùng tên. Kiểm tra ba biến sau trong file chung:

```dotenv
APP_LLM_SERVICE_TOKEN=<token-noi-bo>
LLM_SERVICE_TOKEN=<token-noi-bo>
OPENROUTER_API_KEY=<openrouter-api-key>
```

Dùng cùng một token cho `APP_LLM_SERVICE_TOKEN` và `LLM_SERVICE_TOKEN`. Giữ riêng khóa OpenRouter và tránh ghi bí mật vào log hoặc Git.

Bảng dưới đây liệt kê mặc định trong `Settings`. [File mẫu LLM](.env.example) đặt timeout cho request là 300 giây và cho provider là 180 giây.

| Biến môi trường | Mặc định trong cấu hình | Mục đích |
|---|---|---|
| `LLM_SERVICE_TOKEN` | Không có; bắt buộc khi khởi động | Xác thực Bearer nội bộ |
| `OPENROUTER_API_KEY` | Không có; cần khi gọi provider | Xác thực OpenRouter |
| `OPENROUTER_MODEL` | `nvidia/nemotron-3.5-super-vl:free` | Model do service gửi cho gateway |
| `OPENROUTER_GROUP_A_MAX_OUTPUT_TOKENS` | `8192` | Giới hạn đầu ra của nhóm Actions |
| `OPENROUTER_GROUP_B_MAX_OUTPUT_TOKENS` | `8192` | Giới hạn đầu ra của nhóm Summary, Decisions và Issues |
| `OPENROUTER_CONTEXT_CAPACITY_TOKENS` | Chưa cấu hình | Context window của model đã chọn. Khi cấu hình, kiểm tra từng prompt đã render và ngân sách đầu ra trước mọi lượt gọi provider. |
| `LLM_SERVICE_REQUEST_TIMEOUT_SECONDS` | `180` | Timeout tổng cho extraction HTTP request |
| `LLM_SERVICE_PROVIDER_TIMEOUT_SECONDS` | `60` | Timeout cho mỗi lần gọi provider |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | Base URL của gateway |
| `OPENROUTER_STRUCTURED_OUTPUT_MODE` | `json_object` | Chế độ output. Hỗ trợ `json_object`, `json_schema` và `text`. |
| `OPENROUTER_REASONING_EFFORT` | `none` | Giá trị `reasoning.effort` gửi đến OpenRouter |
| `OPENROUTER_TEMPERATURE` | `0` | Tham số sinh |
| `OPENROUTER_REQUIRE_PARAMETERS` | `true` | Yêu cầu route hỗ trợ các tham số gửi đi |

Giới hạn context dùng số byte UTF-8 của message đã serialize cộng allowance cho framing làm ước lượng thận trọng cho đầu vào. Ước lượng có thể từ chối sớm hơn tokenizer của model. Khi vượt giới hạn, API trả `413 TRANSCRIPT_TOO_LONG` trước generation.

`.env.example` đặt `LLM_SERVICE_HOST=127.0.0.1`; nếu không đặt biến này, giá trị mặc định trong `Settings` là `0.0.0.0`. Cấu hình benchmark đóng băng, route quan sát, budget và timeout nằm trong [báo cáo cuối V4](../../docs/llm/report/llm-06/report/llm-06.3.3.md#backend-handoff).

Không commit file `.env` chứa thông tin bí mật lên GitHub.

### Bước 4: Khởi động service

```bash
uv run --locked --env-file ../../.env \
  uvicorn app.main:app \
  --host 127.0.0.1 \
  --port 8000
```

Service chạy tại:

`http://127.0.0.1:8000`

### Bước 5: Kiểm tra hoạt động

```bash
curl http://127.0.0.1:8000/health
```

Kết quả mong đợi:

```json
{
  "status": "ok",
  "service": "llm-service",
  "contract_version": "1.0"
}
```

## 4. API hiện có

| Method | Endpoint | Mô tả |
|---|---|---|
| GET | `/health` | Kiểm tra trạng thái HTTP service |
| POST | `/v1/extractions` | API trích xuất thông tin cuộc họp |
| GET | `/openapi.json` | Xem OpenAPI specification |

`GET /health` chỉ xác nhận process đang phục vụ; endpoint này không kiểm tra kết nối provider. `GET /openapi.json` trả OpenAPI specification.

`POST /v1/extractions`:

- Yêu cầu `Authorization: Bearer ...` với token cấu hình qua `LLM_SERVICE_TOKEN`.
- Nhận JSON `ExtractionRequest`, Contract v1.
- Khi thành công, trả `ExtractionResponse`, Contract v1.
- Khi authentication, request validation, provider, evidence verification, timeout hoặc bước xử lý khác thất bại, trả error envelope có cấu trúc. HTTP 503 chỉ là một lỗi vận hành có thể xảy ra, không phải kết quả mặc định.

Ví dụ gửi request tổng hợp có sẵn của `case-001` (chạy từ `apps/llm-service`). Hãy nạp `LLM_SERVICE_TOKEN` vào môi trường shell bằng phương thức an toàn trước khi chạy; không ghi token trực tiếp vào lệnh hay shell history:

```bash
curl -sS http://127.0.0.1:8000/v1/extractions \
  -H "Authorization: Bearer ${LLM_SERVICE_TOKEN:?Set LLM_SERVICE_TOKEN first}" \
  -H "Content-Type: application/json" \
  --data-binary @evaluation/datasets/llm-03.7-evaluation/cases/case-001/llm-request.json
```

Request extraction thật có thể kích hoạt một hoặc nhiều lượt gọi OpenRouter và phát sinh chi phí. Không dùng request này nếu chưa chủ động chấp thuận việc gọi provider.

## 5. Chạy kiểm thử

Chạy toàn bộ bộ kiểm thử:

```bash
uv run --locked --extra test pytest -q
```

Chạy riêng từng nhóm:

```bash
# Unit tests
uv run --locked --extra test pytest -q tests/unit

# Integration tests
uv run --locked --extra test pytest -q tests/integration

# Contract tests
uv run --locked --extra test pytest -q tests/contract
```

Các bài kiểm thử tự động không yêu cầu kết nối OpenRouter thật.

## 6. Evaluation

Dùng scripted provider và fixtures để kiểm tra offline. Datasets, gold và kết quả lịch sử được lưu trong Git. Quy trình LLM-05 có tại tag `llm-05-experimental-baseline`. [Evaluation](evaluation/README.md)

## 7. Chạy bằng Docker

Từ thư mục gốc repository:

### Build image

```bash
docker build \
  -f apps/llm-service/Dockerfile \
  -t se2026-llm-service \
  apps/llm-service
```

### Chạy container

Chỉ truyền các biến của LLM từ `.env` chung để giữ thông tin đăng nhập của các dịch vụ khác ngoài container. Dùng định dạng `TEN_BIEN=gia_tri` trên từng dòng, không thêm dấu nháy quanh giá trị.

```bash
grep -E '^(LLM_SERVICE_|OPENROUTER_)[A-Z0-9_]+=' .env | docker run --rm \
  --env-file /dev/stdin \
  -e LLM_SERVICE_HOST=0.0.0.0 \
  -p 127.0.0.1:8000:8000 \
  se2026-llm-service
```

Kiểm tra:

```bash
curl http://127.0.0.1:8000/health
```

## 8. Tài liệu liên quan

- [Kiến trúc LLM Service](../../docs/llm/llm-service-architecture.md)
- [Pilot Backlog 3 tuần](../../docs/pilot-3-week-backlog.md)
- [API Contract](../../docs/llm/llm-service-contract.md)
- [Tổng quan LLM-03](../../docs/llm/report/llm-03/llm-03-overview.md)
- [Báo cáo LLM-03.4](../../docs/llm/report/llm-03/llm-03.4-extraction-service-report.md)
- [Hướng dẫn evaluation](evaluation/README.md)
- [Báo cáo đánh giá LLM-03.7.2](../../docs/llm/report/llm-03/llm-03.7.2-deepseek-smoke-and-development-evaluation-report.md)


- [Báo cáo tích hợp LLM-04.3](../../docs/llm/report/llm-04/llm-04.3-pipeline-integration-report.md)
