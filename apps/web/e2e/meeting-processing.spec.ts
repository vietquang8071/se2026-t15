import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";

async function openMeeting(page: Page, title = "Planning") {
  await page.goto("/sign-up");
  await page.getByLabel("Họ và tên").fill("Alex");
  await page.getByLabel("Email").fill(`browser-${randomUUID()}@example.test`);
  await page
    .getByLabel("Mật khẩu", { exact: false })
    .first()
    .fill("synthetic-browser-password");
  await page.getByLabel("Xác nhận mật khẩu").fill("synthetic-browser-password");
  await page.getByLabel("Mã pilot").fill("synthetic-browser-pilot-code");
  await page.getByRole("button", { name: "Tạo tài khoản" }).click();
  await page.getByLabel("Tiêu đề").fill(title);
  await page.getByLabel("Ngày họp").fill("2026-10-05");
  await page.getByLabel("Người tham gia").fill("Alex");
  await page.getByRole("button", { name: "Tạo cuộc họp" }).click();
  await page.getByRole("link", { name: "Mở chi tiết" }).click();
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  return new URL(page.url()).pathname.split("/").at(-1)!;
}

function browserFixture() {
  return JSON.parse(readFileSync(process.env.APP_E2E_FIXTURES!, "utf8"));
}

async function stats(query: Record<string, string>) {
  const response = await fetch(
    `${browserFixture().origin}/stats?${new URLSearchParams(query)}`,
  );
  expect(response.ok).toBe(true);
  return response.json() as Promise<{ assets: number; extractions: number }>;
}

async function selectMedia(
  page: Page,
  kind: "wav" | "mp4",
  name = `sample.${kind}`,
) {
  const fixture = browserFixture();
  await page.getByLabel("Bản ghi", { exact: true }).setInputFiles({
    name,
    mimeType: kind === "wav" ? "audio/wav" : "video/mp4",
    buffer: readFileSync(join(fixture.directory, `sample.${kind}`)),
  });
  return fixture;
}

