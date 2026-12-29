// DEV FIXTURE. Synthetic private records and job responses.
import test from "node:test";
import assert from "node:assert/strict";
import {
  draftSession,
  parseBody,
  parseIdeas,
} from "../src/features/express/drafts.ts";

const language = "en-IN";
const idea = {
  id: crypto.randomUUID(),
  title: "Open mic",
  story: "My poem. I read it.",
  version: 3,
  language,
};

test("only reviewed story fields cross the picker boundary", () => {
  const parse = (record) => parseIdeas({ items: [record] }, [language]);
  assert.deepEqual(parse({ ...idea, owner_id: "private" }).items, [idea]);
  assert.deepEqual(parse({ ...idea, language: "en" }).items, [idea]);
  assert.throws(
    () => parseIdeas({ items: [idea, idea] }, [language]),
    /invalid_response/,
  );
  for (const invalid of [
    { version: 0 },
    { story: " " },
    { language: "bad" },
    { id: "../" },
  ])
    assert.throws(() => parse({ ...idea, ...invalid }), /invalid_response/);
});

test("reject malformed or mixed format output", () => {
  for (const slides of [
    ["one"],
    ["one", " one "],
    ["a", null],
    ["a", "x".repeat(601)],
  ])
    assert.throws(() => parseBody("carousel", { slides }), /invalid_response/);
  for (const body of [
    { script: "" },
    { script: "story", command: "run" },
    { text: "story" },
    { script: "\0" },
  ])
    assert.throws(() => parseBody("faceless", body), /invalid_response/);
});

for (const [format, body] of [
  ["carousel", { slides: ["My poem.", "I read it."] }],
  ["faceless", { script: idea.story }],
]) {
  test(
    format + " pins review, keeps source private and saves structured edits",
    async () => {
      const project = crypto.randomUUID(),
        id = crypto.randomUUID();
      const draft = { format, language, body, asset_ids: [] };
      const row = { id, project_id: project, parent_id: null, draft };
      const replies = [
        { id: project, mode: "express" },
        {
          operation: "express",
          project_id: project,
          id: crypto.randomUUID(),
          status: "succeeded",
          result: { revision_id: id, flags: [] },
        },
        row,
      ];
      const calls = [];
      const session = draftSession(
        async (path, options) => {
          calls.push({ path, ...options });
          return replies.shift();
        },
        async () => {},
        format,
      );
      const generate = (text) =>
        session.generate(
          text,
          language,
          null,
          new AbortController().signal,
          () => {},
          undefined,
          idea,
        );
      await assert.rejects(generate("changed"), /invalid_response/);
      assert.equal(calls.length, 0);
      const first = await generate(idea.story);
      assert.equal(
        calls[1].path,
        "/projects/" + project + "/drafts?expected_version=3",
      );
      assert.deepEqual(JSON.parse(calls[1].body), {
        idea_id: idea.id,
        format,
        language,
      });
      const edited = first.slides
        ? { slides: ["My poem.", "I read it aloud."] }
        : { script: "I read it aloud." };
      const next = {
        ...row,
        id: crypto.randomUUID(),
        parent_id: id,
        draft: { ...draft, body: { text: edited.script ?? edited.slides.join("\n\n") } },
      };
      replies.push(next);
      await session.save(
        first,
        edited.script ?? edited.slides.join("\n\n"),
        edited.slides,
      );
      assert.deepEqual(JSON.parse(calls.at(-1).body), {
        parent_id: id,
        draft: next.draft,
      });
    },
  );
}
