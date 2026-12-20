import { Injectable } from "@nestjs/common";
import { ExtractionHandoffService } from "../extraction/extraction-handoff.service.js";
import { AppError } from "../http/app-error.js";
import { PrismaService } from "../prisma.service.js";
import { AudioClient } from "./audio-client.js";
import { MeetingAudioService } from "./meeting-audio.service.js";

const maxHandoffFailures = 3;
const processingErrorMessage: Record<string, string> = {
  SERVICE_UNAVAILABLE: "Dịch vụ phiên âm tạm thời không khả dụng.",
  EXTRACTION_RETRY_SCHEDULED: "Đang chờ thử lại lượt trích xuất.",
  NO_SPEECH: "Không phát hiện lời nói trong tệp audio.",
  INVALID_AUDIO_TRANSCRIPT: "Dữ liệu bản chép lời từ Audio không hợp lệ.",
  TRANSCRIPT_RECOVERY_EXHAUSTED: "Không thể lấy bản chép lời sau các lần thử.",
};

const transient = new Set(["PROVIDER_UNAVAILABLE", "AUDIO_PROCESSING_TIMEOUT"]);

type Job = Awaited<
  ReturnType<PrismaService["client"]["processingJob"]["findUniqueOrThrow"]>
>;

type AudioJob = Awaited<ReturnType<AudioClient["processingJob"]>>;

export function processingState(remote: AudioJob) {
  const completed = remote.status === "completed";
  const failed = remote.status === "failed";
  const temporary =
    typeof remote.error === "string" && transient.has(remote.error);
  return {
    status: completed ? "running" : remote.status,
    audioCompleted: completed,
    progress: Math.floor(remote.progress * 0.59),
    attempts: remote.attempts,
    errorCode: failed
      ? temporary
        ? "SERVICE_UNAVAILABLE"
        : "TRANSCRIPTION_FAILED"
      : null,
  };
}

export function canRetry(job: Pick<Job, "status" | "errorCode" | "attempts">) {
  return (
    job.status === "failed" &&
    job.errorCode === "SERVICE_UNAVAILABLE" &&
    job.attempts > 0 &&
    job.attempts < 3
  );
}

function view(job: Job) {
  return {
    job_id: job.id,
    ...(job.pending && { recovery_available: true }),
    status: job.status,
    stage:
      job.transcriptRevisionId && job.errorCode !== "NO_SPEECH"
        ? "extraction"
        : "transcription",
    progress: job.progress,
    error: job.errorCode
      ? {
          code: job.errorCode,
          message:
            processingErrorMessage[job.errorCode] ??
            (job.transcriptRevisionId
              ? "Không thể tạo biên bản."
              : "Không thể xử lý audio."),
          retryable: canRetry(job),
        }
      : null,
  };
}

@Injectable()
export class ProcessingService {
  constructor(
    private readonly prisma: PrismaService,
    private readonly attachments: MeetingAudioService,
    private readonly audio: AudioClient,
    private readonly handoff: ExtractionHandoffService,
  ) {}

  async start(ownerId: string, meetingId: string) {
    const audioId = await this.attachments.activeAudio(ownerId, meetingId);
    const jobs = this.prisma.client.processingJob;
    await jobs.createMany({
      data: { meetingId },
      skipDuplicates: true,
    });
    const job = await jobs.findUniqueOrThrow({ where: { meetingId } });
    return job.pending
      ? this.dispatch(job, audioId)
      : this.finish(job, audioId);
  }

  async poll(ownerId: string, meetingId: string) {
    const audioId = await this.attachments.activeAudio(ownerId, meetingId);
    const job = await this.prisma.client.processingJob.findUnique({
      where: { meetingId },
    });
    if (!job)
      throw new AppError(404, "JOB_NOT_FOUND", "Không tìm thấy lượt xử lý.");
    if (job.status === "failed" || job.audioCompleted)
      return this.finish(job, audioId);
    return this.observe(job, audioId);
  }

  async retry(ownerId: string, meetingId: string) {
    const audioId = await this.attachments.activeAudio(ownerId, meetingId);
    const jobs = this.prisma.client.processingJob;
    const job = await jobs.findUnique({ where: { meetingId } });
    if (!job)
      throw new AppError(404, "JOB_NOT_FOUND", "Không tìm thấy lượt xử lý.");
    const denied = () =>
      new AppError(409, "RETRY_NOT_ALLOWED", "Không thể chạy lại lượt xử lý.");
    if (job.audioCompleted || !canRetry(job)) throw denied();

    const { count } = await jobs.updateMany({
      where: { id: job.id, version: job.version },
      data: {
        status: "queued",
        progress: 0,
        errorCode: null,
        pending: String(job.attempts),
        version: { increment: 1 },
      },
    });
    if (!count) throw denied();
    return this.dispatch(
      await jobs.findUniqueOrThrow({ where: { id: job.id } }),
      audioId,
    );
  }

