import {
  Body,
  Controller,
  Get,
  HttpCode,
  Param,
  Patch,
  Post,
  Req,
  Res,
  StreamableFile,
  UseGuards,
} from "@nestjs/common";
import type { Request, Response } from "express";
import { MeetingAudioService } from "../audio/meeting-audio.service.js";
import { MeetingMediaService } from "../audio/meeting-media.service.js";
import { MeetingTranscriptService } from "../audio/meeting-transcript.service.js";
import { ProcessingService } from "../audio/processing.service.js";
import {
  parseTranscriptQuery,
  parseTranscriptRevisionInput,
} from "../audio/transcript-revision-input.js";
import type { AuthUser } from "../auth/auth.service.js";
import { CurrentUser, SessionGuard } from "../auth/session.guard.js";
import {
  ExtractionExecutionService,
  type MinutesView,
} from "../extraction/extraction-execution.service.js";
import { requireJson } from "../http/app-http.js";
import { parseMeeting, parseMeetingPage } from "./meeting-input.js";
import {
  formatMinutesMarkdown,
  markdownDisposition,
} from "./minutes-markdown.js";
import { MeetingsService } from "./meetings.service.js";

@Controller("api/meetings")
@UseGuards(SessionGuard)
export class MeetingsController {
  constructor(
    private readonly meetings: MeetingsService,
    private readonly audio: MeetingAudioService,
    private readonly processing: ProcessingService,
    private readonly media: MeetingMediaService,
    private readonly transcript: MeetingTranscriptService,
    private readonly extraction: ExtractionExecutionService,
  ) {}

  @Get(":id/audio")
  attachment(@CurrentUser() user: AuthUser, @Param("id") id: string) {
    return this.audio.attachment(user.id, id);
  }

  @Post(":id/audio")
  async upload(
    @CurrentUser() user: AuthUser,
    @Param("id") id: string,
    @Req() request: Request,
    @Res({ passthrough: true }) response: Response,
  ) {
    const controller = new AbortController();
    const disconnect = () => controller.abort();
    response.once("close", disconnect);
    if (response.destroyed) disconnect();
    try {
      return await this.audio.upload(user.id, id, request, controller.signal);
    } finally {
      response.off("close", disconnect);
    }
  }

  @Post(":id/processing")
  @HttpCode(202)
  start(
    @CurrentUser() user: AuthUser,
    @Param("id") id: string,
    @Req() request: Request,
    @Body() body?: unknown,
  ) {
    if (request.headers["content-type"]) requireJson(request);
    return this.processing.start(user.id, id, body);
  }

  @Get(":id/processing")
  poll(@CurrentUser() user: AuthUser, @Param("id") id: string) {
    return this.processing.poll(user.id, id);
  }

  @Post(":id/processing/retry")
  @HttpCode(202)
  retry(@CurrentUser() user: AuthUser, @Param("id") id: string) {
    return this.processing.retry(user.id, id);
  }

  @Get(":id/minutes")
  getMinutes(
    @CurrentUser() user: AuthUser,
    @Param("id") id: string,
  ): Promise<MinutesView> {
    return this.extraction.getMinutes(user.id, id);
  }

  @Patch(":id/minutes")
  updateMinutes(
    @CurrentUser() user: AuthUser,
    @Param("id") id: string,
    @Req() request: Request,
    @Body() body: unknown,
  ): Promise<MinutesView> {
    requireJson(request);
    return this.extraction.updateMinutes(user.id, id, body);
  }

  @Post(":id/minutes/re-extract")
  @HttpCode(202)
  reextractMinutes(
    @CurrentUser() user: AuthUser,
    @Param("id") id: string,
    @Req() request: Request,
    @Body() body?: unknown,
  ) {
    if (request.headers["content-type"]) requireJson(request);
    return this.extraction.reextract(user.id, id, body);
  }

  @Get(":id/minutes/export")
  async exportMinutes(@CurrentUser() user: AuthUser, @Param("id") id: string) {
    const { meeting, minutes } = await this.extraction.getMinutesWithMeeting(
      user.id,
      id,
    );
    return new StreamableFile(
      Buffer.from(formatMinutesMarkdown(meeting, minutes), "utf8"),
      {
        type: "text/markdown; charset=utf-8",
        disposition: markdownDisposition(meeting.title),
      },
    );
  }

  @Get(":id/media")
  stream(
    @CurrentUser() user: AuthUser,
    @Param("id") id: string,
    @Req() request: Request,
    @Res() response: Response,
  ) {
    return this.media.stream(user.id, id, request, response);
  }

  @Get(":id/transcript")
  getTranscript(
    @CurrentUser() user: AuthUser,
    @Param("id") id: string,
    @Req() request: Request,
  ) {
    const queryStart = request.originalUrl.indexOf("?");
    const query = new URLSearchParams(
      queryStart === -1 ? "" : request.originalUrl.slice(queryStart),
    );
    const { revisionId } = parseTranscriptQuery(query);
    return this.transcript.get(user.id, id, revisionId);
  }

  @Get(":id/transcript/revisions")
  listTranscriptRevisions(
    @CurrentUser() user: AuthUser,
    @Param("id") id: string,
  ) {
    return this.transcript.listRevisions(user.id, id);
  }

  @Post(":id/transcript/revisions")
  async createTranscriptRevision(
    @CurrentUser() user: AuthUser,
    @Param("id") id: string,
    @Req() request: Request,
    @Body() body: unknown,
    @Res({ passthrough: true }) response: Response,
  ) {
    requireJson(request);
    const created = await this.transcript.createRevision(
      user.id,
      id,
      parseTranscriptRevisionInput(body),
    );
    response.location(
      `/api/meetings/${id}/transcript?revision_id=${encodeURIComponent(created.revision_id)}`,
    );
    return created;
  }

  @Post()
  async create(
    @CurrentUser() user: AuthUser,
    @Req() request: Request,
    @Body() body: unknown,
    @Res({ passthrough: true }) response: Response,
  ) {
    requireJson(request);
    const meeting = await this.meetings.create(user.id, parseMeeting(body));
    response.location(`/api/meetings/${meeting.id}`);
    return meeting;
  }

  @Get()
  list(@CurrentUser() user: AuthUser, @Req() request: Request) {
    const queryStart = request.originalUrl.indexOf("?");
    const query = new URLSearchParams(
      queryStart === -1 ? "" : request.originalUrl.slice(queryStart),
    );
    return this.meetings.list(user.id, parseMeetingPage(query));
  }

  @Get(":id")
  detail(@CurrentUser() user: AuthUser, @Param("id") id: string) {
    return this.meetings.detail(user.id, id);
  }
}
