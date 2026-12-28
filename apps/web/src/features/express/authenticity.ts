import type { Warning } from "./drafts";

// Local checks stay available as the creator edits an unsaved revision.
const month =
  "(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?|जनवरी|फरवरी|मार्च|अप्रैल|मई|जून|जुलाई|अगस्त|सितंबर|अक्टूबर|नवंबर|दिसंबर)";
const date = new RegExp(
  String.raw`(?:\p{Nd}{1,4}[-/.]\p{Nd}{1,2}[-/.]\p{Nd}{1,4}|(?:${month}\s+\p{Nd}{1,2}|\p{Nd}{1,2}\s+${month})(?:,?\s+\p{Nd}{4})?|${month}\s+\p{Nd}{4})(?!\p{N})`,
  "giu",
);
const number =
  /[-+−]?\p{Nd}+(?:[.,]\p{Nd}+)*(?:%|[kKmM])?|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|hundred|thousand|million|lakh|crore)\b/giu;
const names = /(?<![\p{L}\p{M}])\p{Lu}[\p{L}\p{M}'’-]+/gu;
const common = new Set(
  "An And As At But By For From He Her Here How In It My On Our She So That The Then They This Today We What When Why With Yesterday You".split(
    " ",
  ),
);
const person =
  /(?<![\p{L}\p{M}])(?:I|my|we|our|मैं|मैंने|मेरी|मेरा|हम|हमने|ನಾನು|ನನ್ನ|ನಾವು|நான்|என்|నేను|আমি|ഞാൻ|मी|મને|ਮੈਂ|میں)(?![\p{L}\p{M}])/iu;
function normalize(value: string) {
  return value
    .normalize()
    .toLowerCase()
    .replace(/[०-९০-৯੦-੯૦-૯୦-୯௦-௯౦-౯೦-೯൦-൯]/gu, (digit) =>
      String((digit.charCodeAt(0) & 15) - 6),
    )
    .replace(/\s+/g, " ")
    .trim();
}
export function warnings(source: string, text: string, server: Warning[] = []) {
  const found = new Map<string, Warning>();
  function add(value: string, kind: string) {
    const excerpt = value.slice(0, 160);
    if (found.size < 40 && !found.has(excerpt))
      found.set(excerpt, {
        excerpt,
        suggestion: "Check this " + kind + " against your words.",
      });
  }
  for (const [pattern, kind] of [
    [date, "date"],
    [number, "number"],
    [names, "name"],
  ] as const) {
    const known = new Set((source.match(pattern) ?? []).map(normalize));
    for (const value of text.match(pattern) ?? []) {
      if (!common.has(value) && !known.has(normalize(value))) add(value, kind);
    }
  }
  const nativeNames = (input: string) =>
    Array.from(
      input.matchAll(/(?:नाम|ಹೆಸರು|பெயர்|పేరు|নাম)\s+([^\s,।.!?]+)/gu),
      (m) => m[1],
    );
  const knownNames = new Set(nativeNames(source).map(normalize));
  for (const name of nativeNames(text))
    if (!knownNames.has(normalize(name))) add(name, "name");
  const original = new Set(source.split(/[.?!।\n]+/).map(normalize));
  for (const part of text.split(/[.?!।\n]+/)) {
    if (person.test(part) && !original.has(normalize(part)))
      add(part.trim(), "first-person claim");
  }
  for (const flag of server)
    if (text.includes(flag.excerpt) && !found.has(flag.excerpt))
      found.set(flag.excerpt, flag);
  return [...found.values()];
}
