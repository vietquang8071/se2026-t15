# LLM-04.5 — Báo cáo đánh giá temporal

## 1. Executive Summary

**Evaluation completed — strict acceptance not passed.** Live execution và review hoàn tất 16/16 cases; provenance hai split được xác minh offline. Action F1, owner và priority đạt 100%; cả bốn exact dates bắt buộc đúng. Scorer ghi một fabricated/unsupported resolution ở case-008 do evidence ngoài frozen expectation. Summary required fact coverage trên holdout giảm từ 100% xuống 95,83%, nên cũng chưa chứng minh được tiêu chí không regression chất lượng. Các kết quả này không đủ để đóng nghiệm thu LLM-04.

## 2. Evaluation Objectives and Scope

Đánh giá extraction, temporal resolution, evidence, Summary và hiệu năng trên hai split cố định. Revision chạy là `755499237995d28de3471af717327d2f0fe101b9`; phạm vi này chỉ tổng hợp artifacts hiện có, không thay đổi production hay chạy lại model. LLM-04.5A là infrastructure; 04.5B hoàn tất execution/review; 04.5C là báo cáo này. LLM-04 vẫn chờ quyết định xử lý findings.

## 3. Dataset and Methodology

Dataset 1.0.0 gồm 16 transcript synthetic, 10 development và 6 historical holdout, 18 gold actions (10/8). Nguồn chính là `reports/development-reviewed/report.json` và `reports/holdout-reviewed/report.json` trong các thư mục `~/Study_Space/SE-Evaluation-Results/llm04.5` và `llm04.5-holdout`; baseline tương ứng nằm trong `llm03.7.2/reports/development-reviewed` và `llm03.7.2-holdout/reports/holdout/reviewed`. Các báo cáo ban đầu, responses, metadata, review files và smoke approval được đối chiếu; artifacts không đưa vào repo.

Tổng hợp đếm TP/FP/FN, số đúng và mẫu số của từng split rồi tính tỷ lệ; F1 = 2TP/(2TP+FP+FN). Summary mean gộp được trọng số theo số case đã review (10 và 6); semantic grounding theo số claim. Tỷ lệ historical deadline so với gold lịch sử được giữ riêng với temporal-aware overlay. Giá trị không có mẫu số là N/A.

## 4. Runtime Configuration and Provenance

Model `deepseek/deepseek-v4.1-flash-1017`, provider được báo là OpenRouter, JSON object, 8192 output tokens tối đa, temperature 0, provider timeout 60s, request timeout 180s. Profile `extract-v1.1`, `candidate-v2`, `evidence-v1.4`, verdict `v1.4`, temporal policy `v2`. Metadata hai split ghi cùng clean runtime SHA trên và source SHA-256 `7f5bc4e2169cc20125806a6124c4c54c547877017ff920cce0882713c6947169`.

Chạy lại `python -m evaluation.runner validate-acceptance-provenance --development-dir <llm04.5> --holdout-dir <llm04.5-holdout>` offline trả `Development and holdout provenance validated.` Lệnh kiểm tra provenance, không tự chứng minh semantic quality hay tiêu chí D19. Review được hỗ trợ bởi AI; dấu vết là annotation đã lưu, không chứng minh review độc lập.

## 5. Smoke Evaluation Results

Case-001 technical smoke thành công; approval trong `reviews/smoke-approval.json` ghi `approved`, gắn response, review, runtime, fingerprint và evaluation configuration. Review ghi bảy semantic claims supported. Development metadata cho biết một smoke response được reuse; development thực hiện 9 requests mới thành công. Không tính reuse là request mới.

## 6. Development Evaluation Results

10/10 response hợp lệ và completed; 10 TP, 0 FP, 0 FN; precision/recall/F1 100%; owner và priority 10/10. Historical raw deadline 9/10; temporal-aware status 10/10, exact date 4/4, supported span 9/10, temporal evidence 8/10, unresolved/null 6/6, needs review và reasons đều 10/10. Có một fabricated/unsupported resolution theo scorer, không thiếu deadline hoặc pending semantic resolution. 64/64 semantic claims supported; Summary 10/10 đã review, hallucinations 0.

## 7. Historical Holdout Evaluation Results

6/6 response hợp lệ và completed; 8 TP, 0 FP/FN; precision/recall/F1 100%; owner và priority 8/8. Historical raw 7/8; temporal-aware exact date 1/1, status 8/8, supported span 8/8, evidence 8/8, unresolved/null 7/7, needs review và reasons 8/8. Không có fabricated/unsupported resolution, deadline thiếu hay pending semantic resolution. 52/52 claims supported; Summary 6/6 reviewed, hallucinations 0. Một exact date này đến từ alternative span, ngoài bốn mandatory dates ở development.

