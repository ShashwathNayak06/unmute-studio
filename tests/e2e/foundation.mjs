// DEV FIXTURE: simulated Supabase only. Project requests go to local FastAPI/Postgres.
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { spawn } from "node:child_process";
import { generateKeyPairSync, randomUUID, sign } from "node:crypto";
import assert from "node:assert/strict";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";
const { chromium } = createRequire(
  new URL("../../apps/web/package.json", import.meta.url),
)("playwright");
const cwd = fileURLToPath(new URL("../../", import.meta.url));
const site = "http://127.0.0.1:3014",
  api = "http://127.0.0.1:8014/api/v1";
const issuer = "https://fixture.invalid/auth/v1";
const { publicKey, privateKey } = generateKeyPairSync("ec", {
  namedCurve: "prime256v1",
});
const env = {
  ...process.env,
  PYTHONPATH: "apps/api:scripts",
  APP_ENV: "test",
  SUPABASE_JWT_ISSUER: issuer,
  SUPABASE_JWKS_URL: issuer + "/.well-known/jwks.json",
  SUPABASE_JWT_AUDIENCE: "authenticated",
  WEB_ORIGIN: site,
  FIXTURE_PUBLIC_KEY: JSON.stringify(publicKey.export({ format: "jwk" })),
  NEXT_PUBLIC_API_URL: api,
  NEXT_PUBLIC_SUPABASE_URL: "https://fixture.invalid",
  NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: "fixture-public",
};
const user = {
  id: randomUUID(),
  email: "ananya@example.invalid",
  role: "authenticated",
  aud: "authenticated",
  user_metadata: {},
  app_metadata: {},
};
function encode(data) {
  return Buffer.from(JSON.stringify(data)).toString("base64url");
}
const body =
  encode({ alg: "ES256", typ: "JWT" }) +
  "." +
  encode({
    sub: user.id,
    exp: Math.floor(Date.now() / 1000) + 3600,
    iss: issuer,
    email: user.email,
    role: user.role,
    aud: user.aud,
  });
const token =
  body +
  "." +
  sign("sha256", Buffer.from(body), {
    key: privateKey,
    dsaEncoding: "ieee-p1363",
  }).toString("base64url");
