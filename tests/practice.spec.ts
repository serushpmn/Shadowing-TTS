import { test, expect } from "@playwright/test";
test.use({ channel: "msedge" });
test("real clip transitions and shortcuts without generation", async ({
  page,
}) => {
  const url = process.env.ECHO_TEST_URL ?? "http://127.0.0.1:8000";
  const projects = (
    await (await page.request.get(url + "/api/v1/projects")).json()
  ).items;
  let id = "";
  for (const project of projects) {
    const doc = await (
      await page.request.get(
        url + "/api/v1/projects/" + project.id + "/sentences",
      )
    ).json();
    if (
      doc.sentences.length >= 2 &&
      doc.sentences
        .slice(0, 2)
        .every(
          (s: { audio?: { assetId: string; durationMs: number } }) =>
            s.audio?.assetId && s.audio.durationMs < 6000,
        )
    ) {
      id = project.id;
      break;
    }
  }
  expect(
    id,
    "Run the editor live test first to create two recordings",
  ).toBeTruthy();
  await page.route("**/api/v1/projects", (route) =>
    route.fulfill({
      json: { items: [projects.find((p: { id: string }) => p.id === id)] },
    }),
  );
  let posts = 0;
  page.on("request", (r) => {
    if (r.method() === "POST") posts++;
  });
  await page.goto(url);
  await page.getByText("Saved projects").click();
  await page.locator(".editor .max-h-60 button").first().click();
  await page.getByText("Start shadowing").click();
  const d = page.getByRole("dialog"),
    active = d.locator("[aria-current=true]");
  const key = (k: string) => page.keyboard.press(k);
  await key("Space");
  await expect(d.getByRole("status")).toContainText("Playing");
  await key("Space");
  await expect(d.getByRole("status")).toContainText("Paused");
  await key("ArrowRight");
  await expect(active).toContainText("02");
  await key("ArrowLeft");
  await expect(active).toContainText("01");
  await key("r");
  await expect(d.getByRole("status")).toContainText("Your turn", {
    timeout: 8500,
  });
  await expect(active).toContainText("02");
  await key("Escape");
  await expect(d.getByRole("status")).toContainText("Ready");
  await d.getByLabel("Speed").selectOption("1.5");
  await d.getByRole("combobox", { name: "Playback" }).selectOption("range");
  const first = d.getByRole("combobox", { name: "From", exact: true });
  await first.selectOption({ value: "1" });
  await expect(first).toHaveValue("1");
  await d
    .getByRole("combobox", { name: "Through" })
    .selectOption({ value: "1" });
  await d.getByRole("button", { name: "Play", exact: true }).click();
  await expect(d.getByRole("status")).toContainText("Playing");
  await expect(d.getByRole("status")).toContainText("Your turn");
  await expect(d.getByRole("status")).toContainText("Playing");
  await expect(active).toContainText("02");
  await d.getByLabel("Stop", { exact: true }).click();
  await page.setViewportSize({ width: 360, height: 800 });
  await d.screenshot({ path: "test-results/practice.png" });
  await d.getByLabel("Return to editor").click();
  await expect(page.locator(".line[aria-current=true]")).toContainText("02");
  expect(posts).toBe(0);
});
