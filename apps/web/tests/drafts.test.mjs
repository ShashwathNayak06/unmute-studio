// DEV FIXTURE. Protocol simulation only.
import test from "node:test";
import assert from "node:assert/strict";
import { draftSession } from "../src/features/express/drafts.ts";
import { warnings } from "../src/features/express/authenticity.ts";

const project = crypto.randomUUID(),
  jobId = crypto.randomUUID(),
  revisionId = crypto.randomUUID();
const source = "ನಾನು read 3 books.";
const language = "kn-IN";
const job = {
  operation: "express",
  project_id: project,
  id: jobId,
  status: "running",
};
const done = {
  ...job,
  status: "succeeded",
  result: { revision_id: revisionId, flags: [] },
};
const row = {
  project_id: project,
  id: revisionId,
  parent_id: null,
  draft: { format: "post", language, body: { text: source }, asset_ids: [] },
};
function fixture(replies, wait = async () => {}) {
  const calls = [];
  const api = async (path, options) => {
    calls.push({ path, ...options });
    if (path === "/projects") return { id: project, mode: "express" };
    const reply = replies.shift();
    if (reply instanceof Error) throw reply;
    assert.ok(reply, "unexpected request");
    return reply;
  };
  const session = draftSession(api, wait);
  const generate = (parent = null, controller = new AbortController()) =>
    session.generate(source, language, parent, controller.signal, () => {});
  return { calls, session, generate };
}
test("posts corrected text without a profile and edits against the returned revision", async () => {
  const second = {
    ...row,
    id: crypto.randomUUID(),
    parent_id: revisionId,
    draft: { ...row.draft, body: { text: "edit" } },
  };
  const { calls, generate, session } = fixture([job, done, row, second]);
  const first = await generate();
  assert.equal(first.text, source);
  assert.deepEqual(JSON.parse(calls[1].body), {
    turn: { text: source, language, base_revision_id: null },
    format: "post",
    language,
  });
  assert.equal(calls[2].path, "/jobs/" + jobId);
  assert.equal((await session.save(first, "edit")).id, second.id);
  assert.deepEqual(JSON.parse(calls.at(-1).body), {
    parent_id: revisionId,
    draft: second.draft,
  });
});
test("stale parent rejected and current revision fetched explicitly", async () => {
  const { session, generate, calls } = fixture([done, row, row]);
  const parent = crypto.randomUUID();
  await assert.rejects(generate(parent), /stale_revision/);
  assert.equal(JSON.parse(calls[1].body).turn.base_revision_id, parent);
  assert.equal((await session.current()).text, source);
  assert.equal(calls.at(-1).path, "/projects/" + project + "/drafts/current");
});
test("ambiguous submission reuses key and interrupted polls resume by job ID", async () => {
  const { calls, generate } = fixture([
    new Error("offline"),
    job,
    new Error("offline"),
    done,
    row,
  ]);
  await assert.rejects(generate(), /offline/);
  await assert.rejects(generate(), /offline/);
  assert.equal((await generate()).id, revisionId);
  assert.equal(
    calls[1].headers["Idempotency-Key"],
    calls[2].headers["Idempotency-Key"],
  );
  assert.equal(calls[3].path, calls[4].path);
});
test("cancel stops polling and never reads a revision", async () => {
  const controller = new AbortController();
  const { calls, generate } = fixture(
    [job, { ...job, status: "cancelled" }],
    async () => controller.abort(),
  );
  await assert.rejects(generate(null, controller), /cancelled/);
  assert.equal(calls.at(-1).path, "/jobs/" + jobId + "/cancel");
  assert.equal(calls.length, 3);
});
for (const [name, replies, reason] of [
  [
    "foreign project",
    [{ ...job, project_id: crypto.randomUUID() }],
    /invalid_response/,
  ],
  [
    "failed",
    [{ ...job, status: "failed", error: { code: "provider_timeout" } }],
    /provider_timeout/,
  ],
  ["cancelled", [{ ...job, status: "cancelled" }], /cancelled/],
  [
    "unsafe revision ID",
    [{ ...done, result: { revision_id: "../me" } }],
    /invalid_response/,
  ],
  [
    "foreign revision",
    [done, { ...row, project_id: crypto.randomUUID() }],
    /invalid_response/,
  ],
  [
    "wrong format",
    [done, { ...row, draft: { ...row.draft, format: "faceless" } }],
    /invalid_response/,
  ],
  [
    "invented flag operation",
    [
      {
        ...done,
        result: { revision_id: revisionId, flags: [{ kind: "publish" }] },
      },
      row,
    ],
    /invalid_response/,
  ],
]) {
  test(name + " cannot become a draft", async () => {
    await assert.rejects(fixture(replies).generate(), reason);
  });
}
test("voice corrections reuse the inspected project without uploading audio again", async () => {
  const { session, calls } = fixture([done, row]);
  await session.generate(
    source,
    language,
    null,
    new AbortController().signal,
    () => {},
    project,
  );
  assert.equal(calls[0].path, "/projects/" + project + "/drafts");
  assert.equal(calls.length, 2);
});

test("native digits, native name cues and changed qualifiers", () => {
  assert.deepEqual(warnings("मैंने ३ books पढ़ीं।", "मैंने 3 books पढ़ीं।"), []);
  assert(
    warnings("ನನ್ನ ಹೆಸರು ಆಶಾ", "ನನ್ನ ಹೆಸರು ಮೀರಾ").some(
      (flag) => flag.excerpt === "ಮೀರಾ",
    ),
  );
  assert(
    warnings("I won nothing.", "I won.").some((flag) =>
      flag.suggestion.includes("first-person"),
    ),
  );
});

test("live edits identify unsupported facts, retaining exact excerpts", () => {
  const input = "I read 12 books.";
  const post = "I met Alice on 5 May 2025 and won 2 awards.";
  const flags = warnings(input, post);
  for (const detail of ["name", "number", "date", "first-person claim"]) {
    assert(
      flags.some(
        (f) => f.suggestion.includes(detail) && post.includes(f.excerpt),
      ),
    );
  }
  assert.deepEqual(warnings(input, input), []);
  assert.deepEqual(warnings(source, source), []);
  assert.equal(
    warnings(source, "ನಾನು ಓದಿದೆ.")[0].suggestion.includes("first-person"),
    true,
  );
});