  private async snapshot(job: Job, audioId: string) {
    const id = job.upstreamId ?? (await this.audio.processingJobId(audioId));
    return id
      ? { id, remote: await this.audio.processingJob(audioId, id) }
      : null;
  }

  private needsDispatch(
    job: Job,
    snapshot: Awaited<ReturnType<ProcessingService["snapshot"]>>,
  ) {
    return job.pending === "new"
      ? snapshot === null
      : job.pending !== null &&
          snapshot?.remote.status === "failed" &&
          String(snapshot.remote.attempts) === job.pending;
  }

  private async dispatch(job: Job, audioId: string) {
    const snapshot = await this.snapshot(job, audioId);
    if (job.pending && this.needsDispatch(job, snapshot)) {
      if (job.upstreamId) await this.audio.processingJobId(audioId);
      await this.audio.process(audioId, job.pending);
      return this.observe(job, audioId);
    }
    return this.persistObservation(job, audioId, snapshot);
  }

  private async observe(job: Job, audioId: string) {
    return this.persistObservation(
      job,
      audioId,
      await this.snapshot(job, audioId),
    );
  }

  private async persistObservation(
    job: Job,
    audioId: string,
    snapshot: Awaited<ReturnType<ProcessingService["snapshot"]>>,
  ) {
    const jobs = this.prisma.client.processingJob;
    if (snapshot && !this.needsDispatch(job, snapshot)) {
      await jobs.updateMany({
        where: { id: job.id, version: job.version },
        data: {
          upstreamId: snapshot.id,
          ...processingState(snapshot.remote),
          pending: null,
          version: { increment: 1 },
        },
      });
    }
    return this.finish(
      await jobs.findUniqueOrThrow({ where: { id: job.id } }),
      audioId,
    );
  }

  private async finish(job: Job, audioId: string) {
    if (
      !job.audioCompleted ||
      job.transcriptRevisionId ||
      job.status !== "running"
    ) {
      return view(job);
    }

    const retryAfter = job.handoffRetryAt
      ? Math.ceil((job.handoffRetryAt.getTime() - Date.now()) / 1000)
      : 0;
    if (retryAfter > 0) {
      throw new AppError(
        503,
        "SERVICE_UNAVAILABLE",
        "Đang chờ tải lại bản chép lời.",
        [],
        retryAfter,
      );
    }

    try {
      return view(await this.handoff.establish(job.meetingId, audioId));
    } catch (error) {
      if (!(error instanceof AppError)) throw error;
      const body = error.getResponse();
      const code =
        typeof body === "object" && "code" in body ? body.code : null;
      const malformed =
        error.getStatus() === 502 && code === "INVALID_AUDIO_TRANSCRIPT";
      const recoverable =
        (error.getStatus() === 503 && code === "SERVICE_UNAVAILABLE") ||
        (error.getStatus() === 409 && code === "TRANSCRIPT_NOT_READY");
      if (!malformed && !recoverable) throw error;

      const failures = job.handoffFailures + Number(recoverable);
      const exhausted = failures >= maxHandoffFailures;
      const terminal = malformed || exhausted;
      const delay = Math.max(1, error.retryAfter ?? 0);
      const jobs = this.prisma.client.processingJob;
      const { count } = await jobs.updateMany({
        where: {
          id: job.id,
          audioCompleted: true,
          status: "running",
          transcriptRevisionId: null,
          // Concurrent temporary failures from the same poll window consume one slot.
          ...(recoverable && { version: job.version }),
        },
        data: {
          status: terminal ? "failed" : "running",
          errorCode: malformed
            ? "INVALID_AUDIO_TRANSCRIPT"
            : exhausted
              ? "TRANSCRIPT_RECOVERY_EXHAUSTED"
              : null,
          ...(recoverable && { handoffFailures: failures }),
          handoffRetryAt: terminal ? null : new Date(Date.now() + delay * 1000),
          version: { increment: 1 },
        },
      });
      if (count) throw error;
      return view(await jobs.findUniqueOrThrow({ where: { id: job.id } }));
    }
  }
}
