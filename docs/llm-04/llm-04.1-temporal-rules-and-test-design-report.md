# Báo cáo LLM-04.1 — Temporal Rules & Test Design

## Mục tiêu và trạng thái

Hoàn thiện thiết kế Temporal Resolution v1 cho LLM-04.2–04.4, với 18 rules và test matrix. Tài liệu đang chờ review và tích hợp vào develop. TemporalResolver và phần mở rộng verifier chưa được triển khai. Public Contract v1 giữ nguyên schema, field types và contract_version.

## Kết quả review và quyết định

- R05 phân biệt weekday “này” inclusive, “tới” và bare weekday strictly future, weekday “tuần sau” thuộc ISO week kế tiếp. Chỉ áp dụng với temporal claim tương lai đã xác minh.
- R08 dùng năm ngày cuối tháng inclusive, trả date_range cần review. ISO weeks cũng trả inclusive range. R17 bổ sung relative day offsets, R18 bổ sung explicit date ranges.
- R09 bổ sung typed structured context cùng target, đã được SourceValidator và EvidenceVerifier xác minh, có source IDs thuộc artifact và revision. Context do extraction đề xuất chưa được tin cậy. Không dùng anchor để điền phần thiếu.
- R12–R14 dùng internal semantic reasons trong EvidenceVerifier hiện có để phân biệt điều kiện, dependency, phủ định, correction và conflict. Không thêm temporal agent hay provider call. Reason internal không trở thành public enum.
- ResponseBuilder tiếp tục recompute safeguard. Factory cần inject cùng resolver và immutable policy vào pipeline và consistency check. Không fallback sang toàn bộ source IDs artifact khi metadata của temporal claim thiếu.
- Thứ tự review reasons theo runtime được đồng bộ trong contract. P02 là wrapper test độc lập. E12 là regression case-008 với đúng anchor, evidence và raw prediction.

Các lựa chọn kỹ thuật giới hạn grammar full-match, Unicode NFC/casefold trên bản sao, tháng tiếng Anh theo bảng cố định, offset N từ 0 đến 365000 ngày và overflow unresolved. Giới hạn offset chỉ xác định miền an toàn cho v1, không phải cam kết sản phẩm về các mốc xa. Slash date mơ hồ, “cuối tuần” và các wrapper chưa có trong whitelist unresolved. Các mức này có trong [đặc tả](../llm/spec/temporal-resolution-v1.md).

## Evidence, case-008 và evaluation

Runtime LLM-03 có SourceValidator, EvidenceVerifier và TemporalReviewProcessor, xử lý Summary/Action Items và canonical raw ISO. ResponseBuilder hiện tạo processor mới để recompute. SourceValidator có thể loại action hoặc topic có source sai và giữ artifact độc lập hợp lệ. Nếu requested actions có candidates nhưng không còn action hợp lệ, response fail closed. Khi mở rộng context, cần bảo toàn behavior này.

Case-008 có anchor 2026-11-23, source SEG-0002/SEG-0003. Prediction raw “vào 2026-12-15” phải được giữ nguyên, resolve 2026-12-15/exact_date, temporal needs_review=false khi evidence đầy đủ. Gold hiện dùng raw “2026-12-15”. Đánh giá riêng raw-expression exact match, resolved-date accuracy và temporal-status accuracy. Không sửa gold hoặc prediction. Case-006, case-011 và case-015 là regression đã quan sát cần theo dõi tại milestone phù hợp. Các case holdout đã dùng để thiết kế regression không còn là đánh giá holdout độc lập chưa quan sát.

## Test design

[Test matrix](../llm/spec/temporal-test-matrix-v1.md) có 100 cases, gồm 43 case cũ được rà soát, trong đó 13 case được cập nhật, và 57 case mới. Coverage theo assertion cụ thể gồm 6 Covered, 16 Partial và 78 Missing. Partial chỉ cho biết existing test liên quan, không xác nhận policy mới. Mỗi R01–R18 được tham chiếu trong matrix. Các test cần triển khai ở resolver unit, safeguard unit, verifier, contract, integration và offline evaluation sau đó.

## File trong phạm vi

Ba tài liệu LLM-04.1 được tạo trên nhánh thiết kế. Contract và architecture được đồng bộ policy, data flow và ví dụ mà không đổi public schema. Pilot Backlog giữ LLM-04.1 chưa hoàn thành cho đến khi được tích hợp. README mô tả trạng thái thiết kế và runtime.

Product Description, Feature Overview và Implementation Roadmap nằm ngoài danh sách chỉnh sửa. Các ví dụ hoặc mô tả chính sách cũ trong những tài liệu này cần task đồng bộ riêng sau khi nhóm quyết định phạm vi. Báo cáo LLM-03, source, prompts, tests, dataset và gold giữ nguyên.

## Kiểm tra và giới hạn

Xác minh danh sách rule và test IDs, coverage, calendar examples, các JSON block thay đổi, Markdown links và diff theo phạm vi được ghi lại trong PR. Đây là tài liệu thiết kế, không chứng minh runtime đã thực hiện policy. Không chạy provider hoặc paid inference. Các phép đo cũ và evaluation datasets được giữ nguyên.

## Các bước tiếp theo

- LLM-04.2 thực hiện resolver deterministic, grammar và calendar arithmetic theo đặc tả.
- LLM-04.3 nối structured context, evidence gate và dependency injection dùng chung, giữ consistency check.
- LLM-04.4 bổ sung resolver, safeguard, verifier, contract và integration tests theo matrix.
- LLM-04.5 đánh giá offline riêng raw-expression, resolved date và temporal status, báo cáo regression và provenance của tập đánh giá.
