ALTER TABLE "Meeting"
    ADD COLUMN "participants" TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    ADD COLUMN "ownerId" TEXT;

CREATE INDEX "Meeting_ownerId_anchorDate_id_idx" ON "Meeting"("ownerId", "anchorDate", "id");

ALTER TABLE "Meeting" ADD CONSTRAINT "Meeting_ownerId_fkey"
    FOREIGN KEY ("ownerId") REFERENCES "User"("id") ON DELETE SET NULL ON UPDATE CASCADE;
