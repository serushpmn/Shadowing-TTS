import { test, expect } from "@playwright/test";

let previousDefaults: unknown;
test.beforeEach(async ({ request }) => {
  previousDefaults = await (await request.get("/api/v1/settings")).json();
});
test.afterEach(async ({ request }) => {
  const { csrfToken } = await (await request.get("/api/v1/session")).json();
  const response = await request.put("/api/v1/settings", {
    data: previousDefaults,
    headers: { "X-CSRF-Token": csrfToken },
  });
  expect(response.ok()).toBe(true);
});

test("switches providers for generation and persists the preferred engine", async ({
  page,
}) => {
  const generated: string[] = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && request.url().endsWith("/generations"))
      generated.push(request.postDataJSON().providerId);
  });
  await page.goto("/");
  const engine = page.getByRole("combobox", { name: "Engine", exact: true });
  await expect(engine).toHaveValue("local");
  await engine.selectOption("piper");
  await expect(
    page.getByRole("combobox", { name: "Voice", exact: true }),
  ).toHaveValue("piper-fixture");
  await page
    .getByLabel("Text to speak", { exact: true })
    .fill("Grüße aus Köln!");
  await page
    .getByRole("button", { name: "Generate audio", exact: true })
    .click();
  await expect(page.getByLabel("Recording preview")).toBeVisible();
  await engine.selectOption("local");
  await expect(
    page.getByRole("combobox", { name: "Voice", exact: true }),
  ).toHaveValue("fixture");
  await page
    .getByRole("button", { name: "Generate audio", exact: true })
    .click();
  await expect(page.getByLabel("Recording preview")).toBeVisible();
  expect(generated).toEqual(["piper", "local"]);
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await page
    .getByRole("combobox", { name: "Default engine", exact: true })
    .selectOption("piper");
  await expect(
    page
      .getByRole("combobox", { name: "Default voice", exact: true })
      .getByRole("option", { name: "Thorsten (simulated)" }),
  ).toBeAttached();
  await page
    .getByRole("combobox", { name: "Default voice", exact: true })
    .selectOption("piper-fixture");
  await page.getByRole("button", { name: "Save defaults" }).click();
  await expect(
    page.getByText("Defaults saved. New defaults apply on reload."),
  ).toBeVisible();
  await page.reload();
  await expect(engine).toHaveValue("piper");
  await expect(
    page.getByRole("combobox", { name: "Voice", exact: true }),
  ).toHaveValue("piper-fixture");
  await page.setViewportSize({ width: 360, height: 800 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    360,
  );
  await page.screenshot({
    path: "test-results/engine-selector.png",
    fullPage: true,
  });
});
