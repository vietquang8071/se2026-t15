import { Injectable } from "@nestjs/common";
import { AppError } from "../http/app-error.js";
import { PrismaService } from "../prisma.service.js";
import { AudioClient, unavailable } from "./audio-client.js";
import { MeetingAudioService } from "./meeting-audio.service.js";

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
  const temporary = job.errorCode === "SERVICE_UNAVAILABLE";
  return {
    job_id: job.id,
    status: job.status,
    stage: "transcription",
    progress: job.progress,
    error: job.errorCode
      ? {
          code: job.errorCode,
          message: temporary
            ? "Dịch vụ phiên âm tạm thời không khả dụng."
            : "Không thể xử lý audio.",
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
  ) {}

  async start(ownerId: string, meetingId: string) {
    const audioId = await this.attachments.activeAudio(ownerId, meetingId);
    const jobs = this.prisma.client.processingJob;
    const { count } = await jobs.createMany({
      data: { meetingId },
      skipDuplicates: true,
    });
    const job = await jobs.findUniqueOrThrow({ where: { meetingId } });
    return count ? this.reconcile(job, audioId) : view(job);
  }

  async poll(ownerId: string, meetingId: string) {
    const audioId = await this.attachments.activeAudio(ownerId, meetingId);
    const job = await this.prisma.client.processingJob.findUnique({
      where: { meetingId },
    });
    if (!job)
      throw new AppError(404, "JOB_NOT_FOUND", "Không tìm thấy lượt xử lý.");
    if (job.status === "failed" || job.audioCompleted) return view(job);
    return this.reconcile(job, audioId);
  }

  async retry(ownerId: string, meetingId: string) {
    const audioId = await this.attachments.activeAudio(ownerId, meetingId);
    const jobs = this.prisma.client.processingJob;
    const job = await jobs.findUnique({ where: { meetingId } });
    if (!job)
      throw new AppError(404, "JOB_NOT_FOUND", "Không tìm thấy lượt xử lý.");
    const denied = () =>
      new AppError(409, "RETRY_NOT_ALLOWED", "Không thể chạy lại lượt xử lý.");
    if (!canRetry(job)) throw denied();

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
    return this.reconcile(
      await jobs.findUniqueOrThrow({ where: { id: job.id } }),
      audioId,
    );
  }

  private async reconcile(job: Job, audioId: string) {
    const jobs = this.prisma.client.processingJob;
    let id = job.upstreamId ?? (await this.audio.processingJobId(audioId));
    let remote = id ? await this.audio.processingJob(audioId, id) : null;
    if (
      job.pending &&
      ((!remote && job.pending === "new") ||
        (remote?.status === "failed" &&
          String(remote.attempts) === job.pending))
    ) {
      if (job.upstreamId) await this.audio.processingJobId(audioId);
      await this.audio.process(audioId, job.pending);
      id ??= await this.audio.processingJobId(audioId);
      remote = id ? await this.audio.processingJob(audioId, id) : null;
    }
    if (!remote || !id) throw unavailable();
    await jobs.updateMany({
      where: { id: job.id, version: job.version },
      data: {
        upstreamId: id,
        ...processingState(remote),
        pending: null,
        version: { increment: 1 },
      },
    });
    return view(await jobs.findUniqueOrThrow({ where: { id: job.id } }));
  }
}
