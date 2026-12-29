import {fixtureLogin} from "./feature-auth.mjs";
// DEV FIXTURE. Private profile actions stay in the mounted browser tab.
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
    viewport: { width: 1280, height: 940 },
  });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.name));
  await page.route("**/api/v1/**", (route) => {
    if (!route.request().url().endsWith("/health/ready"))
      errors.push("private request");
    return route.fulfill({ json: { status: "ready" } });
  });
  page.setDefaultTimeout(7000);
  await fixtureLogin(page);
  await page.goto("/express", { timeout: 60000 });
  await page.getByText("API · Connected").first().waitFor();
  const panel = page.getByRole("region", { name: "Personality DNA" });
  const toggle = panel.getByRole("button", { name: /Personality DNA/ });
  const button = (name) => panel.getByRole("button", { name, exact: true });
  const tone = panel.getByLabel("Tone", { exact: true });
  const words = panel.getByLabel(/Vocabulary ·/);
  const preview = button("Preview sample suggestions");
  assert.equal(await toggle.getAttribute("aria-expanded"), "false");
  await toggle.press("Enter");
  await button("Skip for now").click();
  await page
    .getByLabel("Your words", { exact: true })
    .fill("I shared my first poem.");
  await toggle.click();
  await panel.getByText("Learning is off").waitFor();
  assert.equal(await preview.count(), 0);
  await tone.fill("Calm");
  await words.fill("नमस्ते");
  await panel
    .getByLabel("Storytelling", { exact: true })
    .fill("Start with a question");
  await panel.getByLabel("Add preferred language").selectOption("hi-IN");
  await button("Save preferences").click();
  await toggle.click();
  await toggle.click();
  assert.equal(await tone.inputValue(), "Calm");
  await button("Remove hi-IN").click();
  await button("Allow learning").click();
  await preview.click();
  await button("Apply selected").waitFor();
  assert(await button("Apply selected").isDisabled());
  if (process.env.PERSONALITY_SCREENSHOT)
    await page.screenshot({
      path: process.env.PERSONALITY_SCREENSHOT,
      fullPage: true,
    });
  await panel.getByRole("checkbox", { name: /Tone/ }).check();
  await button("Apply selected").click();
  assert.equal(await tone.inputValue(), "Warm and conversational");
  assert.equal(await words.inputValue(), "नमस्ते");
  await toggle.click();
  await toggle.click();
  assert.equal(await tone.inputValue(), "Calm");
  await preview.click();
  await panel.getByRole("checkbox", { name: /Tone/ }).check();
  await button("Apply selected").click();
  await button("Save preferences").click();
  await toggle.click();
  await toggle.click();
  assert.equal(await tone.inputValue(), "Warm and conversational");
  await page.setViewportSize({ width: 375, height: 800 });
  await preview.click();
  await button("Withdraw consent").click();
  await panel.getByText("Learning is off").waitFor();
  assert.equal(await preview.count(), 0);
  assert.equal(await panel.getByRole("checkbox").count(), 0);
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await button("Delete profile").click();
  await button("Keep profile").click();
  await button("Delete profile").click();
  await button("Confirm deletion").click();
  await button("Skip for now").waitFor();
  await toggle.click();
  await toggle.click();
  assert.equal(await tone.inputValue(), "");
  assert.equal(
    await page.getByLabel("Your words", { exact: true }).inputValue(),
    "I shared my first poem.",
  );
  assert.deepEqual(errors, []);
  console.log(
    "Personality DEV FIXTURE passed: skip, edit, review, explicit save, withdrawal, deletion, isolation, mobile.",
  );
} finally {
  await browser.close();
}
