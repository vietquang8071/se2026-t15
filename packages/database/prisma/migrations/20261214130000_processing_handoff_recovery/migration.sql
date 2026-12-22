ALTER TABLE "ProcessingJob"
ADD COLUMN "handoffFailures" INTEGER NOT NULL DEFAULT 0 CHECK ("handoffFailures" BETWEEN 0 AND 3),
ADD COLUMN "handoffRetryAt" TIMESTAMP(3);
