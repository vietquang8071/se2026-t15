import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

const pilotCode = "synthetic-browser-pilot-code";
const password = "mật-khẩu-browser-test🔑";

function account(name: string) {
  return { name, email: `browser-${randomUUID()}@example.test` };
}

async function enterRegistration(
  page: Page,
  user: ReturnType<typeof account>,
  code = pilotCode,
) {
  await page.goto("/sign-up");
  await page.getByLabel("Họ và tên").fill(user.name);
  await page.getByLabel("Email", { exact: false }).fill(user.email);
  await page.getByLabel("Mật khẩu", { exact: false }).first().fill(password);
  await page.getByLabel("Xác nhận mật khẩu").fill(password);
  await page.getByLabel("Mã pilot").fill(code);
}

async function signUp(page: Page, user: ReturnType<typeof account>) {
  await enterRegistration(page, user);
  await page.getByRole("button", { name: "Tạo tài khoản" }).click();
  await expect(
    page.getByRole("heading", { name: "Cuộc họp của bạn" }),
  ).toBeVisible();
}

async function signIn(page: Page, user: ReturnType<typeof account>) {
  await page.goto("/sign-in?next=https://example.test");
  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Mật khẩu").fill(password);
  await page.getByRole("button", { name: "Đăng nhập" }).click();
  await expect(page).toHaveURL("/");
  await expect(
    page.getByRole("heading", { name: "Cuộc họp của bạn" }),
  ).toBeVisible();
}

async function enterMeeting(page: Page, title: string) {
  await page.getByLabel("Tiêu đề").fill(title);
  await page.getByLabel("Ngày họp").fill("2028-02-29");
  await page.getByLabel("Người tham gia").fill("  Ánh\n\nBình  ");
}

async function noHorizontalOverflow(page: Page) {
  await expect
    .poll(() =>
      page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    )
    .toBe(true);
}

test("pilot signup, persisted metadata, account isolation and logout at 360 px", async ({
  page,
  browser,
}) => {
  await page.setViewportSize({ width: 360, height: 780 });
  await page.goto("/");
  await expect(page).toHaveURL("/sign-in");

  const first = account("Thành viên thứ nhất");
  await enterRegistration(page, first, "wrong-code");
  await noHorizontalOverflow(page);
  await page.getByRole("button", { name: "Tạo tài khoản" }).click();
  await expect(page.getByRole("main").getByRole("alert")).toHaveText(
    "Mã pilot không đúng.",
  );
  await page.getByLabel("Mã pilot").fill(pilotCode);
  await page.getByRole("button", { name: "Tạo tài khoản" }).click();
  await expect(page).toHaveURL("/");
  await expect(page.getByText(first.name)).toBeVisible();
  await expect(page.getByText("Bạn chưa có cuộc họp nào.")).toBeVisible();
  await noHorizontalOverflow(page);

  const title = "Họp riêng " + "Đ".repeat(120);
  await enterMeeting(page, title);
  await page.getByRole("button", { name: "Tạo cuộc họp" }).click();
  await expect(page.getByRole("link", { name: title })).toBeVisible();
  await expect(page.getByRole("status")).toContainText("Đã tạo cuộc họp.");
  await noHorizontalOverflow(page);
  await page.getByRole("link", { name: "Mở chi tiết" }).click();
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  const detail = new URL(page.url()).pathname;
  await page.reload();
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  await expect(page.getByText("2028-02-29")).toBeVisible();
  await expect(
    page.getByRole("listitem").filter({ hasText: "Ánh" }),
  ).toBeVisible();
  await expect(
    page.getByRole("listitem").filter({ hasText: "Bình" }),
  ).toBeVisible();
  const fileInput = page.getByLabel("Bản ghi", { exact: true });
  await expect(fileInput).toBeVisible();
  for (const width of [360, 768, 1024]) {
    await page.setViewportSize({ width, height: 780 });
    await noHorizontalOverflow(page);
    await expect
      .poll(() =>
        fileInput.evaluate((input) => {
          const card = input.closest(".pilot-card");
          if (!card) return false;
          const style = getComputedStyle(card);
          const contentRight =
            card.getBoundingClientRect().right -
            parseFloat(style.borderRightWidth) -
            parseFloat(style.paddingRight);
          return input.getBoundingClientRect().right <= contentRight + 0.5;
        }),
      )
      .toBe(true);
  }
  await page.setViewportSize({ width: 360, height: 780 });
  await page.getByRole("link", { name: "Lịch sử cuộc họp" }).click();
  await expect(page.getByRole("link", { name: title })).toBeVisible();

  const second = await browser.newPage({ baseURL: new URL(page.url()).origin });
  try {
    await signUp(second, account("Thành viên thứ hai"));
    await expect(second.getByText("Bạn chưa có cuộc họp nào.")).toBeVisible();
    const forbidden = second.waitForResponse(
      (response) =>
        new URL(response.url()).pathname === `/api${detail}` &&
        response.request().method() === "GET",
    );
    await second.goto(detail);
    expect((await forbidden).status()).toBe(404);
    await expect(
      second.getByRole("heading", { name: "Không tìm thấy cuộc họp" }),
    ).toBeVisible();
    await expect(second.getByText(title)).toHaveCount(0);
  } finally {
    await second.close();
  }

  await page.getByRole("button", { name: "Đăng xuất" }).click();
  await expect(page).toHaveURL("/sign-in");
  await page.goBack();
  await expect(page).toHaveURL("/sign-in");
  await expect(page.getByText(title)).toHaveCount(0);
  await signIn(page, first);
  await expect(page.getByRole("link", { name: title })).toBeVisible();
});

