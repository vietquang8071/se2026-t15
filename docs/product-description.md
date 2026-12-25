# Product Description: Meeting Minutes Assistant (MVP)

> **Cập nhật kiến trúc audio:** Các mô tả Whisper, timestamp theo từ và chia chunk bên dưới là kế hoạch/lịch sử cũ. Pipeline hiện tại dùng một request `gpt-4o-transcribe-diarize`, transcript v2 theo segment; xem [audio service API](audio/audio-service-api.md). Các phần App/LLM vẫn cần tích hợp và kiểm chứng riêng.

- **Document Version:** 1.3
- **Status:** Approved / In Progress
- **Target Milestone:** Minimum Viable Product (MVP)
- **Repository:** `se2026-t15`

---

> **Approved LLM-06 scope.** The MVP draft covers Meeting Summary, Action Items, Decision Log and Open Issues / Unresolved Questions. Follow-up Items and Timeline Events are Post-MVP. Contract v1 retains six slots. The current default serves Summary and Actions. Grouped 1+3 and four-module activation are LLM-06 milestones. [LLM-06 decisions](llm/report/llm-06/llm-06-overview.md)

## 1. Product Overview & Vision

### 1.1 Executive Summary
The **Meeting Minutes Assistant** is an intelligent meeting productivity tool designed to convert uploaded meeting audio into structured, accurate, and actionable documentation.

By leveraging a single OpenAI transcription and diarization model and LLM-driven business extraction, the product eliminates manual note-taking friction, preserves critical organizational memory, and ensures transparent team alignment.

### 1.2 Core Problem Statement
* **Information Loss:** Crucial decisions, upcoming milestone commitments, and assigned deliverables discussed verbally are frequently forgotten.
* **Distracted Attendees:** Meeting participants spend time taking fragmented notes instead of actively engaging in the discussion.
* **Ambiguous Ownership:** Teams often leave meetings without a crisp, shared understanding of *who* is responsible for *what*, and *when* it is due.
* **Vague Timelines:** Verbal scheduling commitments (e.g., *"Thứ 6 demo"*, *"Tuần sau deploy"*) are rarely recorded with the calendar precision supported by the discussion, causing slipped deadlines.
* **Lack of Verifiable Context:** Traditional meeting summaries lack exact timestamps, making it difficult to trace why or when a decision was made.

### 1.3 Value Proposition
* **Audio Upload:** Submit existing meeting audio files for transcription and structured minutes.
* **Verifiable Transcript:** Speaker-labeled transcripts with timestamps allow users to inspect the exact spoken source.
* **Source-linked meeting draft.** AI extraction prepares four modules for human review.
  1. Meeting Summary
  2. Action Items
  3. Decision Log
  4. Open Issues / Unresolved Questions

---

## 2. MVP Scope & Technical Boundaries

### 2.1 In-Scope (MVP)
1. **Audio Ingestion:**
   * Direct audio upload up to 100 MB per file (MP3, M4A, WAV, WebM).
   * Meeting metadata capture (Meeting Title, Anchor Date / Date of the Meeting).
2. **Audio Transcription & Attribution:**
   * Transcription and speaker labeling by **gpt-4o-transcribe-diarize**.
   * Speaker labeling (Speaker 1, Speaker 2, or participant tags).
   * Segment-level timestamps on the source timeline.
3. **Structured Business Output Generation:**
   * Grouped 1+3 extraction produces an AI-generated draft with source references and review warnings. People review and finalize the minutes.
   * Python resolves eligible Action Item deadlines using calendar rules and the meeting anchor date and timezone when applicable. It keeps sourced expressions unresolved when context is insufficient.
   * Exportable meeting documentation (Markdown / structured JSON / formatted view).

### 2.2 Out-of-Scope (Post-MVP Considerations)
* Real-time live streaming transcription during the meeting.
* In-browser or microphone recording; users provide existing audio files through upload.
* Direct integration with calendar platforms (Google Calendar, Outlook) and video conferencing bots (Zoom/Meet/Teams bot joins).
* Automated direct integration with project management tools (e.g., auto-creating Jira tickets or Trello cards).
* Complex biometric voice-print training.
* Follow-up Items and Timeline / Event Extraction as independent business modules. Their Contract v1 schemas remain reserved; the source timeline and Action Item temporal resolution remain in MVP.

