"use client";

import { useEffect, useState, useRef } from "react";
import { Download } from "lucide-react";
import { privateApi } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import { coreExports } from "./exports";

type Client = ReturnType<typeof coreExports>;
type Rows = Awaited<ReturnType<Client["refresh"]>>;

export function ExportPanel({
  project,
  revision,
  count,
}: {
  project: string;
  revision: string;
  count: number;
}) {
  const client = useRef<Client | null>(null);
  const [rows, setRows] = useState<Rows>();
  const [busy, wait] = useState(false);
  const [note, notify] = useState("");
  useEffect(() => {
    const c = new AbortController();
    client.current = coreExports(
      privateApi,
      project,
      revision,
      count,
      c.signal,
    );
    return () => {
      c.abort();
      client.current = null;
    };
  }, [project, revision, count]);
  async function run(action: (service: Client) => Promise<Rows | void>) {
    const service = client.current;
    if (!service || busy) return;
    wait(true);
    notify("");
    try {
      const result = await action(service);
      if (result) setRows(result);
    } catch (e) {
      setRows(undefined);
      const code = e instanceof Error ? e.message : "";
      notify(
        code === "approval_required"
          ? "Review and approve this revision in Studio first."
          : code === "stale_revision"
            ? "This revision has changed. Reload the latest version."
            : "Core could not verify this export. Refresh approval and try again.",
      );
    } finally {
      wait(false);
    }
  }

  return (
    <section className="mt-5 space-y-3 rounded-2xl bg-violet-50 p-4 text-sm">
      <h3 className="font-semibold">Approved downloads</h3>
      <p>
        Review your saved revision in Studio. Each verified file needs separate
        export approval.
      </p>
      <a className="underline" href={`/projects/${project}/studio`}>
        Review privacy and approve this revision in Studio
      </a>
      <Button disabled={busy} onClick={() => run((c) => c.refresh())}>
        {busy ? "Checking…" : "Refresh outputs"}
      </Button>
      {rows?.length === 0 && (
        <Button
          className="ml-2"
          disabled={busy}
          onClick={() =>
            run(async (c) => {
              await c.prepare();
              setRows(undefined);
              notify(
                "Request submitted. Refresh outputs when Core finishes rendering.",
              );
            })
          }
        >
          Prepare {count ? "PNGs" : "text"}
        </Button>
      )}
      {rows?.map((o) => (
        <div key={o.id} className="space-y-2 border-t border-violet-200 pt-3">
          <p className="font-medium">
            {count ? "Slide " + o.slide_index + " · PNG" : "UTF-8 text"} ·{" "}
            {o.size_bytes} bytes
          </p>
          <details>
            <summary>File integrity</summary>
            <p className="break-all">SHA-256 · {o.sha256}</p>
          </details>
          <div className="flex flex-wrap gap-2">
            <Button disabled={busy} onClick={() => run((c) => c.consent(o))}>
              {o.consent_id ? "Revoke export approval" : "Approve this export"}
            </Button>
            {o.consent_id && (
              <Button
                disabled={busy}
                onClick={() =>
                  run(async (c) => {
                    const { blob, name } = await c.download(o);
                    const link = document.createElement("a");
                    link.href = URL.createObjectURL(blob);
                    link.download = name;
                    try {
                      link.click();
                    } finally {
                      setTimeout(() => URL.revokeObjectURL(link.href), 30000);
                    }
                  })
                }
              >
                <Download size={16} />
                Download {count ? "PNG" : "TXT"}
              </Button>
            )}
          </div>
        </div>
      ))}
      {note && <p role="status">{note}</p>}
    </section>
  );
}
