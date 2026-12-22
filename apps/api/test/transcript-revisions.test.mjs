import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { once } from "node:events";
import { createServer } from "node:http";
import { test } from "node:test";
import {
  api,
  db,
  expectError,
  origin,
  pilotCode,
  startApi,
  stopApi,
} from "./http-fixture.mjs";

test(
  "immutable transcript revisions support per-segment speaker splitting, text edits, conflict detection, ownership and expiry",
  { timeout: 25000 },
  async (t) => {
    const audioId = randomUUID();
    const email = `transcript-rev-${randomUUID()}@example.test`;
    const outsiderEmail = `transcript-outsider-${randomUUID()}@example.test`;
    let upstreamReady = false;
    let transcriptFetches = 0;

    const upstream = createServer((req, res) => {
      const send = (status, data) => {
        res.writeHead(status, { "Content-Type": "application/json" });
        res.end(JSON.stringify(data));
      };
      if (
        req.url === `/api/audio/${audioId}/transcript` &&
        req.method === "GET"
      ) {
        transcriptFetches++;
        if (!upstreamReady) {
          return send(409, { error: { code: "TRANSCRIPT_NOT_READY" } });
        }
        return send(200, {
          schema_version: 2,
          audio_id: audioId,
          language: "vi",
          timeline: "source",
          source_audio_start_sec: 0.25,
          duration_sec: 30,
          text: "Chào Spyroom\nChị là Hiền\nMình là Thu",
          speakers: [
            { id: "speaker_1", name: "speaker_1" },
            { id: "speaker_2", name: "speaker_2" },
          ],
          segments: [
            {
              id: "SEG-0001",
              start: 0.5,
              end: 5.2,
              speaker: "speaker_1",
              text: "Chào Spyroom",
            },
            {
              id: "SEG-0002",
              start: 5.8,
              end: 12.1,
              speaker: "speaker_2",
              text: "Chị là Hiền",
            },
            {
              id: "SEG-0003",
              start: 12.5,
              end: 19.4,
              speaker: "speaker_2",
              text: "Mình là Thu",
            },
          ],
          warnings: [
            "Nhãn người nói do model suy luận, không phải danh tính đã xác thực.",
          ],
          models: { transcription_and_diarization: "assemblyai-stt-3-7" },
        });
      }
      send(404, { error: { code: "AUDIO_NOT_FOUND" } });
    });
    upstream.listen(0, "127.0.0.1");
    await once(upstream, "listening");

    t.after(async () => {
      await stopApi();
      upstream.closeAllConnections();
      await new Promise((resolve) => upstream.close(resolve));
      const users = await db.user.findMany({
        where: { email: { in: [email, outsiderEmail] } },
      });
      await db.meeting.deleteMany({
        where: { ownerId: { in: users.map(({ id }) => id) } },
      });
      await db.user.deleteMany({
        where: { email: { in: [email, outsiderEmail] } },
      });
      await db.authThrottle.deleteMany();
      await db.$disconnect();
    });

    await startApi({
      APP_AUDIO_ORIGIN: `http://127.0.0.1:${upstream.address().port}`,
      APP_AUDIO_API_KEY: "synthetic-transcript-test-key",
    });

    async function account(userEmail) {
      const response = await fetch(`${api}/api/auth/register`, {
        method: "POST",
        headers: { Origin: origin, "Content-Type": "application/json" },
        body: JSON.stringify({
          email: userEmail,
          name: "Transcript Tester",
          password: "synthetic-transcript-password",
          pilot_code: pilotCode,
        }),
      });
      assert.equal(response.status, 201);
      return {
        id: (await response.json()).id,
        cookie: response.headers.get("set-cookie").split(";")[0],
      };
    }

    const owner = await account(email);
    const outsider = await account(outsiderEmail);
    const meeting = await db.meeting.create({
      data: {
        ownerId: owner.id,
        title: "Họp thử revision transcript",
        anchorDate: new Date("2026-12-12"),
      },
    });
    const otherMeeting = await db.meeting.create({
      data: {
        ownerId: owner.id,
        title: "Họp khác",
        anchorDate: new Date("2026-12-12"),
      },
    });

    const getTranscript = (suffix = "", auth = owner.cookie, id = meeting.id) =>
      fetch(`${api}/api/meetings/${id}/transcript${suffix}`, {
        headers: { ...(auth ? { Cookie: auth } : {}) },
      });
    const postRevision = (
      body,
      { auth = owner.cookie, headerOrigin = origin, id = meeting.id } = {},
    ) =>
      fetch(`${api}/api/meetings/${id}/transcript/revisions`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(headerOrigin ? { Origin: headerOrigin } : {}),
          ...(auth ? { Cookie: auth } : {}),
        },
        body: JSON.stringify(body),
      });

    // Auth, ownership & missing audio guards
    await expectError(await getTranscript("", false), 401, "AUTH_REQUIRED");
    await expectError(
      await getTranscript("", outsider.cookie),
      404,
      "MEETING_NOT_FOUND",
    );
    await expectError(await getTranscript(), 404, "AUDIO_NOT_FOUND");
    assert.equal(transcriptFetches, 0);

    await db.meetingAudio.create({
      data: {
        meetingId: meeting.id,
        audioId,
        retentionDays: 30,
        expiresAt: new Date(Date.now() + 600_000),
      },
    });

    // Before Audio finishes -> 409 TRANSCRIPT_NOT_READY
    await expectError(await getTranscript(), 409, "TRANSCRIPT_NOT_READY");
    assert.equal(transcriptFetches, 1);

    // Once Audio completes -> imports Revision 1 once, subsequent GET reads PostgreSQL
    upstreamReady = true;
    const rev1Res = await getTranscript();
    assert.equal(rev1Res.status, 200);
    const rev1 = await rev1Res.json();
    assert.equal(rev1.revision_number, 1);
    assert.equal(rev1.parent_revision_id, null);
    assert.equal(rev1.source_audio_start_sec, 0.25);
    assert.equal(rev1.speakers.length, 2);
    assert.equal(rev1.segments.length, 3);
    assert.equal(transcriptFetches, 2);

    const rev1Again = await (await getTranscript()).json();
    assert.equal(rev1Again.revision_id, rev1.revision_id);
    assert.equal(transcriptFetches, 2);

    // CSRF Origin guard on POST revision
    await expectError(
      await postRevision(
        { speaker_renames: [{ speaker_id: "speaker_1", name: "Việt Anh" }] },
        { headerOrigin: "https://evil.example" },
      ),
      403,
      "CSRF_ORIGIN_MISMATCH",
    );

    const edit = {
      segment_edits: [{ segment_id: "SEG-0001", text: "Conflict candidate" }],
    };
    for (const body of [
      edit,
      { ...edit, base_revision_id: 42 },
      { ...edit, base_revision_id: " " },
    ]) {
      const errors = await expectError(
        await postRevision(body),
        400,
        "VALIDATION_ERROR",
      );
      assert.ok(errors.some(({ field }) => field === "base_revision_id"));
    }
    await expectError(
      await postRevision({ ...edit, base_revision_id: "unknown-revision" }),
      404,
      "TRANSCRIPT_NOT_FOUND",
    );

    // Create Revision 2: split SEG-0003 into speaker_3 ("Chị Thu"), rename speakers, fix OOV text
    const rev2Res = await postRevision({
      base_revision_id: rev1.revision_id,
      speaker_renames: [
        { speaker_id: "speaker_1", name: "Việt Anh" },
        { speaker_id: "speaker_2", name: "Chị Hiền" },
      ],
      segment_edits: [
        { segment_id: "SEG-0001", text: "Chào Spiderum" },
        {
          segment_id: "SEG-0003",
          speaker: "speaker_3",
          speaker_name: "Chị Thu",
        },
      ],
    });
    assert.equal(rev2Res.status, 201);
    const rev2 = await rev2Res.json();
    assert.equal(rev2.revision_number, 2);
    assert.equal(rev2.parent_revision_id, rev1.revision_id);
    assert.equal(
      rev2Res.headers.get("location"),
      `/api/meetings/${meeting.id}/transcript?revision_id=${rev2.revision_id}`,
    );
    assert.deepEqual(rev2.speakers, [
      { id: "speaker_1", name: "Việt Anh" },
      { id: "speaker_2", name: "Chị Hiền" },
      { id: "speaker_3", name: "Chị Thu" },
    ]);
    assert.equal(rev2.segments[0].text, "Chào Spiderum");
    assert.equal(rev2.segments[0].start, 0.5);
    assert.equal(rev2.segments[0].end, 5.2);
    assert.equal(rev2.segments[2].speaker, "speaker_3");
    assert.equal(rev2.segments[2].start, 12.5);
    assert.equal(rev2.segments[2].end, 19.4);

    // Default GET now serves latest Revision 2
    const latest = await (await getTranscript()).json();
    assert.equal(latest.revision_id, rev2.revision_id);

    // Revision 1 remains completely immutable and readable by revision_id
    const original = await (
      await getTranscript(
        `?revision_id=${encodeURIComponent(rev1.revision_id)}`,
      )
    ).json();
    assert.equal(original.revision_id, rev1.revision_id);
    assert.equal(original.speakers.length, 2);
    assert.equal(original.segments[0].text, "Chào Spyroom");
    assert.equal(original.segments[2].speaker, "speaker_2");

    // List revisions returns chronological history
    const listRes = await getTranscript("/revisions");
    assert.equal(listRes.status, 200);
    const list = await listRes.json();
    assert.equal(list.items.length, 2);
    assert.deepEqual(
      list.items.map((item) => [item.revision_number, item.speaker_count]),
      [
        [1, 2],
        [2, 3],
      ],
    );

    // Optimistic concurrency conflict when editing against stale rev1
    await expectError(
      await postRevision({
        base_revision_id: rev1.revision_id,
        speaker_renames: [{ speaker_id: "speaker_1", name: "Stale" }],
      }),
      409,
      "REVISION_CONFLICT",
    );

    // Cross-meeting revision lookup rejected with 404 TRANSCRIPT_NOT_FOUND
    await db.meetingAudio.create({
      data: {
        meetingId: otherMeeting.id,
        audioId: randomUUID(),
        retentionDays: 30,
        expiresAt: new Date(Date.now() + 600_000),
      },
    });
    await expectError(
      await getTranscript(
        `?revision_id=${encodeURIComponent(rev1.revision_id)}`,
        owner.cookie,
        otherMeeting.id,
      ),
      404,
      "TRANSCRIPT_NOT_FOUND",
    );

    // Expired audio blocks both GET and POST with 410 AUDIO_EXPIRED
    const competing = await Promise.all([
      postRevision({ ...edit, base_revision_id: rev2.revision_id }),
      postRevision({
        base_revision_id: rev2.revision_id,
        segment_edits: [{ segment_id: "SEG-0001", text: "Other candidate" }],
      }),
    ]);
    assert.deepEqual(competing.map(({ status }) => status).sort(), [201, 409]);
    await expectError(
      competing.find(({ status }) => status === 409),
      409,
      "REVISION_CONFLICT",
    );
    const rev3 = await competing.find(({ status }) => status === 201).json();
    assert.equal(rev3.parent_revision_id, rev2.revision_id);
    assert.deepEqual(
      rev3.segments.map(({ id, start, end }) => [id, start, end]),
      rev2.segments.map(({ id, start, end }) => [id, start, end]),
    );
    assert.deepEqual(
      await (await getTranscript(`?revision_id=${rev2.revision_id}`)).json(),
      rev2,
    );
    assert.equal(
      (await (await getTranscript("/revisions")).json()).items.length,
      3,
    );

    await db.meetingAudio.update({
      where: { meetingId: meeting.id },
      data: { expiresAt: new Date(Date.now() - 1000) },
    });
    await expectError(await getTranscript(), 410, "AUDIO_EXPIRED");
    await expectError(
      await postRevision({
        base_revision_id: rev3.revision_id,
        speaker_renames: [{ speaker_id: "speaker_1", name: "Expired" }],
      }),
      410,
      "AUDIO_EXPIRED",
    );
  },
);