test("private data stays hidden until session validation and failed reads can be retried", async ({
  page,
}) => {
  const user = account("Khôi phục phiên");
  await signUp(page, user);
  const session = Promise.withResolvers<void>();
  await page.route(
    "**/api/auth/session",
    async (route) => {
      await session.promise;
      await route.fulfill({ status: 503, body: "Service unavailable" });
    },
    { times: 1 },
  );
  await page.reload();
  await expect(page.getByText("Đang kiểm tra phiên đăng nhập…")).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Cuộc họp của bạn" }),
  ).toHaveCount(0);
  session.resolve();
  await expect(page.getByRole("main").getByRole("alert")).toHaveText(
    "Dịch vụ tạm thời không khả dụng.",
  );
  await expect(page).toHaveURL("/");

  await page.route(
    "**/api/meetings?limit=20",
    (route) => route.abort("failed"),
    {
      times: 1,
    },
  );
  await page.getByRole("button", { name: "Thử lại" }).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText(
    "Kiểm tra kết nối",
  );
  await page.getByRole("button", { name: "Thử lại" }).click();
  await expect(page.getByText("Bạn chưa có cuộc họp nào.")).toBeVisible();

  const cookies = await page.context().cookies();
  const cookie = cookies.find(({ name }) => name === "mm_session")!;
  expect(cookie.httpOnly).toBe(true);
  execFileSync(process.execPath, [
    "../api/test/browser-fixtures.mjs",
    "expire",
    user.email,
  ]);
  await page.reload();
  await expect(page).toHaveURL("/sign-in");
});

test("pending creation blocks duplicate submissions and loads the next history page", async ({
  page,
}) => {
  await signUp(page, account("Kiểm tra lịch sử"));
  const firstReads = Promise.withResolvers<void>();
  let posts = 0;
  await page.route("**/api/meetings", async (route) => {
    if (route.request().method() !== "POST") {
      await route.continue();
      return;
    }
    posts += 1;
    await firstReads.promise;
    await route.continue();
  });

  await enterMeeting(page, "Họp tạo một lần");
  await page
    .locator("form")
    .filter({ has: page.getByLabel("Tiêu đề") })
    .evaluate((form: HTMLFormElement) => {
      form.requestSubmit();
      form.requestSubmit();
    });
  await expect(page.getByRole("button", { name: "Đang tạo…" })).toBeDisabled();
  await expect(page.getByLabel("Tiêu đề")).toBeDisabled();
  firstReads.resolve();
  await expect(
    page.getByRole("link", { name: "Họp tạo một lần" }),
  ).toBeVisible();
  expect(posts).toBe(1);

  const origin = new URL(page.url()).origin;
  for (let index = 1; index <= 20; index++) {
    const response = await page.request.post("/api/meetings", {
      headers: { Origin: origin },
      data: { title: `Lịch sử ${index}`, anchor_date: "2029-01-01" },
    });
    expect(response.status()).toBe(201);
  }
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Xem thêm cuộc họp" }),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: "Họp tạo một lần" })).toHaveCount(
    0,
  );
  await page.getByRole("button", { name: "Xem thêm cuộc họp" }).click();
  await expect(
    page.getByRole("link", { name: "Họp tạo một lần" }),
  ).toBeVisible();
});

