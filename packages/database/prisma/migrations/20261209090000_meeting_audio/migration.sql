CREATE TABLE "MeetingAudio" (
    "meetingId" TEXT NOT NULL PRIMARY KEY REFERENCES "Meeting"("id") ON DELETE CASCADE ON UPDATE CASCADE,
    "audioId" TEXT UNIQUE,
    "retentionDays" INTEGER NOT NULL CHECK ("retentionDays" IN (30, 60)),
    "expiresAt" TIMESTAMP(3),
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,
    CHECK (("audioId" IS NULL) = ("expiresAt" IS NULL))
);
