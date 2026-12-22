CREATE TABLE "ProcessingJob" (
    "id" TEXT PRIMARY KEY,
    "meetingId" TEXT NOT NULL UNIQUE REFERENCES "Meeting"("id") ON DELETE CASCADE ON UPDATE CASCADE,
    "upstreamId" TEXT,
    "status" TEXT NOT NULL DEFAULT 'queued',
    "progress" INTEGER NOT NULL DEFAULT 0 CHECK ("progress" BETWEEN 0 AND 100),
    "errorCode" TEXT,
    "attempts" INTEGER NOT NULL DEFAULT 0 CHECK ("attempts" BETWEEN 0 AND 3),
    "pending" TEXT DEFAULT 'new',
    "audioCompleted" BOOLEAN NOT NULL DEFAULT false,
    "version" INTEGER NOT NULL DEFAULT 0,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL
);