## 8. Combined Evaluation Results

| Metric temporal-aware | Development | Holdout | Tổng |
|---|---:|---:|---:|
| Raw exact | 9/10 | 7/8 | 16/18 = 88,89% |
| Supported span | 9/10 | 8/8 | 17/18 = 94,44% |
| Exact date | 4/4 | 1/1 | 5/5 = 100% |
| Status | 10/10 | 8/8 | 18/18 = 100% |
| Range endpoints | N/A | N/A | N/A (0 cases) |
| Unresolved/null | 6/6 | 7/7 | 13/13 = 100% |
| Needs review / reasons | 10/10 / 10/10 | 8/8 / 8/8 | 18/18 / 18/18 |
| Temporal evidence | 8/10 | 8/8 | 16/18 = 88,89% |
| Fabricated/unsupported | 1 | 0 | 1 |
| Missing deadlines / pending semantic | 0 / 0 | 0 / 0 | 0 / 0 |

Semantic grounding 116/116 supported, 0 unsupported, 0 pending. Summary faithfulness 5/5; required fact coverage 96,875%; conciseness/actionability 4,6875/5; Summary grounding 100%; hallucinations 0. Contract và structural grounding đều 16/16. Các điểm Summary là mean theo case, không phải tỷ lệ claim.

## 9. Comparison with LLM-03.7.2

| Metric | Development LLM-03 → 04 | Holdout LLM-03 → 04 | Tổng LLM-03 → 04 |
|---|---:|---:|---:|
| Extraction / Contract | 10/10 → 10/10 | 6/6 → 6/6 | 16/16 → 16/16 |
| TP/FP/FN | 10/0/0 → 10/0/0 | 8/1/0 → 8/0/0 | 18/1/0 → 18/0/0 |
| Precision / recall / F1 | 100/100/100% → 100/100/100% | 88,89/100/94,12% → 100/100/100% | 94,74/100/97,30% → 100/100/100% |
| Owner / priority | 10/10 → 10/10 | 8/8 → 8/8 | 18/18 → 18/18 |
| Historical raw deadline | 8/10 → 9/10 | 7/8 → 7/8 | 15/18 → 16/18 |
| Historical date | 0/1 → 1/4 | N/A → 0/1 | 0/1 → 1/5 |
| Historical status | 9/10 → 7/10 | 8/8 → 7/8 | 17/18 → 14/18 |
| Summary coverage | 97,5% → 97,5% | 100% → 95,83% | 98,4375% → 96,875% |
| Summary faithfulness | 5 → 5 | 5 → 5 | 5 → 5 |
| Summary actionability | 4,2 → 4,6 | 4,333 → 4,833 | 4,25 → 4,6875 |
| Semantic grounding | 68/68 → 64/64 | 50/50 → 52/52 | 118/118 → 116/116 |
| Summary hallucinations | 0 → 0 | 0 → 0 | 0 → 0 |

Historical date/status and fabricated counters use LLM-03 gold semantics: relative dates labelled unresolved. Their apparent degradation and four historical fabricated counts for LLM-04 must not be interpreted as four hallucinations; correct new temporal resolutions require the separate overlay scoring. Coverage giảm thực tế là điểm human review trên tập nhỏ, cần adjudication trước khi kết luận nguyên nhân hoặc miễn tiêu chí.

## 10. Temporal Regression Case Studies

**Case-008:** raw `2026-12-15`, due date `2026-12-15`, `exact_date`, temporal review false: cả bốn kiểm tra ngày bắt buộc đều đúng. Response cites temporal IDs SEG-0002, SEG-0003, SEG-0004; overlay cho phép SEG-0002/0003. SEG-0004 xác nhận cả hạn và ưu tiên, có ý nghĩa khi đọc cùng đoạn trước, nhưng không chứa ngày hoặc task độc lập. Do đó ngày đúng và evidence có hỗ trợ ngữ cảnh; source set vẫn vi phạm frozen expectation và regression specification. Live case-008 pass về ngày, fail về strict temporal evidence.

**Case-006:** transcript SEG-0004 và gold có `vào thứ Ba tuần tới`; prediction `thứ Ba tuần tới` là substring cùng nghĩa, không bỏ điều kiện hoặc phủ định. Nó không exact-match và không có trong overlay supported spans nên supported-span và temporal-evidence đều 0; status unresolved/null, needs-review và temporal reason vẫn đúng theo grammar full-match đã duyệt. Không tự suy ra việc cắt từ dẫn luôn an toàn cho mọi câu.

