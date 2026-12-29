import {fixtureLogin} from "./feature-auth.mjs";
// DEV FIXTURE. Exercise local examples only, with no private API access.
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
  });
  const failures = [];
  page.on("pageerror", (error) => failures.push(error.name));
  await page.route("**/api/v1/**", (route) => {
    if (!route.request().url().endsWith("/health/ready"))
      failures.push("private request");
    return route.fulfill({ json: { status: "ready" } });
  });
  page.setDefaultTimeout(8000);
  await fixtureLogin(page);
  await page.goto("/express", { timeout: 60000 });
  await page.getByText("API · Connected").first().waitFor();
  const button = (name) => page.getByRole("button", { name, exact: true });
  const words = page.getByLabel("Your words", { exact: true });
  const phrase = "I wrote a poem. I read it aloud.";
  await words.fill(phrase);
  await button("Mark as reviewed").click();
  await button("Carousel").click();
  await button("Generate carousel").click();
  const carousel = page.getByRole("region", { name: "Carousel editor" });
  const slide = carousel.getByLabel("Slide 2");
  assert.equal(await slide.inputValue(), "I read it aloud.");
  const preview = carousel.getByRole("region", { name: "Carousel preview" });
  const visible = preview.getByRole("article");
  assert.equal(await visible.textContent(), "I wrote a poem.");
  assert(await button("Move earlier").isDisabled());
  await button("Next slide").click();
  assert.equal(await visible.textContent(), "I read it aloud.");
  await button("Move earlier").click();
  assert.equal(await slide.inputValue(), "I wrote a poem.");
  assert(await button("Previous slide").isDisabled());
  await button("Save revision").click();
  await carousel.getByText("Revision saved.").waitFor();
  await button("Move later").click();
  assert.equal(await slide.inputValue(), "I read it aloud.");
  await slide.fill("ನನ್ನ ಕಥೆ। मेरी कहानी <img src=x onerror=alert(1)>");
  assert.match(await visible.textContent(), /ನನ್ನ ಕಥೆ। मेरी कहानी <img/);
  assert.equal(await preview.locator("img").count(), 0);
  await page.setViewportSize({ width: 375, height: 820 });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await slide.fill("line\n".repeat(70));
  await preview.getByText(/Shorten slide 2/).waitFor();
  assert(await button("Save revision").isDisabled());
  assert.equal(await button("Download PNG").count(), 0);
  await button("Previous slide").click();
  assert.equal(await visible.textContent(), "I wrote a poem.");
  await page.setViewportSize({ width: 1280, height: 900 });
  await slide.fill("I wrote a poem.");
  assert(await button("Save revision").isDisabled());
  await slide.fill("I read it.");
  await carousel.getByText(/Details to check/).waitFor();
  assert(await button("Save revision").isDisabled());
  await carousel.getByRole("checkbox").check();
  await button("Save revision").click();
  await carousel.getByText("Revision saved.").waitFor();
  await button("Narration script").click();
  await button("Generate narration script").click();
  const script = page.getByLabel("Edit narration script");
  assert.equal(await script.inputValue(), phrase);
  await script.fill("I wrote a poem.");
  await button("Carousel").click();
  assert.equal(await slide.inputValue(), "I read it.");
  await button("Use a saved idea").click();
  await page.getByText(/DEV FIXTURE · Example story/).waitFor();
  await page
    .getByLabel("Saved story")
    .selectOption({ label: "My first open mic" });
  assert.equal(await button("Generate post").count(), 0);
  await button("Use this reviewed story").click();
  await button("Generate post").click();
  const panel = page.getByRole("region", { name: "Post editor" });
  const post = panel.getByLabel("Edit post");
  assert.match(await post.inputValue(), /my first poem on stage/);
  await post.fill("I nearly left before my turn.");
  await button("Save revision").click();
  await panel.getByText("Revision saved.").waitFor();
  await page.setViewportSize({ width: 375, height: 820 });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await button("Back to my words").click();
  assert.equal(await words.inputValue(), phrase);
  assert.deepEqual(failures, []);
  console.log(
    "Express structured drafts and reviewed Idea Bank fixture passed",
  );
} finally {
  await browser.close();
}