async function upload(
  page: Page,
  kind: "wav" | "mp4",
  name = `sample.${kind}`,
) {
  const fixture = await selectMedia(page, kind, name);
  const uploaded = page.waitForResponse(
    (response) =>
      response.url().endsWith("/audio") &&
      response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Tải lên", exact: true }).click();
  const response = await uploaded;
  expect(response.status()).toBe(201);
  const { audio_id } = await response.json();
  return async (status: string) => {
    const controlled = await fetch(
      `${fixture.origin}/control?asset=${audio_id}&status=${status}`,
      { method: "POST" },
    );
    expect(controlled.ok).toBe(true);
  };
}

function runFixture(operation: string, id: string) {
  execFileSync(process.execPath, [
    "../api/test/browser-fixtures.mjs",
    operation,
    id,
  ]);
}

for (const kind of ["wav", "mp4"] as const) {
  test(`persists and plays ${kind} evidence through the App API`, async ({
    page,
    browser,
  }) => {
    await page.setViewportSize({ width: 360, height: 780 });
    const id = await openMeeting(page);
    const nativeRange = page.waitForResponse(
      (response) =>
        response.url().endsWith("/media") &&
        ["audio", "video", "media"].includes(
          response.request().resourceType(),
        ) &&
        !!response.request().headers().range,
    );
    const control = await upload(page, kind);
    expect((await nativeRange).status()).toBe(206);
    await expect(
      page.getByRole("button", { name: "Bắt đầu xử lý" }),
    ).toBeEnabled();
    await page.reload();
    await expect(
      page.getByRole("button", { name: "Bắt đầu xử lý" }),
    ).toBeEnabled();
    await expect(
      page.getByRole("heading", { name: "Tải bản ghi" }),
    ).toHaveCount(0);
    await page.getByRole("button", { name: "Bắt đầu xử lý" }).click();
    await expect(page.getByText("Phiên âm · Đang xử lý · 29%")).toBeVisible();
    await page.reload();
    await expect(page.getByText("Phiên âm · Đang xử lý · 29%")).toBeVisible();
    await control("completed");
    await expect(
      page.getByText("Tạo biên bản · Hoàn tất · 100%"),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Tóm tắt cuộc họp" }),
    ).toBeVisible();
    await expect(page.getByRole("heading", { name: "Quyết định" })).toHaveCount(
      0,
    );
    await expect(
      page.getByRole("heading", { name: "Vấn đề còn mở" }),
    ).toHaveCount(0);
    const player = page.locator(kind === "mp4" ? "video" : "audio");
    await expect
      .poll(() => player.evaluate((node: HTMLMediaElement) => node.readyState))
      .toBeGreaterThan(0);
    if (kind === "mp4") {
      const revision = await page.request.get(`/api/meetings/${id}/transcript`);
      expect((await revision.json()).source_audio_start_sec).toBeGreaterThan(0);
    }
    await page.getByRole("button", { name: "Nguồn seg-a1" }).first().click();
    await expect
      .poll(() => player.evaluate((node: HTMLMediaElement) => node.currentTime))
      .toBeCloseTo(12.5, 2);
    await expect(page.locator('[data-segment-id="seg-a1"]')).toHaveAttribute(
      "aria-current",
      "true",
    );
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(360);

    if (kind === "mp4") return;
    await page
      .getByRole("combobox", { name: "Phiên bản", exact: true })
      .selectOption("");
    await page.getByRole("button", { name: "Chỉnh sửa bản chép lời" }).click();
    await page.getByLabel("Lời thoại").fill("Bản nháp cần giữ");
    const current = await (
      await page.request.get(`/api/meetings/${id}/transcript`)
    ).json();
    const concurrent = await page.request.post(
      `/api/meetings/${id}/transcript/revisions`,
      {
        headers: { Origin: new URL(page.url()).origin },
        data: {
          base_revision_id: current.revision_id,
          segment_edits: [{ segment_id: "seg-a1", text: "Bản sửa đồng thời" }],
        },
      },
    );
    expect(concurrent.status()).toBe(201);
    await page.getByRole("button", { name: "Lưu phiên bản" }).click();
    await expect(
      page.getByText("Đã có phiên bản mới hơn. Bản nháp vẫn được giữ."),
    ).toBeVisible();
    await expect(page.getByLabel("Lời thoại")).toHaveValue("Bản nháp cần giữ");
    await page
      .getByRole("button", { name: "Tiếp tục đối chiếu trên phiên bản 2" })
      .click();
    await page.getByRole("button", { name: "Lưu phiên bản" }).click();
    await expect(
      page.getByText("Phiên bản 3 · Mới nhất", { exact: false }),
    ).toBeVisible();
    await expect(
      page.getByText("Biên bản được tạo từ phiên bản bản chép lời trước đó."),
    ).toBeVisible();
    await page.getByRole("button", { name: "Nguồn seg-a1" }).first().click();
    await expect(
      page.getByText("Phiên bản 1 · Chỉ đọc", { exact: false }),
    ).toBeVisible();
    await expect(page.locator('[data-segment-id="seg-a1"]')).toContainText(
      "Tôi sẽ gửi bản ghi chú",
    );

    runFixture("four-module", id);
    await page.reload();
    await expect(
      page.getByRole("heading", { name: "Quyết định" }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "DEC-001 · Tiếp tục rà soát tiến độ" }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Vấn đề còn mở" }),
    ).toBeVisible();
    await expect(page.getByText("Không có mục nào.")).toBeVisible();

    const other = await browser.newContext({
      baseURL: new URL(page.url()).origin,
    });
    try {
      const origin = new URL(page.url()).origin;
      const signup = await other.request.post("/api/auth/register", {
        headers: { Origin: origin },
        data: {
          email: `browser-${randomUUID()}@example.test`,
          name: "Người dùng khác",
          password: "synthetic-browser-password",
          pilot_code: "synthetic-browser-pilot-code",
        },
      });
      expect(signup.status()).toBe(201);
      for (const endpoint of [
        "audio",
        "media",
        "minutes",
        "transcript",
        "processing",
      ]) {
        const response = await other.request.get(
          `/api/meetings/${id}/${endpoint}`,
        );
        expect(response.status()).toBe(404);
      }
    } finally {
      await other.close();
    }

    runFixture("expire-source", id);
    await page.getByRole("button", { name: "Nguồn seg-a1" }).first().click();
    await expect(
      page.getByText("Bản ghi và bản chép lời đã hết hạn."),
    ).toBeVisible();
    await page.reload();
    await expect(
      page.getByText("Bản ghi và bản chép lời đã hết hạn."),
    ).toBeVisible();
    await expect(player).toHaveCount(0);
    await expect(
      page.getByRole("heading", { name: "Tóm tắt cuộc họp" }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Nguồn seg-a1" }).first(),
    ).toBeDisabled();
  });
}

test("shows recovery cooldown, allowed ASR retry and nonretryable invalid transcript", async ({
  page,
}) => {
  await openMeeting(page);
  const control = await upload(page, "wav", "invalid.wav");
  await page.getByRole("button", { name: "Bắt đầu xử lý" }).click();
  await expect(page.getByText("Phiên âm · Đang xử lý · 29%")).toBeVisible();
  await control("cooldown");
  await expect(
    page.getByText("Đang chờ hết thời gian tạm nghỉ của dịch vụ."),
  ).toBeVisible();
  await control("temporary");
  await page.getByRole("button", { name: "Thử phiên âm lại" }).click();
  await expect(page.getByText("Phiên âm · Đang xử lý · 29%")).toBeVisible();
  await control("completed");
  await expect(
    page.getByText("Dữ liệu bản chép lời không hợp lệ.", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Thử phiên âm lại" }),
  ).toHaveCount(0);
});

test("shows empty transcript without offering ASR retry", async ({ page }) => {
  await openMeeting(page);
  const control = await upload(page, "wav", "silent.wav");
  await page.getByRole("button", { name: "Bắt đầu xử lý" }).click();
  await expect(page.getByText("Phiên âm · Đang xử lý · 29%")).toBeVisible();
  await control("completed");
  await expect(
    page.getByText("Không phát hiện lời nói trong bản ghi.").first(),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Thử phiên âm lại" }),
  ).toHaveCount(0);
});

test("restores an unsent authorization and observes scheduled extraction without manual retry", async ({
  page,
}) => {
  await openMeeting(page, "Lịch thử lại");
  const control = await upload(page, "wav");
  await control("unsent");
  let mutations = 0;
  page.on("request", (request) => {
    if (request.url().endsWith("/processing") && request.method() === "POST")
      mutations++;
  });
  await page.getByRole("button", { name: "Bắt đầu xử lý" }).click();
  await expect(
    page.getByRole("button", { name: "Khôi phục yêu cầu xử lý" }),
  ).toBeEnabled();
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Khôi phục yêu cầu xử lý" }),
  ).toBeEnabled();
  expect(mutations).toBe(1);
  await page.getByRole("button", { name: "Khôi phục yêu cầu xử lý" }).click();
  await expect(page.getByText("Phiên âm · Đang xử lý · 29%")).toBeVisible();
  await control("completed");
  await expect(
    page.getByText("Đang chờ lượt tạo biên bản tiếp theo."),
  ).toBeVisible();
  await expect(page.getByText("Tạo biên bản · Đang xử lý · 60%")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Thử phiên âm lại" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("heading", { name: "Tóm tắt cuộc họp" }),
  ).toBeVisible();
});

test("corrective upload recovers from confirmed busy rejection after cooldown", async ({
  page,
}) => {
  const id = await openMeeting(page);
  const endpoint = `/api/meetings/${id}/audio`;
  await page.clock.install();
  const file = `busy-${id}.wav`;
  await selectMedia(page, "wav", file);
  await page
    .getByRole("combobox", { name: "Thời gian lưu" })
    .selectOption("60");
  let posts = 0;
  page.on("request", (request) => {
    if (request.url().endsWith(endpoint) && request.method() === "POST")
      posts++;
  });
  const button = page.getByRole("button", { name: "Tải lên", exact: true });
  const rejected = page.waitForResponse(
    (response) =>
      response.url().endsWith(endpoint) &&
      response.request().method() === "POST",
  );
  await button.click();
  expect((await rejected).status()).toBe(503);
  await expect(button).toBeDisabled();
  expect((await (await page.request.get(endpoint)).json()).status).toBe(
    "absent",
  );
  expect(posts).toBe(1);
  expect((await stats({ file })).assets).toBe(0);
  await expect(
    page.getByText("Đang chờ hết thời gian tạm nghỉ của dịch vụ."),
  ).toBeVisible();
  await page.clock.runFor(3100);
  await expect(button).toBeEnabled();
  await expect(
    page.getByRole("combobox", { name: "Thời gian lưu" }),
  ).toHaveValue("60");
  expect(posts).toBe(1);
  const accepted = page.waitForResponse(
    (response) =>
      response.url().endsWith(endpoint) &&
      response.request().method() === "POST",
  );
  await button.click();
  expect((await accepted).status()).toBe(201);
  expect(posts).toBe(2);
  expect((await stats({ file })).assets).toBe(1);
  await expect(
    page.getByRole("button", { name: "Bắt đầu xử lý" }),
  ).toBeVisible();
});

async function complete(page: Page) {
  const control = await upload(page, "wav");
  await page.getByRole("button", { name: "Bắt đầu xử lý" }).click();
  await expect(page.getByText("Phiên âm · Đang xử lý · 29%")).toBeVisible();
  await control("completed");
}

test("corrective latest navigation revalidates while evidence stays pinned", async ({
  page,
}) => {
  const id = await openMeeting(page);
  await complete(page);
  const evidence = page.getByRole("button", { name: "Nguồn seg-a1" }).first();
  await page.getByRole("button", { name: "Chỉnh sửa bản chép lời" }).click();
  await page.getByLabel("Lời thoại").fill("Giữ bản nháp R1");
  await evidence.click();
  await expect(
    page.getByText("Phiên bản 1 · Chỉ đọc", { exact: false }),
  ).toBeVisible();
  const endpoint = `/api/meetings/${id}/transcript`;
  const current = await (await page.request.get(endpoint)).json();
  const edited = await page.request.post(`${endpoint}/revisions`, {
    headers: { Origin: new URL(page.url()).origin },
    data: {
      base_revision_id: current.revision_id,
      segment_edits: [{ segment_id: "seg-a1", text: "Sửa từ máy khác" }],
    },
  });
  expect(edited.status()).toBe(201);
  const selector = page.getByRole("combobox", {
    name: "Phiên bản",
    exact: true,
  });
  await selector.selectOption("");
  await expect(
    page.getByText("Phiên bản 2 · Mới nhất", { exact: false }),
  ).toBeVisible();
  await expect(page.getByText("Sửa từ máy khác")).toBeVisible();
  await expect(page.getByLabel("Lời thoại")).toHaveValue("Giữ bản nháp R1");
  await expect(page.getByText("Đang sửa phiên bản 1.")).toBeVisible();
  await expect(
    selector.locator("option").filter({ hasText: "Phiên bản 2" }),
  ).toHaveCount(1);
  await evidence.click();
  await expect(
    page.getByText("Phiên bản 1 · Chỉ đọc", { exact: false }),
  ).toBeVisible();
  await page.route(
    `**${endpoint}`,
    (route) =>
      route.fulfill({ status: 503, json: { code: "SERVICE_UNAVAILABLE" } }),
    { times: 1 },
  );
  await selector.selectOption("");
  await expect(
    page.getByText("Dịch vụ tạm thời không khả dụng."),
  ).toBeVisible();
  await expect(
    page.getByText("Phiên bản 1 · Chỉ đọc", { exact: false }),
  ).toBeVisible();
  const oldRequest = Promise.withResolvers<void>();
  const release = Promise.withResolvers<void>();
  await page.route(
    `**${endpoint}`,
    async (route) => {
      oldRequest.resolve();
      await release.promise;
      await route.fulfill({ json: current });
    },
    { times: 1 },
  );
  await selector.selectOption("");
  await oldRequest.promise;
  await expect(page.getByText("Đang mở phiên bản nguồn…")).toBeVisible();
  release.resolve();
  await expect(
    page.getByText("Phiên bản 2 · Mới nhất", { exact: false }),
  ).toBeVisible();
  await expect(page.getByText("Sửa từ máy khác")).toBeVisible();

  await evidence.click();
  await expect(
    page.getByText("Phiên bản 1 · Chỉ đọc", { exact: false }),
  ).toBeVisible();
});

test("corrective minutes recover when source expires before a completion observation", async ({
  page,
}) => {
  const id = await openMeeting(page);
  const endpoint = `/api/meetings/${id}`;
  await expect(page.getByText("Biên bản chưa sẵn sàng.")).toBeVisible();
  const stillPending = page.waitForResponse((response) =>
    response.url().endsWith("/minutes"),
  );
  await page.getByRole("button", { name: "Tải lại biên bản" }).click();
  expect((await stillPending).status()).toBe(409);
  await expect(page.getByText("Biên bản chưa sẵn sàng.")).toBeVisible();
  let mutations = 0;
  page.on("request", (request) => {
    if (request.method() === "POST" && request.url().includes("/processing"))
      mutations++;
  });
  const control = await upload(page, "wav");
  await page.getByRole("button", { name: "Bắt đầu xử lý" }).click();
  await expect(page.getByText("Phiên âm · Đang xử lý · 29%")).toBeVisible();
  await page.route(`**${endpoint}/processing`, (route) => route.abort());
  await control("completed");
  expect((await page.request.get(`${endpoint}/processing`)).ok()).toBe(true);
  await expect
    .poll(async () => (await page.request.get(`${endpoint}/minutes`)).status())
    .toBe(200);
  runFixture("expire-source", id);
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(
    page.getByText("Bản ghi và bản chép lời đã hết hạn."),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Tóm tắt cuộc họp" }),
  ).toBeVisible();
  await expect(page.locator("audio")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Bản chép lời" })).toHaveCount(
    0,
  );
  await expect(page.getByRole("heading", { name: "Planning" })).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Nguồn seg-a1" }).first(),
  ).toBeDisabled();
  await page.reload();
  await expect(
    page.getByText("Bản ghi và bản chép lời đã hết hạn."),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Tóm tắt cuộc họp" }),
  ).toBeVisible();
  await expect(page.locator("audio, video")).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Chỉnh sửa bản chép lời" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Thử phiên âm lại" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Nguồn seg-a1" }).first(),
  ).toBeDisabled();
  expect(mutations).toBe(1);
  expect((await stats({ meeting: id })).extractions).toBe(1);
});

