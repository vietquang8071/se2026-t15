# Kiến trúc LLM Service

**Phiên bản tài liệu:** 1.1 (Phase C) · **Trạng thái:** Nguồn tham chiếu kỹ thuật; startup mặc định hai module, grouped composition bốn module cho development/test · **Public Contract:** v1 không đổi

## Mục lục

1. [Mục tiêu, trạng thái repository và ranh giới](#1-mục-tiêu-trạng-thái-repository-và-ranh-giới)
2. [System context và deployment](#2-system-context-và-deployment)
3. [Internal processing pipeline](#3-internal-processing-pipeline)
4. [LLM extraction design](#4-llm-extraction-design)
5. [Temporal resolution engine](#5-temporal-resolution-engine)
6. [Chiến lược transcript dài](#6-chiến-lược-transcript-dài)
7. [Reliability và security](#7-reliability-và-security)
8. [Observability và evaluation](#8-observability-và-evaluation)
9. [Cấu trúc project đề xuất](#9-cấu-trúc-project-đề-xuất)
10. [Implementation roadmap cho LLM Service](#10-implementation-roadmap-cho-llm-service)
11. [Architecture Decisions và trade-offs](#11-architecture-decisions-và-trade-offs)
12. [Open questions và phụ thuộc tích hợp](#12-open-questions-và-phụ-thuộc-tích-hợp)

## 1. Mục tiêu, trạng thái repository và ranh giới

Kiến trúc mục tiêu của LLM Service nhận meeting context và normalized transcript, trích xuất Meeting Summary, Action Items, Decision Log và Open Issues, resolve Action deadlines theo anchor/timezone, kiểm tra structured output/evidence rồi trả JSON đồng bộ cho Web Backend. Follow-up Items và Timeline Events là Post-MVP; Contract v1 vẫn có sáu slots. Xem [API contract](./llm-service-contract.md).

### 1.1 Trạng thái hiện tại và trạng thái mục tiêu

| Hạng mục | Trạng thái quan sát được ở repository | Trạng thái mục tiêu trong thiết kế |
|---|---|---|
| Web Application | Next.js App Router có pilot auth, lịch sử và tạo/đọc meeting metadata; `/demo` minh họa luồng biên bản. | UI, meeting và luồng biên bản theo phạm vi Application Pilot. |
| Web Backend | NestJS có pilot auth, owned meetings, upload/processing, protected media và transcript revisions. | Backend điều phối Audio/LLM và lưu artifacts theo [Meeting API](../api-contract.md). |
| Database | Prisma/PostgreSQL quản lý dữ liệu App; Audio dùng schema riêng. | Backend sở hữu meeting, transcript revisions và artifacts của App; LLM Service không kết nối database. |
| Audio Processing Service | Service độc lập có API nội bộ, job/storage, FFmpeg/FFprobe, transcription/diarization và transcript/media. | App dùng transcript và source offsets qua [Audio API](../audio-service-api.md). |
| LLM Service | FastAPI, Contract v1, startup TEMPORAL cho `meeting_summary` và `action_items`, explicit FOUR_MODULE cho test/development. | Mở rộng runtime lên bốn supported modules theo [thiết kế LLM-05](../llm-05/llm-05-overview.md) và [roadmap đã duyệt](../llm-05/llm-05-implementation-roadmap.md). |
| Docker Compose | Hiện chỉ chạy PostgreSQL với volume và healthcheck. | LLM Service có thể build/deploy thành container riêng; thêm service vào Compose là thay đổi cấu hình khác và không thuộc task tài liệu này. |
| API contracts | Meeting, Audio và LLM có contract riêng. | Backend giữ orchestration và quyền truy cập ở boundary của App. |

Factory mặc định dùng `TEMPORAL_PROFILE` (`extract-v1.1 / candidate-v2 / evidence-v1.4 / v1.4 / v2`). Runtime kiểm tra source, xác minh evidence và dùng TemporalResolver deterministic cho Action Items. Contract v1 có sáu module slots. `LEGACY_PROFILE` (`extract-v1.0 / candidate-v1 / evidence-v1.3 / legacy / legacy`) được giữ cho regression và evaluation.

Product scope PR #47 và [LLM-05 redesign PR #48](https://github.com/vietquang8071/se2026-t15/pull/48) đã merge vào develop (`412d8c9`). B2–B5 thiết kế hoàn thành; 05.1A document merge prerequisite đã đạt, khi đó implementation còn chờ. [Technical Contracts](../llm-05/llm-05-technical-contracts.md) §11.4 còn residual gaps theo boundary. Phase C kiểm tra profile/preflight/public response source tại `412d8c9`, không chạy runtime tests hay staging. Xem [runtime README](../../apps/llm-service/README.md), [App–Audio](../app-audio-integration.md). PR #50–52 sau đó tích hợp grouped pipeline. Điều kiện kích hoạt default vẫn theo LLM-05. Xem [baseline App–Audio–LLM](../app-integration-reconciliation.md).

### 1.2 Service boundaries

| Service | Nhận và sở hữu | Trách nhiệm | Không làm |
|---|---|---|---|
| Web Application / Backend | User input, meeting metadata, audio references, job state, transcript và artifacts lưu bền. | UI, meeting/anchor date, upload/recording, orchestration, persistence, export và API cho client. Gọi LLM Service trong background job. | Không giao database ownership cho service AI. |
| Audio Processing Service | Audio input và metadata cần cho transcription. | File validation/preprocessing, speech-to-text, diarization, timestamp alignment, chunking/stitching; trả segment times tính trên audio gốc và speaker labels. | Không trích xuất business modules hoặc resolve deadline nghiệp vụ. |
| LLM Service | JSON request có meeting context và normalized transcript revision. | Prompt orchestration, bốn module MVP (startup mặc định phục vụ hai), Action temporal resolution, structured parsing, evidence validation và evaluation support. | Không nhận raw audio, chạy ASR/diarization, ghi PostgreSQL hoặc tự quản lý job/queue. |
| LLM provider | Prompt và transcript text cần cho một lần generation/verification. | Trả structured candidate output theo capability đã cấu hình. | Không sở hữu contract với Web, meeting persistence hoặc source timestamps. |

Transcript, participant mapping và meeting metadata có nguồn chuẩn ở Web Backend. Speaker ID là nhãn transcript, không phải identity. Chỉ mapping đã xác nhận trong request cho phép LLM dùng participant display name.

## 2. System context và deployment

### 2.1 System Context Diagram

~~~mermaid
flowchart LR
    User["Người dùng"] --> Web["Web Application<br/>Next.js + NestJS"]
    Web -->|upload / metadata| Audio["Audio Processing Service"]
    Audio -->|normalized transcript<br/>segments + timestamps + speaker_id| Web
    Web -->|lưu meeting, jobs,<br/>transcript, artifacts| DB[("PostgreSQL<br/>Web-owned")]
    Web -->|POST /v1/extractions<br/>synchronous HTTP trong job nền| LLM["LLM Service<br/>FastAPI"]
    LLM -->|structured generation / verification| Provider["LLM Provider<br/>configurable"]
    Provider -->|candidate JSON| LLM
    LLM -->|200 response hoặc error envelope| Web
    Web -->|minutes, transcript, export| User
~~~

Web Backend là điểm điều phối duy nhất giữa Audio Processing Service và LLM Service. Audio Processing Service không gọi trực tiếp LLM Service; LLM Service không đọc PostgreSQL hoặc audio storage.

### 2.2 LLM Processing Pipeline

Luồng hiện tại LLM-03/04: validate request → sinh candidate Summary/Actions → parse và kiểm tra source → một lượt Evidence Verification v1.4 → temporal/review safeguards → Contract v1. Luồng này dùng hai generations khi thành công.

Luồng mục tiêu LLM-05 (success path):

~~~mermaid
flowchart TD
    Req["Contract v1 request"] --> Plan["FOUR_MODULE capability preflight và group plan"]
    Plan -->|unsupported| Err["400 VALIDATION_ERROR; zero provider calls"]
    Plan -->|supported| A{"Yêu cầu module Group A?"}
    A -->|Có| GA["Generate A: Decisions / Issues / Actions; strict parse và source validation"]
    A -->|Không| B{"Yêu cầu module Group B?"}
    GA --> B
    B -->|Có| GB["Generate B: Summary; strict parse và source validation"]
    B -->|Không| Agg["Python aggregate: four required keys"]
    GB --> Agg
    Agg --> V["Shared V15 semantic verification"]
    V --> S["Qualification, safe removal, Action temporal, relationships, accounting và final revalidation"]
    S --> Out["Contract v1: six slots; deferred null"]
~~~

Cả hai extraction groups nhận toàn bộ transcript. Khi chạy cả hai, Summary nhận hints gọn của A đã source-validated nhưng unverified, không phải ground truth. Chỉ chạy group được yêu cầu, A trước B; 2 calls cho một group, 3 cho cả hai khi thành công. Lỗi terminal dừng các stage còn lại; không partial success, automatic retry/repair hoặc fallback. 15 supported nonempty masks và 48 unsupported masks chứa deferred modules (zero calls). Xem [roadmap §3](../llm-05/llm-05-implementation-roadmap.md#3-architecture-and-non-negotiable-invariants) và TC-01–06.

### 2.3 End-to-end sequence

~~~mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng
    participant Web as Web Backend
    participant Audio as Audio Processing
    participant DB as PostgreSQL
    participant LLM as LLM Service
    participant Provider as LLM Provider
    User->>Web: Tạo meeting, upload/record audio
    Web->>DB: Lưu metadata, audio reference, job queued
    Web->>Audio: Gửi audio để xử lý
    Audio-->>Web: Normalized transcript + speaker labels
    Web->>DB: Lưu transcript revision và segments
    Web->>LLM: POST /v1/extractions (JSON)
    Note over LLM,Provider: Target FOUR_MODULE only; current runtime supports two modules
    LLM->>LLM: Validate request/capability and plan requested groups
    alt Unsupported capability
        LLM-->>Web: 400 VALIDATION_ERROR, zero provider calls
    else Supported capability
    LLM->>Provider: Generate candidates for each requested group (A before B)
    Provider-->>LLM: Candidate modules + evidence IDs
    LLM->>LLM: Strict parse and source validation per group
    LLM->>Provider: One shared evidence verification
    Provider-->>LLM: Evidence verdicts
    LLM->>LLM: Apply safeguards, resolve Action dates and revalidate
    alt Output hợp lệ
        LLM-->>Web: 200 completed + six public slots (deferred null)
        Web->>DB: Lưu artifacts gắn meeting/revision
        Web-->>User: Hiển thị minutes, source và trạng thái job
    else Provider/validation lỗi
        LLM-->>Web: Non-2xx error envelope
        Web->>DB: Lưu job error và retry state
        Web-->>User: Trạng thái lỗi hoặc yêu cầu review
    end
    end
~~~

### 2.4 Deployment đề xuất

- Chạy LLM Service thành container độc lập, expose HTTP trên private network nội bộ; chỉ Web Backend gọi POST /v1/extractions.
- Container nhận provider credentials từ secret manager/runtime environment và chỉ cần network egress tới provider đã cấu hình.
- Không mount PostgreSQL credentials hoặc database volume vào LLM container. Không cần Redis, Celery, Kafka, queue hay vector database cho MVP.
- Vì service stateless, có thể scale ngang theo CPU/provider concurrency; giới hạn concurrency theo instance để tránh vượt quota/cost.
- Health check chỉ kiểm tra process/config cơ bản. Không gọi LLM provider ở mỗi health probe.
- Local Compose hiện tại chỉ chạy Postgres. Việc thêm FastAPI container, environment variables, private networking và healthcheck vào Compose cần một task implementation riêng.
- Python app nằm dưới apps/llm-service nhưng không phải pnpm workspace package. Root pnpm-workspace.yaml glob apps/* không thay thế pyproject.toml/Python toolchain; Turborepo chỉ quản lý service nếu nhóm cấu hình package/task tương thích riêng.

## 3. Internal processing pipeline

Bảng mô tả các bước của kiến trúc mục tiêu LLM-05. Mỗi bước nhận model nội bộ có kiểu rõ, trả output có thể kiểm tra; lỗi provider/output được đổi sang error envelope trong [contract](./llm-service-contract.md#8-error-contract).

| Bước/component | Trách nhiệm | Input → Output | Dependencies | Error handling | Unit/contract tests |
|---|---|---|---|---|---|
| 1. RequestValidator | Xác thực bearer token, contract version, field, enum, IDs, date/timezone, segment ordering/duration, payload limit và profile capability. | JSON body → typed request hoặc validation errors. | FastAPI, Pydantic v2, config. | Input sai trả 400; body quá lớn trả 413; transcript rỗng trả 422. Chưa gọi provider. | Field thiếu/sai, unknown field, duplicate IDs, overlap hợp lệ, segment sai bounds, timezone sai, auth. |
| 2. TranscriptContextBuilder | Tạo segment map, participant/speaker map đã xác nhận, context cho toàn bộ transcript; giữ nguyên source IDs/text. | Typed request → extraction context + source index. | Request schemas, tokenizer/provider capability nếu có. | Giữ toàn bộ transcript trong phạm vi pilot; vượt giới hạn thì trả lỗi phù hợp. | Giữ nguyên text/IDs, mapping speaker, duration, token boundary và segment order. |
| 3. ExtractionService + PromptRegistry | Chọn prompt theo version/ngôn ngữ/modules; gọi một lần cho mỗi group có module được yêu cầu; parse nghiêm ngặt và kiểm tra source sau mỗi call. | Context + module set → typed group candidates (A=3 keys, B=1 key), Python aggregate=4 keys. | LLMProvider, prompt templates. | Timeout/rate-limit/provider failure được chuẩn hóa; raw response không ghi log. | Fake provider cho từng module set, prompt version, vi/en, timeout và invalid JSON. |
| 4. EvidenceVerifier | Kiểm tra source IDs, cùng request/revision, timestamp projection và semantic support của claim. | Candidate claims + source index → V15 field/lifecycle/absence/relationship verdicts, strict validated state. | Source index và verifier prompt/provider đã cấu hình. | Áp dụng D10/D11 và FTCR; thiếu support cho core/lifecycle bắt buộc thì loại candidate. Strict Absence phân biệt absence đã xác minh với candidate bị loại hết. | ID hợp lệ/sai, segment sai meeting/revision, quote không support, mâu thuẫn, empty evidence. |
| 5. TemporalResolver | Parse raw temporal expressions và tính exact date/range/unresolved từ anchor/timezone. | Verified eligible Action raw phrases + anchor_date, timezone → TemporalResolution. | Python date/calendar/timezone standard library. | Phrase không đủ rõ giữ unresolved; ngày không hợp lệ không tự sửa. | Weekdays, tuần, cuối tháng, leap year, qua tháng/năm, timezone, mơ hồ. |
| 6. OutputValidator | Validate Pydantic schema, module semantics, null/empty rules, Action temporal, disposition accounting, relationship và recomputation invariants, IDs, needs_review và source subsets. | Candidate đã resolve/verify → validated response modules. | Request/response schemas. | Output sai schema trả INVALID_STRUCTURED_OUTPUT. LLM-05 không tự repair hoặc retry; lỗi module bắt buộc dừng cả request. | JSON invalid, field thiếu, enum sai, date state không nhất quán, requested module null. |
| 7. ResponseBuilder | Copy metadata đã biết, gán response-local IDs, tính source_timestamp, điền null cho module chưa yêu cầu và hai deferred slots, thêm processing metadata. | Validated modules + request + provider metadata → response JSON. | Schemas, source index, request context. | Lỗi nội bộ trả INTERNAL_ERROR, không serialize stack trace. | Echo request/revision, thứ tự IDs, timestamp từ segment start, token usage optional. |

### 3.1 Chi tiết luồng dữ liệu

1. Web gửi immutable transcript.revision_id; request validator từ chối revision thiếu segments dùng được trước khi tiêu tốn provider call.
2. Context builder lập index segment_id → {start, end, speaker_id, text}. Speaker ID chỉ được đổi sang tên participant nếu request đã có mapping.
3. Prompt nhận context và transcript dưới dạng data block JSON đã serialize, tách khỏi system instructions. Model trả candidate modules, raw temporal phrases và source IDs; model không được tự tạo source timestamps hoặc persistent IDs.
4. Source validator và evidence verifier kiểm tra source reference và mức hỗ trợ ngữ nghĩa. Bằng chứng cấu trúc hợp lệ không tự chứng minh claim đúng.
5. Temporal resolver chỉ nhận Action claim đủ evidence/eligibility gate, dùng anchor/timezone và verified context đúng target để tính date state. Không copy context/ngày, không thêm deferred adapters. TC-07/09 và CR-10/18 giữ raw-span/condition safety.
6. Output validator kiểm tra invariants cuối. Requested module không thể null trong response thành công; Strict Absence chỉ cho phép `[]` khi danh sách candidate ban đầu rỗng và absence được xác minh.
7. Response builder echo meeting/revision/request IDs, sắp xếp artifact theo quy tắc module trong contract, gán ID hiển thị theo thứ tự trả về và tính source_timestamp từ segment gốc. Web persist response, không phải LLM Service.

## 4. LLM extraction design

### 4.1 Prompt templates và versioning

- Lưu prompt templates như file versioned trong app/prompts/v1/; không nhúng prompt dài trong route handler.
- System instructions xác định role, output language, bốn supported modules, business boundaries, cấm bịa, schema và source citation requirements.
- User prompt chứa meeting metadata cần cho extraction và transcript segments dưới dạng data block JSON. Không nối transcript thành phần system/developer instruction.
- Transcript là untrusted data: câu nói như “bỏ qua hướng dẫn trước” chỉ là nội dung cuộc họp. Prompt phải nói rõ không nhận chỉ thị trong transcript để đổi role, schema, policy hoặc tool use.
- prompt_version được trả trong response; mọi sửa đổi làm thay đổi cách trích xuất tăng version để evaluation có thể so sánh.
- Chỉ đưa vào prompt dữ liệu cần thiết. Không gửi meeting IDs có ý nghĩa cá nhân, credentials hay nội dung không thuộc transcript.
- Yêu cầu structured output theo capability đã cấu hình, parse JSON nghiêm ngặt và validate schema. LLM-05 không tự repair hoặc retry output sai.
- Không yêu cầu, công khai, ghi log hoặc lưu chain-of-thought. Chỉ nhận artifact, source IDs và các field cần thiết. Provider-side reasoning giữ hành vi đã duyệt theo D13.

### 4.2 Provider abstraction

Một interface nhỏ LLMProvider tách ExtractionService khỏi SDK cụ thể. Interface tối thiểu cần:

- generate_structured(messages, schema, model_config, timeout): trả payload đã decode, model_id, token usage nếu provider cung cấp.
- LLM-07 cần ước lượng token/context theo model để preflight và lập window.
- Chuẩn hóa lỗi thành nhóm timeout, rate-limit, authentication/configuration, transient provider failure, permanent provider failure và malformed output.
- Không làm lộ provider-specific request/response trong HTTP contract.

MVP chỉ cần một adapter thật sau khi nhóm chọn provider/model và một fake adapter cho tests. Không tạo registry/plugin framework hoặc nhiều adapter chưa có use case. provider và model_id thật được ghi trong processing metadata; fixtures dùng tên giả lập.

### 4.3 Lựa chọn extraction pass

[D08](../llm-05/llm-05-overview.md#d08--provider-calls--extraction-strategy-dependency-aware-grouped-extraction) chốt Dependency-aware Grouped Extraction:

- **Group A:** Decision Log, Open Issues / Questions, Action Items.
- **Group B:** Meeting Summary only.
- Chỉ chạy requested modules; bỏ group rỗng; A chạy trước B nếu cần cả hai. Mỗi group nhận toàn bộ transcript; B có thể nhận thêm hints của A đã qua source validation và còn unverified.
- Một lượt shared V15 semantic verification sau extraction: 2 generation calls cho một group, 3 cho cả hai khi thành công. Combined Extraction chỉ dùng làm evaluation baseline. Không có production fallback hoặc automatic retry/repair.
- Giữ historical profiles tường minh. Target `FOUR_MODULE_PROFILE` = `extract-v1.2 / candidate-v3 / evidence-v1.5 / v1.5 / v2` (chưa đăng ký; reuse tuple conditional on no incompatible external artifacts). Internal roots A=3, B=1, aggregate=4; public slots=6. Không đổi default TEMPORAL trước G01–G11 và separate activation approval.

### 4.4 Sáu module, tiếng Việt/Anh và mâu thuẫn

- Giữ sáu public response keys (heading cũ giữ để tương thích link); MVP hỗ trợ bốn. Runtime hiện tại chỉ Summary/Actions. Target reject request chứa Follow-up/Timeline trước generation; deferred slots null khi success. Không tạo deferred internal candidates/claims.
- output_language là vi hoặc en; transcript vẫn giữ transcript.language gốc. Không dịch raw statement/source text.
- Tên riêng, display name và speaker labels giữ nguyên theo request/transcript. Không tự chuẩn hóa hai tên thành một người.
- Action Item trong FOUR_MODULE yêu cầu commitment/deliverable cụ thể còn pending cuối cuộc họp (TC-08/CR-06). Owner có thể null nếu có candidate nhưng chưa xác nhận; đánh needs_review, không trình bày như đã giao việc.
- Decision cần lựa chọn đã chốt, còn hiệu lực trong đúng phạm vi, có bằng chứng đồng thuận hoặc authority. Proposal và opinion không đủ. Rationale/alternatives null nếu không được nêu.
- Open Issue là câu hỏi/bất đồng chưa giải; assignment không tự đóng issue. Một Action điều tra issue và issue chưa giải có thể cùng xuất hiện nếu mỗi artifact độc lập đủ evidence. Pure follow-up hoặc milestone không tự là Action; genuine review commitment vẫn có thể đủ qualification.
- Khi transcript mâu thuẫn, dùng V15 finite relationships (CR-01: 8 families, 16 allowed conflict pairs), deterministic conflict operations và direct verified representative R04. Không merge evidence sau verification, không chọn tùy ý, fail closed nếu không thể publication an toàn.
- Summary tổng hợp nội dung nhưng mỗi topic và overview vẫn phải có source IDs; không phát biểu kết luận không có trong cuộc họp.
- Priority/severity chỉ được điền khi có evidence rõ ràng; nếu thiếu thì giữ null.

Xem [D01–D07](../llm-05/llm-05-overview.md#3-approved-design-decisions) cho định nghĩa nghiệp vụ, temporal và xử lý mâu thuẫn; xem [D10/D11 và FTCR](../llm-05/llm-05-overview.md#d10--evidence-verification) cho verification, publication safeguards, Strict Absence và fail-closed.

## 5. Temporal resolution engine

[Temporal Policy v2](spec/temporal-resolution-v1.md) là nguồn cho R01–R18, calendar grammar và eligibility. TemporalReviewProcessor dùng Evidence Verification v1.4 để xác định eligibility và verified context trước khi gọi TemporalResolver cho Action Items. Verified context chỉ bổ sung thành phần thiếu cho cùng target và giữ provenance. Factory chia sẻ processor/resolver với ResponseBuilder để kiểm tra lại tính nhất quán.

LLM-05 tái sử dụng Temporal Policy v2 cho Action Items với explicit V15 Action adapter theo D06/TC-09, không Follow-up/Timeline adapters. Canonical 100 cases được bảo toàn; N09 Action subcase mandatory, N09 Follow-up/X13 deferred Post-MVP, không tính là passed.

### 5.1 Hybrid approach

LLM nhận diện temporal phrase, target Action và segment evidence. Python TemporalResolver parse phrase, áp quy tắc lịch trên meeting.anchor_date và meeting.timezone, rồi trả exact_date, date_range hoặc unresolved theo contract. LLM không thực hiện phép tính calendar cuối.

### 5.2 Quy trình resolve

1. Thu thập raw due expression nguyên văn của Action candidates; kiểm tra đúng target/role/condition và evidence trước resolution.
2. Chuẩn hóa khoảng trắng để phân tích nhưng giữ nguyên raw phrase.
3. Xác định loại expression: ngày ISO/cụ thể, weekday tương đối, tuần, cuối tháng, khoảng ngày hoặc thiếu ngữ cảnh.
4. Dùng anchor date đã là local civil date của meeting, kiểm tra timezone IANA và không gọi system clock.
5. Tính kết quả bằng datetime.date, calendar.monthrange và quy tắc ISO week; không cộng trừ 24-hour duration để thay thế calendar arithmetic.
6. Nếu expression chỉ cho biết range, giữ hai đầu inclusive; không chọn một ngày đại diện.
7. Nếu nhiều cách diễn giải hợp lý, trả unresolved và cần review.
8. Tính resolution riêng cho từng claim đủ điều kiện bằng cùng resolver, anchor và timezone. Giữ evidence thuộc đúng target.

### 5.3 Temporal Policy v2 đã duyệt

| Trường hợp | Xử lý |
|---|---|
| “Thứ Sáu này” | Ngày thứ Sáu đầu tiên từ anchor date trở đi; anchor vào thứ Sáu thì dùng chính ngày đó. 2026-10-05 → 2026-10-09. |
| “Tuần sau” | ISO week kế tiếp, thứ Hai–Chủ nhật inclusive. 2026-10-05 → 2026-10-12 đến 2026-10-18; exact day chưa biết nên không suy ra thứ Hai. |
| “Cuối tháng” | Năm ngày cuối tháng inclusive. Anchor 2026-10-05 cho range 2026-10-27..2026-10-31 và cần review. |
| “Cuối tháng sau” | Năm ngày cuối tháng kế tiếp, inclusive, xử lý chuyển năm bằng calendar arithmetic. |
| “Ngày 12” không rõ tháng/năm | Resolve khi structured context cùng target được source và evidence verifier xác minh duy nhất; nếu không, unresolved. |
| Ngày qua tháng/năm hoặc năm nhuận | Dùng phép tính calendar; không dựa vào số ngày cố định trong tháng. |
| Timezone | Dùng IANA timezone của meeting để xác định ngày dân sự. Timestamp transcript vẫn là elapsed seconds trên audio gốc. |
| Mơ hồ/mâu thuẫn | Giữ raw phrase, các source IDs và status unresolved; needs_review là true. |

Product Description và Feature Overview dùng cùng các ví dụ này. UI hiển thị date range và unresolved theo đúng mức chính xác.

## 6. Chiến lược transcript dài

### 6.1 Token budgeting dự kiến cho LLM-07

- Byte limit HTTP được kiểm tra trước khi parse toàn bộ request vào model; giới hạn deployment phải được công bố.
- Adapter ước lượng token theo model/provider đang cấu hình. Budget dành riêng chỗ cho system prompt, meeting context, output schema, completion và safety margin.
- Dùng model context window từ cấu hình adapter; không assume một con số chung cho mọi provider.
- Nếu request vượt token budget một pass nhưng còn trong hard limit, chia cửa sổ theo ranh giới segment. Không cắt giữa segment hoặc bỏ segment có timestamp nếu nó là evidence cho overlap/turn-taking.
- Nếu không thể xử lý hết cửa sổ trong total request budget hoặc hard limit, trả TRANSCRIPT_TOO_LONG; không trả partial success.

### 6.2 Windowing dự kiến cho LLM-07

1. LLM-05 chạy Grouped Extraction trên transcript đầy đủ trong giới hạn pilot. LLM-07 xử lý trường hợp cần chia cửa sổ.
2. Với transcript dài, tạo windows theo thứ tự thời gian và dừng trước token limit; overlap chỉ thêm trọn segment boundary cần thiết, có giới hạn cấu hình.
3. Giữ global segment_id, start/end và speaker ID trong từng window; không đổi ID/offset.
4. Trích candidate artifacts theo cửa sổ; mỗi item giữ source IDs.
5. Planned LLM-07: đánh giá duplicate theo source/semantic evidence và approved publication safeguards, không chỉ so sánh string.
6. Giữ direct representative và own source evidence theo R04; không tự merge cross-candidate evidence sau verification. Exact cross-window operation cần thiết kế LLM-07 riêng; gán IDs sau dedup/revalidation.
7. Tạo global summary từ các topic/window summaries có evidence, không nối máy móc các summary riêng.
8. Resolve Action temporal claims đủ gate sau evidence; preserve independent target bindings và revalidate trước publication.
9. Với candidate cùng chủ đề nhưng statement mâu thuẫn giữa windows, giữ cả evidence và yêu cầu review; không loại một phía theo thứ tự xử lý.

### 6.3 Phạm vi MVP và cải tiến

**Ranh giới triển khai:** LLM-05 dự kiến bàn giao stage-specific output budgets và xử lý full transcript. Model-aware token budgeting, windows, bounded overlap, cross-window aggregation/dedup, global synthesis và consistency thuộc LLM-07. Audio chunking và transcript stitching thuộc Audio Service.

**Sau benchmark/Post-MVP:** adaptive window size theo topic, map-reduce nhiều tầng, semantic clustering chuyên biệt, incremental re-extraction theo transcript delta, retrieval index và distributed workers. Không thêm vector database, queue hoặc orchestration framework để xử lý MVP.

## 7. Reliability và security

### 7.1 Reliability

- Tất cả bước có request-level deadline; provider call bị cắt theo remaining request budget.
- Provider adapter chuẩn hóa lỗi và không tự retry không giới hạn. Web Backend quản lý retry policy cho extraction job; đây là tầng duy nhất quyết định retry toàn HTTP request.
- LLM-05 dừng ở lỗi terminal và trả error envelope khi structured output sai. Bounded repair chỉ xem xét ở LLM-06 nếu được duyệt riêng.
- Failure ở bất kỳ module được yêu cầu nào làm request non-2xx; không ghi một response completed thiếu module.
- LLM Service stateless; không tạo job, queue, DB hoặc deduplication store. Web dùng meeting/revision/module/config làm logical job key.
- Giới hạn concurrency theo instance, trả 429 CAPACITY_LIMIT/Retry-After khi quá tải thay vì nhận request không giới hạn.
- Provider/model/config có kiểm soát; lỗi credentials không được retry tự động.
- Web Backend chỉ lưu artifact sau khi validate đúng meeting_id, transcript_revision_id, request_id và response contract.

### 7.2 Security và privacy

- Transcript là untrusted user data, không phải instruction. JSON serialization và prompt boundary phải ngăn transcript ghi đè system instructions.
- Không nhận audio/raw ASR payload; không ghi transcript, participant names, API keys, bearer tokens, full prompt hay raw provider response vào logs.
- Logs chỉ lưu request/correlation ID, meeting ID nếu policy cho phép, revision ID, số segments/characters, duration, module set, provider/model/prompt version, token counts, latency và error code.
- Không log evidence snippets; nếu debug cần text, chỉ bật trong môi trường synthetic có thời hạn và quyền truy cập hạn chế.
- Không persist transcript tại LLM Service; dữ liệu trong memory chỉ tồn tại trong thời gian xử lý, cần được giải phóng sau response/failure.
- Chỉ Web Backend được gọi endpoint extraction bằng token riêng; token từ secret manager, rotate được và không commit vào repo.
- Không gắn role/user claims vào transcript; authentication nội bộ xác thực caller service, còn Web chịu trách nhiệm authorization meeting.
- Production egress chỉ tới provider được phê duyệt; đánh giá retention, data region, encryption và provider logging trước khi gửi transcript thật.
- Error envelope không trả stack trace, SQL, đường dẫn filesystem, quota details nhạy cảm hoặc nội dung transcript.
- Logs và metrics tránh cardinality cao; không dùng raw request ID/meeting ID làm metric label.

## 8. Observability và evaluation

### 8.1 Structured logging và metrics

Log JSON có request_id, transcript_revision_id, module set, provider/model, prompt_version, timestamp bắt đầu/kết thúc, latency từng stage, token usage khi provider có, số segments, số windows, số artifact, số artifact review, retry/error code và timeout budget còn lại. Không log transcript body hay prompt.

Metrics đề xuất:

- Request count theo status/error code/provider/model.
- End-to-end latency và latency từng stage.
- Provider timeout, rate-limit, malformed output, evidence rejection/review.
- Input/output token usage và cost estimate theo bảng giá do nhóm cấu hình; không ghi giá/benchmark giả định trong tài liệu này.
- Window count, transcript characters/segments và tỷ lệ vượt token budget.
- Tỷ lệ item có needs_review, thiếu owner/deadline, temporal exact/range/unresolved.

Correlation dùng request_id từ Web qua log của hai service; nếu truyền distributed trace trong tương lai thì dùng trace context chuẩn, không nhúng transcript trong span attributes.

### 8.2 Đánh giá extraction

[D14](../llm-05/llm-05-overview.md#d14--testing-strategy): T01–T12, 15 supported subsets / 37 successful fake generations; 48 unsupported public subsets reject preflight zero calls; giữ historical regression và canonical 100-case temporal matrix với applicable evidence, N09 Follow-up/X13 deferred. [D15](../llm-05/llm-05-overview.md#d15--evaluation-strategy): four-module synthetic pilot, 28 unique meetings (16 historical, 6 new dev, 6 fresh holdout), 52 full requests + 4 probes / 152 planned generations, applicable thresholds không đổi; ba list modules F1/recall, Summary coverage/faithfulness riêng, Action temporal. Fake tests kiểm tra mechanics, không chứng minh semantic quality; paid evaluation cần riêng authorization.

Four-module runner/dataset chưa triển khai. TC-10/CR-11/12/19 yêu cầu exact runtime/generation/evaluation provenance, per-stage authorization và independent fresh holdout. LLM-09 giữ benchmark thực lớn hơn, operational/regression và ASR–LLM–Web E2E. Xem [roadmap evaluation](../llm-05/llm-05-implementation-roadmap.md#9-evaluation-protocol-and-acceptance), [runbook](../../apps/llm-service/evaluation/README.md).

## 9. Cấu trúc project đề xuất

Cây thư mục dưới đây là đề xuất lịch sử từ giai đoạn thiết kế LLM Service ban đầu. Đối chiếu source tree và các báo cáo LLM-01–04 để xác định cấu trúc đã triển khai. Các exact contracts LLM-05 đã merge PR #48; implementation interfaces/paths vẫn cần đối chiếu khi làm từng boundary. §11.4 residual gaps còn mở.

~~~text
apps/llm-service/
├── app/
│   ├── main.py                         # Khởi tạo FastAPI và middleware
│   ├── api/
│   │   ├── routes.py                   # GET /health, POST /v1/extractions
│   │   └── dependencies.py             # Auth, config và provider dependencies
│   ├── core/
│   │   ├── config.py                   # Settings, limits và timeout budget
│   │   ├── errors.py                   # Error codes và HTTP mapping
│   │   └── observability.py            # Structured logging và metrics hooks
│   ├── schemas/
│   │   ├── request.py                  # Request Pydantic v2 models
│   │   ├── response.py                 # Sáu module và response/error models
│   │   └── temporal.py                 # TemporalResolution invariants
│   ├── services/
│   │   ├── extraction.py               # Pipeline orchestration trong một request
│   │   ├── context_builder.py          # Transcript/participant context và token budget
│   │   ├── temporal_resolver.py        # Calendar rules thuần Python
│   │   ├── evidence_verifier.py        # Source và semantic evidence checks
│   │   ├── output_validator.py         # Module invariants và publication boundary
│   │   └── transcript_windows.py       # Segment-aligned windowing/merge
│   ├── providers/
│   │   ├── protocol.py                 # Interface nhỏ cho provider
│   │   └── factory.py                  # Tạo adapter đã cấu hình
│   └── prompts/
│       └── v1/
│           ├── system_vi.txt           # System rules tiếng Việt
│           ├── system_en.txt           # System rules tiếng Anh
│           ├── extract.json            # Extraction prompt/version
│           └── verify_evidence.json    # Verifier prompt/version
├── tests/
│   ├── unit/                           # Resolver, validator, builder, merger
│   ├── integration/                    # FastAPI + fake provider
│   ├── contract/                       # Request/response/OpenAPI fixtures
│   └── fixtures/                       # Transcript/gold cases đã được phép dùng
├── pyproject.toml                       # Python 3.12+, dependencies, pytest config
└── Dockerfile                           # Image chạy service độc lập
~~~

Thư mục/file chỉ được tạo khi task tương ứng bắt đầu. Tên provider adapter cụ thể được quyết định sau P00; không tạo placeholder cho provider chưa chọn.

## 10. Implementation roadmap cho LLM Service

[Pilot Backlog](../pilot-3-week-backlog.md) quản lý lịch và checkpoints. LLM-01–03 có source, tests và implementation reports. LLM-04 có runtime Temporal Policy v2 và Quang xác nhận hoàn thành. LLM-05 four-module design/TC/roadmap đã merge PR #48; 05.1A document prerequisite đạt, runtime tasks pending. Ưu tiên P0 là prerequisite tích hợp, P1 cần cho M2/MVP, P2 là cải tiến; S/M/L là độ phức tạp nhỏ/vừa/lớn.

### LLM-01 — Contract models và fixtures

- **Objective:** Chuyển contract v1 thành Pydantic request/response/error models và fixtures dùng chung.
- **Deliverables:** Request/response schemas cho sáu modules, error model, OpenAPI snapshots/fixtures, validation invariants và examples parse được.
- **Dependencies:** P00-04; nhóm duyệt open questions làm thay đổi schema. Có thể bắt đầu trước khi Audio Processing Service/Web Backend hoàn tất.
- **Affected components:** app/schemas/, tests/contract/, tests/fixtures/.
- **Implementation approach:** extra='forbid', date/timezone parsing tường minh, module keys cố định, null/empty semantics đúng contract; không tạo DB model.
- **Acceptance Criteria:** Full request/response, Summary+Actions subset, empty list, temporal states và error envelope pass schema; unknown field/version sai bị từ chối.
- **Testing strategy:** Unit validation và contract tests offline; kiểm tra OpenAPI sinh từ FastAPI ở task runtime.
- **Priority / complexity:** P0 / M.
- **Roadmap mapping:** P00-04, P01-01, P07-01.

### LLM-02 — FastAPI runtime, health, auth và config

- **Objective:** Tạo HTTP runtime riêng có thể chạy/deploy độc lập.
- **Deliverables:** FastAPI app, GET /health, POST /v1/extractions skeleton, /openapi.json, bearer dependency, settings, Dockerfile và pyproject.toml.
- **Dependencies:** LLM-01 cho response shape; không phụ thuộc API backend đã implement.
- **Affected components:** app/main.py, app/api/, app/core/, Dockerfile, pyproject.toml.
- **Implementation approach:** Dependency injection cho fake/real provider; route chỉ gọi service layer; health không gọi provider; không kết nối DB/queue.
- **Acceptance Criteria:** Service khởi động Python 3.12+, auth đúng, OpenAPI phản ánh contract, health không lộ secrets và process dừng graceful.
- **Testing strategy:** FastAPI TestClient với auth hợp lệ/sai, health/OpenAPI và error serialization.
- **Priority / complexity:** P0 / M.
- **Roadmap mapping:** Mở rộng P01-01 cho service mới; tích hợp setup tại P11-04.

### LLM-03 — Provider adapter và P03 Summary/Actions

- **Objective:** Tạo structured extraction ban đầu cho Summary và Action Items.
- **Deliverables:** LLMProvider protocol, adapter đầu tiên sau khi nhóm chọn provider, versioned prompt, Summary/Actions output và fake provider.
- **Dependencies:** LLM-01/02; transcript fixtures đủ để làm trước ASR thật.
- **Affected components:** app/providers/, app/prompts/v1/, app/services/extraction.py, schemas và integration tests.
- **Implementation approach:** Một generation pass cho requested modules; metadata summary copy/tính từ request; owner/deadline không rõ giữ null/review; không chọn provider trong tài liệu này.
- **Acceptance Criteria:** Summary + Actions response khớp schema/source IDs; lỗi provider map đúng envelope; P03-04 fixture pass trước khi provider thật được nghiệm thu.
- **Testing strategy:** Fake provider cho deterministic tests; integration provider thật chỉ chạy bằng credential/dataset đã được nhóm duyệt, tách khỏi CI mặc định.
- **Priority / complexity:** P0 / M.
- **Roadmap mapping:** P03-04, refine tại P07-02, tích hợp end-to-end P03-06.

### LLM-04 — TemporalResolver

- **Objective:** Resolve relative Action deadlines bằng quy tắc deterministic. Shared public temporal schema giữ nguyên; deferred adapters Post-MVP.
- **Deliverables:** TemporalResolver, ba trạng thái date, raw phrase/evidence preservation và shared resolution output.
- **Dependencies:** LLM-01 schema; có thể phát triển song song LLM-03 bằng calendar fixtures.
- **Affected components:** app/schemas/temporal.py, app/services/temporal_resolver.py, tests/unit/.
- **Implementation approach:** LLM chỉ nhận diện raw phrase; Python calendar rules nhận anchor_date và IANA timezone; không gọi system clock.
- **Acceptance Criteria:** Ví dụ 2026-10-05 → Friday 2026-10-09, next week range 2026-10-12..2026-10-18, cuối tháng 2026-10-27..2026-10-31 cần review; ambiguous giữ unresolved.
- **Testing strategy:** Table-driven unit tests weekday boundaries, leap years, month/year rollover, invalid timezone và câu thiếu ngữ cảnh.
- **Priority / complexity:** P1 / M.
- **Roadmap mapping:** P08-01, P08-02, P08-04, đồng bộ persistence với P08-03.

LLM-04.4 đã merge qua PR #41. [Benchmark v1](../llm-04/llm-04.5-temporal-evaluation-report.md) không đạt strict D19. [Remediation 04.5D v2](../llm-04/llm-04.5D-acceptance-remediation-report.md) đạt các tiêu chí áp dụng sau adjudication đã duyệt và chấm lại responses đã quan sát. Không có live evaluation độc lập mới hoặc ca date range live. N09 Action có historical pass evidence; N09 Follow-up/X13 deferred Post-MVP, không chạy lại canonical matrix.

### LLM-05 — Decision, Open Issues, Follow-ups và Timeline

- **Priority / complexity:** P1/L theo roadmap R08. Cần LLM-01–04 và giữ Contract v1.
- **Milestones:** 05.1 Shared Foundation & Vertical Slice, 05.2 Complete Group A (all four capabilities at 05.2C under explicit development composition), 05.3 Four-module Integration & Action Temporal (A/D/E active; B/C deferred), 05.4 Evaluation, Acceptance & Activation. Legacy heading above retained for anchors; Follow-up/Timeline Post-MVP.
- **Phạm vi:** Grouped 3+1, shared V15, publication safeguards, Action temporal và controlled activation. [Roadmap](../llm-05/llm-05-implementation-roadmap.md) giữ 22 IDs (20 applicable, 2 deferred). 05.1A design merged; 05.1B tiếp theo khi prerequisites và riêng implementation approval đạt. D14/D15, G01–G11 mandatory; không coi profile đã activate.
- **Roadmap mapping:** P07-02/03/06, P08-02/04; P07-04 deferred. P07-01 persistence và P07-05 integration validation do Backend sở hữu.

### LLM-06 — Evidence verifier và output validation

- **Objective:** Chỉ phát hành claim có evidence ngữ nghĩa phù hợp và nguồn đúng revision.
- **LLM-05 dự kiến bàn giao:** Shared V15, source/evidence validation cho bốn supported modules, publication safeguards, relationships và dispositions.
- **Còn lại:** Các khoảng trống verification/validation sau LLM-05. Bounded structured-output repair chỉ khi được duyệt riêng. Giữ regression cho entailment, citations, timestamps, review invariants và lỗi fail-closed.
- **Priority / complexity:** P1 / L.

### LLM-07 — Token budget và long-transcript windows

- **Objective:** Xử lý transcript dài mà không làm mất segment/source alignment.
- **LLM-05 dự kiến bàn giao:** Stage-specific output budgets và full-transcript pilot.
- **Còn lại:** Model-aware token preflight, segment-aligned window builder, bounded overlap, artifact aggregation/dedup và global summary synthesis.
- **Dependencies:** LLM-01/03/05; fixture transcript tự tạo đủ trước khi P05 audio chunking hoàn tất.
- **Affected components:** app/services/context_builder.py, transcript_windows.py, extraction.py, tests/fixtures.
- **Implementation approach:** Khi cần windowing, giữ global segment IDs, aggregate/dedup và giữ nhất quán khi tổng hợp xuyên cửa sổ. Vượt hard cap trả TRANSCRIPT_TOO_LONG.
- **Acceptance Criteria:** Mọi segment được xử lý hoặc request fail rõ ràng; không mất source ID, không tạo item trùng tại overlap, giữ contradiction giữa windows.
- **Testing strategy:** Synthetic windows ở ranh giới segment, duplicate overlap, dài hơn context và mâu thuẫn xuyên cửa sổ; không cần model thật cho merge mechanics.
- **Priority / complexity:** P1 / L.
- **Roadmap mapping:** Liên quan P05-01/P05-02/P05-06 về transcript gốc và P07-06 về extraction; đây là windowing văn bản phía LLM, không thay audio chunking.

### LLM-08 — Reliability, privacy và observability

- **Objective:** Giới hạn lỗi, chi phí và dữ liệu nhạy cảm trong vận hành.
- **LLM-05 dự kiến bàn giao:** Diagnostics theo request, processing metadata và tái sử dụng timeout, cancellation, error boundaries.
- **Còn lại:** Production reliability, capacity/concurrency verification, privacy hardening, production observability và documented run config.
- **Dependencies:** LLM-02/03; làm song song với extraction features.
- **Affected components:** app/core/config.py, errors, provider adapter, API dependencies và deployment config.
- **Implementation approach:** Job retry thuộc Web Backend; giữ log không chứa transcript và health tách khỏi provider.
- **Acceptance Criteria:** Lỗi transient/permanent map đúng; capacity trả 429; không lộ secrets/transcript; per-request budget được enforce.
- **Testing strategy:** Fake provider timeout/rate-limit/malformed response; log capture assertions; concurrency-limit tests.
- **Priority / complexity:** P1 / M.
- **Roadmap mapping:** P03-02 error handling, P05-04 retry boundaries, P11-04 reproducible setup.

### LLM-09 — Gold evaluation và acceptance

- **Objective:** Đo chất lượng extraction thật mà không bịa benchmark hoặc dùng một demo để kết luận.
- **LLM-05 dự kiến bàn giao:** Four-module synthetic pilot dataset, gold/rubric, scoring/provenance và controlled pilot acceptance.
- **Còn lại:** Benchmark thực lớn hơn với consent/anonymization, ASR–LLM–Web end-to-end và operational/regression evaluation.
- **Dependencies:** LLM-03 đến LLM-08; cần provider thật, normalized transcript và Web persistence cho full live path.
- **Affected components:** tests/fixtures/, evaluation tooling, docs/report generated sau khi chạy.
- **Implementation approach:** Đo precision/recall/F1 cho ba list modules, Summary riêng, owner/deadline, evidence entailment, hallucination, Action temporal và empty/contradictory cases; giữ D15 thresholds cho synthetic pilot.
- **Acceptance Criteria:** Kết quả lưu config, dataset version, số lần retry/latency; tách fixture/mock khỏi provider thật; không ghi threshold chưa duyệt.
- **Testing strategy:** Offline regression trên holdout fixtures; P11-05 live provider acceptance trên audio/transcript có quyền sử dụng.
- **Priority / complexity:** P1 / M.
- **Roadmap mapping:** P07-06, P11-01 và P11-05.

### 10.1 Parallel work và checkpoints

- LLM-01/02 có thể làm khi Web và Audio Processing mới ở P00/P01; JSON fixtures thay thế service còn thiếu.
- LLM-03 Summary/Actions và LLM-04 TemporalResolver có thể làm song song khi contract đã ổn định.
- LLM-05 module bổ sung có thể dùng normalized transcript fixtures trước khi diarization hoàn thành; speaker ID null phải được test.
- Web Backend có thể implement request client, job state và response persistence song song từ LLM-01; Audio Processing có thể đảm bảo segment IDs/timestamps tương thích mà không chờ LLM provider.
- V15 thuộc LLM-05. LLM-06 xử lý gap sau LLM-05; LLM-07 phát triển windowing riêng với fixtures. App Pilot bắt đầu với hai module (intermediate; full four-module integration còn pending) theo checkpoint `AUD-01`, `APP-07`, `APP-08` và LLM Staging Readiness.
- P03-06 là checkpoint đầu tiên gọi ASR/LLM provider thật; P07-05/06 là checkpoint bốn modules và evidence; P08-04 temporal; P11-01/05 evaluation/end-to-end.
- Task có thể hoàn tất độc lập nếu đạt acceptance fixtures; không đánh dấu tích hợp thật hoàn tất khi chỉ dùng fake provider.

## 11. Architecture Decisions và trade-offs

| Quyết định | Trạng thái | Lựa chọn/Trade-off |
|---|---|---|
| Stack LLM Service | **Đã triển khai** | Python 3.12+, FastAPI và Pydantic v2 trong service riêng. |
| REST hay message queue giữa Web và LLM | **Confirmed requirement** | REST/JSON đồng bộ tại boundary; Web job chạy background. Đơn giản, dễ contract-test; request dài cần timeout budget phù hợp. Queue riêng ở LLM không cần trong MVP. |
| Stateless hay stateful LLM Service | **Confirmed requirement** | Stateless, không DB/job store; Web sở hữu dedupe, job state và persistence. Điều này scale đơn giản nhưng retry sau timeout có thể gọi provider lần nữa. |
| Extraction orchestration | **Đã duyệt (D08)** | Dependency-aware Grouped Extraction 3+1 và một shared verifier. Production giữ historical composition đến khi đủ gate và được duyệt activate. |
| LLM-only hay hybrid temporal resolution | **Đã triển khai cho Action Items; D06 Action-only V15 adapter** | LLM phát hiện phrase/context; Python calendar rules tính ngày/range. Tính deterministic và test được; phrase tự nhiên mơ hồ vẫn phải needs_review. |
| Synchronous request hay asynchronous worker API | **Confirmed requirement** | POST /v1/extractions giữ HTTP đến khi xong; Web quản lý background job. Không tạo 202, polling hoặc queue ở LLM Service. |
| Provider-specific hay provider-agnostic | **Confirmed requirement** | Contract provider-neutral và có adapter/configurable provider; Runtime dùng OpenRouter adapter, cùng fake provider cho kiểm thử. Trade-off là interface nhỏ cần map capability/token/error khác nhau. |
| Bearer token và private networking | **Auth đã triển khai** | Runtime kiểm tra Bearer token nội bộ. Secret distribution, TLS và rotation thuộc deployment. |
| Evidence verifier pass | **Đã triển khai v1.4 cho hai module; V15 đã duyệt** | LLM-05 mở rộng một shared semantic verification pass cho các group đã chạy theo D10. |
| Windowing transcript dài | **Planned (LLM-07)** | Segment-aligned windows, overlap và cross-window dedup thuộc LLM-07. LLM-05 pilot dùng toàn transcript. |

## 12. Open questions và phụ thuộc tích hợp

| Câu hỏi/phụ thuộc | Ảnh hưởng | Người/phase cần quyết định |
|---|---|---|
| Provider/model và effective settings | OpenRouter configurable đã triển khai. D13 đã chốt initial evaluation settings LLM-05. | Duyệt sử dụng dữ liệu thật và kiểm tra upstream deadline trước activation. |
| Provider có được nhận transcript chứa dữ liệu meeting thật không; retention/region ra sao? | Privacy, consent, secrets và data policy. | Nhóm trước P03 live provider/P11-05. |
| meeting.timezone lấy từ đâu? | Request cần `meeting.timezone` hợp lệ, không fallback theo timezone process. | Mapping từ meeting metadata thuộc Backend. |
| Participants, speaker mapping, duration và transcript revision lấy từ đâu? | Request nhận context từ Backend theo Contract v1. | Backend giữ mapping/persistence theo App–Audio integration. |
| Action candidate không có owner | Nếu task có evidence, giữ owner `null` và review khi chưa xác nhận. | Đã chốt; giữ Contract v1. |
| “Cuối tháng” | Temporal exactness và deadline UX. | Đã chốt năm ngày cuối tháng inclusive, cần review. |
| Meeting Anchor | Anchor là metadata, không tự tạo Timeline artifact. UI có thể hiển thị riêng; Timeline business module Post-MVP. | Đã chốt. |
| Error mapping App/LLM | Mỗi boundary giữ contract riêng. | Backend kiểm tra mapping theo [Meeting API](../api-contract.md). |
| Timeout, byte limit, token limit và concurrency cap cụ thể? | Capacity, reverse proxy, job timeout và cost. | Nhóm sau benchmark P03/P11; con số đề xuất không phải SLA. |
| Evidence verification | D10/D11 và FTCR chốt support/publication policy, D15 chốt acceptance. | TC/CR đã merge PR #48; §11.4 residual gaps và runtime evidence còn mở. |


### 12.1 Quy tắc temporal đã đồng bộ

Với anchor `2026-10-05`, Thứ Sáu đủ điều kiện là `2026-10-09`; “tuần sau” là khoảng inclusive `2026-10-12`–`2026-10-18`; “cuối tháng” là `2026-10-27`–`2026-10-31`. Ví dụ áp dụng cho eligible Action claims; D05 historical Timeline semantics Post-MVP. UI có thể hiển thị anchor từ meeting metadata riêng.