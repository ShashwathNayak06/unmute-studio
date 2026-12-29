import { AudioLines } from "lucide-react";
export function Brand() {
  return (
    <span className="inline-flex items-center gap-2.5 text-xl font-bold tracking-tight">
      <AudioLines
        className="rounded-xl bg-violet-500 p-1.5 text-white"
        size={35}
      />
      Unmute <span className="-ml-1.5 font-normal text-zinc-400">Studio</span>
    </span>
  );
}
