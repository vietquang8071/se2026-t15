import { AppApiError, requestApp, requestAppResponse } from "./app-api.ts";

export type Attachment =
  | { status: "absent" | "reserved" }
  | {
      status: "attached" | "expired";
      expires_at: string;
      expires_in_ms?: number;
      retention_days: number;
    };

export type Processing = {
  job_id: string;
  status: "queued" | "running" | "awaiting_review" | "failed" | "completed";
  stage: "transcription" | "extraction";
  progress: number;
  recovery_available?: true;
  error: { code: string; message: string; retryable: boolean } | null;
};

export type Segment = {
  id: string;
  start: number;
  end: number;
  speaker: string;
  text: string;
};
export type RevisionInfo = {
  revision_id: string;
  revision_number: number;
  parent_revision_id: string | null;
  created_at: string;
};
export type Transcript = RevisionInfo & {
  language: string;
  timeline: "source";
  duration_sec: number;
  source_audio_start_sec: number;
  speakers: { id: string; name: string }[];
  segments: Segment[];
  warnings: string[];
};
export type RevisionEdit = {
  base_revision_id: string;
  speaker_renames: { speaker_id: string; name: string }[];
  segment_edits: { segment_id: string; text?: string; speaker?: string }[];
};

export type Source = { source_segment_ids: string[] };
export type Reviewed = Source & {
  needs_review: boolean;
  review_reasons: string[];
};
type Artifact = Reviewed & {
  id: string;
  origin?: "manual";
  source_timestamp?: string;
};
type Priority = "High" | "Medium" | "Low" | null;
export type Action = Artifact & {
  task: string;
  owner: string | null;
  due_date: string | null;
  due_date_source?: "ai" | "manual";
  raw_due_expression: string | null;
  priority: Priority;
  context: string | null;
  due_date_resolution:
    | (Source & {
        status: "exact_date" | "date_range" | "unresolved";
        resolved_date: string | null;
        start_date: string | null;
        end_date: string | null;
        needs_review: boolean;
      })
    | null;
};
export type MinutesEditInput = {
  base_minutes_id: string;
  base_version: number;
  meeting_summary?: {
    overview?: string;
    key_topics?: Array<{
      op?: "create" | "delete";
      id?: string;
      index?: number;
      topic?: string;
      brief_discussion?: string;
    }>;
  };
  action_items?: Array<{
    id: string;
    op?: "create" | "delete";
    task?: string;
    owner?: string | null;
    due_date?: string | null;
    priority?: Priority;
    context?: string | null;
  }>;
  decision_log?: Array<{
    id: string;
    op?: "create" | "delete";
    decision?: string;
    rationale?: string | null;
    alternatives_considered?: string | null;
  }>;
  open_issues?: Array<{
    id: string;
    op?: "create" | "delete";
    issue_or_question?: string;
    raised_by?: string | null;
    blocker_severity?: Priority;
  }>;
};

export type Minutes = {
  minutes_id: string;
  edit_version?: number;
  persisted_at: string;
  contract_version: "1.0";
  status: "completed";
  meeting_id: string;
  transcript_revision_id: string;
  request_id: string;
  requested_modules: string[];
  processing: {
    provider: string;
    model_id: string;
    prompt_version: string;
    evidence_prompt_version: string | null;
    started_at: string;
    completed_at: string;
    token_usage: { input_tokens: number; output_tokens: number } | null;
  };
  modules: {
    meeting_summary:
      | (Reviewed & {
          title: string;
          date: string;
          duration_minutes: number;
          participants: string[];
          overview: string;
          key_topics: (Reviewed & {
            id?: string;
            origin?: "manual";
            topic: string;
            brief_discussion: string;
          })[];
        })
      | null;
    action_items: Action[] | null;
    decision_log:
      | (Artifact & {
          decision: string;
          rationale: string | null;
          alternatives_considered: string | null;
        })[]
      | null;
    open_issues:
      | (Artifact & {
          issue_or_question: string;
          raised_by: string | null;
          blocker_severity: Priority | null;
          status: "Unresolved";
        })[]
      | null;
    follow_up_items: null;
    timeline_events: null;
  };
};

export function meetingApi(id: string) {
  const root = `/api/meetings/${encodeURIComponent(id)}` as const;
  const transcript = `${root}/transcript` as const;
  const media = `${root}/media` as const;
  return {
    attachment: (signal: AbortSignal) =>
      requestApp<Attachment>(`${root}/audio`, { signal }),
    upload(file: File, days: 30 | 60, signal: AbortSignal) {
      const body = new FormData();
      body.set("file", file);
      body.set("retention_days", String(days));
      return requestApp<{
        audio_id: string;
        expires_at: string;
        retention_days: number;
      }>(`${root}/audio`, { method: "POST", body, signal, timeoutMs: 600_000 });
    },
    processing: (signal: AbortSignal) =>
      requestApp<Processing>(`${root}/processing`, {
        signal,
        timeoutMs: 30_000,
      }),
    dispatch: (
      retry: boolean,
      signal: AbortSignal,
      options?: { pauseBeforeExtraction?: boolean },
    ) =>
      requestApp<Processing>(
        retry ? `${root}/processing/retry` : `${root}/processing`,
        {
          method: "POST",
          ...(!retry && options?.pauseBeforeExtraction
            ? { body: { pause_before_extraction: true } }
            : {}),
          signal,
          timeoutMs: 45_000,
        },
      ),
    minutes: (signal: AbortSignal) =>
      requestApp<Minutes>(`${root}/minutes`, { signal }),
    updateMinutes: (body: MinutesEditInput, signal: AbortSignal) =>
      requestApp<Minutes>(`${root}/minutes`, {
        method: "PATCH",
        body,
        signal,
        timeoutMs: 30_000,
      }),
    reextract: (revisionId: string | undefined, signal: AbortSignal) =>
      requestApp<Processing>(`${root}/minutes/re-extract`, {
        method: "POST",
        body: revisionId ? { revision_id: revisionId } : {},
        signal,
        timeoutMs: 45_000,
      }),
    exportMinutes: (signal: AbortSignal) =>
      requestAppResponse(`${root}/minutes/export`, { signal }),
    transcript: (signal: AbortSignal, revision?: string) =>
      requestApp<Transcript>(
        revision
          ? `${transcript}?revision_id=${encodeURIComponent(revision)}`
          : transcript,
        { signal },
      ),
    revisions: (signal: AbortSignal) =>
      requestApp<{ items: RevisionInfo[] }>(`${transcript}/revisions`, {
        signal,
      }),
    edit: (body: RevisionEdit, signal: AbortSignal) =>
      requestApp<Transcript>(`${transcript}/revisions`, {
        method: "POST",
        body,
        signal,
      }),
    media,
    async mediaKind(signal: AbortSignal) {
      const response = await fetch(media, {
        signal: AbortSignal.any([signal, AbortSignal.timeout(15_000)]),
        headers: { Range: "bytes=0-0" },
        redirect: "error",
        credentials: "same-origin",
        cache: "no-store",
      });
      if (!response.ok) {
        const data = await response.json().catch(() => null);
        throw new AppApiError(
          response.status,
          typeof data?.code === "string" ? data.code : "",
        );
      }
      await response.body?.cancel();
      return response.headers.get("Content-Type") === "video/mp4"
        ? ("video" as const)
        : ("audio" as const);
    },
  };
}
