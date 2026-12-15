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

async function upload(
  page: Page,
  kind: "wav" | "mp4",
  name = `sample.${kind}`,
) {
  const fixture = JSON.parse(
    readFileSync(process.env.APP_E2E_FIXTURES!, "utf8"),
  );
  await page.getByLabel("Bản ghi", { exact: true }).setInputFiles({
    name,
    mimeType: kind === "wav" ? "audio/wav" : "video/mp4",
    buffer: readFileSync(join(fixture.directory, `sample.${kind}`)),
  });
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
