# Evidence: No Secret Recording (Kiểm chứng không lộ bí mật & bản ghi riêng tư)

Tài liệu này tổng hợp bằng chứng kiểm toán rằng repository, lịch sử Git, log vận hành, phản hồi lỗi API và tệp xuất ra không chứa bí mật (API keys, tokens, mật khẩu, private keys) hoặc bản ghi âm thanh cuộc họp riêng tư, phù hợp với chính sách trong [`SECURITY.md`](../../SECURITY.md).

## 1. Phạm vi và thời điểm kiểm toán

- **Ngày kiểm toán:** 2026-12-24
- **Commit kiểm chứng:** `bf656ec` (`main`)
- **Phạm vi kiểm tra:**
  1. Toàn bộ `626` tệp đang được theo dõi trong Git (`git ls-files`) và toàn bộ lịch sử commit (`git log --all`).
  2. Quy tắc loại trừ `.gitignore` cho tệp môi trường và thư mục dữ liệu/ghi âm cục bộ.
  3. Log tiến trình thật của `apps/audio` trong chiến dịch chạy 9 ca live AssemblyAI STT.
  4. Bộ kiểm thử tự động về ẩn bí mật, sanitize phản hồi lỗi, hash mật khẩu/session, và chính sách xóa dữ liệu theo hạn lưu (`30`/`60` ngày).
  5. Quyền hạn workflow CI trên GitHub Actions.

## 2. Kết quả quét Repository và lịch sử Git (`bf656ec`)

Đã chạy script quét trực tiếp trên worktree sạch của `main` (`bf656ec`) và toàn bộ lịch sử nhánh trong repo:

| Hạng mục kiểm tra                                                                                                                           | Phạm vi quét                                                                                              |    Kết quả quan sát | Trạng thái |
| ------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- | ------------------: | ---------- |
| Tệp `.env` thật được track (trừ `.env.example`, `.env.production.example`)                                                                  | `git ls-files` (`626` tệp)                                                                                |             **`0`** | Pass       |
| Tệp audio/video được track (`.wav`, `.mp3`, `.m4a`, `.mp4`, `.webm`, `.ogg`, `.flac`, `.aac`, `.opus`)                                      | `git ls-files` (`626` tệp)                                                                                |             **`0`** | Pass       |
| Tệp trong `artifacts/private/` hoặc `data/` được track                                                                                      | `git ls-files` (`626` tệp)                                                                                |             **`0`** | Pass       |
| Chuỗi bí mật trong worktree (`sk-or-v1-*`, `sk-*` dài, `AIzaSy*`, `ghp_*/github_pat_*`, `BEGIN * PRIVATE KEY`, `AKIA*`, `Bearer <hex>=48+`) | Toàn bộ tệp văn bản trong `git ls-files`                                                                  |         **`0` hit** | Pass       |
| Chuỗi bí mật trong toàn bộ lịch sử Git                                                                                                      | `git log --all -G <regex>`                                                                                |      **`0` commit** | Pass       |
| Tệp `.env` hoặc media từng xuất hiện trong lịch sử Git                                                                                      | `git log --all --name-only`                                                                               |         **`0` tệp** | Pass       |
| Xác minh `git check-ignore` cho đường dẫn nhạy cảm                                                                                          | `.env`, `apps/llm-service/.env`, `.env.production`, `artifacts/private/test.wav`, `data/audio/sample.wav` | **5 / 5 `IGNORED`** | Pass       |

Các tệp mẫu môi trường công khai (`.env.example`, `.env.production.example`, `apps/llm-service/.env.example`) chỉ chứa chuỗi rỗng hoặc giá trị phát triển cục bộ giả định (`local-pilot-code`, `meeting_minutes`), không chứa khóa thật.

## 3. Kiểm chứng Log thực tế & Sanitize phản hồi lỗi

### 3.1. Log runtime trong lượt chạy live STT (`apps/audio`)

Trong quá trình chạy 9 ca thực tế với AssemblyAI thật trên `bf656ec` ([Noisy-Audio Cases](noisy-audio-cases.md)), log tiêu chuẩn của tiến trình `apps/audio` đã được kiểm tra ngay sau khi chạy xong:

- Số lần xuất hiện tên biến / tiền tố khóa thật / `AUDIO_API_KEY`: **`0`** (`secret_hits=0`)
- Số lần xuất hiện trích đoạn nội dung lời thoại tiếng Việt: **`0`** (`transcript_text_hits=0`)
- Số dòng lỗi/cảnh báo rò rỉ stack trace: **`0`** (`error_warn_lines=0`)

### 3.2. Kiểm thử tự động bảo vệ bí mật và dữ liệu nhạy cảm

Tất cả các test bảo mật sau đã được chạy lại và đạt **Pass** trên `bf656ec`:

