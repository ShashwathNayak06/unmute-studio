"use client";

import { useLayoutEffect, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, ChevronLeft, ChevronRight } from "lucide-react";

type Props = {
  slides: string[];
  language: string;
  busy: boolean;
  onChange: (slides: string[]) => void;
  onOverflow: (indexes: number[]) => void;
  errors: number[];
};

const control =
  "inline-flex items-center justify-center gap-1 rounded-full bg-white px-3 py-2 font-medium text-violet-900 ring-1 ring-violet-200 enabled:hover:bg-violet-100 disabled:opacity-40";

export function CarouselPreview({
  slides,
  language,
  busy,
  onChange,
  onOverflow,
  errors,
}: Props) {
  const [selected, select] = useState(0);
  const current = Math.min(selected, slides.length - 1);
  const frame = useRef<HTMLDivElement>(null);
  const copies = useRef<(HTMLElement | null)[]>([]);

  useLayoutEffect(() => {
    const node = frame.current!;
    const resize = () => {
      if (!node.clientWidth) return;
      node.style.setProperty(
        "--preview-scale",
        String(node.clientWidth / 1080),
      );
      const overflow: number[] = [];
      slides.forEach((_, i) => {
        const copy = copies.current[i]!;
        let fits = false;
        for (let px = 88; px >= 36; px -= 2) {
          copy.style.fontSize = px + "px";
          if (copy.scrollHeight <= 684 && copy.scrollWidth <= 912) {
            fits = true;
            break;
          }
        }
        if (!fits) overflow.push(i + 1);
      });
      onOverflow(overflow);
    };
    const observer = new ResizeObserver(resize);
    observer.observe(node);
    resize();
    return () => observer.disconnect();
  }, [slides, language, onOverflow]);

  function move(to: number) {
    if (to < 0 || to >= slides.length || busy) return;
    const next = slides.slice();
    [next[current], next[to]] = [next[to], next[current]];
    onChange(next);
    select(to);
  }

  return (
    <section
      aria-label="Carousel preview"
      className="mt-5 rounded-3xl bg-[#f1edfc] p-4 sm:p-6"
    >
      <div className="mb-4 flex items-center justify-between text-sm font-semibold text-violet-950">
        <span>Preview · Square</span>
        <span className="font-normal">1,080 × 1,080</span>
      </div>
      <div
        ref={frame}
        className="relative mx-auto aspect-square max-w-[440px] overflow-hidden rounded-2xl shadow-md"
      >
        <div
          style={{
            width: 1080,
            height: 1080,
            padding: 84,
            transformOrigin: "top left",
            transform: "scale(var(--preview-scale))",
            background:
              "radial-gradient(circle at 100% 0,#ded4ff,transparent 52%),#f8f6ff",
            color: "#281955",
            font: "600 32px Arial,sans-serif",
          }}
          className="absolute left-0 top-0 flex flex-col justify-between"
        >
          <div className="flex items-center gap-[18px] tracking-[-1px]">
            <div className="flex size-[68px] items-center justify-center gap-[6px] rounded-[22px] bg-[#5135c9]">
              {[15, 32, 42, 22].map((h) => (
                <span
                  key={h}
                  style={{ height: h }}
                  className="w-[6px] rounded-full bg-white"
                />
              ))}
            </div>
            Unmute Studio
          </div>
          <div className="relative h-[684px] overflow-hidden">
            {slides.map((text, i) => (
              <div
                key={i}
                aria-hidden={i !== current}
                className="absolute inset-0 flex items-center"
                style={{ visibility: i === current ? "visible" : "hidden" }}
              >
                <article
                  ref={(node) => {
                    copies.current[i] = node;
                  }}
                  dir="auto"
                  lang={language}
                  className="w-full whitespace-pre-wrap wrap-anywhere"
                  style={{
                    lineHeight: 1.35,
                    fontFamily:
                      'Arial,"Noto Sans","Nirmala UI","Noto Sans Devanagari","Noto Sans Kannada","Noto Naskh Arabic",sans-serif',
                  }}
                >
                  {text}
                </article>
              </div>
            ))}
          </div>
          <div className="flex items-center gap-[18px] text-[28px] leading-normal text-[#5135c9] tabular-nums">
            {slides.map((_, i) => (
              <span
                key={i}
                className={
                  "h-[10px] flex-1 rounded-full " +
                  (i <= current ? "bg-[#5135c9]" : "bg-[#ded4ff]")
                }
              />
            ))}
            {String(current + 1).padStart(2, "0")} /{" "}
            {String(slides.length).padStart(2, "0")}
          </div>
        </div>
      </div>
      <div className="mt-5 flex items-center justify-center gap-3 text-sm">
        <button
          className={control}
          aria-label="Previous slide"
          disabled={!current}
          onClick={() => select(current - 1)}
        >
          <ChevronLeft size={18} />
        </button>
        <span aria-live="polite">
          Slide {current + 1} of {slides.length}
        </span>
        <button
          className={control}
          aria-label="Next slide"
          disabled={current === slides.length - 1}
          onClick={() => select(current + 1)}
        >
          <ChevronRight size={18} />
        </button>
      </div>
      <div className="mt-3 flex flex-wrap justify-center gap-2 text-xs">
        <button
          className={control}
          onClick={() => move(current - 1)}
          disabled={busy || !current}
        >
          <ArrowLeft size={15} /> Move earlier
        </button>
        <button
          className={control}
          onClick={() => move(current + 1)}
          disabled={busy || current === slides.length - 1}
        >
          Move later <ArrowRight size={15} />
        </button>
      </div>
      {errors.length > 0 && (
        <p role="alert" className="mt-3 text-sm font-semibold text-red-800">
          Shorten slide {errors.join(", ")} or remove line breaks. Text exceeds
          the preview area.
        </p>
      )}
    </section>
  );
}