## 11. Performance and Token Analysis

| Run | Processing mean / median / min / max (s) | HTTP mean / median (s) | Input / output / tổng tokens |
|---|---:|---:|---:|
| LLM-03 development (10) | 15,716 / 14,844 / 8,739 / 24,524 | 15,722 / 14,847 | 70.430 / 23.799 / 94.229 |
| LLM-04 development (10) | 24,000 / 22,080 / 11,255 / 37,517 | 24,002 / 22,082 | 78.716 / 33.929 / 112.645 |
| LLM-03 holdout (6) | 19,132 / 13,906 / 10,513 / 41,578 | 19,137 / 13,916 | 44.372 / 22.081 / 66.453 |
| LLM-04 holdout (6) | 41,769 / 33,564 / 12,729 / 80,309 | 41,772 / 33,566 | 49.676 / 36.763 / 86.439 |
| LLM-03 tổng (16) | 16,997 / 14,844 / 8,739 / 41,578 | 17,003 / 14,847 | 114.802 / 45.880 / 160.682 |
| LLM-04 tổng (16) | 30,664 / 26,510 / 11,255 / 80,309 | 30,666 / 26,512 | 128.392 / 70.692 / 199.084 |

Processing tính từ timestamps trong responses; HTTP từ per-case metadata, gồm smoke reuse một lần ở development. Mean tăng 80,4%, tổng tokens tăng 23,9% (input +11,8%, output +54,1%). Đây là so sánh mô tả 16 cases, không phải phép đo nhân quả. Prompt length, candidate v2, verification, temporal context, model generation, provider latency và input/output size đều có thể góp phần; artifacts không phân rã thời gian/tokens theo stage để xác định nguyên nhân. Actual billed cost, upstream route và số generations thực tế không có dữ liệu xác minh; không ghi zero.

## 12. Outstanding Findings and Root-Cause Analysis

