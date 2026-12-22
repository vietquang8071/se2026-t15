import { Injectable } from "@nestjs/common";
import { AppError } from "../http/app-error.js";
import { PrismaService } from "../prisma.service.js";
import type { parseMeeting, parseMeetingPage } from "./meeting-input.js";

import { searchMeetingRows, type MeetingMatch } from "./meeting-search.js";

const metadata = {
  id: true,
  title: true,
  anchorDate: true,
  participants: true,
  createdAt: true,
  updatedAt: true,
} as const;

function serializeMeeting(meeting: {
  id: string;
  title: string;
  anchorDate: Date;
  participants: string[];
  createdAt: Date;
  updatedAt: Date;
}) {
  return {
    id: meeting.id,
    title: meeting.title,
    anchor_date: meeting.anchorDate.toISOString().slice(0, 10),
    participants: meeting.participants,
    created_at: meeting.createdAt.toISOString(),
    updated_at: meeting.updatedAt.toISOString(),
  };
}

@Injectable()
export class MeetingsService {
  constructor(private readonly prisma: PrismaService) {}

  async create(ownerId: string, input: ReturnType<typeof parseMeeting>) {
    const meeting = await this.prisma.client.meeting.create({
      data: { ...input, ownerId },
      select: metadata,
    });
    return serializeMeeting(meeting);
  }

  async detail(ownerId: string, id: string) {
    // A path with U+0000 cannot match a PostgreSQL text ID.
    const meeting = id.includes("\u0000")
      ? null
      : await this.prisma.client.meeting.findUnique({
          where: { id, ownerId },
          select: metadata,
        });
    if (!meeting) {
      throw new AppError(404, "MEETING_NOT_FOUND", "Không tìm thấy meeting.");
    }
    return serializeMeeting(meeting);
  }

  async list(ownerId: string, options: ReturnType<typeof parseMeetingPage>) {
    const { limit, cursor, q, from, to, scope } = options;
    const rows: (Parameters<typeof serializeMeeting>[0] & {
      match?: MeetingMatch;
    })[] = q
      ? await searchMeetingRows(
          this.prisma.client,
          ownerId,
          { ...options, q },
          new Date(),
        )
      : await this.prisma.client.meeting.findMany({
          where: {
            ownerId,
            ...((from || to) && { anchorDate: { gte: from, lte: to } }),
            ...(cursor && {
              OR: [
                { anchorDate: { lt: cursor.anchorDate } },
                { anchorDate: cursor.anchorDate, id: { lt: cursor.id } },
              ],
            }),
          },
          orderBy: [{ anchorDate: "desc" }, { id: "desc" }],
          take: limit + 1,
          select: metadata,
        });
    const items = rows.slice(0, limit).map((row) => ({
      ...serializeMeeting(row),
      ...(row.match && { match: row.match }),
    }));
    const last = items.at(-1);
    const next_cursor =
      last && rows.length > limit
        ? Buffer.from(
            JSON.stringify({
              anchor_date: last.anchor_date,
              id: last.id,
              scope,
            }),
          ).toString("base64url")
        : null;
    return { items, next_cursor };
  }
}
