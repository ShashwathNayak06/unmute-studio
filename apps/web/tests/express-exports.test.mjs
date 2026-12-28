// DEV FIXTURE. In-memory Core protocol, no authenticated network calls.
import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { coreExports } from "../src/features/express/exports.ts";

const uuid = () => crypto.randomUUID();
function fixture(count = 2) {
  const project = uuid(),
    revision = uuid(),
    job = uuid();
  const file = count
    ? Buffer.from("89504e470d0a1a0a0000000d494844520000043800000438", "hex")
    : Buffer.from("ನನ್ನ ಕಥೆ");
  const ws = {
    revision_id: revision,
    approval_id: uuid(),
    outputs: Array.from({ length: count || 1 }, (_, i) => ({
      id: uuid(),
      asset_id: uuid(),
      job_id: job,
      revision_id: revision,
      format: count ? "carousel" : "text",
      fixture: false,
      size_bytes: file.length,
      sha256: createHash("sha256").update(file).digest("hex"),
      consent_id: null,
      ...(count ? { slide_index: count - i } : {}),
    })),
  };
  const calls = [];
  const controller = new AbortController();
  const api = async (path, opts, binary) => {
    const body = opts.body && JSON.parse(opts.body);
    calls.push({ path, body, headers: opts.headers, binary });
    if (path === "/projects/" + project + "/outputs")
      return structuredClone(ws);
    if (path === "/projects/" + project + "/jobs") return { id: job };
    if (path === "/revisions/" + revision + "/approve-export") {
      const o = ws.outputs.find((v) => v.id === body.output_id);
      assert.deepEqual(body.asset_ids, [o.asset_id]);
      assert.equal(body.sha256, o.sha256);
      o.consent_id = body.confirm ? uuid() : null;
      return;
    }
    assert(binary && path.endsWith("/download?revision_id=" + revision));
    return new Blob([file], {
      type: count ? "image/png" : "text/plain; charset=utf-8",
    });
  };
  return {
    ws,
    calls,
    file,
    controller,
    client: coreExports(api, project, revision, count, controller.signal),
  };
}
for (const n of [0, 2]) {
  test(
    "verify, explicitly authorize, download and revoke " + (n ? "PNG" : "text"),
    async () => {
      const { client, calls } = fixture(n);
      const [first] = await client.refresh();
      if (n) assert.equal(first.slide_index, 1);
      await assert.rejects(client.download(first));
      assert(!calls.some((c) => c.binary));
      const [approved] = await client.consent(first);
      assert.equal(
        (await client.download(approved)).name,
        n ? "slide-01.png" : "unmute.txt",
      );
      await client.consent(approved);
      await assert.rejects(client.download(approved));
      assert.equal(calls.filter((c) => c.binary).length, 1);
    },
  );
}
test("request only an approved saved revision and reuse retry key", async () => {
  const { ws, calls, client } = fixture();
  ws.outputs = [];
  await client.prepare();
  await client.prepare();
  const jobs = calls.filter((c) => c.body);
  assert.equal(
    jobs[0].headers["Idempotency-Key"],
    jobs[1].headers["Idempotency-Key"],
  );
  assert.deepEqual(jobs[0].body, {
    operation: "render",
    format: "carousel",
    approval_id: ws.approval_id,
    revision_id: ws.revision_id,
    aspect_ratio: "1:1",
    template_id: "minimal",
  });
  ws.approval_id = null;
  await assert.rejects(client.prepare(), /approval_required/);
  ws.revision_id = uuid();
  await assert.rejects(client.prepare(), /stale_revision/);
  assert.equal(calls.filter((c) => c.body).length, 2);
});
test("reject incomplete, mixed, unsafe and duplicated outputs", async () => {
  for (const patch of [
    { slide_index: 1 },
    { job_id: uuid() },
    { fixture: true },
    { asset_id: "../private" },
    { sha256: "bad" },
    { revision_id: uuid() },
  ]) {
    const { ws, client } = fixture();
    Object.assign(ws.outputs[0], patch);
    await assert.rejects(client.refresh(), /invalid_output/);
  }
});
test("require renewed review if the approval changes", async () => {
  const { ws, client, calls } = fixture();
  const [row] = await client.refresh();
  ws.approval_id = uuid();
  await assert.rejects(client.consent(row), /invalid_output/);
  assert(!calls.some((c) => c.body));
});
test("reject tampering and cancelled requests", async () => {
  const { client, file, controller } = fixture();
  const [first] = await client.refresh();
  const [approved] = await client.consent(first);
  file[0] = 0;
  await assert.rejects(client.download(approved), /invalid_output/);
  controller.abort();
  await assert.rejects(client.download(approved), { name: "AbortError" });
});
