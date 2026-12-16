ALTER TABLE "ExtractionExecution" ADD COLUMN "firstClaimedAt" TIMESTAMP(3);

-- The old recovery clock started at creation. Retain that deadline for executions
-- that already consumed a claim, since their actual initial claim time is unknown.
UPDATE "ExtractionExecution" SET "firstClaimedAt" = "createdAt" WHERE "attempts" > 0;

ALTER TABLE "ExtractionExecution" ADD CONSTRAINT "ExtractionExecution_firstClaimedAt_check"
CHECK (("attempts" = 0) = ("firstClaimedAt" IS NULL));