test("corrective source stays active when the client clock is ahead", async ({
  page,
}) => {
  const id = await openMeeting(page);
  await page.clock.setSystemTime(Date.now() + 48 * 60 * 60 * 1000);
  await upload(page, "wav");
  expect(
    (await (await page.request.get(`/api/meetings/${id}/audio`)).json()).status,
  ).toBe("attached");
  await expect(page.locator("audio")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Bắt đầu xử lý" }),
  ).toBeVisible();
});

test("corrective upload reconciles an ambiguous reservation without replay", async ({
  page,
}) => {
  const id = await openMeeting(page);
  const endpoint = `/api/meetings/${id}/audio`;
  await selectMedia(page, "wav", "ambiguous.wav");
  let uploads = 0;
  page.on("request", (request) => {
    if (request.url().endsWith(endpoint) && request.method() === "POST")
      uploads++;
  });
  await page.getByRole("button", { name: "Tải lên", exact: true }).click();
  await expect(page.getByText("Đang chờ xác nhận tệp tải lên.")).toBeVisible();
  const checked = page.waitForResponse((response) =>
    response.url().endsWith(endpoint),
  );
  await page.getByRole("button", { name: "Kiểm tra tệp đính kèm" }).click();
  expect(await (await checked).json()).toEqual({ status: "reserved" });
  await expect(
    page.getByRole("button", { name: "Tải lên", exact: true }),
  ).toHaveCount(0);
  expect(uploads).toBe(1);
  const duplicate = await page.request.post(endpoint, {
    headers: { Origin: new URL(page.url()).origin },
    multipart: {
      retention_days: "30",
      file: {
        name: "duplicate.wav",
        mimeType: "audio/wav",
        buffer: Buffer.from("duplicate"),
      },
    },
  });
  expect(duplicate.status()).toBe(409);
  expect((await duplicate.json()).code).toBe("AUDIO_ALREADY_ATTACHED");
});

