"use client";
import { Button } from "@/components/ui/button";
export default function ErrorView({ reset }: { reset: () => void }) {
  return (
    <>
      <p role="alert" className="mb-4">
        This page could not load.
      </p>
      <Button onClick={reset}>Try again</Button>
    </>
  );
}
