import {fixtureLogin} from "./feature-auth.mjs";
// DEV FIXTURE. Chromium fake microphone and labelled local transcript only.
import { createRequire } from "node:module";
import assert from "node:assert/strict";
const { chromium } = createRequire(
  new URL("../../apps/web/package.json", import.meta.url),
)("playwright");
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH,
  args: [
    "--use-fake-device-for-media-stream",
    "--use-fake-ui-for-media-stream",
  ],
});
try {
  const page = await browser.newPage({
    baseURL: process.env.EXPRESS_URL || "http://localhost:3000",
    viewport: { width: 1280, height: 940 },
  });
  const failures = [];
  page.on("pageerror", (error) => failures.push(error.name));
  await page.route("**/api/v1/**", (route) => {
    if (!route.request().url().endsWith("/health/ready"))
      failures.push("unexpected API request");
    return route.fulfill({ json: { status: "ready" } });
  });
  page.setDefaultTimeout(12000);
  const button = (name) => page.getByRole("button", { name, exact: true });
  const editor = page.getByLabel("Your words", { exact: true });
  await fixtureLogin(page);
  await page.goto("/express", { timeout: 60000 });
  await page
    .getByRole("region", { name: "Voice input" })
    .getByText(/DEV FIXTURE/)
    .waitFor();
  await page.getByText("API · Connected").first().waitFor();
  if (process.env.EXPRESS_SCREENSHOT)
    await page.screenshot({
      path: process.env.EXPRESS_SCREENSHOT,
      fullPage: true,
    });
  await button("Type instead").press("Enter");
  assert(await editor.evaluate((e) => e === document.activeElement));
  await editor.fill("My story");
  await page.getByLabel("Language", { exact: true }).selectOption("hi-IN");
  await page.evaluate(() => {
    const get = navigator.mediaDevices.getUserMedia.bind(
      navigator.mediaDevices,
    );
    navigator.mediaDevices.getUserMedia = async (options) => {
      const stream = await get(options);
      window.testTracks = stream.getTracks();
      return stream;
    };
  });
  await button("Start recording").click();
  await button("Pause").waitFor();
  await page.waitForTimeout(550);
  await button("Pause").click();
  await button("Resume").click();
  await button("Stop").click();
  await button("Load sample transcript").waitFor();
  assert(
    await page.evaluate(() =>
      window.testTracks.every((t) => t.readyState === "ended"),
    ),
  );
  assert(
    await page
      .locator("audio")
      .evaluate(async (el) => (await (await fetch(el.src)).blob()).size > 0),
  );
  await button("Load sample transcript").click();
  await button("Cancel").click();
  assert.equal(await editor.inputValue(), "My story");
  await button("Load sample transcript").click();
  await button("Add to my words").click();
  assert.match(await editor.inputValue(), /^My story\n\nआज/);
  await editor.fill("मैंने अपनी कहानी सुनाई।");
  await button("Next prompt").click();
  await page.getByLabel("What surprised you?").fill("सबने ताली बजाई।");
  await button("Add detail").click();
  await button("Mark as reviewed").click();
  await button("Reviewed · Undo").waitFor();
  assert.match(await editor.inputValue(), /ताली/);
  await button("Generate post").click();
  const post = page.getByLabel("Edit post", { exact: true });
  await post.waitFor();
  assert.match(await post.inputValue(), /ताली/);
  assert.doesNotMatch(await post.inputValue(), /My story/);
  await button("Record again").click();
  await button("Pause").waitFor();
  await page.waitForTimeout(500);
  await button("Stop").click();
  const takes = page.getByRole("combobox", { name: "Original audio" });
  await takes.selectOption("0");
  assert.equal(await takes.inputValue(), "0");
  assert.match(await editor.inputValue(), /ताली/);
  await page.setViewportSize({ width: 375, height: 800 });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await page.reload();
  await button("Start recording").waitFor();
  await page.evaluate(() => {
    navigator.mediaDevices.getUserMedia = async () => {
      throw new DOMException("denied", "NotAllowedError");
    };
  });
  await button("Start recording").click();
  await page.getByText(/Microphone access denied/).waitFor();
  await editor.fill("Typed instead");
  await button("Mark as reviewed").click();
  assert.equal(await editor.inputValue(), "Typed instead");
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  assert.deepEqual(failures, []);
  console.log(
    "Express DEV FIXTURE passed: keyboard, audio capture, pause, resume, stop, track release, cancel, Hindi, edits, prompts, denied mic and mobile.",
  );
} finally {
  await browser.close();
}
