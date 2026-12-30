import { test, expect } from "@playwright/test";
test.use({ channel: "msedge" });
test("analyze, revise, play independent clips and reuse across reload", async ({
  page,
}) => {
  test.setTimeout(300000);
  page.setDefaultTimeout(15000);
  await page.goto(process.env.ECHO_TEST_URL ?? "http://127.0.0.1:8000");
  const click = (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  await page
    .getByRole("combobox", { name: "Voice" })
    .selectOption({ label: "Martin" });
  await page.getByLabel("Text to speak").fill("Dr. Müller kommt. Guten Tag!");
  await click("Analyze Text");
  await expect(page.getByText("2 sentences")).toBeVisible();
  const edit = page.getByRole("textbox", { name: "Sentence 1", exact: true });
  await edit.fill("Änderung");
  await click("Cancel");
  await expect(edit).toHaveValue("Dr. Müller kommt. ");
  await edit.evaluate((el: HTMLTextAreaElement) => el.setSelectionRange(4, 4));
  await click("Split at cursor");
  await expect(page.getByText("3 sentences")).toBeVisible();
  await click("Merge next");
  await expect(edit).toHaveValue("Dr. Müller kommt. ");
  await click("Move down");
  await expect(
    page.getByRole("textbox", { name: "Sentence 2", exact: true }),
  ).toHaveValue("Dr. Müller kommt. ");
  await click("Move up");
  const generate = async () => {
    const started = Date.now();
    await click("Generate sentences");
    await expect(page.getByText(/Recorded or reused 2 of 2/)).toBeVisible({
      timeout: 150000,
    });
    console.log("Batch elapsed ms", Date.now() - started);
  };
  await generate();
  const player = page.getByLabel("Sentence preview");
  const play = async () => {
    await player.evaluate((a: HTMLAudioElement) => a.play());
    await expect
      .poll(() => player.evaluate((a: HTMLAudioElement) => a.currentTime))
      .toBeGreaterThan(0);
    return player.getAttribute("src");
  };
  const a = await play();
  const rows = page.locator(".line");
  await rows.nth(1).click();
  const b = await play();
  expect(a).not.toEqual(b);
  await page
    .getByRole("textbox", { name: "Sentence 2", exact: true })
    .fill("Gute Nacht!");
  await click("Save");
  await expect(player).toHaveCount(0);
  await generate();
  const c = await play();
  expect(c).not.toEqual(b);
  await rows.first().click();
  expect(await play()).toEqual(a);
  await generate();
  await page.reload();
  await click("Saved projects");
  await page
    .getByRole("button", { name: "Dr. Müller kommt. Guten Tag!" })
    .first()
    .click();
  await expect(player).toHaveAttribute("src", a!);
  await expect(page.getByText("2 ready with these settings")).toBeVisible();
  await rows.nth(1).click();
  await expect(player).toHaveAttribute("src", c!);
  await page.getByText("Export audio").click();
  for (const name of [
    "project WAV",
    "project MP3",
    "sentence WAV",
    "sentence MP3",
  ]) {
    const pending = page.waitForEvent("download");
    await click("Export " + name);
    const file = await pending;
    expect(await file.failure()).toBeNull();
    expect(file.suggestedFilename()).toContain(name.slice(-3).toLowerCase());
  }
  await page.setViewportSize({ width: 360, height: 800 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    360,
  );
  await page.locator(".editor").screenshot({ path: "test-results/editor.png" });
});