**F01 — evidence case-008, blocker D19.** Transcript xác định task và deadline ở SEG-0002/0003, SEG-0004 xác nhận bằng tham chiếu ngữ cảnh. Pipeline theo [spec](../../spec/temporal-resolution-v1.md#case-008-regression--llm-037) đi candidate → source validation → evidence verification → temporal processor → resolver → response builder. [temporal_resolution_v2.py](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/temporal_resolution_v2.py) truyền claim source IDs vào resolver; public response lưu IDs, không lưu candidate hay verdict nội bộ từng stage. Vì vậy không thể xác nhận độc lập verifier đã xét riêng SEG-0004 hay xác định stage đưa ID đó vào. [temporal_scoring.py](../../../../apps/llm-service/evaluation/temporal_scoring.py) yêu cầu mọi temporal ID thuộc evidence references và có span được phép; overlay chỉ cho 0002/0003, nên thêm 0004 tạo evidence false và tăng fabricated/unsupported counter. Đây là mismatch đã xác minh giữa output và frozen acceptance, không đủ bằng chứng để kết luận runtime hoặc verifier sai. Label fabricated/unsupported của scorer gộp nhiều nguyên nhân và không chứng minh ngày được bịa. Với người dùng, ngày vẫn đúng; đoạn xác nhận bổ sung có thể giúp trace nhưng không tự chứa ngày, nên tính chính xác của trích dẫn cần được review theo context.

**F02 — case-006, limited raw-span coverage.** Thiếu wrapper trung tính gây mismatch raw, span và evidence dù nghĩa tương đương trong transcript. Đây là hạn chế overlay/scoring đối với span này; không thay grammar hay tự hợp thức hóa các qualifiers. Có thể backlog sau khi đánh giá tác động với target raw exact theo split; development vẫn đạt 90% so với baseline 80%.

**F03 — performance.** Có tăng latency và tokens như bảng trên; chưa có stage telemetry để quy nguyên nhân. LLM-07/08 nên đo stage timings, prompt/input/output tokens và provider route trước, sau đó đánh giá rút prompt/context hoặc giảm generation dựa trên benchmark và giữ evidence safeguards.

**F04 — evaluation limitations.** Dataset nhỏ, synthetic; holdout đã dùng ở LLM-03 nên không hoàn toàn chưa quan sát. Không có live range case; synthetic range tests không chứng minh model quality. Review có AI hỗ trợ, tính độc lập hạn chế. Không có billed cost, actual upstream route hoặc số model generations thực tế. Chưa có dữ liệu đủ cho meeting dài, âm thanh và transcript thực tế; không suy rộng sang toàn bộ production.

## 13. D19 Acceptance Checklist

| Tiêu chí | Target | Actual / evidence | Status |
|---|---|---|---|
| Extraction | 16/16 | 16/16 saved responses completed; smoke 1 + development 9 + holdout 6 successful HTTP | PASS |
| Contract | 100% | 16/16 reviewed reports | PASS |
| Structural evidence | 100% | 16/16 reviewed reports | PASS |
| Fabricated resolutions | 0 | temporal scorer 1, case-008 | FAIL |
| Unsupported published claims | 0 | 0/116 semantic claims reviewed unsupported | PASS |
| Human review | complete | 16/16 Summary; 116/116 semantic claims; AI-assisted | PASS với giới hạn independence |
| Case-008 live | date và evidence đúng | date đúng; evidence 0/1 theo overlay/spec | FAIL |
| Mandatory exact dates | 4/4 | 4/4 development | PASS |
| Quality không regression | không thấp hơn historical | Summary fact coverage holdout 100% → 95,83%; tổng 98,4375% → 96,875% | FAIL |
| Development Action F1 | 100% | 10 TP, 0 FP/FN; 100% | PASS |
| Holdout Action F1 | ≥94,12% | 100%, 8 TP, 0 FP/FN | PASS |
| Owner / priority | 100% | 18/18 mỗi metric | PASS |
| Raw exact theo split | không regression | dev 80% → 90%; holdout 87,5% → 87,5% | PASS |
| Summary hallucinations | 0 | 0 sau review | PASS |
| Date-range live | không có target riêng | 0 applicable cases | NOT APPLICABLE |

Provenance là trạng thái kiểm tra riêng: joint validation PASS. Các metrics không có target D19 riêng vẫn được báo ở trên; không coi N/A là 100%.

## 14. Evaluation Limitations

Ngoài F04, verifier verdict và candidate nội bộ không được lưu trong public artifacts nên không thể tái dựng toàn bộ từng stage hoặc thời gian từng provider generation. Nguồn `provided_sidecar_unverified` trong báo cáo offline không tự chứng minh provenance; lệnh strict joint validation được chạy riêng như mục 4. Review và approval không phải chữ ký mật mã hay bằng chứng reviewer độc lập.

## 15. Recommended Remediation and Follow-up Tasks

1. Trước khi đóng LLM-04, yêu cầu người duyệt policy xác định SEG-0004 có thể là contextual evidence bổ sung hay regression expectation yêu cầu tập con 0002/0003. Giữ nguyên frozen overlay và kết quả hiện tại đến khi được phê duyệt. Có thể mở task remediation riêng; không xem task đó là acceptance đã qua.
2. Nếu chấp nhận evidence ngữ cảnh, tạo overlay version mới được review, kiểm tra semantic/task provenance và scorer với regression 0002/0003/0004, unrelated task, conditional/negation, missing sources và range incomplete; offline rescore saved responses và review lại D19, bảo toàn báo cáo cũ. Nếu quyết định runtime phải chỉ ra tập con, sửa source selection tại pipeline phù hợp và thêm integration fake-provider, contract, temporal và case-008 regression tests; cần live rerun để xác nhận hành vi model/runtime mới, theo authorization riêng. Không chọn một phương án như đã được phê duyệt.
3. Review case-006 span alternative có source thật và bảo toàn qualifiers; nếu duyệt, version overlay riêng và thêm tests tương ứng. Adjudicate Summary coverage holdout và xem xét bằng chứng không regression, không sửa nhãn để đạt target.
4. LLM-07/08: benchmark thời gian/token theo stage với cùng input, đo phân phối và route khi có, sau đó kiểm tra tối ưu bằng regression và human review. Chuẩn bị tập meeting thực tế dài, holdout mới và reviewer độc lập.

## 16. Final Acceptance Decision

**Evaluation completed — strict acceptance not passed.** Execution, joint provenance và semantic review hoàn tất theo artifacts; temporal exact dates đạt, nhưng case-008 evidence và quality non-regression chưa đạt strict D19. Khuyến nghị xử lý F01 và adjudicate Summary coverage trước khi đóng LLM-04. LLM-05 có thể được chuẩn bị ở mức thiết kế/fixture theo quyết định nhóm, với rủi ro evidence được theo dõi; không suy diễn đã được phép nhận nghiệm thu LLM-04.

Kiểm tra offline từ `apps/llm-service`: evaluation `194 passed in 4.93s`; full suite `1350 passed in 7.75s`; dataset valid 16 cases (10/6); strict joint provenance validated. Các lệnh dùng provider giả hoặc offline; không gọi model trong công việc báo cáo này. `git diff --check` và scope tài liệu được kiểm tra tại thời điểm bàn giao.
