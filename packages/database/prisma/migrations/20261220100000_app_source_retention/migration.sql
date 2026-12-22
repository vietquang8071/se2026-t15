ALTER TABLE "MeetingAudio"
  ADD COLUMN "sourceUnavailableAt" TIMESTAMP(3),
  ADD COLUMN "retentionPurgedAt" TIMESTAMP(3);

CREATE INDEX "MeetingAudio_retention_pending_idx" ON "MeetingAudio" ("expiresAt", "meetingId")
  WHERE "retentionPurgedAt" IS NULL AND "audioId" IS NOT NULL;
