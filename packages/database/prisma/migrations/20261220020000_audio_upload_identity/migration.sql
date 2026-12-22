ALTER TABLE "MeetingAudio" ADD COLUMN "uploadId" TEXT;

CREATE UNIQUE INDEX "MeetingAudio_uploadId_key" ON "MeetingAudio"("uploadId");
