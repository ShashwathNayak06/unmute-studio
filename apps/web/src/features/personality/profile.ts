export type Profile = {
  learning_consent: boolean;
  tone: string;
  vocabulary: string[];
  storytelling: string;
  languages: string[];
};
export type Proposal = Pick<Profile, "tone" | "vocabulary" | "storytelling">;
type Expected = "enabled" | "disabled" | "unset";

export function emptyProfile(): Profile {
  return {
    learning_consent: false,
    tone: "",
    vocabulary: [],
    storytelling: "",
    languages: [],
  };
}

export function consent(profile: Profile | null): Expected {
  return !profile ? "unset" : profile.learning_consent ? "enabled" : "disabled";
}

function validText(
  value: unknown,
  limit: number,
  required = false,
): value is string {
  return (
    typeof value === "string" &&
    (!required || !!value.trim()) &&
    Array.from(value).length <= limit
  );
}

export function parseStyle(data: unknown, proposal: boolean): Proposal {
  if (!data || typeof data !== "object") throw new Error("invalid_response");
  const value = data as Partial<Proposal>;
  if (
    !validText(value.tone, 100, proposal) ||
    !validText(value.storytelling, 400, proposal) ||
    !Array.isArray(value.vocabulary) ||
    value.vocabulary.length > (proposal ? 8 : 30) ||
    !value.vocabulary.every((item) => validText(item, 64, true)) ||
    (proposal &&
      Object.keys(value).some(
        (key) => !["tone", "storytelling", "vocabulary"].includes(key),
      ))
  )
    throw new Error("invalid_response");
  return {
    tone: value.tone,
    storytelling: value.storytelling,
    vocabulary: value.vocabulary,
  };
}

export function parseProfile(data: unknown, tags: string[]): Profile {
  const style = parseStyle(data, false);
  const value = data as Partial<Profile>;
  if (
    typeof value.learning_consent !== "boolean" ||
    !Array.isArray(value.languages) ||
    !value.languages.every((tag) => tags.includes(tag)) ||
    new Set(value.languages).size !== value.languages.length
  )
    throw new Error("invalid_response");
  return {
    ...style,
    learning_consent: value.learning_consent,
    languages: value.languages,
  };
}

export function words(input: string) {
  return [
    ...new Set(
      input
        .split(/[,\n]/)
        .map((s) => s.trim())
        .filter(Boolean),
    ),
  ];
}

export function applyChoices(
  profile: Profile,
  proposal: Proposal,
  choices: (keyof Proposal)[],
): Profile {
  if (!profile.learning_consent || !choices.length)
    throw new Error("approval_required");
  return {
    ...profile,
    tone: choices.includes("tone") ? proposal.tone : profile.tone,
    storytelling: choices.includes("storytelling")
      ? proposal.storytelling
      : profile.storytelling,
    vocabulary: choices.includes("vocabulary")
      ? [...new Set([...profile.vocabulary, ...proposal.vocabulary])]
      : profile.vocabulary,
  };
}
