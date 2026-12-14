ALTER TABLE "ProcessingJob" ADD COLUMN "transcriptRevisionId" TEXT;

ALTER TABLE "ProcessingJob" ADD CONSTRAINT "ProcessingJob_transcriptRevisionId_fkey"
FOREIGN KEY ("transcriptRevisionId") REFERENCES "TranscriptRevision"("id")
ON DELETE NO ACTION ON UPDATE CASCADE;

CREATE INDEX "ProcessingJob_transcriptRevisionId_idx"
ON "ProcessingJob"("transcriptRevisionId");
