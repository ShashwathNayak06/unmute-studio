import { createRequire } from "node:module";
import assert from "node:assert/strict";
const { chromium } = createRequire(
  new URL("../../apps/web/package.json", import.meta.url),
)("playwright");
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH,
});
try {
  const page = await browser.newPage({ baseURL: "http://localhost:3000" });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await page.getByText("API · Connected").waitFor({ timeout: 15000 });
  for (const name of ["Express", "Perform", "Discover", "Studio"]) {
    await page.getByRole("navigation").getByText(name, { exact: true }).click();
    await page.waitForURL("/" + name.toLowerCase());
    await page.getByRole("heading", { name, exact: true }).waitFor();
    await page.getByText("Coming soon").waitFor();
    await page.reload();
    await page.getByRole("heading", { name, exact: true }).waitFor();
    await page.getByRole("link", { name: "Back home" }).click();
    await page.waitForURL("/");
  }
  await page.setViewportSize({ width: 375, height: 800 });
  await page.getByRole("navigation").getByText("Home").click();
  await page.getByText("Workspace preview").waitFor();
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  assert.deepEqual(errors, []);
  console.log("Browser readiness, navigation and mobile width passed");
} finally {
  await browser.close();
}
