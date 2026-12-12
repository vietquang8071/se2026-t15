CREATE TABLE "TranscriptRevision" (
    "id" TEXT PRIMARY KEY,
    "meetingId" TEXT NOT NULL REFERENCES "Meeting"("id") ON DELETE CASCADE ON UPDATE CASCADE,
    "revisionNumber" INTEGER NOT NULL CHECK ("revisionNumber" >= 1),
    "parentRevisionId" TEXT,
    "sourceAudioId" TEXT NOT NULL,
    "language" TEXT NOT NULL,
    "timeline" TEXT NOT NULL,
    "sourceAudioStartSec" DOUBLE PRECISION NOT NULL DEFAULT 0 CHECK ("sourceAudioStartSec" >= 0),
    "durationSec" DOUBLE PRECISION NOT NULL CHECK ("durationSec" > 0),
    "speakers" JSONB NOT NULL,
    "segments" JSONB NOT NULL,
    "warnings" TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE ("meetingId", "revisionNumber")
);

CREATE INDEX "TranscriptRevision_meetingId_createdAt_idx"
    ON "TranscriptRevision"("meetingId", "createdAt");
