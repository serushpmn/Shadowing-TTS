import { test, expect } from "@playwright/test";
import { stat } from "node:fs/promises";

test.use({ channel: "msedge" });
test("real local speech, preview and download", async ({ page }) => {
  test.setTimeout(300000);
  page.setDefaultTimeout(12000);
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  await page.goto(process.env.ECHO_TEST_URL ?? "http://127.0.0.1:8000");
  await expect(page.getByText("Local database ready")).toBeVisible();
  const button = page.getByRole("button", { name: "Generate audio" });
  await expect(button).toBeDisabled();
  await expect(page.getByLabel("Language")).toHaveValue("de-DE", {
    timeout: 15000,
  });
  await page.getByLabel("Text to speak").fill("Guten Morgen! Grüße aus Köln.");
  for (const [label, format] of [
    ["Victoria", "mp3"],
    ["Martin", "wav"],
  ]) {
    await page.getByRole("combobox", { name: "Voice" }).selectOption({ label });
    await page.getByRole("combobox", { name: "Format" }).selectOption(format);
    await button.click();
    await expect(
      page.getByText(/^Ready in/).or(page.getByRole("alert")),
    ).toBeVisible({ timeout: 135000 });
    await expect(page.getByRole("alert")).toHaveCount(0);
    const audio = page.locator("audio");
    await expect
      .poll(() => audio.evaluate((a: HTMLAudioElement) => a.duration))
      .toBeGreaterThan(0);
    await audio.evaluate((a: HTMLAudioElement) => a.play());
    await expect
      .poll(() => audio.evaluate((a: HTMLAudioElement) => a.currentTime))
      .toBeGreaterThan(0);
    const download = page.waitForEvent("download");
    await page.getByText("Download audio").click();
    const file = await download;
    expect(file.suggestedFilename()).toMatch(new RegExp(format + "$"));
    const bytes = (await stat(await file.path())).size;
    expect(bytes).toBeGreaterThan(1000);
    console.log(
      label,
      format,
      await page.getByText(/^Ready in/).textContent(),
      bytes,
      await audio.getAttribute("src"),
    );
  }
  expect(errors).toEqual([]);
});