---

## 3. System Workflow & Data Pipeline

```mermaid
flowchart LR
    A["Uploaded Audio<br/>+ Meeting Anchor Date"] --> B["OpenAI Transcription<br/>+ Diarization"]
    B --> C["Timestamped & Speaker-Labeled<br/>Transcript"]
    C --> D["Grouped 1+3 extraction<br/>and deterministic postprocessing"]
    D --> E1["1. Meeting Summary"]
    D --> E2["2. Action Items"]
    D --> E3["3. Decision Log"]
    D --> E4["4. Open Issues / Questions"]
    E1 & E2 & E3 & E4 --> H["AI-generated draft for human review"]
    H --> F["Consolidated Meeting Document<br/>(Markdown / Export)"]
```

1. **Ingest & Context:** User uploads an existing audio file and supplies meeting context (specifically the **Meeting Anchor Date**, e.g., `05/10/2026`).
2. **Transcribe & Tag:** Audio is processed using `gpt-4o-transcribe-diarize` to yield transcripts with segment timestamps and speaker attribution.
3. **Extract & Resolve.** The LLM extracts Action Items separately from Summary, Decisions and Open Issues. Python checks structure and source references, removes unusable list entries and exact duplicates, and resolves eligible Action Item deadlines.
4. **Review & Deliver.** The user reviews the source-linked draft, including items with review warnings, and finalizes the minutes.

A requested list may be empty after extraction and cleanup. An empty list indicates that no items were retained. The service rejects a request only when a technical failure prevents a valid response. [Contract v1](llm/llm-service-contract.md)

---

## 4. Deep Dive: Core Business Modules Covered

To avoid ambiguity, ensure consistent extraction, and provide high utility, the MVP covers four business modules. The two deferred module definitions below are retained for Post-MVP reference. Each module has a distinct definition, purpose, schema, and extraction boundary.

