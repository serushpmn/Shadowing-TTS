import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";

test("bulk keeps practice time after repeat two and downloads a decodable practice MP3", async ({
  page,
}) => {
  await page.goto("/#bulk");
  await expect(
    page.getByRole("combobox", { name: "Voice", exact: true }),
  ).toHaveValue("fixture");
  await page.getByLabel(/Bulk text/).fill("Hallo!\nGuten Tag!");
  await page.getByLabel("Repetitions per line").fill("2");
  await page.getByLabel("Pause mode").selectOption("manual");
  await page
    .getByLabel("Pause between repetitions (seconds)", { exact: true })
    .fill("0.5");
  await page
    .getByLabel("Pause between lines (seconds)", { exact: true })
    .fill("0.5");
  await page
    .getByRole("button", { name: "Prepare audio", exact: true })
    .click();
  await page.getByRole("button", { name: "Start", exact: true }).click();
  const status = page
    .getByRole("region", { name: "Bulk playback controls" })
    .getByRole("status");
  await expect(status).toContainText("Repetition 2 of 2");
  await expect(status).toContainText("Your turn");
  await page.waitForTimeout(600);
  await expect(status).toContainText("Line 1 of 2");
  await expect(status).toContainText("Line 2 of 2");
  await page.getByRole("button", { name: "Stop", exact: true }).click();
  const pending = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download MP3", exact: true }).click();
  const download = await pending;
  expect(download.suggestedFilename()).toMatch(/\.mp3$/);
  const bytes = await readFile((await download.path())!);
  const seconds = await page.evaluate(
    async (data) => {
      const context = new AudioContext();
      try {
        return (await context.decodeAudioData(new Uint8Array(data).buffer))
          .duration;
      } finally {
        await context.close();
      }
    },
    [...bytes],
  );
  expect(seconds).toBeGreaterThanOrEqual(3.2);
  expect(seconds).toBeLessThan(3.4);
});

test("bulk manual repetitions, frozen pause refresh, navigation and stop reuse saved audio", async ({
  page,
}) => {
  test.setTimeout(60000);
  await page.addInitScript(() => {
    const original = window.Audio;
    const media: HTMLAudioElement[] = [];
    Object.defineProperty(window, "__qaMedia", { value: media });
    window.Audio = new Proxy(original, {
      construct(target, args) {
        const audio = Reflect.construct(target, args) as HTMLAudioElement;
        media.push(audio);
        return audio;
      },
    });
  });
  let generationRequests = 0;
  page.on("request", (r) => {
    if (r.method() === "POST" && r.url().endsWith("/generations"))
      generationRequests++;
  });
  const playing = () =>
    page.evaluate(
      () =>
        (
          window as unknown as { __qaMedia: HTMLAudioElement[] }
        ).__qaMedia.filter((a) => !a.paused).length,
    );
  await page.goto("/#bulk");
  await expect(
    page.getByRole("combobox", { name: "Voice", exact: true }),
  ).toHaveValue("fixture");
  await expect(
    page.getByRole("button", { name: "Generate audio", exact: true }),
  ).toHaveCount(0);
  await page
    .getByLabel(/Bulk text/)
    .fill("Hallo. Noch ein Satz!\n\nGrüße aus Köln!\n  ");
  await expect(page.locator(".bulk-lines li")).toHaveCount(2);
  await page
    .getByRole("combobox", { name: "Pause mode" })
    .selectOption("manual");
  await page
    .getByRole("spinbutton", {
      name: "Pause between repetitions (seconds)",
      exact: true,
    })
    .fill("5");
  await page
    .getByRole("spinbutton", {
      name: "Pause between lines (seconds)",
      exact: true,
    })
    .fill("1");
  await page
    .getByRole("button", { name: "Prepare audio", exact: true })
    .click();
  await page.getByRole("button", { name: "Start", exact: true }).click();
  const controls = page.getByRole("region", { name: "Bulk playback controls" });
  await expect(controls.getByRole("status")).toContainText("Your turn");
  await controls.getByRole("button", { name: "Pause", exact: true }).click();
  await expect(controls.getByRole("status")).toContainText("Break paused");
  const frozen = await page.getByLabel("Remaining pause time").textContent();
  // Deliberately allow wall time to elapse to verify the countdown is frozen.
  await page.waitForTimeout(400);
  await expect(page.getByLabel("Remaining pause time")).toHaveText(frozen!);
  await page.reload();
  await expect(controls.getByRole("status")).toContainText("Break paused");
  await expect(page.getByLabel("Remaining pause time")).toHaveText(frozen!);
  expect(await playing()).toBe(0);
  await controls.getByRole("button", { name: "Resume", exact: true }).click();
  await expect(controls.getByRole("status")).toContainText(
    "Repetition 2 of 3",
    { timeout: 8000 },
  );
  expect(await playing()).toBeLessThanOrEqual(1);
  await controls.getByRole("button", { name: "Next line" }).click();
  await expect(controls.getByRole("status")).toContainText("Line 2 of 2");
  await expect(controls.locator(".bulk-current")).toHaveText("Grüße aus Köln!");
  await controls.getByRole("button", { name: "Previous line" }).click();
  await expect(controls.getByRole("status")).toContainText("Line 1 of 2");
  await controls.getByRole("button", { name: "Stop", exact: true }).click();
  await expect(controls.getByRole("status")).toContainText("Ready");
  await page.waitForTimeout(5200);
  await expect(controls.getByRole("status")).toContainText(
    "Line 1 of 2 · Repetition 1 of 3Ready",
  );
  expect(await playing()).toBe(0);
  expect(generationRequests).toBe(1);
  await page.setViewportSize({ width: 360, height: 800 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    360,
  );
  await page
    .locator(".bulk")
    .screenshot({ path: "test-results/bulk-repetition.png" });
});

test("bulk automatic pauses and changing workspace cancels audio without regeneration", async ({
  page,
}) => {
  await page.goto("/#bulk");
  await expect(
    page.getByRole("combobox", { name: "Voice", exact: true }),
  ).toHaveValue("fixture");
  await page.getByLabel(/Bulk text/).fill("Kurz.\nNoch eine Zeile.");
  await page
    .getByRole("spinbutton", { name: "Repetitions per line" })
    .fill("2");
  await page
    .getByRole("button", { name: "Prepare audio", exact: true })
    .click();
  await expect(page.locator(".bulk-lines li").first()).toContainText(
    "2.5 s pause",
  );
  await page.getByRole("button", { name: "Start", exact: true }).click();
  const controls = page.getByRole("region", { name: "Bulk playback controls" });
  await expect(controls.getByRole("status")).toContainText("Your turn");
  await page
    .getByRole("button", { name: "Sentence studio", exact: true })
    .click();
  await expect(controls).toHaveCount(0);
  await page
    .getByRole("button", { name: "Bulk repetition", exact: true })
    .click();
  await expect(controls.getByRole("status")).toContainText("Break paused");
  await expect(
    controls.getByRole("button", { name: "Resume", exact: true }),
  ).toBeVisible();
});
