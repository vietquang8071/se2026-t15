import {
  Injectable,
  Logger,
  type OnApplicationBootstrap,
  type OnModuleDestroy,
} from "@nestjs/common";
import {
  ExtractionExecutionService,
  executionFailure,
  recoveryWindowClosed,
} from "./extraction-execution.service.js";
import { ExtractionHandoffService } from "./extraction-handoff.service.js";
import {
  InvalidExtractionConfiguration,
  InvalidExtractionContext,
  type ExtractionConfiguration,
} from "./extraction-request.js";
import { LlmClient, LlmConfig, LlmFailure } from "./llm-client.js";
import { validateExtractionResponse } from "./llm-response.js";
import { PrismaService } from "../prisma.service.js";

@Injectable()
export class ExtractionWorker
  implements OnApplicationBootstrap, OnModuleDestroy
{
  private readonly stopping = new AbortController();
  private readonly logger = new Logger(ExtractionWorker.name);
  private timer?: NodeJS.Timeout;
  private active?: Promise<void>;

  constructor(
    private readonly config: LlmConfig,
    private readonly executions: ExtractionExecutionService,
    private readonly handoff: ExtractionHandoffService,
    private readonly llm: LlmClient,
    private readonly prisma: PrismaService,
  ) {}

  onApplicationBootstrap() {
    if (this.config.origin) this.schedule(0);
  }

  async onModuleDestroy() {
    clearTimeout(this.timer);
    this.stopping.abort();
    await this.active;
  }

  private schedule(delay: number) {
    if (this.stopping.signal.aborted) return;
    this.timer = setTimeout(() => {
      this.active = this.runOnce()
        .catch(() => this.logger.error("Extraction worker operation failed."))
        .finally(() => {
          this.active = undefined;
          this.schedule(500);
        });
    }, delay);
    this.timer.unref();
  }

  async runOnce(configuration?: ExtractionConfiguration) {
    await this.executions.enqueue(configuration);
    const execution = await this.executions.claim();
    if (!execution || this.stopping.signal.aborted) return;
    try {
      const meeting = await this.prisma.client.meeting.findUnique({
        where: { id: execution.meetingId },
        select: { ownerId: true },
      });
      if (!meeting?.ownerId) throw new LlmFailure("EXTRACTION_INPUT_INVALID");
      const expectedRequestId =
        execution.requestId ?? execution.processingJobId;
      const request = await this.handoff.getPreparedRequest(
        meeting.ownerId,
        execution.meetingId,
        {
          output_language: execution.outputLanguage,
          requested_modules: execution.requestedModules,
        } as ExtractionConfiguration,
        {
          revisionId: execution.transcriptRevisionId,
          requestId: expectedRequestId,
        },
      );
      if (
        !request ||
        request.contract_version !== execution.contractVersion ||
        request.request_id !== expectedRequestId ||
        request.transcript.revision_id !== execution.transcriptRevisionId
      ) {
        throw new LlmFailure("EXTRACTION_INPUT_INVALID");
      }
      if (!(await this.executions.hasActiveSource(execution))) {
        throw new LlmFailure("EXTRACTION_SOURCE_EXPIRED");
      }
      if (
        this.stopping.signal.aborted ||
        !execution.leaseUntil ||
        +execution.leaseUntil - Date.now() < this.config.timeoutMs
      )
        return;
      if (recoveryWindowClosed(execution.firstClaimedAt, Date.now())) {
        throw new LlmFailure("LLM_RETRY_WINDOW_EXCEEDED");
      }
      const payload = await this.llm.extract(request, this.stopping.signal);
      if (!this.stopping.signal.aborted) {
        await this.executions.complete(
          execution,
          validateExtractionResponse(request, payload),
        );
      }
    } catch (error) {
      if (this.stopping.signal.aborted) return;
      const failure =
        error instanceof InvalidExtractionContext ||
        error instanceof InvalidExtractionConfiguration
          ? new LlmFailure("EXTRACTION_INPUT_INVALID")
          : executionFailure(error);
      // Unknown and persistence failures leave the claim for fenced lease recovery.
      if (!failure) throw error;
      await this.executions.fail(execution, failure);
    }
  }
}
