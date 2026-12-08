import {
  Body,
  Controller,
  Get,
  HttpCode,
  Param,
  Post,
  Req,
  Res,
  UseGuards,
} from "@nestjs/common";
import type { Request, Response } from "express";
import { MeetingAudioService } from "../audio/meeting-audio.service.js";
import { MeetingMediaService } from "../audio/meeting-media.service.js";
import { ProcessingService } from "../audio/processing.service.js";
import type { AuthUser } from "../auth/auth.service.js";
import { CurrentUser, SessionGuard } from "../auth/session.guard.js";
import { requireJson } from "../http/app-http.js";
import { parseMeeting, parseMeetingPage } from "./meeting-input.js";
import { MeetingsService } from "./meetings.service.js";

@Controller("api/meetings")
@UseGuards(SessionGuard)
export class MeetingsController {
  constructor(
    private readonly meetings: MeetingsService,
    private readonly audio: MeetingAudioService,
    private readonly processing: ProcessingService,
    private readonly media: MeetingMediaService,
  ) {}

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
  start(@CurrentUser() user: AuthUser, @Param("id") id: string) {
    return this.processing.start(user.id, id);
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

  @Get(":id/media")
  stream(
    @CurrentUser() user: AuthUser,
    @Param("id") id: string,
    @Req() request: Request,
    @Res() response: Response,
  ) {
    return this.media.stream(user.id, id, request, response);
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
