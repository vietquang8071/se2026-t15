# Baseline Automated Checks — `apps/audio`

- **Ngày kiểm tra:** 2026-12-19
- **Nhánh làm việc:** `feature/audio-youtube-benchmark-eval`
- **Commit `develop` gốc:** `e7fcd8dd1501d285e2d3c46c51f6fb9365ec9aee` (Merge PR #63)
- **Môi trường:**
  - Node.js: `v24.22.3`
  - pnpm: `11.1.1`
  - FFmpeg: `6.1.1-3ubuntu5`
  - FFprobe: `6.1.1-3ubuntu5`
  - PostgreSQL: `17.11` (Docker container `se2026-t15-postgres-1`, database `meeting_minutes_audio`)

## Kết quả lệnh kiểm tra

| Bước | Lệnh | Kết quả | Chi tiết |
| --- | --- | --- | --- |
| Install | `pnpm install --frozen-lockfile` | PASS | Lockfile đồng bộ, không thay đổi dependency (571ms) |
| Prisma validate | `pnpm --filter @meeting-minutes/audio exec prisma validate --config prisma.config.ts` | PASS | Schema hợp lệ |
| Prisma generate | `pnpm --filter @meeting-minutes/audio db:generate` | PASS | Sinh Prisma Client 7.10.1 thành công (39ms) |
| Prisma deploy | `pnpm --filter @meeting-minutes/audio db:deploy` | PASS | 1 migration, không có migration tồn đọng |
| Lint | `pnpm --filter @meeting-minutes/audio lint` | PASS | 0 lỗi, 0 cảnh báo |
| Typecheck | `pnpm --filter @meeting-minutes/audio typecheck` | PASS | 0 lỗi TypeScript |
| Build | `pnpm --filter @meeting-minutes/audio build` | PASS | Build NestJS thành công |
| Audio unit/contract tests | `pnpm --filter @meeting-minutes/audio test:audio` | PASS | **52/52 pass**, 0 fail, 0 skip (3.66s) |
| Audio HTTP integration tests | `pnpm --filter @meeting-minutes/audio test:http` | PASS | **19/19 pass**, 0 fail, 0 skip (30.40s) |

## Ghi chú môi trường & cảnh báo

- Mặc định trên máy `/usr/bin/node` là `v18.19.1` và `pnpm` không nằm trong `PATH`; các lệnh trên được chạy bằng Node `v24.22.3` và pnpm `11.1.1` qua `PATH` cục bộ.
- `pnpm` hiển thị thông báo có bản mới (`11.1.1 → 12.30.1`) và `prisma` hiển thị thông báo bản major (`7.10.1 → 8.0.0-rc.45`). Không nâng cấp để giữ nguyên lockfile.
- Các suite `test:audio` và `test:http` dùng provider giả trong test code, không gọi API OpenAI/AssemblyAI thật.