const session = {
  user,
  access_token: token,
  refresh_token: "fixture",
  token_type: "bearer",
  expires_in: 3600,
};
const server = spawn(".venv/bin/python", ["tests/e2e/fixture_api.py"], {
  cwd,
  env,
  stdio: "inherit",
});
const mediaWorker = spawn(
  ".venv/bin/celery",
  [
    "-A",
    "app.tasks.worker:celery_app",
    "worker",
    "-Q",
    "media",
    "--concurrency=1",
    "-l",
    "WARNING",
  ],
  { cwd, env, stdio: "ignore" },
);
const fixtureWorker = spawn(
  ".venv/bin/python",
  ["scripts/director_fixture.py", "worker"],
  { cwd, env, stdio: "ignore" },
);
const web = spawn(
  process.execPath,
  [
    "node_modules/next/dist/bin/next",
    "dev",
    "--webpack",
    "--hostname",
    "127.0.0.1",
    "--port",
    "3014",
  ],
  { cwd: cwd + "apps/web", env, stdio: "ignore" },
);
let browser;
async function ready(url, proc) {
  for (let i = 0; i < 80; i++) {
    if (proc.exitCode !== null)
      throw Error(
        "Fixture server unavailable. Stop any existing Next dev server.",
      );
    try {
      if ((await fetch(url)).ok) return;
    } catch {}
    await sleep(300);
  }
  throw Error("Fixture services not ready");
}
try {
  await Promise.all([
    ready(api + "/health/ready", server),
    ready(site + "/login", web),
  ]);
  browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH,
  });
  const page = await browser.newPage({
    baseURL: site,
    viewport: { width: 1366, height: 900 },
  });
  page.setDefaultTimeout(8000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.name));
  let signup = false,
    reset = false,
    updated = false;
  await page.route("**/*", async (route) => {
    const req = route.request(),
      url = new URL(req.url());
    if (url.origin === site || url.origin === "http://127.0.0.1:8014")
      return route.continue();
    if (!req.url().startsWith(issuer + "/")) return route.abort();
    const response = (json, status = 200) => route.fulfill({ json, status });
    if (process.env.UM_SHOTS) console.log("Fixture auth", url.pathname);
    if (url.pathname.endsWith("/signup")) {
      signup = true;
      return response(user);
    }
    if (url.pathname.endsWith("/recover")) {
      reset = true;
      return response({});
    }
    if (url.pathname.endsWith("/user")) {
      if (req.method() === "PUT") updated = true;
      return response(user);
    }
    if (url.pathname.endsWith("/token"))
      return req.postDataJSON().password === "invalid!"
        ? response(
            {
              code: 400,
              error_code: "invalid_credentials",
              msg: "bad credentials",
            },
            400,
          )
        : response(session);
    if (url.pathname.endsWith("/logout")) return route.fulfill({ status: 204 });
    return route.abort();
  });
  const button = (name) => page.getByRole("button", { name, exact: true });
  const link = (name) => page.getByRole("link", { name, exact: true });
  const visible = (text) =>
    page.getByText(text, { exact: true }).first().waitFor();
  const email = () => page.locator("[name=email]").fill(user.email);
  const password = (value = "synthetic-passphrase") =>
    page.locator("[name=password]").fill(value);
  const shot = async (name) => {
    if (process.env.UM_SHOTS)
      await page.screenshot({ path: "/tmp/unmute-" + name + ".png" });
  };
  await page.goto("/projects");
  await page.waitForURL("/login");
  await button("Sign in").waitFor();
  await shot("login");
  await link("Create account").click();
  await page.waitForURL("/register");
  await button("Create account").waitFor();
  await email();
  await password();
  await button("Create account").click();
  await visible("Check your email");
  assert(signup);
  await link("Back to sign in").click();
  await page.waitForURL("/login");
  await button("Sign in").waitFor();
  await link("Forgot password?").click();
  await page.waitForURL("/forgot-password");
  await button("Send reset link").waitFor();
  await email();
  await button("Send reset link").click();
  await visible("Check your email");
  assert(reset);
  await link("Back to sign in").click();
  await page.waitForURL("/login");
  await button("Sign in").waitFor();
  await email();
  await password("invalid!");
  await button("Sign in").click();
  await visible("The email or password is incorrect.");
  await password();
  await button("Sign in").click();
  await page.waitForURL("/");
  await visible("Your first project starts here");
  await page.reload();
  await visible("Welcome, Ananya");
  await visible("API · Connected");
  await shot("home");
  console.log(
    "PASS protected redirect, registration, recovery request, login errors and persistence",
  );
  for (const name of ["Express", "Perform", "Discover"]) {
    await page.getByRole("navigation").getByText(name, { exact: true }).click();
    await page.waitForURL("/" + name.toLowerCase());
    await page.getByRole("heading", { name, exact: true }).first().waitFor();
    await page
      .getByRole("navigation")
      .getByText("Dashboard", { exact: true })
      .click();
  }
  await button("New project").click();
  await page.getByLabel("Project title").fill("DEV FIXTURE");
  await page.locator("select[name=mode]").selectOption("perform");
  await button("Create project").click();
  await visible("Project workspace");
  const workspace = page.url();
  await button("Edit details").click();
  await page.getByLabel("Project title").fill("Morning sessions");
  await page.locator("[name=language]").fill("kn-IN");
  await button("Save changes").click();
  await visible("Morning sessions");
  await visible("kn-IN");
  const draft = page.getByLabel("Draft text");
  await visible("New draft");
  const firstText = "DEV FIXTURE · ನಮಸ್ಕಾರ";
  await draft.fill(firstText);
  await visible("Unsaved changes");
  await button("Save revision").click();
  await visible("Saved · v1");
  await page.reload();
  await visible("Saved · v1");
  assert.equal(await draft.inputValue(), firstText);
  const revisions =
    api +
    "/projects/" +
    new URL(workspace).pathname.split("/")[2] +
    "/revisions";
  const headers = {
    Authorization: "Bearer " + token,
    "Content-Type": "application/json",
  };
  const [first] = (await (await fetch(revisions, { headers })).json()).items;
  await draft.fill("DEV FIXTURE · local");
  const concurrent = await fetch(revisions, {
    method: "POST",
    headers,
    body: JSON.stringify({
      parent_id: first.id,
      draft: { ...first.draft, body: { text: "DEV FIXTURE · remote" } },
    }),
  });
  assert.equal(concurrent.status, 201);
  await button("Save revision").click();
  await visible("A newer version was saved");
  await visible("DEV FIXTURE · remote");
  assert.equal(await draft.inputValue(), "DEV FIXTURE · local");
  await button("Keep my text").click();
  await button("Save revision").click();
  await visible("Saved · v3");
  await button("Preview version 1").click();
  await visible("Preview v1");
  await visible(firstText);
  await button("Restore as new").click();
  await visible("Saved · v4");
  assert.equal(await draft.inputValue(), firstText);
  await page.setViewportSize({ width: 375, height: 812 });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  page.once("dialog", (dialog) => dialog.accept());
  await button("Clear draft").click();
  await visible("Saved · v5");
  assert.equal(await draft.inputValue(), "");
  await button("Preview version 4").click();
  await button("Restore as new").click();
  await visible("Saved · v6");
  await draft.fill("DEV FIXTURE · retry");
  await page.route(
    revisions,
    (route) =>
      route.fulfill({ status: 503, json: { error: { code: "unavailable" } } }),
    { times: 1 },
  );
  await button("Save revision").click();
  await page
    .getByText("Could not confirm this change.", { exact: false })
    .waitFor();
  assert.equal(await draft.inputValue(), "DEV FIXTURE · retry");
  await button("Save revision").click();
  await visible("Saved · v7");
  await visible("DEV FIXTURE · No live AI");
  const chat = page.getByLabel("Message Director");
  await chat.fill("DEV FIXTURE · my story");
  await button("Send message").click();
  await button("Confirm and run").waitFor();
  await page.reload();
  await visible("DEV FIXTURE · my story");
  await button("Confirm and run").click();
  await button("Review in editor").waitFor();
  assert.equal(await draft.inputValue(), "DEV FIXTURE · retry");
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await draft.fill("local changes");
  assert(await button("Review in editor").isDisabled());
  await button("Discard edits").click();
  await button("Review in editor").click();
  await visible("Unsaved changes");
  assert((await draft.inputValue()).includes("DEV FIXTURE · sample post"));
  await button("Save revision").click();
  await visible("Saved · v8");
  await visible("Earlier version · preview only");
  await chat.fill("DEV FIXTURE · cancel");
  await button("Send message").click();
  await button("Confirm and run").click();
  await button("Cancel job").click();
  await visible("Cancelled");
  await page.reload();
  await visible("Cancelled");
  await visible("Saved · v8");
  console.log(
    "PASS mobile Director fixture, plan confirmation, review, manual save, cancellation and reload",
  );
  await draft.fill("🪶 Reach dev@example.invalid");
  await button("Save revision").click();
  await visible("Saved · v9");
  await button("Scan for personal details").click();
  await page.getByLabel("Decision").selectOption("custom");
  await page.getByLabel("Replacement", { exact: true }).fill("Sky");
  await visible("🪶 Reach Sky");
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await button("Save redacted revision").click();
  await visible("Saved · v10");
  assert.equal(await draft.inputValue(), "🪶 Reach Sky");
  await button("Scan for personal details").click();
  await button("Complete review").click();
  await button("Approve content · v10").press("Enter");
  await visible("Content approved · v10");
  await page.reload();
  await visible("Content approved · v10");
  await button("Revoke content approval").click();
  await visible("Draft · reviewed");
  console.log(
    "PASS mobile privacy preview, immutable redaction, explicit approval, reload and revoke",
  );
  await draft.fill("ನನ್ನ ಕಥೆ ಇಂದು ಆರಂಭವಾಗುತ್ತದೆ.");
  await button("Save revision").click();
  await visible("Saved · v11");
  await button("Scan for personal details").click();
  await button("Complete review").click();
  await button("Approve content · v11").click();
  await button("Faceless reel").click();
  await page.getByLabel("I reviewed this narration and caption timing").check();
  await button("Render MP4").click();
  await button("Cancel task").first().waitFor();
  await page.reload();
  await button("Preview video").click({ timeout: 45000 });
  await page.waitForFunction(
    () => document.querySelector("video")?.readyState >= 2,
  );
  const playback = await page.locator("video").evaluate(async (v) => {
    v.muted = true;
    await v.play();
    await new Promise((r) => setTimeout(r, 400));
    v.pause();
    return [v.videoWidth, v.videoHeight, v.currentTime];
  });
  assert(playback[2] > 0);
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await button("Approve this export").click();
  const downloading = page.waitForEvent("download");
  await button("Download MP4").click();
  const download = await downloading;
  assert.equal(await download.failure(), null);
  assert(download.suggestedFilename().endsWith(".mp4"));
  const bytes = await readFile(await download.path());
  const full = await page.evaluate(async (b64) => {
    const v = document.createElement("video");
    v.src = "data:video/mp4;base64," + b64;
    v.muted = true;
    await v.play();
    await new Promise((r) => setTimeout(r, 450));
    v.pause();
    return [v.videoWidth, v.videoHeight, v.currentTime];
  }, bytes.toString("base64"));
  assert(full[0] === 1080 && full[1] === 1920 && full[2] > 0);
  console.log("PASS full downloaded video playback", full);
  await button("Revoke export approval").click();
  await button("Approve this export").waitFor();
  console.log(
    "PASS Kannada mobile render, job reload, preview playback, consent, download and revoke",
    playback,
  );
  await page.setViewportSize({ width: 1366, height: 900 });
  console.log(
    "PASS draft persistence, stale comparison, explicit retry, preview, restore and mobile clear",
  );
  await link("Choose another project").click();
  await link("Resume Morning sessions").click();
  await page.waitForURL(workspace);
  await link("Dashboard").click();
  await link("Resume Morning sessions").waitFor();
  await shot("dashboard");
  await page.getByLabel("Search projects").fill("missing");
  await visible("No matching projects");
  await button("Clear filters").click();
  await page.getByLabel("Status filter").selectOption("draft");
  await page.getByLabel("Mode filter").selectOption("perform");
  await button("Archive Morning sessions").click();
  await button("Archive project").click();
  await visible("Your first project starts here");
  await page.getByLabel("Status filter").selectOption("archived");
  await button("Restore Morning sessions").click();
  await button("Restore project").click();
  await visible("Your archive is empty");
  await button("See active projects").click();
  await link("Resume Morning sessions").waitFor();
  console.log(
    "PASS mode navigation, create, edit, studio resume, filters, archive and restore",
  );
  await page.setViewportSize({ width: 375, height: 812 });
  await shot("mobile");
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await button("Open menu").click();
  await page.getByRole("dialog").getByText("Projects", { exact: true }).click();
  await page.waitForURL("/projects");
  await button("Archive Morning sessions").click();
  await button("Archive project").click();
  await visible("Your first project starts here");
  await page.goto("/perform");
  await page
    .locator('input[type="file"]')
    .setInputFiles("apps/api/app/media/fixtures/en.wav");
  await button("Upload originals").click();
  await button("Process preview").click();
  await button("Compare original track").waitFor({ timeout: 45000 });
  await page.locator("video").evaluate(async (v) => {
    v.muted = true;
    await v.play();
    v.pause();
  });
  await button("Add cue at playhead").click();
  await page.getByLabel("end_ms").fill("500");
  await page.getByLabel("text", { exact: true }).fill("Hello");
  await button("Save reviewed mix to Studio").click();
  await button("Scan for personal details").click();
  await button("Complete review").click();
  await button("Approve content · v1").click();
  await button("Render performance MP4").click();
  await button("Preview video").click({ timeout: 45000 });
  await page.locator("video").evaluate(async (v) => {
    v.muted = true;
    await v.play();
    v.pause();
  });
  await button("Approve this export").click();
  const performanceDownload = page.waitForEvent("download");
  await button("Download MP4").click();
  assert.equal(await (await performanceDownload).failure(), null);
  console.log(
    "PASS Perform mobile upload, worker preview playback, caption edit, approval, render, review and MP4 download",
  );
  const mixId = new URL(page.url()).pathname.split("/")[2];
  assert.equal(
    (await fetch(api + "/projects/" + mixId, { headers, method: "DELETE" }))
      .status,
    204,
  );
  await page.goto(workspace);
  await page
    .getByRole("alert")
    .filter({ hasText: "Project unavailable" })
    .waitFor();
  await page.getByLabel("Profile menu").click();
  await button("Sign out").click();
  await page.waitForURL("/login");
  await button("Sign in").waitFor();
  await page.goto("/studio");
  await page.waitForURL("/login");
  await button("Sign in").waitFor();
  await page.goto(
    "/reset-password#access_token=" +
      token +
      "&refresh_token=fixture&expires_in=3600&token_type=bearer&type=recovery",
  );
  await password();
  await button("Save password").click();
  await page.waitForURL("/");
  assert(updated);
  await visible("Your first project starts here");
  await page.route(
    api + "/projects?**",
    (route) => route.fulfill({ status: 503, json: {} }),
    { times: 1 },
  );
  await button("Refresh projects").click();
  await button("Try again").click();
  await visible("Your first project starts here");
  await page.route(api + "/projects?**", (route) =>
    route.fulfill({ status: 401, json: {} }),
  );
  await button("Refresh projects").click();
  await visible("Your session expired or access was denied.");
  console.log("PASS API retry and expired session gate");

  assert.deepEqual(errors, []);
  console.log(
    "PASS mobile, project denial, logout, protected re-entry and password update",
  );
} finally {
  await browser?.close();
  mediaWorker.kill();
  fixtureWorker.kill();
  web.kill();
  server.kill();
}
