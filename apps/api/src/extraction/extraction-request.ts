import type {
  UpstreamTranscriptSegment,
  UpstreamTranscriptSpeaker,
} from "../audio/audio-client.js";

export type ExtractionModule =
  "meeting_summary" | "action_items" | "decision_log" | "open_issues";

export interface ExtractionConfiguration {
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

export const fourModuleExtraction = {
  output_language: "vi",
  requested_modules: [
    "meeting_summary",
    "action_items",
    "decision_log",
    "open_issues",
  ],
} as const satisfies ExtractionConfiguration;

export class InvalidExtractionTranscript extends Error {}

export class InvalidExtractionContext extends Error {}

export class InvalidExtractionConfiguration extends Error {}

const supportedModules = new Set<ExtractionModule>([
  ...fourModuleExtraction.requested_modules,
]);

export function parseRequestedModules(
  raw: string | undefined,
): readonly ExtractionModule[] {
  if (raw === undefined || raw.trim() === "") {
    return [...fourModuleExtraction.requested_modules];
  }
  const modules = raw.split(",").map((item) => item.trim());
  if (
    modules.length === 0 ||
    modules.some((item) => !supportedModules.has(item as ExtractionModule)) ||
    new Set(modules).size !== modules.length
  ) {
    throw new Error("Invalid APP_LLM_REQUESTED_MODULES.");
  }
  return modules as ExtractionModule[];
}

// Python str.strip() also treats these four information separators as whitespace.
const contractWhitespace = /^[\p{White_Space}\u001c-\u001f]*$/u;
const edgeWhitespace =
  /^[\p{White_Space}\u001c-\u001f]|[\p{White_Space}\u001c-\u001f]$/u;

function nonBlank(value: unknown, maxLength = Infinity): value is string {
  return (
    typeof value === "string" &&
    !contractWhitespace.test(value) &&
    (maxLength === Infinity || Array.from(value).length <= maxLength)
  );
}

function normalizeParticipantName(value: string) {
  return value.trim().normalize("NFC").toLocaleLowerCase("vi");
}

function buildParticipants(
  declaredParticipants: readonly string[],
  speakers: readonly UpstreamTranscriptSpeaker[],
) {
  const participants = declaredParticipants.map((display_name, index) => ({
    id: `participant-${index + 1}`,
    display_name,
    speaker_ids: [] as string[],
  }));

  for (const speaker of speakers) {
    if (speaker.id === "unknown" || typeof speaker.name !== "string") continue;
    const displayName = speaker.name.trim();
    if (
      !displayName ||
      displayName === speaker.id ||
      Array.from(displayName).length > 200
    ) {
      continue;
    }
    const normalized = normalizeParticipantName(displayName);
    const matching = participants.filter(
      (participant) =>
        normalizeParticipantName(participant.display_name) === normalized,
    );
    const target =
      matching.find((participant) => participant.speaker_ids.length === 0) ??
      matching[0];
    if (target) {
      if (!target.speaker_ids.includes(speaker.id)) {
        target.speaker_ids.push(speaker.id);
      }
      continue;
    }
    participants.push({
      id: `participant-${participants.length + 1}`,
      display_name: displayName,
      speaker_ids: [speaker.id],
    });
  }

  return participants;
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
    !revision ||
    !nonBlank(revision.revision_id, 128) ||
    revision.timeline !== "source" ||
    typeof revision.language !== "string" ||
    !/^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$/.test(revision.language) ||
    !Number.isFinite(revision.duration_sec) ||
    revision.duration_sec <= 0 ||
    !Array.isArray(revision.speakers) ||
    !Array.isArray(revision.segments)
  ) {
    throw new InvalidExtractionTranscript();
  }

  const speakerIds = new Set<string>();
  for (const speaker of revision.speakers) {
    if (!speaker || !nonBlank(speaker.id, 128))
      throw new InvalidExtractionTranscript();
    speakerIds.add(speaker.id);
  }
  const segmentIds = new Set<string>();
  let previousStart = -1;
  const segments = revision.segments.map((segment) => {
    if (!segment) throw new InvalidExtractionTranscript();
    const { id, start, end, speaker, text } = segment;
    if (
      !nonBlank(id, 128) ||
      segmentIds.has(id) ||
      !Number.isFinite(start) ||
      !Number.isFinite(end) ||
      start < 0 ||
      start >= end ||
      end > revision.duration_sec ||
      start < previousStart ||
      !nonBlank(speaker, 128) ||
      !speakerIds.has(speaker) ||
      !nonBlank(text)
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
  });

  const anchor = meeting.anchorDate;
  if (
    !nonBlank(meeting.id, 128) ||
    !nonBlank(requestId, 128) ||
    !nonBlank(meeting.title, 200) ||
    edgeWhitespace.test(meeting.title) ||
    !(anchor instanceof Date) ||
    !Number.isFinite(anchor.getTime()) ||
    anchor.getUTCFullYear() < 1 ||
    anchor.getUTCFullYear() > 9999 ||
    !Array.isArray(meeting.participants) ||
    ![...meeting.participants].every((name) => nonBlank(name, 200))
  ) {
    throw new InvalidExtractionContext();
  }

  const modules = configuration?.requested_modules;
  if (
    (configuration?.output_language !== "vi" &&
      configuration?.output_language !== "en") ||
    !Array.isArray(modules) ||
    modules.length === 0 ||
    new Set(modules).size !== modules.length ||
    [...modules].some((module) => !supportedModules.has(module))
  ) {
    throw new InvalidExtractionConfiguration();
  }

  if (segments.length === 0) return null;

  return {
    contract_version: "1.0" as const,
    request_id: requestId,
    meeting: {
      id: meeting.id,
      title: meeting.title,
      anchor_date: anchor.toISOString().slice(0, 10),
      timezone: "Asia/Ho_Chi_Minh",
      duration_seconds: revision.duration_sec,
      participants: buildParticipants(meeting.participants, revision.speakers),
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

export type ExtractionRequest = NonNullable<
  ReturnType<typeof mapExtractionRequest>
>;
