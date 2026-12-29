import test from "node:test";
import assert from "node:assert/strict";
import {
  applyChoices,
  consent,
  emptyProfile,
  parseProfile,
  parseStyle,
  words,
} from "../src/features/personality/profile.ts";

const proposal = {
  tone: "Friendly",
  vocabulary: ["one", "two"],
  storytelling: "Open with a question",
};
const saved = {
  ...emptyProfile(),
  learning_consent: true,
  vocabulary: ["one"],
  tone: "Calm",
};

test("onboarding is opt-in and distinguishes a missing profile", () => {
  assert.equal(consent(null), "unset");
  assert.equal(consent(emptyProfile()), "disabled");
  assert.equal(consent(saved), "enabled");
});
test("only selected traits apply and the saved profile stays unchanged", () => {
  const next = applyChoices(saved, proposal, ["vocabulary", "storytelling"]);
  assert.deepEqual(next.vocabulary, ["one", "two"]);
  assert.equal(next.tone, "Calm");
  assert.equal(next.storytelling, proposal.storytelling);
  assert.deepEqual(saved.vocabulary, ["one"]);
});
test("consent and selection are independently required", () => {
  assert.throws(() => applyChoices(emptyProfile(), proposal, ["tone"]));
  assert.throws(() => applyChoices(saved, proposal, []));
});
test("review rejects suggestions containing authority or blank text", () => {
  assert.throws(() =>
    parseStyle({ ...proposal, learning_consent: true }, true),
  );
  assert.throws(() => parseStyle({ ...proposal, tone: " " }, true));
  assert.deepEqual(parseStyle(proposal, true), proposal);
});
test("profile validation rejects invalid consent and unsupported languages", () => {
  assert.throws(() => parseProfile({ ...saved, learning_consent: 1 }, []));
  assert.throws(() => parseProfile({ ...saved, languages: ["xx"] }, ["hi-IN"]));
  assert.deepEqual(parseProfile(saved, []), saved);
});
test("normalize multilingual phrases without duplicates", () => {
  assert.deepEqual(words("हैलो, hello, हैलो\n ನಮಸ್ಕಾರ"), [
    "हैलो",
    "hello",
    "ನಮಸ್ಕಾರ",
  ]);
});
