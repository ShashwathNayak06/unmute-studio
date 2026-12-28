import { privateApi } from "@/lib/auth";
import { ApiError } from "@/lib/api";
import { languages, wait } from "../express/transcription";
import {
  consent,
  parseProfile,
  parseStyle,
  type Profile,
  type Proposal,
} from "./profile";

export const preview =
  process.env.NODE_ENV === "development" &&
  process.env.NEXT_PUBLIC_PERSONALITY_FIXTURES !== "off";
const tags = Object.keys(languages).map((code) => code + "-IN");

export function profileClient() {
  // DEV FIXTURE, in memory per mounted Express workspace. Never stores writing samples.
  let fixture: Profile | null = null;
  return {
    async load(): Promise<Profile | null> {
      if (preview) return fixture;
      try {
        return parseProfile(await privateApi("/profile"), tags);
      } catch (error) {
        if (
          error instanceof ApiError &&
          error.status === 404 &&
          error.detail?.code === "profile_unset"
        )
          return null;
        throw error;
      }
    },
    async save(profile: Profile, previous: Profile | null): Promise<Profile> {
      const next = parseProfile(profile, tags);
      if (preview) {
        if (consent(fixture) !== consent(previous)) throw new ApiError(409);
        fixture = next;
        return next;
      }
      return parseProfile(
        await privateApi("/profile?expected=" + consent(previous), {
          method: "PUT",
          body: JSON.stringify(next),
        }),
        tags,
      );
    },
    async remove() {
      if (preview) {
        fixture = null;
        return;
      }
      await privateApi("/profile", { method: "DELETE" });
    },
    async suggest(
      text: string,
      language: string,
      signal: AbortSignal,
    ): Promise<Proposal> {
      if (preview) {
        if (!fixture?.learning_consent) throw new ApiError(409);
        await wait(450, signal);
        return {
          tone: "Warm and conversational",
          vocabulary: ["at first", "little by little"],
          storytelling: "Start with a small moment, then share what changed.",
        };
      }
      return parseStyle(
        await privateApi("/profile/suggestions", {
          method: "POST",
          body: JSON.stringify({ text, language }),
          signal: AbortSignal.any([signal, AbortSignal.timeout(35000)]),
        }),
        true,
      );
    },
  };
}
