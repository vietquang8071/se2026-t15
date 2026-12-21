import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { expect, test, type Page } from "@playwright/test";

test.beforeAll(() => {
  // Search owns disposable accounts and starts with a fresh loopback auth bucket.
  execFileSync(process.execPath, [
    "../api/test/browser-fixtures.mjs",
    "reset-loopback-throttle",
  ]);
});

const history = (page: Page) =>
  page.getByRole("region", { name: "Lịch sử cuộc họp" });
const listing = (url: URL) =>
  url.pathname === "/api/meetings" && url.searchParams.has("limit");

async function register(page: Page, origin: string) {
  const response = await page.request.post("/api/auth/register", {
    headers: { Origin: origin },
    data: {
      email: `browser-${randomUUID()}@example.test`,
      name: "Tài khoản tìm kiếm",
      password: "synthetic-browser-password",
      pilot_code: "synthetic-browser-pilot-code",
    },
  });
  expect(response.status()).toBe(201);
}

async function create(page: Page, origin: string, title: string, date: string) {
  const response = await page.request.post("/api/meetings", {
    headers: { Origin: origin },
    data: { title, anchor_date: date, participants: ["Nguyễn Ánh"] },
  });
  expect(response.status()).toBe(201);
  return (await response.json()).id as string;
}

async function submit(page: Page, query: string) {
  await page.getByRole("searchbox", { name: "Từ khóa" }).fill(query);
  await page.getByRole("searchbox", { name: "Từ khóa" }).press("Enter");
}

async function fit(page: Page) {
  await expect
    .poll(() =>
      page.evaluate(
        () =>
          document.documentElement.scrollWidth <=
          document.documentElement.clientWidth,
      ),
    )
    .toBe(true);
}

test("real title search applies inclusive dates, restores history and safely displays literal snippets", async ({
  page,
  baseURL,
}) => {
  const origin = baseURL!;
  await register(page, origin);
  const title = "Đường sắt <img src=x onerror=alert(1)>";
  const id = await create(page, origin, title, "2028-02-29");
  await create(page, origin, "Đường sắt tháng ba", "2028-03-01");
  await create(page, origin, "Ngoài phạm vi", "2028-02-28");
  await page.goto("/");
  await expect(history(page).getByRole("link")).toHaveCount(3);

  const waitForScope = (params: Record<string, string>) =>
    page.waitForResponse((response) => {
      const url = new URL(response.url());
      return (
        listing(url) &&
        url.searchParams.get("limit") === "20" &&
        url.searchParams.size === Object.keys(params).length + 1 &&
        Object.entries(params).every(
          ([key, value]) => url.searchParams.get(key) === value,
        )
      );
    });
  const accented = waitForScope({ q: "ĐƯỜNG SẮT" });
  await submit(page, "ĐƯỜNG SẮT");
  expect((await accented).status()).toBe(200);
  await expect(history(page).getByRole("link")).toHaveCount(2);

  const oldResult = history(page).getByRole("link", { name: title });
  const oldHref = `/meetings/${id}?${new URLSearchParams({ q: "ĐƯỜNG SẮT" })}`;
  await expect(oldResult).toHaveAttribute("href", oldHref);

  // Hold the task that commits Next's URL transition while the old, equally
  // sized result set is still visible and the user edits the dates.
  await page.evaluate(() => {
    const push = window.history.pushState;
    const post = MessagePort.prototype.postMessage;
    const queued: (() => void)[] = [];
    window.history.pushState = function (data, title, url) {
      window.history.pushState = push;
      MessagePort.prototype.postMessage = function (...args) {
        queued.push(() => Reflect.apply(post, this, args));
      };
      document.addEventListener(
        "release-search-scope",
        () => {
          MessagePort.prototype.postMessage = post;
          for (const dispatch of queued) dispatch();
        },
        { once: true },
      );
      return push.call(this, data, title, url);
    };
  });
  const from = page.getByLabel("Từ ngày", { exact: true });
  const to = page.getByLabel("Đến ngày", { exact: true });
  const unaccented = waitForScope({ q: "duong sat" });
  try {
    await submit(page, "duong sat");
    await expect(page).toHaveURL("/?q=duong+sat");
    await expect(history(page).getByRole("link")).toHaveCount(2);
    await expect(oldResult).toHaveAttribute("href", oldHref);
    await from.fill("2028-02-29");
    await to.fill("2028-02-29");
  } finally {
    await page.evaluate(() =>
      document.dispatchEvent(new Event("release-search-scope")),
    );
  }
  const unaccentedResponse = await unaccented;
  expect(unaccentedResponse.status()).toBe(200);
  expect(
    (await unaccentedResponse.json()).items.map(
      (item: { title: string }) => item.title,
    ),
  ).toEqual(["Đường sắt tháng ba", title]);
  await expect(history(page).getByRole("link")).toHaveCount(2);
  await expect(from).toHaveValue("2028-02-29");
  await expect(to).toHaveValue("2028-02-29");

  const filtered = waitForScope({
    q: "duong sat",
    from: "2028-02-29",
    to: "2028-02-29",
  });
  await page.getByRole("button", { name: "Tìm kiếm" }).click();
  await expect(page).toHaveURL("/?q=duong+sat&from=2028-02-29&to=2028-02-29");
  const filteredResponse = await filtered;
  expect(filteredResponse.status()).toBe(200);
  expect((await filteredResponse.json()).items).toEqual([
    expect.objectContaining({ id, title, anchor_date: "2028-02-29" }),
  ]);
  await expect(history(page).getByRole("link")).toHaveCount(1);
  await expect(history(page).getByText(`Tiêu đề · ${title}`)).toBeVisible();
  await expect(history(page).locator("img")).toHaveCount(0);
  await expect(
    history(page).getByText("Người tham gia: Nguyễn Ánh"),
  ).toBeVisible();

  await page.getByLabel("Đến ngày", { exact: true }).fill("2028-02-28");
  await page.getByRole("button", { name: "Tìm kiếm" }).click();
  await expect(history(page).getByRole("alert")).toContainText("Ngày bắt đầu");
  await expect(page).toHaveURL(/to=2028-02-29/);
  await page.getByRole("link", { name: title }).click();
  await expect(page).toHaveURL(new RegExp(`/meetings/${id}\\?`));
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("searchbox")).toHaveValue("duong sat");
  await expect(page.getByLabel("Đến ngày", { exact: true })).toHaveValue(
    "2028-02-29",
  );
  await expect(history(page).getByRole("link")).toHaveCount(1);
  await page.getByRole("button", { name: "Đặt lại bộ lọc ngày" }).click();
  await expect(history(page).getByRole("link")).toHaveCount(2);
  await page.getByRole("button", { name: "Xóa từ khóa" }).click();
  await expect(history(page).getByRole("link")).toHaveCount(3);
  await submit(page, "không có kết quả thử nghiệm");
  await expect(
    history(page).getByText("Không tìm thấy cuộc họp phù hợp."),
  ).toBeVisible();
  await submit(page, "😀".repeat(201));
  await expect(history(page).getByRole("alert")).toContainText("200");
  await submit(page, "   ");
  await expect(history(page).getByRole("link")).toHaveCount(3);
});