| Kiểm soát bảo mật                                                | Cơ chế triển khai                                                                                                                                                                 | Bằng chứng test đã pass                                                                                                                                                                                                                                                                          |
| ---------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Không phản xạ token / cấu hình lỗi**                           | `LlmClient` không đưa `message` từ upstream hoặc `APP_LLM_SERVICE_TOKEN` vào lỗi trả ra; `Settings` của LLM dùng `pydantic.SecretStr`.                                            | `apps/api/test/llm-client.test.mjs` (`test-secret-never-echo`, `rejects partial, path-bearing and invalid timeout configuration without echoing secrets`)                                                                                                                                        |
| **Không rò rỉ raw output / exception chứa khóa từ LLM provider** | `OpenRouterProvider` không giữ nguyên body lỗi HTTP hoặc ngoại lệ mạng nhạy cảm; pipeline extraction không phản xạ chuỗi thô `SENSITIVE-RAW-OUTPUT` trong HTTP response.          | `apps/llm-service/tests/unit/providers/test_openrouter.py` (`test_http_errors_make_one_attempt_without_leaking_body`, `test_provider_error_does_not_retain_sensitive_http_exception`), `apps/llm-service/tests/integration/test_draft_extraction.py` (`SENSITIVE-RAW-OUTPUT` absent in response) |
| **Lưu mật khẩu & session dạng hash**                             | `apps/api/src/auth/auth-crypto.ts` băm mật khẩu bằng `scrypt` (`N=32768, r=8, p=3`, salt 16 byte), so sánh hằng thời gian `timingSafeEqual`, lưu session token dạng SHA-256 hash. | `apps/api/test/auth.http.test.mjs` (`register normalizes identity and stores only password and session hashes`, `invalid pilot code does not reveal existing email`)                                                                                                                             |
| **Không rò rỉ đường dẫn hệ thống tệp**                           | `apps/audio` chỉ trả metadata công khai và mã lỗi contract, không trả `storage` path hay lỗi tệp nội bộ.                                                                          | `apps/audio/test/audio/audio-inspection.test.mjs` (`rejects a missing file without leaking the path`), `apps/audio/test/http/audio-http.test.mjs` (`persist UTC 30/60-day metadata without leaking storage paths`)                                                                               |
| **Không render server message thô & thoát Markdown/Excel**       | Web không render message nội bộ của server; export Markdown thoát raw HTML/autolinks; export Excel ép chuỗi tránh formula injection.                                              | `apps/web/src/lib/app-api.test.ts`, `apps/api/test/minutes-markdown.test.mjs`, `apps/audio/test/audio/transcript-export.test.mjs`                                                                                                                                                                |
| **Kiểm tra timeout & script triển khai không in credentials**    | `deploy/check-llm-timeouts.py` đọc JSON qua stdin không log secret; `deploy/test-scripts.sh` kiểm chứng offline.                                                                  | `bash deploy/test-scripts.sh` (**Pass**)                                                                                                                                                                                                                                                         |

## 4. Vòng đời bản ghi âm thanh & Bảo vệ quyền riêng tư

1. **Xóa bản ghi phía provider ngoài sau STT:** `transcribeWithAssemblyAI` gọi `DELETE https://api.assemblyai.com/v2/transcript/{id}` ngay sau khi lấy xong transcript (`apps/audio/test/audio/media-provider.test.mjs` xác minh `deleted === true`).
2. **Hạn lưu 30 hoặc 60 ngày theo UTC:** Cả `apps/audio` và `apps/api` lưu `expires_at` theo UTC. Khi hết hạn:
   - `apps/audio` từ chối ngay playback/transcript và xóa tệp media + bản ghi (`expiry refuses transcript/media immediately and cleanup deletes transcript, jobs and files`).
   - `apps/api` chặn đọc/chỉnh sửa (`410 AUDIO_EXPIRED`), xóa `TranscriptRevision` qua `RetentionCleanupService`, ẩn khỏi tìm kiếm transcript nhưng vẫn giữ metadata và biên bản đã hoàn tất cho chủ sở hữu (`apps/api/test/retention.http.test.mjs`, **8/8 ca retention pass**).
3. **CI Least Privilege:** [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) đặt `permissions: { contents: read }`, pin SHA đầy đủ cho GitHub Actions và cấu hình `persist-credentials: false` tại mọi bước checkout.

## 5. Cách tự chạy lại lệnh kiểm toán

```sh
# 1. Xác minh không có file .env thật hoặc file âm thanh/video nào bị track
git ls-files | grep -E '(^|/)\.env($|\.)|\.(wav|mp3|m4a|mp4|webm|ogg|flac|aac|opus)$' | grep -v '\.example$' || echo "Clean: 0 tracked secrets/recordings"

# 2. Xác minh các đường dẫn nhạy cảm đều bị gitignore
git check-ignore -v .env apps/llm-service/.env .env.production artifacts/private/sample.wav data/audio/sample.wav

# 3. Chạy lại các test sanitize & retention
pnpm --filter @meeting-minutes/api test:http
pnpm --filter @meeting-minutes/audio test:audio
(cd apps/llm-service && uv run --locked --extra test pytest -q tests/unit/providers/test_openrouter.py tests/integration/test_draft_extraction.py)
bash deploy/test-scripts.sh
```

## 6. Giới hạn xác minh

- Quét biểu thức chính quy không thay thế hoàn toàn các công cụ secret scanning chuyên dụng ở mức entropy (như GitHub Secret Scanning / gitleaks) hoặc kiểm tra các nhánh ngoài remote chưa được fetch về máy cục bộ.
- Việc sử dụng dịch vụ STT/LLM thật (AssemblyAI, OpenRouter) mặc định truyền audio/transcript qua HTTPS ra ngoài ranh giới service; người dùng chỉ nên xử lý dữ liệu thật khi đã chấp thuận chính sách lưu trữ dữ liệu của nhà cung cấp và cấu hình biến môi trường riêng tư (`chmod 600 .env`).
