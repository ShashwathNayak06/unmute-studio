import Link from "next/link";
import { modes } from "@/lib/modes";
import { Button } from "@/components/ui/button";
type ModeId = (typeof modes)[number]["id"];

export function ModePlaceholder({ mode }: { mode: ModeId }) {
  const item = modes.find((entry) => entry.id === mode);
  if (!item) throw new Error("Missing placeholder metadata");
  return (
    <section
      style={{ background: item.color }}
      className="rounded-3xl p-10 text-neutral-950"
    >
      <p>Coming soon</p>
      <h1 className="my-6 text-5xl font-bold">{item.name}</h1>
      <p className="mb-8">{item.description}</p>
      <Button asChild>
        <Link href="/">Back home</Link>
      </Button>
    </section>
  );
}