test("corrective upload restores an attachment even when its response is lost", async ({
  page,
}) => {
  const id = await openMeeting(page);
  const endpoint = `/api/meetings/${id}/audio`;
  const committed = Promise.withResolvers<number>();
  await page.route(`**${endpoint}`, async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    const result = await route.fetch();
    await route.abort();
    committed.resolve(result.status());
  });
  const file = `lost-${id}.wav`;
  await selectMedia(page, "wav", file);
  await page.getByRole("button", { name: "Tải lên", exact: true }).click();
  expect(await committed.promise).toBe(201);
  expect((await stats({ file })).assets).toBe(1);
  await expect(
    page.getByRole("button", { name: "Bắt đầu xử lý" }),
  ).toBeVisible();
  expect((await (await page.request.get(endpoint)).json()).status).toBe(
    "attached",
  );
});

test("corrective provisional expiry hides source and stale success cannot restore confirmed expiry", async ({
  page,
}) => {
  await page.clock.install();
  const id = await openMeeting(page);
  await complete(page);
  const summary = page.getByRole("heading", { name: "Tóm tắt cuộc họp" });
  await expect(summary).toBeVisible();
  await expect(
    page.getByText("Phiên bản 1 · Mới nhất", { exact: false }),
  ).toBeVisible();
  await page.clock.setSystemTime(Date.now() + 48 * 60 * 60 * 1000);
  const path = `**/api/meetings/${id}/audio`;
  const focus = () =>
    page.evaluate(() => window.dispatchEvent(new Event("focus")));
  const shortLifetime = page.waitForResponse((response) =>
    response.url().endsWith("/audio"),
  );
  await page.route(
    path,
    async (route) => {
      const response = await route.fetch();
      await route.fulfill({
        response,
        json: { ...(await response.json()), expires_in_ms: 1000 },
      });
    },
    { times: 1 },
  );
  await focus();
  await shortLifetime;
  const unavailable = page.waitForResponse(
    (response) =>
      response.url().endsWith("/audio") && response.status() === 503,
  );
  let checks = 0;
  page.on("request", (request) => {
    if (request.url().endsWith("/audio") && request.method() === "GET")
      checks++;
  });
  await page.route(
    path,
    (route) =>
      route.fulfill({ status: 503, json: { code: "SERVICE_UNAVAILABLE" } }),
    { times: 1 },
  );
  await page.clock.runFor(1200);
  await unavailable;
  await expect(
    page.getByText("Không thể kiểm tra tệp đính kèm."),
  ).toBeVisible();
  await expect(page.locator("audio")).toHaveCount(0);
  await expect(
    page.getByRole("heading", { name: "Bản chép lời" }),
  ).toBeHidden();
  await expect(summary).toBeVisible();
  await page.clock.runFor(3000);
  expect(checks).toBe(1);
  await focus();
  await expect(page.locator("audio")).toBeVisible();

  const snapshot = Promise.withResolvers<void>();
  const release = Promise.withResolvers<void>();
  const delivered = Promise.withResolvers<void>();
  await page.route(
    path,
    async (route) => {
      const response = await route.fetch();
      snapshot.resolve();
      await release.promise;
      await route.fulfill({ response }).catch(() => {});
      delivered.resolve();
    },
    { times: 1 },
  );
  try {
    await focus();
    await snapshot.promise;
    runFixture("expire-source", id);
    const retained = page.waitForResponse(
      (response) =>
        response.url().endsWith("/minutes") && response.status() === 200,
    );
    await page.getByRole("button", { name: "Nguồn seg-a1" }).first().click();
    await expect(
      page.getByText("Bản ghi và bản chép lời đã hết hạn."),
    ).toBeVisible();
    await retained;
  } finally {
    release.resolve();
  }
  await delivered.promise;
  await expect(page.locator("audio")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Bản chép lời" })).toHaveCount(
    0,
  );
  await expect(
    page.getByRole("button", { name: "Nguồn seg-a1" }).first(),
  ).toBeDisabled();
  await expect(summary).toBeVisible();
});

test("corrective upload does not unlock an ambiguous absent observation", async ({
  page,
}) => {
  const id = await openMeeting(page);
  const path = `**/api/meetings/${id}/audio`;
  let attempts = 0;
  await page.route(path, (route) => {
    if (route.request().method() !== "POST") return route.continue();
    attempts++;
    return route.abort();
  });
  await selectMedia(page, "wav");
  await page.getByRole("button", { name: "Tải lên", exact: true }).click();
  const check = page.getByRole("button", { name: "Kiểm tra tệp đính kèm" });
  await expect(check).toBeEnabled();
  const absent = page.waitForResponse((response) =>
    response.url().endsWith("/audio"),
  );
  await check.click();
  expect(await (await absent).json()).toEqual({ status: "absent" });
  await expect(
    page.getByRole("button", { name: "Tải lên", exact: true }),
  ).toBeDisabled();
  await expect(page.getByLabel("Bản ghi", { exact: true })).toBeDisabled();
  expect(attempts).toBe(1);
});

