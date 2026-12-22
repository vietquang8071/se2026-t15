import assert from "node:assert/strict";
import test from "node:test";
import { parseMeetingForm } from "./meeting-validation.ts";

test("meeting fields preserve a leap date and trim each nonempty line in order", () => {
  assert.deepEqual(
    parseMeetingForm("  Họp pilot  ", "2028-02-29", " An \r\n\n  Ánh\n An "),
    {
      input: {
        title: "Họp pilot",
        anchor_date: "2028-02-29",
        participants: ["An", "Ánh", "An"],
      },
      errors: {},
    },
  );
});

test("meeting fields reject invalid dates and over-limit text", () => {
  for (const date of [
    "2026-02-29",
    "2026-04-31",
    "0000-01-01",
    "2026-1-01",
    "2026-01-01\n",
  ]) {
    const { errors } = parseMeetingForm(
      "a".repeat(201),
      date,
      "👋".repeat(101),
    );
    assert.deepEqual(Object.keys(errors).sort(), [
      "anchor_date",
      "participants",
      "title",
    ]);
  }
  assert.ok(
    parseMeetingForm("Họp", "0001-01-01", "A\n".repeat(51)).errors.participants,
  );
  assert.deepEqual(
    parseMeetingForm("👋".repeat(200), "9999-12-31", "👋".repeat(100)).errors,
    {},
  );
});
