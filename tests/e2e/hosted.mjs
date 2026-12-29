import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { parseEnv } from "node:util";
import assert from "node:assert/strict";
const env = parseEnv(readFileSync(".env", "utf8"));
const { chromium } = createRequire(
  new URL("../../apps/web/package.json", import.meta.url),
)("playwright");
if (
  process.env.UNMUTE_LIVE !== "1" ||
  !env.NEXT_PUBLIC_SUPABASE_URL.startsWith("https://")
)
  throw Error("Opt in to hosted test accounts and paid requests");
const browser = await chromium.launch({
  args:
    process.env.HOSTED_STORY === "1"
      ? [
          "--use-fake-device-for-media-stream",
          "--use-fake-ui-for-media-stream",
          "--use-file-for-fake-audio-capture=" + process.env.SYNTHETIC_WAV,
        ]
      : [],
});
let stage = "login";
const log = (s) => console.log((stage = s));
const button = (p, name) => p.getByRole("button", { name, exact: true });
async function login(i) {
  const p = await browser.newPage({ baseURL: "http://localhost:3000" });
  p.setDefaultTimeout(18000);
  await p.route("**/*", (r) => {
    const u = new URL(r.request().url());
    return [
      "http://localhost:3000",
      "http://localhost:8000",
      new URL(env.NEXT_PUBLIC_SUPABASE_URL).origin,
    ].includes(u.origin)
      ? r.continue()
      : r.abort();
  });
  await p.goto("/login");
  await p.locator("[name=email]").fill(env["TEST_EMAIL_" + i]);
  await p.locator("[name=password]").fill(env["TEST_PASSWORD_" + i]);
  await button(p, "Sign in").click();
  await p.waitForURL("/");
  await p.reload();
  await p.getByLabel("Profile menu").waitFor();
  log("signed in and reloaded " + i);
  return p;
}
async function api(p, path, body, status = 200) {
  const result = await p.evaluate(
    async ({ path, body }) => {
      const session = JSON.parse(
        localStorage.getItem(
          Object.keys(localStorage).find((k) => k.endsWith("-auth-token")),
        ),
      );
      const r = await fetch("http://localhost:8000/api/v1/" + path, {
        headers: {
          Authorization: "Bearer " + session.access_token,
          "Content-Type": "application/json",
          "Idempotency-Key": crypto.randomUUID(),
        },
        method: body ? "POST" : "GET",
        body: JSON.stringify(body),
        redirect: "error",
      });
      return [
        r.status,
        r.ok && r.headers.get("content-type")?.includes("application/json")
          ? await r.json()
          : null,
      ];
    },
    { path, body },
  );
  if (result[0] !== status) throw new Error("status " + result[0]);
  return result[1];
}
async function logout(p) {
  await p.getByLabel("Profile menu").click();
  await button(p, "Sign out").first().click();
  await p.waitForURL("/login");
  await p.goto("/projects");
  await p.waitForURL("/login");
  assert.ok(
    await p.evaluate(
      () => !Object.keys(localStorage).some((k) => k.endsWith("-auth-token")),
    ),
  );
}
try {
  const p = await login(1),
    q = await login(2);
  assert.ok((await api(p, "me")).id !== (await api(q, "me")).id);
  const click = (name) => button(p, name).click({ timeout: 45000 });
  const create = async (mode) =>
    await api(
      p,
      "projects",
      {
        mode,
        title: "Synthetic " + crypto.randomUUID().slice(0, 8),
        language: "en-IN",
      },
      201,
    );
  async function approve(v) {
    await click("Scan for personal details");
    await click("Complete review");
    await click("Approve content · v" + v);
    await p.getByText("Content approved · v" + v, { exact: true }).waitFor();
  }
  if (process.env.HOSTED_PROFILE === "1") {
    // Dedicated test accounts only. Never overwrite an existing profile.
    await api(p, "profile", undefined, 404);
    await api(q, "profile", undefined, 404);
    await p.goto("/express");
    await p
      .getByLabel("Your words", { exact: true })
      .fill(
        "My mango tree has a new leaf today. I smile whenever I water it. Small things make me happy.",
      );
    const panel = p.getByRole("region", { name: "Personality DNA" });
    const toggle = panel.getByRole("button", { name: /Personality DNA/ });
    await toggle.click();
    await click("Allow learning");
    await button(p, "Withdraw consent").waitFor();
    try {
      await api(q, "profile", undefined, 404);
      const response = p.waitForResponse(
        (r) =>
          r.url().endsWith("/profile/suggestions") &&
          r.request().method() === "POST",
        { timeout: 40000 },
      );
      await click("Suggest from my words");
      const code = (await response).status();
      if (code !== 200) throw new Error("status " + code);
      await panel.getByRole("checkbox", { name: /Tone/ }).check();
      await click("Apply selected");
      const tone = await panel.getByLabel("Tone", { exact: true }).inputValue();
      assert.ok(tone);
      assert.ok(!(await api(p, "profile")).tone);
      const saved = p.waitForResponse(
        (r) => r.request().method() === "PUT" && r.url().includes("/profile?"),
      );
      await click("Save preferences");
      assert.ok((await saved).ok());
      assert.ok((await api(p, "profile")).tone === tone);
      await toggle.click();
      await toggle.click();
      await p.waitForFunction(() => document.querySelector("input") !== null);
      assert.ok(
        (await panel.getByLabel("Tone", { exact: true }).inputValue()) === tone,
      );
      log("live style suggestion and explicit save");
    } finally {
      if (!(await button(p, "Withdraw consent").isVisible()))
        await toggle.click();
      await click("Withdraw consent");
      await button(p, "Allow learning").waitFor();
      assert.ok(!(await api(p, "profile")).learning_consent);
      await click("Delete profile");
      await click("Confirm deletion");
      await button(p, "Skip for now").waitFor();
      await api(p, "profile", undefined, 404);
      log("consent withdrawn and synthetic profile deleted");
    }
  } else if (process.env.HOSTED_CAROUSEL === "1") {
    await p.goto("/express");
    await p
      .getByLabel("Your words", { exact: true })
      .fill("I planted a mango tree. My family helped me water it.");
    await click("Mark as reviewed");
    await click("Carousel");
    const response = p.waitForResponse(
      (r) => r.url().endsWith("/drafts") && r.status() === 202,
    );
    await click("Generate carousel");
    const id = (await (await response).json()).project_id;
    await p.getByLabel("Slide 2", { exact: true }).waitFor({ timeout: 45000 });
    log("carousel generated");
    await p.goto("/projects/" + id + "/studio");
    await approve(1);
    await click("Render carousel PNGs");
    await p.getByText(/Verified Slide 2/).waitFor({ timeout: 45000 });
    const outs = (await api(p, "projects/" + id + "/outputs")).outputs;
    for (const [i, o] of outs.entries()) {
      assert.equal(o.slide_index, i + 1);
      const card = p
        .locator("article")
        .filter({ hasText: "Verified Slide " + o.slide_index + " · PNG" })
        .last();
      await button(card, "Approve this export").click();
      const event = p.waitForEvent("download");
      await button(card, "Download PNG").click();
      const png = readFileSync(await (await event).path());
      assert.equal(png.subarray(1, 4).toString(), "PNG");
      assert.equal(png.readUInt32BE(16), 1080);
      await button(card, "Revoke export approval").click();
      await button(card, "Approve this export").waitFor();
    }
    log("ordered PNG downloads passed");
  } else if (process.env.HOSTED_STORY === "1") {
    if (!(await api(p, "projects")).items.some((i) => i.mode === "discover"))
      await create("discover");
    await p.goto("/discover");
    await click("Record voice");
    await p.waitForTimeout(7200);
    await click("Stop recording");
    await p.getByText(/Review your voice turn/).waitFor();
    await click("Send");
    await p
      .getByText("Interview reply saved.", { exact: true })
      .waitFor({ timeout: 60000 });
    log("live voice interview");
    await p.getByRole("tab", { name: /Idea Bank/ }).click();
    const title = "Garden " + crypto.randomUUID().slice(0, 6);
    await p.locator("#new-idea-title").fill(title);
    await p
      .locator("#new-idea-story")
      .fill("Last Sunday I planted a mango tree with my family in the garden.");
    await click("Save idea");
    await p.getByText(title, { exact: true }).first().waitFor();
    await p.goto("/express");
    await click("Use a saved idea");
    await p.getByLabel("Saved story").selectOption({ label: title });
    await click("Use this reviewed story");
    await click("Generate post");
    await p
      .getByLabel("Edit post", { exact: true })
      .waitFor({ timeout: 45000 });
    log("Idea Bank through Express draft");
  } else {
    const shield = await create("express");
    await p.goto("/projects/" + shield.id + "/studio");
    const editor = p.getByLabel("Draft text");
    await editor.fill("Contact synthetic@example.invalid");
    await click("Save revision");
    await click("Scan for personal details");
    await p.getByLabel("Decision").selectOption("custom");
    await p.getByLabel("Replacement", { exact: true }).fill("Sky");
    await click("Save redacted revision");
    await p.getByText("Saved · v2", { exact: true }).first().waitFor();
    assert.ok((await editor.inputValue()) === "Contact Sky");
    await approve(2);
    await p.reload();
    await click("Revoke content approval");
    await p.getByText("Draft · reviewed", { exact: true }).waitFor();
    log("Identity Shield passed");
    const project = await create("perform");
    const base = "projects/" + project.id;
    await api(q, base, undefined, 404);
    log("ownership passed");
    await p.goto("/perform");
    await p.getByLabel("Destination project").selectOption(project.id);
    await p
      .locator("input[type=file]")
      .setInputFiles("apps/api/app/media/fixtures/en.wav");
    const upload = p.waitForResponse(
      (r) => r.url().endsWith("/assets") && r.status() === 201,
    );
    await click("Upload originals");
    const asset = (await (await upload).json()).id;
    await api(q, "assets/" + asset + "/preview", undefined, 404);
    log("media denial passed");
    await click("Process preview");
    await button(p, "Compare original track").waitFor({ timeout: 45000 });
    await click("Add cue at playhead");
    await p.getByLabel("end_ms").fill("500");
    await p.getByLabel("text", { exact: true }).fill("Hello");
    await click("Save reviewed mix to Studio");
    await approve(1);
    await click("Render performance MP4");
    await click("Preview video");
    await p.locator("video").evaluate(async (v) => {
      v.muted = true;
      await v.play();
      v.pause();
    });
    const out = (await api(p, base + "/outputs")).outputs[0];
    const url =
      "assets/" +
      out.asset_id +
      "/download?revision_id=" +
      (await api(p, base)).head_revision_id;
    await api(p, url, undefined, 403);
    await click("Approve this export");
    const download = p.waitForEvent("download");
    await click("Download MP4");
    assert.equal(await (await download).failure(), null);
    await api(q, url, undefined, 404);
    await api(q, "assets/" + out.asset_id + "/preview", undefined, 404);
    await api(q, base + "/outputs", undefined, 404);
    await click("Revoke export approval");
    await button(p, "Approve this export").waitFor();
    await api(p, url, undefined, 403);
    log("Perform, preview, download, foreign denial and revocation passed");
    const script = await create("express");
    const studio = "/projects/" + script.id + "/studio";
    await p.goto(studio);
    await p.getByLabel("Message Director").fill("Help me");
    await click("Send message");
    await p.waitForFunction(() =>
      Array.from(document.querySelectorAll("p")).some(
        (el) => el.dir === "auto" && el.textContent.includes("?"),
      ),
    );
    assert.equal(await button(p, "Confirm and run").count(), 0);
    log("clarification without execution passed");
    await p
      .getByLabel("Message Director")
      .fill(
        "Draft a short English post about planting a mango tree with my family last Sunday.",
      );
    await click("Send message");
    await click("Confirm and run");
    await click("Review in editor");
    await click("Save revision");
    await approve(1);
    log("Director proposal, execution, save and privacy passed");
    async function multi() {
      await p.goto("/discover");
      await p.getByRole("tab", { name: /Multilingual/ }).click();
      const select = p.getByLabel("Script project");
      if ((await select.inputValue()) !== script.id)
        await select.selectOption(script.id);
    }
    await multi();
    await click("Translate approved script");
    await p
      .getByText(/Translation saved as/)
      .first()
      .waitFor();
    await p.goto(studio);
    await approve(2);
    log("translation and reapproval passed");
    await multi();
    await click("Generate narration preview");
    await p
      .getByText(/Private narration is ready/)
      .first()
      .waitFor();
    await p.goto(studio);
    await click("Faceless reel");
    await p.getByLabel("I reviewed this narration and caption timing").check();
    await click("Render MP4");
    await click("Preview video");
    await p.locator("video").evaluate(async (v) => {
      v.muted = true;
      await v.play();
      v.pause();
    });
    await click("Approve this export");
    const reel = p.waitForEvent("download");
    await click("Download MP4");
    assert.equal(await (await reel).failure(), null);
    await click("Revoke export approval");
    await button(p, "Approve this export").waitFor();
    log("narration and faceless download passed");
  }
  await logout(q);
  await logout(p);
  log("both logged out");
} catch (e) {
  console.error(
    "FAIL",
    stage,
    e.name,
    e.message.match(/^status [0-9]+$/)?.[0],
    e.stack.match(/hosted.mjs:\d+/g),
  );
  process.exitCode = 1;
} finally {
  await browser.close();
}