test("round 2 delayed active responses never reopen a provisionally hidden source", async ({
  page,
}) => {
  await page.clock.install();
  const id = await openMeeting(page);
  await complete(page);
  const summary = page.getByRole("heading", { name: "Tóm tắt cuộc họp" });
  const transcript = page.getByRole("heading", { name: "Bản chép lời" });
  const evidence = page.getByRole("button", { name: "Nguồn seg-a1" }).first();
  const draft = page.getByLabel("Lời thoại");
  await expect(summary).toBeVisible();
  await page.getByRole("button", { name: "Chỉnh sửa bản chép lời" }).click();
  await draft.fill("Bản nháp trong lúc xác minh");

  const endpoint = `/api/meetings/${id}/audio`;
  const path = `**${endpoint}`;
  const focus = () =>
    page.evaluate(() => window.dispatchEvent(new Event("focus")));

  for (const next of ["fresh", "expired"]) {
    const shortLifetime = page.waitForResponse((response) =>
      response.url().endsWith(endpoint),
    );
    await page.route(
      path,
      async (route) => {
        const response = await route.fetch();
        await route.fulfill({
          response,
          json: { ...(await response.json()), expires_in_ms: 1000 },
        });
      },
      { times: 1 },
    );
    await focus();
    await shortLifetime;

    const held = Promise.withResolvers<void>();
    const release = Promise.withResolvers<void>();
    await page.route(
      path,
      async (route) => {
        const response = await route.fetch();
        const attachment = await response.json();
        held.resolve();
        await release.promise;
        await route
          .fulfill({
            response,
            json: { ...attachment, expires_in_ms: 1000 },
          })
          .catch(() => {});
      },
      { times: 1 },
    );
    const delayed = page.waitForResponse((response) =>
      response.url().endsWith(endpoint),
    );
    await focus();
    await held.promise;
    await page.clock.runFor(1500);
    await expect(transcript).toBeHidden();
    await expect(page.locator("audio")).toHaveCount(0);
    await expect(evidence).toBeDisabled();
    // Record every DOM commit so an intermediate remount cannot escape a final-state assertion.
    const observation = await page.evaluateHandle(() => {
      const root = document.querySelector(".meeting-workspace")!;
      const exposures: string[] = [];
      const inspect = () => {
        if (root.querySelector("audio, video")) exposures.push("playback");
        const segment = root.querySelector('[data-segment-id="seg-a1"]');
        if (segment?.getClientRects().length) exposures.push("transcript");
        const source = [...root.querySelectorAll("button")].find(
          (button) => button.textContent?.trim() === "Nguồn seg-a1",
        );
        if (source && !source.disabled) exposures.push("evidence");
      };
      const observer = new MutationObserver(inspect);
      observer.observe(root, {
        subtree: true,
        childList: true,
        attributes: true,
      });
      return { observer, exposures };
    });
    release.resolve();
    await delayed;
    await page.clock.runFor(1250);
    expect(
      await observation.evaluate(({ observer, exposures }) => {
        observer.disconnect();
        return exposures;
      }),
    ).toEqual([]);
    await observation.dispose();
    await expect(transcript).toBeHidden();
    await expect(evidence).toBeDisabled();
    await expect(summary).toBeVisible();

    if (next === "expired") runFixture("expire-source", id);
    await page.getByRole("button", { name: "Kiểm tra tệp đính kèm" }).click();
    if (next === "fresh") {
      await expect(page.locator("audio")).toBeVisible();
      await expect(evidence).toBeEnabled();
      await expect(draft).toHaveValue("Bản nháp trong lúc xác minh");
    } else {
      await expect(
        page.getByText("Bản ghi và bản chép lời đã hết hạn."),
      ).toBeVisible();
      await expect(page.locator('[data-segment-id="seg-a1"]')).toHaveCount(0);
      await expect(draft).toHaveCount(0);
      await expect(page.locator("audio")).toHaveCount(0);
      await expect(evidence).toBeDisabled();
      await expect(summary).toBeVisible();
      await expect(
        page.getByRole("heading", { name: "Planning" }),
      ).toBeVisible();
    }
  }
});

test("round 2 committed upload stays provisional until its lifetime is verified", async ({
  page,
}) => {
  const id = await openMeeting(page);
  const file = `lifetime-${id}.wav`;
  const endpoint = `/api/meetings/${id}/audio`;
  await expect(
    page.getByRole("button", { name: "Tải lên", exact: true }),
  ).toBeVisible();
  let posts = 0;
  await page.route(`**${endpoint}`, (route) => {
    if (route.request().method() === "POST") {
      posts++;
      return route.continue();
    }
    return route.fulfill({
      status: 503,
      json: { code: "SERVICE_UNAVAILABLE" },
    });
  });
  await upload(page, "wav", file);
  expect((await stats({ file })).assets).toBe(1);
  const attachment = await (await page.request.get(endpoint)).json();
  expect(attachment.status).toBe("attached");
  expect(attachment.expires_in_ms).toBeGreaterThan(0);
  await expect(
    page.getByText("Không thể kiểm tra tệp đính kèm."),
  ).toBeVisible();
  await expect(page.locator("audio")).toHaveCount(0);
  const processing = page.getByRole("button", { name: "Bắt đầu xử lý" });
  await expect(processing).toBeHidden();
  await expect(
    page.getByRole("button", { name: "Tải lên", exact: true }),
  ).toHaveCount(0);
  await page.unroute(`**${endpoint}`);
  const verified = page.waitForResponse(
    (response) =>
      response.url().endsWith(endpoint) &&
      response.request().method() === "GET",
  );
  await page.getByRole("button", { name: "Kiểm tra lại" }).click();
  expect((await (await verified).json()).expires_in_ms).toBeGreaterThan(0);
  await expect(page.locator("audio")).toBeVisible();
  await expect(processing).toBeEnabled();
  expect(posts).toBe(1);
  expect((await stats({ file })).assets).toBe(1);
});

test("upload integration rejection asks for support without offering a retry", async ({
  page,
}) => {
  const id = await openMeeting(page);
  await selectMedia(page, "wav", "invalid-multipart.wav");
  const rejected = page.waitForResponse(
    (response) =>
      response.url().endsWith(`/api/meetings/${id}/audio`) &&
      response.request().method() === "POST",
  );
  const submit = page.getByRole("button", { name: "Tải lên", exact: true });
  await submit.click();
  expect((await rejected).status()).toBe(502);
  await expect(
    page.getByText("Không thể gửi bản ghi. Liên hệ bộ phận hỗ trợ."),
  ).toBeVisible();
  await expect(submit).toBeDisabled();
  await expect(
    page.getByRole("button", { name: "Kiểm tra tệp đính kèm" }),
  ).toHaveCount(0);
  expect(
    (await (await page.request.get(`/api/meetings/${id}/audio`)).json()).status,
  ).toBe("absent");
});

test("missing upstream job stops polling and hides processing mutations", async ({
  page,
}) => {
  await openMeeting(page);
  await upload(page, "wav", "missing-job.wav");
  await page.getByRole("button", { name: "Bắt đầu xử lý" }).click();
  await expect(
    page.getByText("Không tìm thấy lượt xử lý. Liên hệ bộ phận hỗ trợ."),
  ).toBeVisible();
  for (const name of [
    "Bắt đầu xử lý",
    "Thử phiên âm lại",
    "Kiểm tra lại tiến độ",
    "Khôi phục yêu cầu xử lý",
  ]) {
    await expect(page.getByRole("button", { name })).toHaveCount(0);
  }
});

async function findSearchMatch(
  page: Page,
  query: string,
  title: string,
  label: string,
) {
  await page.goto(`/?q=${encodeURIComponent(query)}`);
  const link = page.getByRole("link", { name: title });
  await expect(link).toBeVisible();
  await expect(page.getByRole("listitem").filter({ has: link })).toContainText(
    label,
  );
  return link;
}

