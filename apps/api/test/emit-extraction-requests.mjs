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
process.stdout.write(JSON.stringify(requests));
