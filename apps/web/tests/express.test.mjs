// DEV FIXTURE. Script the private HTTP boundary without credentials or network access.
import test from "node:test";
import assert from "node:assert/strict";
import { transcription } from "../src/features/express/transcription.ts";
const project = crypto.randomUUID(),
  asset = crypto.randomUUID(),
  id = crypto.randomUUID(),
  message = crypto.randomUUID();
const clip = new Blob(["fixture"], { type: "audio/webm" });
const base = "/projects/" + project;
const job = {
  id,
  project_id: project,
  operation: "transcribe",
  status: "queued",
};
const success = {
  ...job,
  status: "succeeded",
  result: { message_ids: [message] },
};
const page = {
  items: [
    { id: crypto.randomUUID(), text: "unrelated", role: "user" },
    { id: message, text: "नमस्ते", role: "user" },
  ],
};
function fixture(responses, state = "ready") {
  const calls = [];
  const operation = transcription(
    async (path, options) => {
      calls.push({ path, ...options });
      if (path === "/projects") return { id: project, mode: "express" };
      if (path === base + "/assets")
        return { id: asset, project_id: project, kind: "original", state };
      const next = responses.shift();
      assert.ok(next, "Unexpected request");
      if (next instanceof Error) throw next;
      return typeof next === "function" ? next() : next;
    },
    clip,
    "hi-IN",
  );
  return {
    calls,
    run: (controller = new AbortController()) =>
      operation.run(controller.signal, () => {}),
  };
}

test("pending audio is inspected before the transcript job and only its user message is used", async () => {
  const { run, calls } = fixture(
    [
      { ...success, operation: "inspect", id: crypto.randomUUID() },
      job,
      success,
      page,
    ],
    "pending",
  );
  assert.equal(await run(), "नमस्ते");
  assert.deepEqual(
    calls.map((c) => c.path),
    [
      "/projects",
      base + "/assets",
      base + "/jobs",
      base + "/transcripts",
      "/jobs/" + id,
      base + "/messages?limit=100",
    ],
  );
  assert.equal(calls[1].body.get("file").size, clip.size);
  assert.deepEqual(JSON.parse(calls[2].body), {
    operation: "inspect",
    asset_id: asset,
  });
  assert.deepEqual(JSON.parse(calls[3].body), {
    asset_id: asset,
    language: "hi-IN",
  });
  assert.notEqual(
    calls[2].headers["Idempotency-Key"],
    calls[3].headers["Idempotency-Key"],
  );
});

test("ambiguous submission retries the same key without reuploading", async () => {
  const { run, calls } = fixture([new Error("offline"), success, page]);
  await assert.rejects(run(), /offline/);
  assert.equal(await run(), "नमस्ते");
  assert.deepEqual(calls[2].headers, calls[3].headers);
  assert.equal(calls.filter((c) => c.path.endsWith("/assets")).length, 1);
});

test("cancellation during submission cancels the returned job once", async () => {
  const controller = new AbortController();
  const { run, calls } = fixture([
    () => {
      controller.abort();
      return job;
    },
    { ...job, status: "cancelled" },
  ]);
  await assert.rejects(run(controller), { name: "AbortError" });
  assert.equal(calls.at(-1).path, "/jobs/" + id + "/cancel");
  assert.equal(calls.length, 4);
});

for (const [name, response, error] of [
  [
    "foreign project",
    { ...success, project_id: crypto.randomUUID() },
    /invalid_response/,
  ],
  [
    "failed",
    { ...job, status: "failed", error: { code: "empty_speech" } },
    /empty_speech/,
  ],
  ["cancelled", { ...job, status: "cancelled" }, /cancelled/],
  ["missing result", { ...job, status: "succeeded" }, /invalid_response/],
  [
    "unexpected operation",
    { ...success, operation: "ping" },
    /invalid_response/,
  ],
]) {
  test(name + " stops before fetching messages", async () => {
    const { run, calls } = fixture([response]);
    await assert.rejects(run(), error);
    assert.equal(calls.length, 3);
  });
}
test("a reply cannot replace the creator's transcript", async () => {
  const { run } = fixture([
    success,
    { items: [{ id: message, role: "assistant", text: "wrong" }] },
  ]);
  await assert.rejects(run(), /invalid_response/);
});
