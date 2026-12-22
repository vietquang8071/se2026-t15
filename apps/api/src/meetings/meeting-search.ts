import type { PrismaService } from "../prisma.service.js";
import type { parseMeetingPage } from "./meeting-input.js";

export interface MeetingMatch {
  source:
    | "title"
    | "transcript"
    | "summary"
    | "action_items"
    | "decision_log"
    | "open_issues";
  snippet: string;
  minutes_id: string | null;
  item_id: string | null;
  transcript_revision_id: string | null;
  segment_id: string | null;
  start_seconds: number | null;
  source_available: boolean | null;
}

interface SearchRow {
  id: string;
  title: string;
  anchorDate: Date;
  participants: string[];
  createdAt: Date;
  updatedAt: Date;
  match: MeetingMatch;
}

export function searchMeetingRows(
  db: Pick<PrismaService["client"], "$queryRaw">,
  ownerId: string,
  options: ReturnType<typeof parseMeetingPage> & { q: string },
  asOf: Date,
): Promise<SearchRow[]> {
  const date = (value?: Date) => value?.toISOString().slice(0, 10) ?? null;
  return db.$queryRaw<SearchRow[]>`
    WITH criteria AS (
      SELECT app_search_fold(app_search_text(${options.q})) AS phrase,
        ${date(options.from)}::date AS date_from,
        ${date(options.to)}::date AS date_to,
        ${date(options.cursor?.anchorDate)}::date AS cursor_date,
        ${options.cursor?.id ?? null}::text AS cursor_id,
        ${asOf}::timestamptz AT TIME ZONE 'UTC' AS as_of
    )
    SELECT m.id, m.title, m."anchorDate", m.participants, m."createdAt", m."updatedAt",
      jsonb_build_object(
        'source', best.source,
        'snippet', CASE WHEN snippet.start_at > 1 THEN '…' ELSE '' END
          || substr(best.display, snippet.start_at, 238)
          || CASE WHEN length(best.display) >= snippet.start_at + 238 THEN '…' ELSE '' END,
        'minutes_id', best.minutes_id,
        'item_id', best.item_id,
        'transcript_revision_id', best.revision_id,
        'segment_id', coalesce(best.segment_id, evidence.segment_id),
        'start_seconds', coalesce(best.start_seconds, evidence.start_seconds),
        'source_available', CASE
          WHEN best.source = 'transcript' THEN true
          WHEN jsonb_array_length(best.source_ids) > 0 THEN evidence.segment_id IS NOT NULL
          ELSE NULL END
      ) AS match
    FROM "Meeting" m
    CROSS JOIN criteria c
    LEFT JOIN "MeetingAudio" audio ON audio."meetingId" = m.id
      AND audio."audioId" IS NOT NULL AND audio."sourceUnavailableAt" IS NULL
      AND audio."retentionPurgedAt" IS NULL AND audio."expiresAt" > c.as_of
    CROSS JOIN LATERAL (
      -- Select the effective revision and the currently readable minutes record.
      WITH latest AS (
        SELECT r.id, r."sourceAudioId", r.segments
        FROM "TranscriptRevision" r
        WHERE r."meetingId" = m.id AND audio."audioId" IS NOT NULL
        ORDER BY r."revisionNumber" DESC LIMIT 1
      ), minutes AS (
        SELECT e.id, e."transcriptRevisionId", e.response->'modules' AS modules
        FROM "ExtractionExecution" e
        WHERE e."meetingId" = m.id AND e.status = 'completed'
        ORDER BY e."completedAt" DESC, e.id DESC LIMIT 1
      ), candidates AS (
        SELECT 1 AS priority, 0::bigint AS position, 'title' AS source, m.title AS content,
          NULL::text AS minutes_id, NULL::text AS item_id, NULL::text AS revision_id,
          NULL::text AS segment_id, NULL::jsonb AS start_seconds, NULL::jsonb AS source_ids
        UNION ALL
        SELECT 2, segment.position, 'transcript', segment.value->>'text',
          NULL, NULL, latest.id, segment.value->>'id', segment.value->'start', NULL
        FROM latest
        CROSS JOIN LATERAL jsonb_array_elements(latest.segments)
          WITH ORDINALITY AS segment(value, position)
        WHERE latest."sourceAudioId" = audio."audioId"
        UNION ALL
        SELECT module.priority, item.position, module.source,
          CASE module.source
            WHEN 'summary' THEN concat_ws(' ', item.value->>'title', item.value->>'overview',
              item.value->>'topic', item.value->>'brief_discussion')
            WHEN 'action_items' THEN concat_ws(' ', item.value->>'task', item.value->>'owner',
              item.value->>'context', item.value->>'raw_due_expression', item.value->>'due_date')
            WHEN 'decision_log' THEN concat_ws(' ', item.value->>'decision', item.value->>'rationale',
              item.value->>'alternatives_considered')
            WHEN 'open_issues' THEN concat_ws(' ', item.value->>'issue_or_question', item.value->>'raised_by')
          END,
          minutes.id, CASE WHEN module.source <> 'summary' THEN item.value->>'id' END, minutes."transcriptRevisionId", NULL, NULL,
          CASE WHEN jsonb_typeof(item.value->'source_segment_ids') = 'array'
            THEN item.value->'source_segment_ids' END
        FROM minutes
        CROSS JOIN LATERAL (VALUES
          (3, 'summary', jsonb_build_array(minutes.modules->'meeting_summary') ||
            coalesce(nullif(minutes.modules->'meeting_summary'->'key_topics', 'null'::jsonb), '[]'::jsonb)),
          (4, 'action_items', minutes.modules->'action_items'),
          (5, 'decision_log', minutes.modules->'decision_log'),
          (6, 'open_issues', minutes.modules->'open_issues')
        ) AS module(priority, source, items)
        CROSS JOIN LATERAL jsonb_array_elements(
          CASE WHEN jsonb_typeof(module.items) = 'array' THEN module.items ELSE '[]'::jsonb END
        ) WITH ORDINALITY AS item(value, position)
      )
      SELECT candidate.*, text.display, located.match_at
      FROM candidates candidate
      CROSS JOIN LATERAL (SELECT app_search_text(candidate.content) AS display) text
      CROSS JOIN LATERAL (SELECT strpos(app_search_fold(text.display), c.phrase) AS match_at) located
      WHERE located.match_at > 0
      ORDER BY candidate.priority, candidate.position
      LIMIT 1
    ) best
    CROSS JOIN LATERAL (
      SELECT greatest(1, best.match_at - (238 - length(c.phrase)) / 2) AS start_at
    ) snippet
    LEFT JOIN LATERAL (
      SELECT segment.value->>'id' AS segment_id, segment.value->'start' AS start_seconds
      FROM "TranscriptRevision" revision
      CROSS JOIN LATERAL jsonb_array_elements(revision.segments)
        WITH ORDINALITY AS segment(value, position)
      WHERE best.source_ids IS NOT NULL AND revision.id = best.revision_id
        AND revision."meetingId" = m.id AND revision."sourceAudioId" = audio."audioId"
        AND jsonb_exists(best.source_ids, segment.value->>'id')
      ORDER BY segment.position LIMIT 1
    ) evidence ON true
    WHERE m."ownerId" = ${ownerId}
      AND (c.date_from IS NULL OR m."anchorDate" >= c.date_from)
      AND (c.date_to IS NULL OR m."anchorDate" <= c.date_to)
      AND (c.cursor_date IS NULL OR (m."anchorDate", m.id) < (c.cursor_date, c.cursor_id))
    ORDER BY m."anchorDate" DESC, m.id DESC
    LIMIT ${options.limit + 1}
  `;
}