test("a meeting deleted after search opens the localized missing state", async ({
  page,
  baseURL,
}) => {
  const origin = baseURL!;
  await register(page, origin);
  const title = "Cuộc họp đã xóa";
  const id = await create(page, origin, title, "2028-02-29");
  await page.goto("/?q=cuoc+hop");
  const link = history(page).getByRole("link", { name: title });
  await expect(link).toBeVisible();
  execFileSync(process.execPath, [
    "../api/test/browser-fixtures.mjs",
    "delete-meeting",
    id,
  ]);
  await link.click();
  await expect(
    page.getByRole("heading", { name: "Không tìm thấy cuộc họp" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Lịch sử cuộc họp" }).click();
  await expect(
    history(page).getByText("Không tìm thấy cuộc họp phù hợp."),
  ).toBeVisible();
  await expect(page.getByRole("searchbox")).toHaveValue("cuoc hop");
});

test("real cursor pages retain scope and order, with a single in-flight append", async ({
  page,
  baseURL,
}) => {
  const origin = baseURL!;
  await page.setViewportSize({ width: 360, height: 800 });
  await register(page, origin);
  const titles = Array.from(
    { length: 22 },
    (_, index) => `Kế hoạch ${index + 1}`,
  );
  for (const [index, title] of titles.entries()) {
    await create(
      page,
      origin,
      title,
      `2028-02-${String(index + 1).padStart(2, "0")}`,
    );
  }
  await create(page, origin, "Biên bản khác", "2028-03-01");
  await page.goto("/?q=ke+hoach&from=2028-02-01&to=2028-02-22");
  const links = history(page).getByRole("link");
  const ordered = titles.toReversed();
  await expect(links).toHaveText(ordered.slice(0, 20));
  const held = Promise.withResolvers<void>();
  const release = Promise.withResolvers<void>();
  const paged: URL[] = [];
  await page.route(
    (url) => listing(url) && url.searchParams.has("cursor"),
    async (route) => {
      paged.push(new URL(route.request().url()));
      const response = await route.fetch();
      held.resolve();
      await release.promise;
      await route.fulfill({ response });
    },
  );
  const more = page.getByRole("button", { name: "Xem thêm cuộc họp" });
  await more.evaluate((button: HTMLButtonElement) => {
    button.click();
    button.click();
  });
  await held.promise;
  await expect(more).toBeDisabled();
  release.resolve();
  await expect(links).toHaveText(ordered);
  await fit(page);
  await expect(more).toHaveCount(0);
  expect(paged).toHaveLength(1);
  expect(Object.fromEntries(paged[0].searchParams)).toEqual({
    q: "ke hoach",
    from: "2028-02-01",
    to: "2028-02-22",
    limit: "20",
    cursor: expect.any(String),
  });

  await page.getByLabel("Từ ngày", { exact: true }).fill("2028-02-02");
  await page.getByRole("button", { name: "Tìm kiếm" }).click();
  await expect(links).toHaveText(ordered.slice(0, 20));
  await expect(more).toBeVisible();
  await submit(page, "ke hoach 1");
  await expect(links).toHaveCount(10);
  await expect(more).toHaveCount(0);
});

test("a late search cannot replace newer results and a failed request is recoverable", async ({
  page,
  baseURL,
}) => {
  const origin = baseURL!;
  await register(page, origin);
  await create(page, origin, "Từ khóa cũ", "2028-02-29");
  await create(page, origin, "Từ khóa mới", "2028-02-29");
  await page.goto("/");
  await expect(history(page).getByRole("link")).toHaveCount(2);
  const held = Promise.withResolvers<void>();
  const release = Promise.withResolvers<void>();
  const finished = Promise.withResolvers<void>();
  await page.route(
    (url) => listing(url) && url.searchParams.get("q") === "cũ",
    async (route) => {
      const response = await route.fetch();
      held.resolve();
      await release.promise;
      await route.fulfill({ response }).catch(() => {});
      finished.resolve();
    },
  );
  await submit(page, "cũ");
  await held.promise;
  await submit(page, "mới");
  await expect(history(page).getByRole("link")).toHaveText(["Từ khóa mới"]);
  release.resolve();
  await finished.promise;
  await expect(history(page).getByRole("link")).toHaveText(["Từ khóa mới"]);

  await page.route(
    (url) => listing(url) && url.searchParams.get("q") === "cũ",
    (route) =>
      route.fulfill({ status: 503, json: { code: "SERVICE_UNAVAILABLE" } }),
    { times: 1 },
  );
  await submit(page, "cũ");
  await expect(history(page).getByRole("alert")).toHaveText(
    "Dịch vụ tạm thời không khả dụng.",
  );
  await expect(
    history(page).getByText("Không tìm thấy cuộc họp phù hợp."),
  ).toHaveCount(0);
  // The prior delayed route is still releasable and forwards the real App response.
  await history(page).getByRole("button", { name: "Thử lại" }).click();
  await expect(history(page).getByRole("link")).toHaveText(["Từ khóa cũ"]);
});

for (const width of [360, 768, 1024]) {
  test(`search controls and meeting navigation fit at ${width}px`, async ({
    page,
    baseURL,
  }) => {
    const origin = baseURL!;
    await page.setViewportSize({ width, height: 800 });
    await register(page, origin);
    const title = `Kế hoạch ${"Đườngsắt".repeat(20)}`;
    await create(page, origin, title, "2028-02-29");
    await page.goto("/?q=ke+hoach&from=2028-02-29&to=2028-02-29");
    const result = page.getByRole("link", { name: title });
    await expect(result).toBeVisible();
    await fit(page);
    const cards = await page
      .locator(".pilot-grid > .pilot-card")
      .evaluateAll((elements) =>
        elements.map((element) => element.getBoundingClientRect().top),
      );
    expect(cards).toHaveLength(2);
    if (width === 360) expect(cards[1]).toBeGreaterThan(cards[0]);
    else expect(cards[1]).toBe(cards[0]);
    await page.reload();
    await expect(result).toBeVisible();
    await fit(page);
    await result.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading", { name: title })).toBeVisible();
    await fit(page);
    await page.goBack();
    await expect(result).toBeVisible();
    await fit(page);
  });
}
