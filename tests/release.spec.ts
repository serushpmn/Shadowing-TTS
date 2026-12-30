import { test, expect } from "@playwright/test";

test("isolated regression: edit, generate, practice, exports, trash and settings", async ({
  page,
}) => {
  test.setTimeout(90000);
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await expect(page.getByText("Local database ready")).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Voice" })).toHaveValue(
    "fixture",
  );
  await page
    .getByLabel("Text to speak")
    .fill("Dr. Müller kommt. Grüße aus Köln!");
  await page.getByRole("button", { name: "Analyze Text", exact: true }).click();
  await expect(page.getByText("2 sentences", { exact: true })).toBeVisible();
  await page.getByLabel("Project name").fill("Release QA");
  const sentence = page.getByRole("textbox", {
    name: "Sentence 1",
    exact: true,
  });
  await sentence.fill("Dr. Weiß kommt. ");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await page
    .getByRole("button", { name: "Generate sentences", exact: true })
    .click();
  await expect(page.getByText(/Recorded or reused 2 of 2/)).toContainText(
    "succeeded",
  );
  const preview = page.getByLabel("Sentence preview");
  await preview.evaluate((a: HTMLAudioElement) => a.play());
  await expect
    .poll(() => preview.evaluate((a: HTMLAudioElement) => a.duration))
    .toBeGreaterThan(0);
  await page.getByRole("button", { name: "Start shadowing" }).click();
  const dialog = page.getByRole("dialog", { name: "Shadowing" });
  await dialog
    .getByRole("combobox", { name: "Playback", exact: true })
    .selectOption("loop");
  await dialog
    .getByRole("combobox", { name: "Speed", exact: true })
    .selectOption("1.5");
  await dialog.getByRole("button", { name: "Play", exact: true }).click();
  await expect(dialog.getByRole("status")).toContainText("Playing");
  await page.keyboard.press("Space");
  await expect(dialog.getByRole("status")).toContainText(/Paused|Break paused/);
  await dialog.getByLabel("Return to editor").click();
  await page.getByText("Export audio", { exact: true }).click();
  for (const format of ["WAV", "MP3"]) {
    const pending = page.waitForEvent("download");
    await page
      .getByRole("button", { name: "Export project " + format, exact: true })
      .click();
    const file = await pending;
    expect(await file.failure()).toBeNull();
    expect(file.suggestedFilename()).toMatch(
      new RegExp("\\." + format.toLowerCase() + "$"),
    );
  }
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Saved projects" }).click();
  await page.getByRole("button", { name: "Release QA", exact: true }).click();
  await expect(sentence).toHaveValue("Dr. Weiß kommt. ");
  await expect(preview).toBeVisible();
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await page.getByLabel("On launch").selectOption("library");
  await page.getByRole("button", { name: "Save defaults" }).click();
  await expect(
    page.getByText("Defaults saved. New defaults apply on reload."),
  ).toBeVisible();
  await page.getByRole("button", { name: "Close", exact: true }).click();
  await page.getByRole("button", { name: "Saved projects" }).click();
  page.once("dialog", (d) => d.accept());
  await page
    .getByRole("button", { name: "Delete Release QA", exact: true })
    .click();
  await expect(
    page.getByText("Project deleted.", { exact: true }),
  ).toBeVisible();
  await page.getByText("Trash", { exact: true }).click();
  await page
    .getByRole("button", { name: "Restore Release QA", exact: true })
    .click();
  await expect(
    page.getByText("Project restored.", { exact: true }),
  ).toBeVisible();
  await page.setViewportSize({ width: 360, height: 800 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    360,
  );
  expect(errors).toEqual([]);
});

test("reject foreign origins, invalid input and path traversal", async ({
  request,
}) => {
  expect(
    (
      await request.get("/api/v1/session", {
        headers: { Origin: "https://example.org" },
      })
    ).status(),
  ).toBe(403);
  expect(
    (
      await request.post("/api/v1/projects/analyze", { data: { text: "test" } })
    ).status(),
  ).toBe(403);
  expect((await request.get("/api/v1/assets/not-an-id")).status()).toBe(422);
  expect((await request.get("/data/db/echo.sqlite3")).status()).toBe(404);
});
