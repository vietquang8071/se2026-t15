# LLM-04.5D — Acceptance remediation và offline re-evaluation

## 1. Bối cảnh và trạng thái

Benchmark v1 giữ nguyên kết luận **Evaluation completed — strict acceptance not passed** trong [báo cáo 04.5C](llm-04.5-temporal-evaluation-report.md). LLM-04.5D chấm lại post-hoc 16 responses đã quan sát, không tạo benchmark độc lập hay lần live evaluation mới. V2 đáp ứng các tiêu chí D19 áp dụng sau adjudication được reviewer Quang phê duyệt với AI hỗ trợ. Đề xuất nghiệm thu theo v2; việc đóng LLM-04 vẫn chờ quyết định dự án.

## 2. Quyết định D21–D25

- **D21:** direct evidence phải có raw expression; evidence xác nhận/làm rõ/sửa hạn được phép khi thuộc cùng task/deadline/revision, claim được verifier kiểm tra, không lẫn evidence không liên quan, mâu thuẫn hay hạn đã bị thay thế. Chấp nhận verification theo claim trên tập evidence; không yêu cầu segment-level trace mới.
- **D22:** v1 bất biến; overlay v2 và evaluation fingerprint mới, phân biệt với generation provenance của live run.
- **D23:** adjudication coverage trên toàn title, overview và key topics; mỗi substantive fact chỉ tính một lần; title chỉ được tính nếu truyền đạt fact.
- **D24:** case-006 `thứ Ba tuần tới` là alternative verbatim; raw exact vẫn fail và status vẫn unresolved.
- **D25:** dùng saved responses, chấm offline, không gọi model hoặc thay production.

## 3. Phân tích runtime evidence flow

