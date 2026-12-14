import type {
  UpstreamTranscriptSegment,
  UpstreamTranscriptSpeaker,
} from "../audio/audio-client.js";

type ExtractionModule =
  "meeting_summary" | "action_items" | "decision_log" | "open_issues";

interface ExtractionConfiguration {
  output_language: "vi" | "en";
  requested_modules: readonly ExtractionModule[];
}

interface Revision {
  revision_id: string;
  timeline: string;
  language: string;
  duration_sec: number;
  speakers: UpstreamTranscriptSpeaker[];
  segments: UpstreamTranscriptSegment[];
}

export const temporalExtraction = {
  output_language: "vi",
  requested_modules: ["meeting_summary", "action_items"],
} as const satisfies ExtractionConfiguration;

export class InvalidExtractionTranscript extends Error {}

function opaqueId(value: string) {
  return (
    typeof value === "string" &&
    value.trim().length > 0 &&
    Array.from(value).length <= 128
  );
}

export function mapExtractionRequest(
  meeting: {
    id: string;
    title: string;
    anchorDate: Date;
    participants: string[];
  },
  revision: Revision,
  requestId: string,
  configuration: ExtractionConfiguration,
) {
  if (
    !opaqueId(revision.revision_id) ||
    revision.timeline !== "source" ||
    !/^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$/.test(revision.language) ||
    !Number.isFinite(revision.duration_sec) ||
    revision.duration_sec <= 0 ||
    !Array.isArray(revision.speakers) ||
    !Array.isArray(revision.segments)
  ) {
    throw new InvalidExtractionTranscript();
  }

  const speakerIds = new Set(revision.speakers.map(({ id }) => id));
  const segmentIds = new Set<string>();
  let previousStart = -1;
  const segments = revision.segments.map(
    ({ id, start, end, speaker, text }) => {
      if (
        !opaqueId(id) ||
        segmentIds.has(id) ||
        !Number.isFinite(start) ||
        !Number.isFinite(end) ||
        start < 0 ||
        start >= end ||
        end > revision.duration_sec ||
        start < previousStart ||
        !opaqueId(speaker) ||
        !speakerIds.has(speaker) ||
        typeof text !== "string" ||
        !text.trim()
      ) {
        throw new InvalidExtractionTranscript();
      }
      segmentIds.add(id);
      previousStart = start;
      return {
        id,
        start,
        end,
        speaker_id: speaker === "unknown" ? null : speaker,
        text,
      };
    },
  );

  if (segments.length === 0) return null;

  return {
    contract_version: "1.0" as const,
    request_id: requestId,
    meeting: {
      id: meeting.id,
      title: meeting.title,
      anchor_date: meeting.anchorDate.toISOString().slice(0, 10),
      timezone: "Asia/Ho_Chi_Minh",
      duration_seconds: revision.duration_sec,
      participants: meeting.participants.map((display_name, index) => ({
        id: `participant-${index + 1}`,
        display_name,
        speaker_ids: [],
      })),
    },
    transcript: {
      revision_id: revision.revision_id,
      language: revision.language,
      segments,
    },
    extraction: {
      output_language: configuration.output_language,
      requested_modules: [...configuration.requested_modules],
    },
  };
}
