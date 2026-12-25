import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { modes } from "@/lib/modes";
export default function Home() {
  return (
    <>
      <p className="mb-5 text-xs font-bold uppercase tracking-[.18em] text-violet-700">
        Workspace preview
      </p>
      <h1 className="text-5xl font-semibold tracking-[-.055em] md:text-7xl">
        You express.
        <br />
        We create.
      </h1>
      <p className="mt-5 mb-10 text-neutral-600">
        Explore the workspace. Creation tools are still in development.
      </p>
      <section className="grid gap-5 sm:grid-cols-2">
        {modes.map(({ name, id, description, color }, i) => (
          <Link
            href={"/" + id}
            key={id}
            style={{ background: color }}
            className="group relative overflow-hidden rounded-3xl p-7 transition hover:-translate-y-1"
          >
            <div className="mb-10 flex items-center justify-between">
              <svg viewBox="0 0 160 60" className="w-36" aria-hidden>
                {Array.from({ length: 24 }, (_, k) => {
                  const h =
                    6 +
                    Math.abs(Math.sin(k * 0.34 + i) * Math.cos(k * 0.15 + i)) *
                      49;
                  return (
                    <rect
                      key={k}
                      x={k * 6}
                      y={30 - h / 2}
                      width="4"
                      height={h}
                      rx="2.5"
                      fill="currentColor"
                    />
                  );
                })}
              </svg>
              <ArrowUpRight />
            </div>
            <h2 className="text-3xl font-semibold tracking-tight">{name}</h2>
            <p className="mt-2 text-sm">{description}</p>
          </Link>
        ))}
      </section>
    </>
  );
}
