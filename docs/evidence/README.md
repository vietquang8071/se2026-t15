# Verification Evidence Index

Các báo cáo gốc ghi nhận kết quả trên `main` tại `bf656ec` (2026-12-24). Lần kiểm tra offline trên `develop` tại `eae3e21` (2026-12-25) chỉ bổ sung bằng chứng cho **No Secret Recording**.

| Hạng mục                                        | Commit kiểm chứng | Nội dung                                                                              |
| ----------------------------------------------- | ----------------- | ------------------------------------------------------------------------------------- |
| [WER sample](wer-sample.md)                     | `bf656ec`         | WER và CER trên hội thoại tiếng Việt VietMed.                                         |
| [Noisy-audio cases](noisy-audio-cases.md)       | `bf656ec`         | 9 ca gồm nhiễu, méo tiếng, im lặng và tệp lỗi.                                        |
| [Edit audit](edit-audit.md)                     | `bf656ec`         | Phiên bản transcript, đổi tên người nói và xung đột khi sửa biên bản.                 |
| [Timeout / retry tests](timeout-retry-tests.md) | `bf656ec`         | Giới hạn thời gian, số lần thử lại và phục hồi job.                                   |
| [No Secret Recording](no-secret-recording.md)   | `eae3e21`         | Không thấy mã truy cập micro, ghi âm ngầm hay tự thu âm. Người dùng chủ động gửi tệp. |
