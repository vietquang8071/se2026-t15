import { Module } from "@nestjs/common";
import { AudioClient } from "./audio/audio-client.js";
import { MeetingAudioService } from "./audio/meeting-audio.service.js";
import { MeetingMediaService } from "./audio/meeting-media.service.js";
import { MeetingTranscriptService } from "./audio/meeting-transcript.service.js";
import { ProcessingService } from "./audio/processing.service.js";
import { RetentionCleanupService } from "./audio/retention-cleanup.service.js";
import { AppConfig } from "./app.config.js";
import { AppController } from "./app.controller.js";
import { AuthController } from "./auth/auth.controller.js";
import { AuthThrottleService } from "./auth/auth-throttle.service.js";
import { AuthService } from "./auth/auth.service.js";
import { SessionGuard } from "./auth/session.guard.js";
import { ExtractionExecutionService } from "./extraction/extraction-execution.service.js";
import { ExtractionWorker } from "./extraction/extraction-worker.js";
import { LlmClient, LlmConfig } from "./extraction/llm-client.js";
import { ExtractionHandoffService } from "./extraction/extraction-handoff.service.js";
import { MeetingsController } from "./meetings/meetings.controller.js";
import { MeetingsService } from "./meetings/meetings.service.js";
import { PrismaService } from "./prisma.service.js";

@Module({
  controllers: [AppController, AuthController, MeetingsController],
  providers: [
    AppConfig,
    PrismaService,
    AuthService,
    AuthThrottleService,
    SessionGuard,
    MeetingsService,
    AudioClient,
    MeetingAudioService,
    RetentionCleanupService,
    MeetingMediaService,
    MeetingTranscriptService,
    ProcessingService,
    ExtractionHandoffService,
    ExtractionExecutionService,
    ExtractionWorker,
    LlmClient,
    LlmConfig,
  ],
})
export class AppModule {}