test("search opens the exact transcript revision and all four saved minutes modules", async ({
  page,
  browser,
}) => {
  const title = "Planning";
  const id = await openMeeting(page, title);
  await complete(page);
  await expect(
    page.getByRole("heading", { name: "Tóm tắt cuộc họp" }),
  ).toBeVisible();
  runFixture("search-modules", id);
  const origin = new URL(page.url()).origin;
  const endpoint = `/api/meetings/${id}/transcript`;
  const first = await (await page.request.get(endpoint)).json();
  const link = await findSearchMatch(page, "toi se gui", title, "Bản chép lời");
  const transcriptHref = (await link.getAttribute("href"))!;
  expect(new URL(transcriptHref, origin).searchParams.get("revision")).toBe(
    first.revision_id,
  );
  const revised = await page.request.post(`${endpoint}/revisions`, {
    headers: { Origin: origin },
    data: {
      base_revision_id: first.revision_id,
      segment_edits: [
        { segment_id: "seg-a1", text: "Phiên bản thay thế từ thiết bị khác" },
      ],
    },
  });
  expect(revised.status()).toBe(201);
  await link.click();
  await expect(
    page.getByText("Phiên bản 1 · Chỉ đọc", { exact: false }),
  ).toBeVisible();
  await expect(page.locator('[data-segment-id="seg-a1"]')).toHaveAttribute(
    "aria-current",
    "true",
  );
  await expect(page.locator('[data-segment-id="seg-a1"]')).toContainText(
    "Tôi sẽ gửi",
  );
  const audio = page.locator("audio");
  await expect(audio).toBeVisible();
  await expect
    .poll(() =>
      audio.evaluate((player: HTMLAudioElement) => player.currentTime),
    )
    .toBeCloseTo(12.5);
  expect(
    await audio.evaluate((player: HTMLAudioElement) => player.paused),
  ).toBe(true);

  for (const [query, label, heading, item] of [
    ["ghi nhan cam ket", "Tóm tắt cuộc họp", "Tóm tắt cuộc họp", null],
    ["2026-10-09", "Công việc", "ACT-001 · Gửi bản ghi chú", "ACT-001"],
    [
      "tiep tuc ra soat",
      "Quyết định",
      "DEC-001 · Tiếp tục rà soát tiến độ",
      "DEC-001",
    ],
    [
      "kiem chung ngan sach",
      "Vấn đề còn mở",
      "ISS-001 · Ai kiểm chứng ngân sách?",
      "ISS-001",
    ],
  ] as const) {
    const match = await findSearchMatch(page, query, title, label);
    const url = new URL((await match.getAttribute("href"))!, origin);
    expect(url.searchParams.get("item")).toBe(item);
    await match.click();
    const selected = page.locator(
      '.workspace-minutes-content section[aria-current="true"]',
    );
    await expect(
      selected.getByRole("heading", { name: heading, exact: true }),
    ).toBeVisible();
    await expect(selected).toBeFocused();
    await expect(page.locator("audio, video")).toHaveCount(0);
    await page.goBack();
    await expect(page.getByRole("searchbox")).toHaveValue(query);
  }

  const other = await browser.newContext({ baseURL: origin });
  try {
    const account = await other.request.post("/api/auth/register", {
      headers: { Origin: origin },
      data: {
        email: `browser-${randomUUID()}@example.test`,
        name: "Khác chủ sở hữu",
        password: "synthetic-browser-password",
        pilot_code: "synthetic-browser-pilot-code",
      },
    });
    expect(account.status()).toBe(201);
    const hidden = await other.request.get("/api/meetings?q=toi+se+gui");
    expect(await hidden.json()).toEqual({ items: [], next_cursor: null });
    const intruder = await other.newPage();
    await intruder.goto(transcriptHref);
    await expect(
      intruder.getByRole("heading", { name: "Không tìm thấy cuộc họp" }),
    ).toBeVisible();
    expect(
      (
        await other.request.get(`${endpoint}?revision_id=${first.revision_id}`)
      ).status(),
    ).toBe(404);
  } finally {
    await other.close();
  }
});

test("stale minutes fall back without selecting another item and expiry preserves readable results", async ({
  page,
}) => {
  const title = "Planning";
  const id = await openMeeting(page, title);
  await complete(page);
  await expect(
    page.getByRole("heading", { name: "Tóm tắt cuộc họp" }),
  ).toBeVisible();
  runFixture("search-modules", id);
  const issue = await findSearchMatch(
    page,
    "kiem chung ngan sach",
    title,
    "Vấn đề còn mở",
  );
  runFixture("remove-search-item", id);
  await issue.click();
  const selected = page.locator(
    '.workspace-minutes-content section[aria-current="true"]',
  );
  await expect(
    page.getByText("Kết quả đã thay đổi.", { exact: false }),
  ).toBeVisible();
  await expect(
    selected.getByRole("heading", { name: "Vấn đề còn mở" }),
  ).toBeVisible();
  await expect(selected.getByText("Không có mục nào.")).toBeVisible();
  const transcript = await findSearchMatch(
    page,
    "toi se gui",
    title,
    "Bản chép lời",
  );
  const transcriptHref = (await transcript.getAttribute("href"))!;
  const action = await findSearchMatch(page, "2026-10-09", title, "Công việc");
  const sourceRequests: string[] = [];
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    if (
      path.startsWith(`/api/meetings/${id}/`) &&
      /\/(media|transcript)(\/|$)/.test(path)
    )
      sourceRequests.push(path);
  });
  runFixture("purge-source", id);
  await action.click();
  await expect(
    selected.getByRole("heading", { name: "ACT-001 · Gửi bản ghi chú" }),
  ).toBeVisible();
  await expect(
    selected.getByRole("button", { name: "Nguồn seg-a1" }).first(),
  ).toBeDisabled();
  await expect(
    page.getByText("Bản ghi và bản chép lời đã hết hạn."),
  ).toBeVisible();
  await page.reload();
  await expect(
    selected.getByRole("heading", { name: "ACT-001 · Gửi bản ghi chú" }),
  ).toBeVisible();
  await expect(
    selected.getByRole("button", { name: "Nguồn seg-a1" }).first(),
  ).toBeDisabled();
  await page.goto(transcriptHref);
  await expect(
    page.getByText("Nguồn của kết quả tìm kiếm không còn khả dụng."),
  ).toBeVisible();
  await expect(page.locator("audio, video, [data-segment-id]")).toHaveCount(0);
  expect(sourceRequests).toEqual([]);
});

