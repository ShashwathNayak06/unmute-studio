// DEV FIXTURE. Mock private API and synthetic microphone, no provider calls.
import { createRequire } from "node:module";
import assert from "node:assert/strict";
import { fixtureLogin } from "./feature-auth.mjs";
const { chromium } = createRequire(
  new URL("../../apps/web/package.json", import.meta.url),
)("playwright");
const browser = await chromium.launch({
  args: [
    "--use-fake-device-for-media-stream",
    "--use-fake-ui-for-media-stream",
  ],
});
try {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  const project = {
    id: crypto.randomUUID(),
    title: "Fixture story",
    mode: "discover",
    head_revision_id: crypto.randomUUID(),
  };
  const asset = {
    id: crypto.randomUUID(),
    kind: "original",
    mime: "audio/webm",
    state: "pending",
    project_id: project.id,
  };
  const events = [];
  let foreign = false;
  await page.route("**/api/v1/**", async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname.split("/").pop();
    const reply = (json) => route.fulfill({ json });
    if (path === "projects") return reply({ items: [project] });
    if (path === "revisions")
      return reply({
        items: [
          {
            id: project.head_revision_id,
            draft: {
              format: "post",
              body: { text: "Fixture text" },
              language: "hi-IN",
            },
          },
        ],
      });
    if (path === "privacy")
      return reply({
        revision_id: project.head_revision_id,
        approval_id: crypto.randomUUID(),
      });
    if (path === "messages" || path === "ideas") return reply({ items: [] });
    events.push(path);
    if (path === "assets") return reply(asset);
    if (path === "jobs") {
      assert.deepEqual(req.postDataJSON(), {
        operation: "inspect",
        asset_id: asset.id,
      });
      return reply({ id: "inspection", status: "queued" });
    }
    if (path === "inspection") return reply({ status: "succeeded" });
    if (path === asset.id)
      return reply({
        ...asset,
        state: "ready",
        project_id: foreign ? crypto.randomUUID() : project.id,
      });
    if (path === "interview")
      return reply({ id: "turn", status: "succeeded", result: {} });
    return route.abort();
  });
  await fixtureLogin(page);
  await page.goto("http://localhost:3000/discover");
  await page.getByText("Fixture story", { exact: true }).first().waitFor();
  const click = (name) =>
    page.getByRole("button", { name, exact: true }).click();
  for (const wrong of [false, true]) {
    foreign = wrong;
    events.length = 0;
    await click("Record voice");
    await page.waitForTimeout(500);
    await click("Stop recording");
    await page.getByText(/Review your voice turn/).waitFor();
    assert.equal(events.length, 0);
    await click("Send");
    await page.getByRole("button", { name: "Send", exact: true }).waitFor();
    assert.deepEqual(events, [
      "assets",
      "jobs",
      "inspection",
      asset.id,
      ...(wrong ? [] : ["interview"]),
    ]);
  }
  await page.reload();
  await page.getByRole("tab", { name: /Multilingual/ }).click();
  await page
    .getByRole("button", { name: "Generate narration preview" })
    .waitFor();
  assert.ok(
    await page
      .getByRole("button", { name: "Generate narration preview" })
      .isEnabled(),
  );
  console.log(
    "PASS Discover inspection, foreign asset rejection and narration after reload",
  );
} finally {
  await browser.close();
}
