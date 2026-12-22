ALTER TABLE "ExtractionExecution" DROP CONSTRAINT IF EXISTS "ExtractionExecution_processingJobId_key";
DROP INDEX IF EXISTS "ExtractionExecution_processingJobId_key";
CREATE INDEX "ExtractionExecution_processingJobId_idx" ON "ExtractionExecution"("processingJobId");
ALTER TABLE "ExtractionExecution" ADD COLUMN "requestId" TEXT;
CREATE UNIQUE INDEX "ExtractionExecution_requestId_key" ON "ExtractionExecution"("requestId") WHERE "requestId" IS NOT NULL;
