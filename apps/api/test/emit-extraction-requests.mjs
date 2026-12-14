import { readFileSync } from "node:fs";
import {
  mapExtractionRequest,
  temporalExtraction,
} from "../src/extraction/extraction-request.ts";

const meeting = {
  id: "meeting-fixture",
  title: "Họp triển khai",
  anchorDate: new Date("2026-12-09"),
  participants: ["Minh", "Lan"],
};
const cases = [
  ["standard", temporalExtraction],
  [
    "mp4-offset-unknown",
    {
      output_language: "vi",
      requested_modules: [
        "meeting_summary",
        "action_items",
        "decision_log",
        "open_issues",
      ],
    },
  ],
];
const requests = cases.map(([name, configuration]) => {
  const transcript = JSON.parse(
    readFileSync(
      new URL(
        `../../audio/test/fixtures/contract-v2/transcript-v2-${name}.json`,
        import.meta.url,
      ),
    ),
  );
  return mapExtractionRequest(
    meeting,
    { ...transcript, revision_id: `revision-${name}` },
    `job-${name}`,
    configuration,
  );
});
const maxId = "𐐀".repeat(128);
requests.push(
  mapExtractionRequest(
    {
      id: maxId,
      title: "𐐀".repeat(200),
      anchorDate: new Date("2024-02-29"),
      participants: ["ắ".repeat(200), "ắ".repeat(200)],
    },
    {
      revision_id: maxId,
      language: "vi-VN",
      timeline: "source",
      duration_sec: 2,
      speakers: [{ id: maxId, name: "Người nói" }],
      segments: [
        {
          id: maxId,
          start: 0,
          end: 1.5,
          speaker: maxId,
          text: "Tiếng Việt ".repeat(750),
        },
        { id: "overlap", start: 1, end: 2, speaker: maxId, text: "Đồng ý." },
      ],
    },
    maxId,
    temporalExtraction,
  ),
);
process.stdout.write(JSON.stringify(requests));