The module examples illustrate business content. The complete wire schemas and validation rules are defined in [Contract v1](llm/llm-service-contract.md#5-quy-tắc-sáu-business-modules).

---

### Module 1: Meeting Summary
* **Purpose:** Provide an executive-level overview of the meeting so team members or absent stakeholders can grasp the core discussions and outcomes in under 2 minutes.
* **Key Components:**
  * **Meeting Context:** Title, Date, Duration, Participant list.
  * **Executive Overview:** 2–3 concise paragraphs summarizing the primary themes and outcomes.
  * **Core Discussion Pillars:** Bullet points highlighting the central topics debated or presented.
* **Output Schema:**
  ```json
  {
    "title": "String",
    "date": "YYYY-MM-DD",
    "duration_minutes": "Number",
    "participants": ["String"],
    "overview": "String",
    "key_topics": [
      {
        "topic": "String",
        "brief_discussion": "String"
      }
    ]
  }
  ```

---

### Module 2: Action Items
* **Purpose:** Capture clear, assignable, and accountable operational tasks committed during the meeting.
* **Criteria:** A concrete commitment still pending at the end of the meeting, with a clear deliverable and any stated deadline or material conditions. Unconfirmed ownership stays `null` and requires review.
* **Extraction Rules:**
  * Extract commitments that remain actionable. Exclude proposals, statements that only describe dependencies, and completed or cancelled tasks.
  * Must reference the timestamp where the commitment was stated. Set priority only when explicitly supported.
* **Output Schema:**
  ```json
  [
    {
      "id": "ACT-001",
      "task": "Draft OpenAPI specification for meeting ingestion endpoint",
      "owner": "Alex",
      "due_date": "2026-10-10 or null",
      "priority": "High | Medium | Low",
      "source_timestamp": "00:14:22",
      "context": "Follows the discussion regarding audio payload limits"
    }
  ]
  ```

---

### Module 3: Decision Log
* **Purpose:** Record settled choices, architectural directions, or policy agreements so that decisions are not reopened without cause.
* **Criteria:** A finalized choice that remains in effect for its stated scope, supported by explicit agreement or transcript evidence of decision authority.
* **Extraction Rules:**
  * Distinguish decisions from proposals or opinions. Preserve any material condition or scope. Speaker order, title, or an unsupported claim of authority is insufficient.
  * Capture the *rationale* and alternatives when supported by the transcript.
* **Output Schema:**
  ```json
  [
    {
      "id": "DEC-001",
      "decision": "Use OpenAI Whisper API for speech-to-text processing",
      "rationale": "High transcription accuracy, segment timestamps support, and faster time-to-market for MVP",
      "alternatives_considered": "Self-hosted Whisper on AWS EC2, Google Cloud Speech-to-Text",
      "source_timestamp": "00:08:45"
    }
  ]
  ```

---

### Module 4: Open Issues / Unresolved Questions
* **Purpose:** Track unresolved debates, unanswered questions, blockers, and uncertainties that require further investigation before a decision can be reached.
* **Criteria:** A meaningful question, blocker, uncertainty, or disagreement still unresolved at the end of the meeting. A proposal or an assignment to investigate does not by itself resolve the issue.
* **Extraction Rules:**
  * State what remains unresolved. Set severity only when explicitly supported; otherwise leave it null.
* **Output Schema:**
  ```json
  [
    {
      "id": "ISS-001",
      "issue_or_question": "How will speaker diarization handle overlapping speakers in Whisper API?",
      "raised_by": "Maria",
      "blocker_severity": "High | Medium | Low",
      "status": "Unresolved",
      "source_timestamp": "00:23:10"
    }
  ]
  ```

---

### Post-MVP module definitions (not MVP acceptance criteria)

### Module 5: Follow-up Items — Deferred
* **Purpose:** Capture coordination points, upcoming check-ins, asynchronous reviews, external dependencies, or agenda topics deferred to the next session.
* **Extraction Rules (Distinction Boundary):**
  * *Action Item vs. Follow-up Item:* An Action Item is a committed task with a concrete deliverable (*"Bob builds the script"*). A Follow-up Item is a tracking/monitoring point or scheduled sync (*"Check status with DevOps next Tuesday"*, *"Revisit budget after Q3 numbers arrive"*).
  * *Open Issue vs. Follow-up Item:* An Open Issue is an unresolved blocker/question. A Follow-up Item is a concrete, established tracking step that remains active. One statement may support both artifacts if each independently qualifies. Keep unconfirmed ownership null and require review.
* **Output Schema:**
  ```json
  [
    {
      "id": "FLW-001",
      "item": "Revisit diarization accuracy benchmarks once test dataset is gathered",
      "responsible_party": "Core Dev Team",
      "target_trigger_or_date": "Next sprint planning (2026-10-12)",
      "source_timestamp": "00:31:05"
    }
  ]
  ```

---

### Module 6: Timeline / Event Extraction — Deferred
* **Purpose:** Extract transcript-grounded project milestones, schedules, releases, and deadlines with a supported temporal expression and an eligible event state.
* **Scope Definition:**
  * The project timeline describes milestones stated by participants. Audio playback uses source timestamps.
  * The UI may show the meeting anchor separately from meeting metadata. A metadata-only anchor does not create an extracted event.
* **Temporal Resolution Logic:**
  * Use the meeting `anchor_date`, timezone, and [Temporal Policy v2](llm/spec/temporal-resolution-v1.md). Preserve the raw statement and source references.
  * The historical Timeline examples use anchor `2026-10-05` and assume verified evidence, a meeting-anchor reference, clear temporal orientation and an eligible event:
    * *"Thứ Sáu demo"* → extract `Thứ Sáu` verbatim → `exact_date`, `2026-10-09`.
    * *"Tuần sau deploy"* → extract `Tuần sau` → `date_range`, `2026-10-12` through `2026-10-18` inclusive.
    * *"Cuối tháng submit report"* → extract `Cuối tháng` → `date_range`, `2026-10-27` through `2026-10-31` inclusive.
  * The current grammar does not recognize numeric `Thứ 6`. Keep the verbatim expression and use `unresolved` when publication safeguards permit. Do not rewrite it as `Thứ Sáu` to obtain an exact date.
  * The historical Timeline design kept eligible events with unresolved expressions for review and applied publication safeguards when required event or temporal evidence was missing. [LLM-05 failure policy](llm/report/llm-05/llm-05-overview.md#d11--failure-policy)
* **Output Format:** Order dated events by exact date or range start, then source time. Show unresolved events after dated events.
* **Output Example ([Contract v1](llm/llm-service-contract.md#56-timeline--event-extraction)):**
   ```json
   [
     {
       "id": "EVT-001",
       "event": "Deploy bản thử nghiệm",
       "resolved_date": null,
       "event_type": "milestone",
       "raw_statement": "Tuần sau deploy bản thử nghiệm.",
       "temporal_resolution": {
         "status": "date_range",
         "resolved_date": null,
         "start_date": "2026-10-12",
         "end_date": "2026-10-18",
         "needs_review": true,
         "source_segment_ids": ["seg-003"]
       },
       "source_timestamp": "00:15:00.000",
       "source_segment_ids": ["seg-003"],
       "needs_review": true,
       "review_reasons": ["date_range_needs_confirmation"]
     }
   ]
   ```

---

### Summary Distinction Matrix

| Module | Core Question Answered | Typical Spoken Cue | Concrete Example |
| :--- | :--- | :--- | :--- |
| **1. Meeting Summary** | What was the meeting about at a high level? | *"Hôm nay team họp để thống nhất kiến trúc MVP..."* | Executive overview paragraph |
| **2. Action Items** | Who must do what specific task and by when? | *"Alex sẽ viết API spec trước thứ 6..."* | Alex: Draft OpenAPI schema |
| **3. Decision Log** | What was conclusively agreed upon and why? | *"Chốt dùng Whisper API vì tốc độ và độ chính xác..."* | Decided: Use Whisper API for MVP |
| **4. Open Issues** | What is still blocked, unknown, or unanswered? | *"Vấn đề rate limit khi audio dài vẫn chưa có cách giải quyết..."* | Unresolved Whisper 25MB file limit handling |
| **5. Follow-up Items (Post-MVP)** | What external dependency or review is queued? | *"Tuần sau kiểm tra lại sau khi team DevOps gửi config..."* | Review DevOps infrastructure updates next week |
| **6. Timeline / Event Extraction (Post-MVP)** | What is the project schedule/milestone roadmap? | *"Thứ Sáu demo", "Tuần sau deploy"* | `2026-10-09`: Demo<br/>`2026-10-12`–`2026-10-18`: Deployment |

---

## 5. Technical Considerations & Alignment

1. **OpenAI transcription and diarization:**
   * `gpt-4o-transcribe-diarize` returns speaker-labeled segments and segment timestamps in one request.
   * Model speaker labels are inferred, not verified identities; the model is scheduled to shut down on 26/02/2027.
2. **Temporal Resolution Engine:**
   * Prompts provide the current meeting date (`anchor_date`) to the LLM.
   * For MVP Action Item deadlines, the LLM extracts Vietnamese and English expressions and cites transcript segments. Python applies calendar rules when the raw expression is present in the cited text, temporal sources belong to the Action in the same revision, and the inputs support resolution. Grounded but ambiguous expressions stay unresolved. Invalid raw expressions or sources clear the deadline fields on an otherwise usable Action and trigger a review warning. [Contract v1 §6](llm/llm-service-contract.md#6-temporal-resolution)
3. **File size:**
   * Encode the full audio to MP3 and reject provider payloads at or above 24 MB; do not split it into independent diarization requests.
4. **Structured Document Output:**
   * Stores meeting artifacts in structured JSON and renders to clean, shareable Markdown and HTML/PDF exports.
