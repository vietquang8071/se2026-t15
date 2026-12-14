CREATE TABLE "ExtractionExecution" (
    "id" TEXT PRIMARY KEY,
    "processingJobId" TEXT NOT NULL UNIQUE REFERENCES "ProcessingJob"("id") ON DELETE CASCADE ON UPDATE CASCADE,
    "meetingId" TEXT NOT NULL REFERENCES "Meeting"("id") ON DELETE CASCADE ON UPDATE CASCADE,
    "transcriptRevisionId" TEXT NOT NULL,
    "configKey" TEXT NOT NULL,
    "contractVersion" TEXT NOT NULL,
    "requestedModules" TEXT[] NOT NULL,
    "outputLanguage" TEXT NOT NULL,
    "status" TEXT NOT NULL DEFAULT 'ready' CHECK ("status" IN ('ready','running','waiting','completed','failed')),
    "attempts" INTEGER NOT NULL DEFAULT 0 CHECK ("attempts" BETWEEN 0 AND 3),
    "eligibleAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "leaseUntil" TIMESTAMP(3),
    "errorCode" TEXT,
    "response" JSONB,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "completedAt" TIMESTAMP(3),
    CHECK (("status" = 'running') = ("leaseUntil" IS NOT NULL)),
    CHECK (("status" = 'completed') = ("response" IS NOT NULL AND "completedAt" IS NOT NULL))
);
CREATE UNIQUE INDEX "ExtractionExecution_meetingId_transcriptRevisionId_configKey_key"
ON "ExtractionExecution"("meetingId","transcriptRevisionId","configKey");
CREATE INDEX "ExtractionExecution_status_eligibleAt_idx" ON "ExtractionExecution"("status","eligibleAt");
CREATE INDEX "ExtractionExecution_status_leaseUntil_idx" ON "ExtractionExecution"("status","leaseUntil");
