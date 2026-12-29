import {fixtureLogin} from "./feature-auth.mjs";
// DEV FIXTURE. No auth, external providers or private storage.
import { createRequire } from "node:module";
import assert from "node:assert/strict";
const { chromium } = createRequire(
  new URL("../../apps/web/package.json", import.meta.url),
)("playwright");
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH,
});
try {
  const page = await browser.newPage({
    baseURL: process.env.EXPRESS_URL || "http://localhost:3000",
    viewport: { width: 1280, height: 960 },
  });
  const failures = [];
  page.on("pageerror", (error) => failures.push(error.name));
  await page.route("**/api/v1/**", (route) => {
    if (!route.request().url().endsWith("/health/ready"))
      failures.push("unexpected private request");
    return route.fulfill({ json: { status: "ready" } });
  });
  page.setDefaultTimeout(8000);
  await fixtureLogin(page);
  await page.goto("/express", { timeout: 60000 });
  await page.getByText("API · Connected").first().waitFor();
  const panel = page.getByRole("region", { name: "Post editor" });
  const button = (name) => page.getByRole("button", { name, exact: true });
  const source = page.getByLabel("Your words", { exact: true });
  const edit = panel.getByLabel("Edit post", { exact: true });
  const phrase = "मैंने ३ books पढ़ीं। I shared a story. My first post.";
  await panel
    .getByText(/DEV FIXTURE/)
    .first()
    .waitFor();
  await page.getByLabel("Language", { exact: true }).selectOption("hi-IN");
  await source.fill(phrase);
  assert(await button("Generate post").isDisabled());
  await button("Mark as reviewed").click();
  await button("Generate post").click();
  await button("Cancel generation").click();
  await panel.getByText("Draft generation cancelled.").waitFor();
  assert.equal(await edit.count(), 0);
  await button("Generate post").click();
  await edit.waitFor();
  assert.equal((await edit.inputValue()).replace(/\s+/g, " "), phrase);
  assert.equal(await edit.getAttribute("lang"), "hi-IN");
  const modified = "I met Alice on 5 May 2025 and won 42 prizes.";
  await edit.fill(modified);
  await panel.getByText(/Details to check/).waitFor();
  assert(await button("Save revision").isDisabled());
  await panel
    .getByRole("button", { name: /name against your words.*Alice/ })
    .click();
  assert.equal(
    await edit.evaluate((el) =>
      el.value.slice(el.selectionStart, el.selectionEnd),
    ),
    "Alice",
  );
  assert.equal(await source.inputValue(), phrase);
  await button("Restore source").click();
  assert.equal(await edit.inputValue(), phrase);
  await button("Save revision").click();
  await panel.getByText("Revision saved.").waitFor();
  await edit.fill("<img src=x onerror=alert(1)> I won 42 prizes.");
  assert.equal(await panel.locator("img").count(), 0);
  await panel.getByRole("checkbox").check();
  assert(await button("Save revision").isEnabled());
  await button("Undo edits").click();
  assert.equal(await edit.inputValue(), phrase);
  await page.setViewportSize({ width: 375, height: 820 });
  await edit.fill(modified);
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await button("Undo edits").click();
  await source.fill("Changed source");
  assert(await button("Generate again").isDisabled());
  assert.deepEqual(failures, []);
  console.log(
    "Draft DEV FIXTURE passed: review, cancellation, mixed script, corrections, revision, HTML safety and mobile.",
  );
} finally {
  await browser.close();
}
