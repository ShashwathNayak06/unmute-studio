import type { Mode } from "@/types/platform";

// Decorative line studies, never derived from user recordings.
export function Art({ mode }: { mode: Mode }) {
  return (
    <svg
      aria-hidden
      viewBox="0 0 280 148"
      fill="none"
      className="mode-art"
      stroke="currentColor"
      strokeWidth={1.25}
    >
      {mode === "express"
        ? Array.from({ length: 31 }, (_, i) => (
            <path
              key={i}
              opacity={0.35 + 0.02 * i}
              d={`M -8 ${94 - i * 1.25} C 66 ${130 - i * 3} 64 ${-50 + i * 4} 135 ${56 + i * 1.7} S 202 ${140 - i * 6} 290 ${28 + i * 2}`}
            />
          ))
        : mode === "perform"
          ? Array.from({ length: 42 }, (_, i) => {
              const h =
                5 + Math.abs(Math.cos(i * 0.47) * Math.sin(i * 0.17)) * 51;
              return (
                <path
                  key={i}
                  strokeWidth={3}
                  strokeLinecap="round"
                  d={`M ${12 + 6 * i} ${74 - h} v${2 * h}`}
                />
              );
            })
          : Array.from({ length: 26 }, (_, i) => (
              <ellipse
                key={i}
                cx="151"
                cy="74"
                rx="91"
                ry="41"
                transform={`rotate(${i * 3.4 - 43} 151 74)`}
                opacity={0.45 + i * 0.02}
              />
            ))}
    </svg>
  );
}
