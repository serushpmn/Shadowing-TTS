import { test, expect } from "@playwright/test";
test.use({ channel: "msedge" });
test("library autosave, search, reopen, settings and confirmed deletion", async ({
  page,
}) => {
  test.setTimeout(60000);
  const key = "Test " + crypto.randomUUID();
  const click = (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  await page.goto(process.env.ECHO_TEST_URL ?? "http://127.0.0.1:8000");
  await click("Saved projects");
  await page
    .getByRole("textbox", { name: "New German project" })
    .fill("Grüße aus Bonn. Wie geht es dir?");
  await click("Create project");
  await page.getByLabel("Project name").fill(key);
  await page
    .getByRole("textbox", { name: "Sentence 1" })
    .fill("Grüße aus Köln. ");
  await expect(page.getByText("Saved", { exact: true })).toBeVisible({
    timeout: 8000,
  });
  await page.reload();
  await click("Saved projects");
  await page.getByRole("searchbox").fill(key);
  await expect(page.locator(".project-title")).toHaveCount(1);
  await click(key);
  await expect(page.getByRole("textbox", { name: "Sentence 1" })).toHaveValue(
    "Grüße aus Köln. ",
  );
  await expect(page.getByLabel("Text to speak")).toHaveValue(
    "Grüße aus Bonn. Wie geht es dir?",
  );
  await click("Settings");
  await expect(page.getByText(/echo.sqlite3/)).toBeVisible();
  await expect(page.getByText(/Kokoro · ready/)).toBeVisible();
  await click("Close");
  await click("Saved projects");
  page.once("dialog", (d) => d.dismiss());
  await click("Delete " + key);
  await expect(
    page.getByRole("button", { name: key, exact: true }),
  ).toBeVisible();
  page.once("dialog", (d) => d.accept());
  await click("Delete " + key);
  await expect(page.getByText("Project deleted.")).toBeVisible();
});