test("account transitions clear the workspace in another open tab", async ({
  page,
  context,
}) => {
  const first = account("Tài khoản đang mở");
  await signUp(page, first);
  await enterMeeting(page, "Bản nháp của tài khoản cũ");
  const second = await context.newPage();
  await second.goto("/");
  await expect(second.getByText(first.name)).toBeVisible();
  await second.getByRole("button", { name: "Đăng xuất" }).click();
  await expect(second).toHaveURL("/sign-in");
  await expect(page).toHaveURL("/sign-in");
  await expect(page.getByLabel("Tiêu đề")).toHaveCount(0);

  await signIn(page, first);
  await enterMeeting(page, "Một bản nháp chưa được lưu");
  const newUser = account("Tài khoản vừa chuyển");
  await signUp(second, newUser);
  await expect(page.getByText(newUser.name)).toBeVisible();
  await expect(page.getByText(first.name)).toHaveCount(0);
  await expect(page.getByLabel("Tiêu đề")).toHaveValue("");
});

test("leaving a pending creation and returning releases the form without replay", async ({
  page,
}) => {
  await signUp(page, account("Kiểm tra nút quay lại"));
  await enterMeeting(page, "Bản nháp khi điều hướng");
  const intercepted = Promise.withResolvers<void>();
  const release = Promise.withResolvers<void>();
  let attempts = 0;
  await page.route("**/api/meetings", async (route) => {
    if (route.request().method() !== "POST") {
      await route.continue();
      return;
    }
    attempts += 1;
    intercepted.resolve();
    await release.promise;
    await route.abort().catch(() => {});
  });

  await page.getByRole("button", { name: "Tạo cuộc họp" }).click();
  await intercepted.promise;
  await expect(page.getByRole("button", { name: "Đang tạo…" })).toBeDisabled();
  await page.getByRole("link", { name: "Bản demo" }).click();
  await expect(page).toHaveURL("/demo");
  release.resolve();
  await page.goBack();
  await expect(
    page.getByRole("button", { name: "Tạo cuộc họp" }),
  ).toBeEnabled();
  await expect(page.getByText("Bạn chưa có cuộc họp nào.")).toBeVisible();
  expect(attempts).toBe(1);
});

test("cached detail stays hidden on Back until a fresh session check finishes", async ({
  page,
}) => {
  await signUp(page, account("Kiểm tra trang đã lưu"));
  await enterMeeting(page, "Cuộc họp trong bộ nhớ điều hướng");
  await page.getByRole("button", { name: "Tạo cuộc họp" }).click();
  await page.getByRole("link", { name: "Mở chi tiết" }).click();
  const title = page.getByRole("heading", {
    name: "Cuộc họp trong bộ nhớ điều hướng",
  });
  await expect(title).toBeVisible();
  await page.getByRole("link", { name: "Bản demo" }).click();
  await expect(page).toHaveURL("/demo");
  await page.context().clearCookies({ name: "mm_session" });
  const release = Promise.withResolvers<void>();
  const session = Promise.withResolvers<void>();
  // Hold both metadata and workspace reads so a resource 401 cannot race the session check.
  await page.route("**/api/meetings/**", async (route) => {
    await release.promise;
    await route.continue();
  });
  await page.route("**/api/auth/session", async (route) => {
    session.resolve();
    await release.promise;
    await route.continue();
  });

  try {
    await page.goBack();
    await session.promise;
    await expect(page).toHaveURL(/\/meetings\/[^/]+$/);
    await expect(title).toBeHidden();
    await expect(
      page
        .getByRole("status")
        .filter({ hasText: "Đang kiểm tra phiên đăng nhập…" }),
    ).toBeVisible();
  } finally {
    release.resolve();
  }
  await expect(page).toHaveURL("/sign-in");
});