test("confirmed upstream source loss fences a delayed revision response", async ({
  page,
}) => {
  const title = "Planning";
  const id = await openMeeting(page, title);
  await complete(page);
  await expect(
    page.getByRole("heading", { name: "Tóm tắt cuộc họp" }),
  ).toBeVisible();
  const search = await findSearchMatch(
    page,
    "toi se gui",
    title,
    "Bản chép lời",
  );
  const held = Promise.withResolvers<void>();
  const release = Promise.withResolvers<void>();
  const finished = Promise.withResolvers<void>();
  await page.route(
    (url) =>
      url.pathname === `/api/meetings/${id}/transcript` &&
      url.searchParams.has("revision_id"),
    async (route) => {
      const response = await route.fetch();
      expect(response.ok()).toBe(true);
      held.resolve();
      await release.promise;
      await route.fulfill({ response }).catch(() => {});
      finished.resolve();
    },
  );
  const mediaPaths: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === `/api/meetings/${id}/media`)
      mediaPaths.push(request.url());
  });
  await search.click();
  await held.promise;
  // Remove the actual offline upstream asset, then let App confirm the asset-scoped 404.
  runFixture("confirmed-source-loss", id);
  expect(
    (
      await page.request.get(`/api/meetings/${id}/media`, {
        headers: { Range: "bytes=0-0" },
      })
    ).status(),
  ).toBe(404);
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(
    page.getByText("Nguồn của kết quả tìm kiếm không còn khả dụng."),
  ).toBeVisible();
  release.resolve();
  await finished.promise;
  await expect(page.locator("audio, video, [data-segment-id]")).toHaveCount(0);
  expect(mediaPaths).toEqual([]);
});

test("exports Markdown and copies the saved Summary, including after purge from an APP-12 result", async ({
  page,
  context,
}) => {
  await page.setViewportSize({ width: 360, height: 800 });
  const title = "Họp Đường sắt";
  const id = await openMeeting(page, title);
  await complete(page);
  const download = page.getByRole("button", { name: "Tải Markdown" });
  const copy = page.getByRole("button", { name: "Sao chép tóm tắt" });
  await expect(download).toBeVisible();
  await expect(copy).toBeVisible();
  const endpoint = `**/api/meetings/${id}/minutes/export`;
  const received = Promise.withResolvers<void>();
  const release = Promise.withResolvers<void>();
  let failedRequests = 0;
  await page.route(endpoint, async (route) => {
    failedRequests++;
    received.resolve();
    await release.promise;
    await route.fulfill({ status: 503, json: { code: "SERVICE_UNAVAILABLE" } });
  });
  try {
    await download.click();
    await received.promise;
    await expect(download).toBeDisabled();
    await download.evaluate((button: HTMLButtonElement) => button.click());
  } finally {
    release.resolve();
  }
  await expect(
    page.getByText("Dịch vụ tạm thời không khả dụng.", { exact: true }),
  ).toHaveAttribute("role", "alert");
  await expect(download).toBeEnabled();
  expect(failedRequests).toBe(1);
  await page.unroute(endpoint);

  async function saveMarkdown() {
    const pending = page.waitForEvent("download");
    await download.click();
    const file = await pending;
    expect(file.suggestedFilename()).toBe("bien-ban-Họp-Đường-sắt.md");
    const path = await file.path();
    expect(path).toBeTruthy();
    await expect(page.getByText("Đã bắt đầu tải Markdown.")).toBeVisible();
    return readFileSync(path!, "utf8");
  }

  const original = await saveMarkdown();
  expect(original).toContain("## Tóm tắt cuộc họp");
  expect(original).toContain("## Công việc");
  expect(original).not.toContain("## Quyết định");
  await expect(page.getByRole("heading", { name: title })).toBeVisible();

  const expectedSummary = [
    "Tóm tắt cuộc họp",
    "Cuộc họp rà soát tiến độ và ghi nhận cam kết gửi bản ghi chú.",
    "Chủ đề chính",
    "Chủ đề: Rà soát tiến độ\nThảo luận: Nhóm rà lại tiến độ hiện tại.",
  ].join("\n\n");
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.evaluate(() => {
    const write = navigator.clipboard.writeText.bind(navigator.clipboard);
    navigator.clipboard.writeText = async (text) => {
      await new Promise<void>((resolve) => {
        window.addEventListener("release-copy-summary", () => resolve(), {
          once: true,
        });
      });
      await write(text);
    };
  });
  await copy.click();
  await expect(copy).toBeDisabled();
  await expect(page.getByText("Đã sao chép tóm tắt.")).toHaveCount(0);
  await page.evaluate(() =>
    window.dispatchEvent(new Event("release-copy-summary")),
  );
  await expect(page.getByText("Đã sao chép tóm tắt.")).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(
    expectedSummary,
  );

  await page.evaluate(() => {
    navigator.clipboard.writeText = async () => {
      throw new DOMException("Synthetic clipboard denial", "NotAllowedError");
    };
  });
  await copy.click();
  await expect(
    page.getByText("Không thể sao chép tự động.", { exact: false }),
  ).toHaveAttribute("role", "alert");
  const fallback = page.getByLabel("Tóm tắt để sao chép");
  await expect(fallback).toHaveValue(expectedSummary);
  await fallback.focus();
  await expect(fallback).toBeFocused();
  await expect(page.getByText("Đã sao chép tóm tắt.")).toHaveCount(0);

  runFixture("search-modules", id);
  const issue = await findSearchMatch(
    page,
    "kiem chung ngan sach",
    title,
    "Vấn đề còn mở",
  );
  const sourceRequests: string[] = [];
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    if (
      path.startsWith(`/api/meetings/${id}/`) &&
      /\/(media|transcript)(\/|$)/.test(path)
    ) {
      sourceRequests.push(path);
    }
  });
  runFixture("purge-source", id);
  await issue.click();
  await expect(
    page.getByText("Bản ghi và bản chép lời đã hết hạn."),
  ).toBeVisible();
  await expect(
    page.locator('.workspace-minutes-content section[aria-current="true"]'),
  ).toContainText("Ai kiểm chứng ngân sách?");
  for (const width of [360, 768, 1024]) {
    await page.setViewportSize({ width, height: 800 });
    await expect(download).toBeVisible();
    await expect(copy).toBeVisible();
    await expect
      .poll(() =>
        page.evaluate(
          () =>
            document.documentElement.scrollWidth <=
            document.documentElement.clientWidth,
        ),
      )
      .toBe(true);
    const retained = await saveMarkdown();
    expect(retained).toContain("## Quyết định");
    expect(retained).toContain("## Vấn đề còn mở");
    expect(retained).toContain("Ai kiểm chứng ngân sách?");
  }
  expect(sourceRequests).toEqual([]);
  expect((await stats({ meeting: id })).extractions).toBe(1);
});