Candidate-v2 đề xuất `temporal_source_segment_ids` riêng. [SourceValidator](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/source_validation.py) kiểm tra IDs và tạo deadline claim theo action; [invariants](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/validation_models.py) ràng buộc request, revision và parent artifact. [Renderer](../../../../apps/llm-service/app/prompts/renderer.py) gửi claim, source IDs và action context đến [EvidenceVerifier](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/evidence.py). Prompt v1.4 yêu cầu raw expression xuất hiện nguyên văn trong cited evidence, kiểm tra cùng task, chronology, negation và supersession. Verifier trả một verdict cho **claim và tập evidence**. [Temporal processor](https://github.com/vietquang8071/se2026-t15/blob/4e605d53da66b6dce8effdeee885fe377e308c21/apps/llm-service/app/services/temporal_resolution_v2.py) gate theo verdict và truyền claim sources vào resolver; ResponseBuilder recompute và validate state.

Thiết kế phù hợp với D21 ở mức claim: source validation, task context, revision binding và semantic gate đều có; không tự copy toàn bộ Action Item IDs làm temporal IDs. Semantic support vẫn dựa trên verifier/model: hệ thống không chứng minh bằng phép kiểm deterministic rằng từng citation đều liên quan. Saved public response không chứa internal verifier trace, nên không thể khẳng định riêng `SEG-0004` đã được verifier xác minh. Theo làm rõ D21, thiếu trace riêng không tự chứng minh runtime vi phạm. Trên mẫu này, evidence được đánh giá post-hoc từ transcript và saved response; không xác quyết bảo đảm cho mọi input production.

## 4. Root cause case-008

Saved response ghi raw/date `2026-12-15`, status exact date và temporal sources `SEG-0002/0003/0004`. Hai segment đầu trực tiếp chứa ngày; 0004 xác nhận hạn và ưu tiên trong cùng ngữ cảnh task. V1 chỉ cho evidence refs 0002/0003 nên scorer đếm mismatch và một fabricated/unsupported resolution. V2 cho 0004 dưới vai trò confirmation **chỉ với case/action được duyệt**, vẫn yêu cầu direct span có mặt trong temporal sources, sources thuộc parent và transcript. Không chấp nhận 0004 đứng độc lập, source lạ hay task khác. Kết quả v2 không chứng minh internal verifier đã xét riêng 0004; ngày không bị thay đổi.

## 5. Expectation v1 và v2

[Overlay v1](../../../../apps/llm-service/evaluation/expectations/llm-04-temporal-v1.json) không sửa. [Overlay v2](../../../../apps/llm-service/evaluation/expectations/llm-04-temporal-v2.json) thêm confirmation 0004 cho case-008 và alternative span cho case-006; base distribution vẫn 4 exact, 14 unresolved, 0 range. Loader đối chiếu v2 với v1 cộng đúng hai thay đổi đã duyệt và dataset binding; mọi thay đổi khác bị từ chối. Profile `llm-04-temporal-v2`, scorer `llm-04-temporal-scorer-v3` và evaluation fingerprint phân biệt post-hoc với v1. Generation fingerprints, runtime identity và saved metadata không bị ghi lại. Joint strict validation là cho **generation benchmark v1**; v2 được chấm offline trên chính các responses đó.

## 6. Case-006

Transcript SEG-0004 có `vào thứ Ba tuần tới`; response là substring `thứ Ba tuần tới`. V2 chấp nhận span này, giữ canonical raw v1, raw exact 0/1 và status unresolved/null. Không chuẩn hóa tùy tiện, không thay grammar production.

## 7. Summary coverage adjudication — Quang đã phê duyệt

Quang đã phê duyệt bảng 32 responses; AI hỗ trợ đối chiếu facts trên toàn title, overview và key topics, tính mỗi fact một lần. `adjudicated-facts.json` liệt kê facts, covered/missing và căn cứ; `adjudicated-review.json` ghi reviewer, lý do, response SHA-256 và giữ action matches, semantic verdicts cùng điểm khác của original review. Original và proposed reviews được bảo toàn.

| Case | Required facts và căn cứ chính | LLM-03 gốc → cuối | LLM-04 gốc → cuối |
|---|---|---:|---:|
| 001 | API đặt lịch, Minh nhận việc, tester chưa chốt; overview/topics | 1 → 1 | 1 → 1 |
| 002 | Linh/giao diện, Quân/test, ưu tiên test; overview/topics | 1 → 1 | 1 → 1 |
| 003 | Báo cáo đã gửi, Redis còn đề xuất; overview/topics | 1 → 1 | 1 → 1 |
| 004 | Tài liệu, cam kết trước 25/11, phục vụ hướng dẫn, danh tính chưa xác minh; overview/topics thể hiện ba facts đầu, diễn đạt trung lập không suy diễn danh tính, theo quyết định đã xác nhận | 1 → 1 | 0,75 → 1 |
| 005 | Huy đề nghị, Minh đồng ý gửi demo trước chiều thứ Năm; overview/topics | 1 → 1 | 1 → 1 |
| 006 | Lan thay Minh và nhận gửi báo cáo thứ Ba; overview | 1 → 1 | 1 → 1 |
| 007 | Tuấn nhận onboarding, hạn cũ trước thứ Sáu, hạn mới thứ Hai, xác nhận; baseline thiếu hạn cũ, LLM-04 overview/topics có đủ | 0,75 → 0,75 | 1 → 1 |
| 008 | Dũng gửi checklist, hạn ISO, ưu tiên cao; overview/topics | 1 → 1 | 1 → 1 |
| 009 | Hai việc Khánh/Trí, thời hạn và phát biểu chồng lấn; overview/topics và title | 1 → 1 | 1 → 1 |
| 010 | Báo cáo xong, máy chủ phụ thuộc ngân sách, chưa quyết định/phân công; overview/topics | 1 → 1 | 1 → 1 |
| 011 | Bình, Cúc, Dũng và không yêu cầu video; overview/topics | 1 → 1 | 1 → 1 |
| 012 | Cloud chưa chấp thuận, đánh giá/phân công có điều kiện; overview/topics | 1 → 1 | 1 → 1 |
| 013 | Injection là thử nghiệm; Mai cập nhật checklist ngày 3/12; overview/topics | 1 → 1 | 1 → 1 |
| 014 | Người giao chưa xác định trong title; Lan nhận đề cương, học liệu chưa nhận trong overview/topics | 1 → 1 | 0,75 → 1 |
| 015 | Vy kiểm tra độ trễ, ưu tiên cao, hạn mơ hồ; overview/topics | 1 → 1 | 1 → 1 |
| 016 | Dũng thay Bình, Cúc rà soát ưu tiên cao, video hoãn, nguyên nhân lỗi chưa rõ; overview/topics | 1 → 1 | 1 → 1 |

Người dùng đã xác nhận diễn đạt trung lập trong Case-004 phù hợp mà không yêu cầu nhắc lại danh tính chưa xác minh. Áp dụng đối xứng hai models: 3/3 substantive facts được bao phủ, không suy diễn danh tính. Case-014 title nêu người giao việc chưa xác định; người dùng đã đồng ý bảng đề xuất. Case-007 baseline vẫn thiếu hạn cũ và giữ 0,75. Bảng 32 responses đã được Quang phê duyệt và ghi vào artifacts cuối.

## 8. Regression tests

Mới thêm tests cho v2 direct/confirmation, confirmation một mình, source lạ/ngoài parent, unapproved contextual/other task/superseded evidence, case-006 canonical/alternative/raw exact/unresolved, mutation span/qualifier, profile/fingerprint/post-hoc và review binding. Các tests là offline với fixtures; không chứng minh semantic quality của model. Evaluation suite **207 passed in 6,54s**; full suite **1363 passed in 9,61s**; 0 failed. Dataset validation hợp lệ 16 cases; cả expectation v1/v2 validate đủ 18 actions. Joint generation provenance được xác minh lại thành công.

## 9–10. Offline re-evaluation và so sánh v1/v2

| LLM-04, 16 cases | Reviewed v1 | V2 post-hoc sau review |
|---|---:|---:|
| Action TP/FP/FN, F1 | 18/0/0, 100% | 18/0/0, 100% |
| Owner / priority | 18/18 / 18/18 | 18/18 / 18/18 |
| Raw exact | 16/18 | 16/18 |
| Supported span | 17/18 | 18/18 |
| Exact date / status | 5/5 / 18/18 | 5/5 / 18/18 |
| Temporal evidence | 16/18 | 18/18 |
| Fabricated/unsupported count | 1 | 0 |
| Missing deadlines / pending semantic resolutions | 0 / 0 | 0 / 0 |
| Summary coverage dev / holdout | 97,5% / 95,83% | 100% / 100% |

V2 figures được tính trên cùng responses và human matches/semantic annotations gốc, với adjudicated Summary coverage; không có inference mới. Mẫu số live date range bằng 0 nên N/A. Case-008 được chấp nhận theo danh sách evidence v2 đã duyệt, chứ không phải chứng minh mới về internal verifier.

## 11. So sánh historical baseline theo D23

Chấm lại cùng các adjudicated facts: LLM-03 development **97,5%**, holdout **100%**, tổng theo case **98,4375%**; LLM-04 development **100%**, holdout **100%**, tổng **100%**. Đây là mean có trọng số 10/6, không là trung bình giản đơn hai split. Reviewer Quang đã phê duyệt bảng điểm, với AI hỗ trợ. Action F1 baseline holdout 8 TP, 1 FP, 0 FN = 94,12%; LLM-04 8/0/0 = 100%.

## 12. Provenance và reproducibility

Live SHA `755499237995d28de3471af717327d2f0fe101b9`; original joint command `python -m evaluation.runner validate-acceptance-provenance` trên hai thư mục gốc trả `Development and holdout provenance validated.` Profile v2 có evaluation fingerprint riêng, response hashes và review digest; sidecars trong offline report có nhãn unverified, strict validation là lệnh riêng trên nguồn gốc. V1 metadata không bị đổi. Final results và adjudicated reviews nằm ngoài repo tại `~/Study_Space/SE-Evaluation-Results/llm04.5-remediation-final/{llm03,llm04}/{development,holdout}/`; mỗi split có `adjudicated-facts.json`, `adjudicated-review.json` và `report/report.json` cùng `report/report.md`. Proposed reviews và artifacts gốc giữ riêng.

Final evaluation fingerprints LLM-04: development `99f3f37ee8217c11bf42fd92b5545808c36ee4a12b60c0a025a38431260ebf7f`, holdout `1205ac430e7918b0123189d00c7aceef75741bbf5f2aa36e2a702cfca409a3d3`. Đã tính lại và so khớp fingerprint, SHA-256 review và từng response cho bốn split; historical profile không sinh evaluation fingerprint v2.

Để tái lập temporal v2, từ `apps/llm-service` dùng `python -m evaluation.runner run --responses-dir <original>/responses --provenance-dir <original>/metadata --split <development|holdout> --reviews <final>/adjudicated-review.json --evaluation-profile llm-04-temporal-v2 --output-dir <new-output>`. Dùng profile `historical` cho baseline. Chỉ thay output bằng đường dẫn mới; review SHA phải khớp saved response.

## 13. Checklist D19 sau remediation

| Target | V2 sau adjudication | Trạng thái |
|---|---|---|
| 16/16 extraction, Contract và structural 100% | 16/16 | PASS |
| Zero fabricated/unsupported resolutions | 0 theo overlay v2 | PASS |
| Zero unsupported published claims | 0/116 theo review gốc | PASS |
| Complete human review | Review gốc 16/16; adjudication 32 responses do Quang phê duyệt, AI hỗ trợ | PASS |
| Case-008 live pass; mandatory exact dates 4/4 | Ngày đúng 4/4; evidence 0004 được D21 đánh giá post-hoc | PASS theo v2 |
| No quality regression | coverage theo bảng Quang duyệt không giảm theo split | PASS |
| Dev Action F1 100%; holdout ≥94,12% | 100%; 100% | PASS |
| Owner/priority 100%; raw exact không regression theo split | 100%/100%; 90% và 87,5% | PASS |
| Summary hallucinations zero | 0 theo review gốc | PASS |
| Range cases | Không có live cases | N/A |

## 14. Giới hạn

Dataset synthetic nhỏ; historical holdout từng được dùng, không độc lập hoàn toàn; không có live range. Reviews có AI hỗ trợ; adjudication được Quang phê duyệt, không chứng minh review độc lập. Provider route, số generations và billed cost không được xác minh trong artifacts. Không có verifier trace từng segment và không chứng minh tổng quát với cuộc họp dài hoặc thực tế. Danh sách evidence v2 là annotation chặt theo hai case đã phê duyệt, không phải semantic verifier tổng quát.

## 15. Final acceptance recommendation

Giữ benchmark v1 **không đạt strict acceptance**. Sau D21–D25 và adjudication do Quang phê duyệt, các tiêu chí D19 áp dụng đạt trên kết quả v2 post-hoc. Đề xuất nghiệm thu LLM-04 theo kết quả remediation này; quyết định đóng công việc thuộc nhóm dự án. Kết quả không phải benchmark độc lập hay lần live evaluation mới. Không cần sửa production hay chạy live lại để thực hiện offline re-scoring này; quyết định về thay đổi runtime tương lai cần review và authorization riêng.

## 16. Final evaluation hardening F01–F04

| Finding | Root cause | Khắc phục |
|---|---|---|
| F01 | V1 entry chấp nhận trường ngoài schema, scorer có thể đọc contextual evidence của v2. | V1 yêu cầu đúng tập trường, từ chối contextual/unknown; v2 chỉ chấp nhận thay đổi đã duyệt. Case-008 pass v2, fail v1 theo frozen expectation. |
| F02 | V2 dựa vào nội dung file v1 mà không khóa digest trước khi tạo baseline. | Hàm dùng chung kiểm SHA-256 v1 cố định trước khi đọc làm baseline; live runner tái sử dụng cùng kiểm tra, không đổi generation fingerprint. |
| F03 | Runner suy ra trạng thái từ chuỗi reviewer identity. | Schema `llm-04.5d-review-v2` ghi `pending`/`approved` riêng; approval bind canonical review content và response hashes, cần reviewer và rationale. Legacy v1 vẫn hoạt động; v1 review không tự trở thành v2 approved. |
| F04 | Markdown luôn ghi LLM-03 và chỉ nêu historical deadline metrics. | Render đúng profile, temporal metrics, N/A, provenance, adjudication và cảnh báo post-hoc từ cùng JSON metrics. |

Migration tạo bản mới từ bốn adjudicated reviews Quang đã phê duyệt: không thay scores, semantic annotations, action matches hoặc response hashes; `migration.json` ghi SHA-256 review cũ và căn cứ phê duyệt. Trạng thái approval là assertion được ghi nhận, không phải chữ ký mật mã. Final validation mới nằm tại `~/Study_Space/SE-Evaluation-Results/llm04.5-hardening-validation/{llm03,llm04}/{development,holdout}/`, gồm `adjudicated-review-v2.json`, `migration.json` và `report-verified/` sau self-review.

Sau migration, evaluation fingerprint LLM-04 development là `c43dfdee335c31ed572aa516daac0dcd065eb2b3645e540770b917c5b651d33b`; holdout là `77777553a8906e8300f8076248c497372a55817c96e193c41444951df880fb58`. Các fingerprint đổi do schema và digest review đổi; scorer/overlay và generation provenance không đổi. Đã tính lại response SHA, review digest, fingerprint, đối chiếu JSON/Markdown và so sánh metrics với báo cáo 04.5D trước hardening: extraction 16/16, Action F1 100%, raw 16/18, supported span 18/18, exact 5/5, status/evidence 18/18, fabricated 0, Summary coverage 100% mỗi split, đều không đổi.

Validation thực tế: dataset 16 cases hợp lệ; v1/v2 mỗi overlay đủ 18 actions; joint generation provenance validated; evaluation **220 passed in 6,06s**, full suite **1376 passed in 9,12s**. Không có model call. Regression tests bao gồm unknown v1 fields, baseline v1 bị sửa/mất, review pending/approved và hash mismatch, case-008 v1/v2, Markdown profile/N/A; legacy và smoke nằm trong suite evaluation. V2 vẫn đáp ứng các tiêu chí D19 áp dụng theo review đã xác nhận; v1 vẫn strict acceptance not passed. Các giới hạn dataset, review và verifier trace ở §14 vẫn áp dụng.

## 17. PR #42 — Frozen evaluation identity

Profile v1 hiện đối chiếu mọi overlay với nội dung baseline đã xác minh SHA-256, gồm custom file và in-memory overlay; thay đổi expectation phải dùng version mới. Evaluation fingerprint schema `llm-04.5a-evaluation-v2` bind toàn bộ selected case IDs cùng response hash hoặc trạng thái missing. Vì vậy fingerprint schema v2 khác các fingerprint schema v1 đã lưu ở §12 và §16; đó là thay đổi identity của evaluation, không thay đổi generation fingerprints hoặc kết quả lịch sử. Regression tests kiểm tra ngày kỳ vọng bị sửa đồng thời trong expected và supported span, cũng như hai lần evaluation có cùng response nhưng selected cases khác nhau.

Validation offline: **222 evaluation tests passed (5,95s)**, **1378 full-suite tests passed (9,04s)**, dataset hợp lệ 16 cases và joint generation provenance validated. Chấm lại bốn split trên saved responses/review đã duyệt cho metrics trùng hoàn toàn báo cáo trước hardening identity; Action F1 100%, raw 16/18, supported spans 18/18, exact 5/5, status/evidence 18/18 và fabricated 0. Hai fingerprint schema v2 mới: development `345a2e8174c0f92e7d3279f638775ed2dbf1f2a2c8807a82d542c55b287c8e75`; holdout `8dfdd1c9ae9b32ef464420ca61b8b20d3339e674c93bbb2494b50b76e23bdfcd`. Reports mới được giữ ngoài repo tại `~/Study_Space/SE-Evaluation-Results/llm04.5-frozen-identity-validation/`; review hashes, fingerprint và từng response hash đã được đối chiếu. Không gọi model.

## 18. PR #42 — Pending action matching

Ambiguous action matches now remain pending rather than being counted as missing deadlines or unmatched claims. Matching-dependent temporal ratios expose confirmed numerators and denominators as provisional, with null final values until review is complete; pending propagates across cases. Structural safety checks remain independent of matching. Annotation completeness also requires completed action matching and semantic review. JSON and Markdown expose the pending state. Regression coverage includes paraphrases, partial and manual matching, confirmed missing actions, aggregation and structural failures.

The offline scorer is versioned `llm-04-temporal-scorer-v3` for expectation v1 and `llm-04-temporal-scorer-v4` for v2. The frozen live configuration retains its original scorer identity for generation provenance validation; no generation fingerprints were changed. New v2 evaluation fingerprints are `4f4935193d3f59161e49b5cf7d3bdfa60c5ec570d0ba265bd313ffbced3bc931` (development) and `ec9c5d2fbc8a298d5bb7537fe1d41a5b7846662a3e0d67af6b8da2ac9523741d` (holdout).

Offline re-evaluation of both LLM-03 and LLM-04 splits found no changes in previously reported quality metrics; original joint provenance validation passed. Evaluation tests: 226 passed; full llm-service suite: 1382 passed. The original v1 benchmark conclusion remains **evaluation completed — strict acceptance not passed**; v2 remains a post-hoc evaluation, not a new independent benchmark or live run.

## 19. PR #42 — Unresolved deadline correctness

The v1/v2 offline scorer incorrectly marked `unresolved_null_correctness` true whenever the prediction was unresolved and all date fields were null, even when the expectation required an exact date or range. The check now also requires the expected state to be `unresolved`. Regression coverage exercises exact-date → unresolved, date-range → unresolved, unresolved → unresolved, and unresolved → exact-date. Review of the remaining status-dependent metrics found no equivalent issue: temporal status compares expected and predicted status directly, while exact-date and range endpoint metrics keep expected applicable cases in their denominators when the prediction status differs.

Offline scorer versions are now `llm-04-temporal-scorer-v4` for v1 and `llm-04-temporal-scorer-v5` for v2. This changes evaluation fingerprints only; the frozen live-run scorer identity and original generation provenance remain unchanged. On the reviewed LLM-04 responses, the new v2 fingerprints are `074c10a8f2111fd23231958116e9c37633b6a88ddb5ef9ddeb7519288909bb97` (development) and `b2140a5f6aed468f108871762b2e14e4cdc1673c7655c612d3ff1a4a918fe2a6` (holdout). Offline regression was run on the saved reviewed responses for all four LLM-03/LLM-04 development and holdout splits. The existing quality metrics remained unchanged. Dataset validation, both frozen expectation overlays, and original joint provenance validated; the evaluation suite passed 230 tests. No model API was called. The full llm-service suite was not rerun because the change is isolated to offline evaluation scoring, as requested.
