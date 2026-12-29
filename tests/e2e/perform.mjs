import {fixtureLogin} from "./feature-auth.mjs";
import { createRequire } from "node:module";
import assert from "node:assert/strict";

const { chromium } = createRequire(
  new URL("../../apps/web/package.json", import.meta.url),
)("playwright");
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH });
try {
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await fixtureLogin(page);
  await page.goto((process.env.EXPRESS_URL ?? "http://localhost:3000")+"/perform");
  await page.getByRole("heading", { name: "Perform", exact: true }).waitFor();
  await page.locator('input[type="file"]').setInputFiles({
    name: "dev-fixture-voice.wav",
    mimeType: "audio/wav",
    buffer: Buffer.from("RIFF synthetic development fixture"),
  });
  await page.getByText("dev-fixture-voice.wav", { exact: true }).waitFor();
  const role = page.getByLabel("Track role for dev-fixture-voice.wav");
  await role.selectOption("instrumental");
  assert.equal(await role.inputValue(), "instrumental");
  await page.getByRole("button", { name: "Remove dev-fixture-voice.wav from session" }).click();
  await page.getByText("Add a video or audio track to preview it.").waitFor();
  assert.deepEqual(errors, []);
  console.log("Perform local media selection, role editing and removal passed");
} finally {
  await browser.close();
}