test("minutes draft survives source expiry and requires consent for overlapping edits", async ({
  page,
}) => {
  const id = await openMeeting(page);
  await complete(page);
  const endpoint = `/api/meetings/${id}/minutes`;
  await page.getByRole("button", { name: "Chỉnh sửa biên bản" }).click();
  const overview = page.getByLabel("Tổng quan cuộc họp");
  await overview.fill("Local summary");
  const base = await (await page.request.get(endpoint)).json();
  const remote = await page.request.patch(endpoint, {
    headers: { Origin: new URL(page.url()).origin },
    data: {
      base_minutes_id: base.minutes_id,
      base_version: base.edit_version,
      meeting_summary: { overview: "Remote summary" },
      action_items: [{ id: "ACT-001", owner: "Minh" }],
    },
  });
  expect(remote.ok()).toBe(true);
  runFixture("expire-source", id);
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(
    page.getByText("Bản ghi và bản chép lời đã hết hạn."),
  ).toBeVisible();
  await expect(overview).toHaveValue("Local summary");
  const save = page.getByRole("button", { name: "Lưu biên bản" }).first();
  await save.click();
  const keep = page.getByRole("button", { name: /Giữ bản nháp/ });
  page.once("dialog", (dialog) => dialog.dismiss());
  await keep.click();
  await expect(save).toBeDisabled();
  await expect(overview).toHaveValue("Local summary");
  page.once("dialog", (dialog) => dialog.accept());
  await keep.click();
  await expect(page.getByLabel("Người phụ trách")).toHaveValue("Minh");
  await save.click();
  await expect(page.getByText("Đã lưu chỉnh sửa biên bản.")).toBeVisible();
  const saved = await (await page.request.get(endpoint)).json();
  expect(saved.modules.meeting_summary.overview).toBe("Local summary");
  expect(saved.modules.action_items[0].owner).toBe("Minh");
  expect(saved.edit_version).toBe(base.edit_version + 2);
});

test("active extraction locks minutes and unsaved transcript blocks extraction retry", async ({
  page,
}) => {
  const id = await openMeeting(page);
  await complete(page);
  const edit = page.getByRole("button", { name: "Chỉnh sửa biên bản" });
  await expect(edit).toBeEnabled();
  let status = "running";
  await page.route(`**/meetings/${id}/processing`, async (route) => {
    const response = await route.fetch();
    await route.fulfill({
      response,
      json: {
        ...(await response.json()),
        status,
        progress: 60,
        error:
          status === "failed"
            ? {
                code: "EXTRACTION_FAILED",
                message: "Fixture failure",
                retryable: true,
              }
            : null,
      },
    });
  });
  await page.reload();
  await expect(page.getByText("Tạo biên bản · Đang xử lý · 60%")).toBeVisible();
  await expect(edit).toBeDisabled();
  status = "failed";
  const retry = page.getByRole("button", { name: "Thử tạo biên bản lại" });
  await expect(retry).toBeEnabled();
  await page.getByRole("button", { name: "Chỉnh sửa bản chép lời" }).click();
  await page.getByLabel("Lời thoại").fill("Unsaved transcript");
  await expect(retry).toBeDisabled();
  await page.getByRole("button", { name: "Hủy chỉnh sửa" }).click();
  await expect(retry).toBeEnabled();
  expect((await stats({ meeting: id })).extractions).toBe(1);

  await edit.click();
  const overview = page.getByLabel("Tổng quan cuộc họp");
  await overview.fill("Draft during retry");
  status = "running";
  await page.route(`**/meetings/${id}/minutes/re-extract`, (route) =>
    route.fulfill({
      json: {
        stage: "extraction",
        status,
        progress: 60,
        error: null,
        job_id: "fixture",
      },
    }),
  );
  await retry.click();
  await expect(overview).toBeDisabled();
  status = "completed";
  await expect(overview).toBeEnabled();
  await expect(overview).toHaveValue("Draft during retry");
});

test("manual artifact requires confirmation, supports cancel and persists on save", async ({
  page,
}) => {
  await openMeeting(page);
  await complete(page);
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true }).first();
  const edit = button("Chỉnh sửa biên bản");
  const save = button("Lưu biên bản");
  const task = page.getByLabel("Đầu việc").last();
  await edit.click();
  await button("Thêm công việc").click();
  await save.click();
  await expect(
    page.getByText("Nội dung công việc không được để trống."),
  ).toBeVisible();
  await task.fill("Manual task");
  await button("Hủy chỉnh sửa").click();
  await edit.click();
  await expect(page.getByLabel("Đầu việc")).toHaveCount(1);
  await button("Thêm công việc").click();
  await task.fill("Manual task");
  await save.click();
  await expect(page.getByText("Manual task")).toBeVisible();
  await page.reload();
  await expect(page.getByText("Người dùng thêm")).toBeVisible();
  await edit.click();
  const remove = button("Xóa công việc 2");
  page.once("dialog", (dialog) => dialog.dismiss());
  await remove.click();
  await expect(task).toHaveValue("Manual task");
  page.once("dialog", (dialog) => dialog.accept());
  await remove.click();
  await button("Hủy chỉnh sửa").click();
  await expect(page.getByText("Manual task")).toBeVisible();
  await edit.click();
  page.once("dialog", (dialog) => dialog.accept());
  await remove.click();
  await save.click();
  await expect(edit).toBeVisible();
  await page.reload();
  await expect(edit).toBeVisible();
  await expect(page.getByText("Manual task")).toHaveCount(0);
});

test("manual artifact recovery requires consent after a remote deletion", async ({
  page,
}) => {
  const id = await openMeeting(page);
  await complete(page);
  await page.getByRole("button", { name: "Chỉnh sửa biên bản" }).click();
  const task = page.getByLabel("Đầu việc");
  await task.fill("Restored task");
  const endpoint = `/api/meetings/${id}/minutes`;
  const base = await (await page.request.get(endpoint)).json();
  const response = await page.request.patch(endpoint, {
    headers: { Origin: new URL(page.url()).origin },
    data: {
      base_minutes_id: base.minutes_id,
      base_version: base.edit_version,
      action_items: [{ op: "delete", id: "ACT-001" }],
    },
  });
  expect(response.ok()).toBe(true);
  const save = page.getByRole("button", { name: "Lưu biên bản" }).first();
  await save.click();
  const keep = page.getByRole("button", { name: /Giữ bản nháp/ });
  page.once("dialog", (dialog) => dialog.dismiss());
  await keep.click();
  await expect(save).toBeDisabled();
  await expect(task).toHaveValue("Restored task");
  page.once("dialog", (dialog) => dialog.accept());
  await keep.click();
  await save.click();
  await expect(page.getByText("Restored task")).toBeVisible();
  const saved = await (await page.request.get(endpoint)).json();
  expect(saved.modules.action_items).toMatchObject([
    { task: "Restored task", origin: "manual", source_segment_ids: [] },
  ]);
  expect(saved.modules.action_items[0].source_timestamp).toBeUndefined();
});
