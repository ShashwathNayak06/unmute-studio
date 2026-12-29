// Core owns approval, dispatch, storage and download authorization.
type Api = (
  path: string,
  options?: RequestInit,
  binary?: boolean,
) => Promise<unknown>;
type Output = {
  id: string;
  job_id: string;
  asset_id: string;
  revision_id: string;
  format: "text" | "carousel";
  size_bytes: number;
  sha256: string;
  consent_id: string | null;
  slide_index?: number;
  fixture: boolean;
};
const uuid = (id: unknown) =>
  typeof id === "string" &&
  /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(id);
function check(ok: unknown): asserts ok {
  if (!ok) throw new Error("invalid_output");
}
export function coreExports(
  api: Api,
  project: string,
  revision: string,
  count: number,
  signal: AbortSignal,
) {
  check(
    uuid(project) &&
      uuid(revision) &&
      Number.isInteger(count) &&
      (count === 0 || (count >= 2 && count <= 10)),
  );
  const format = count ? "carousel" : "text";
  const path = "/projects/" + project;
  let key = "",
    approval = "",
    rows: Output[] = [];
  const request = async (
    url: string,
    options: RequestInit = {},
    binary = false,
  ) => {
    signal.throwIfAborted();
    const value = await api(
      url,
      {
        ...options,
        signal: AbortSignal.any([
          signal,
          AbortSignal.timeout(binary ? 45000 : 12000),
        ]),
      },
      binary,
    );
    signal.throwIfAborted();
    return value;
  };
  async function refresh() {
    rows = [];
    const ws = (await request(path + "/outputs")) as {
      approval_id: string | null;
      revision_id: string;
      outputs: Output[];
    };
    if (ws.revision_id !== revision) throw new Error("stale_revision");
    if (!ws.approval_id) throw new Error("approval_required");
    check(uuid(ws.approval_id) && Array.isArray(ws.outputs));
    if (approval !== ws.approval_id) key = crypto.randomUUID();
    approval = ws.approval_id;
    const matches = ws.outputs.filter(
      (o) => o.format === format && o.revision_id === revision,
    );
    if (!matches.length) return rows;
    const batch = matches.filter((o) => o.job_id === matches[0].job_id);
    check(batch.length === (count || 1));
    const ids = new Set<string>();
    for (const o of batch) {
      check(
        uuid(o.id) &&
          uuid(o.job_id) &&
          uuid(o.asset_id) &&
          !ids.has(o.id) &&
          !ids.has(o.asset_id) &&
          o.fixture === false &&
          (o.consent_id === null || uuid(o.consent_id)) &&
          Number.isSafeInteger(o.size_bytes) &&
          o.size_bytes > 0 &&
          o.size_bytes <= 8000000 &&
          typeof o.sha256 === "string" &&
          /^[a-f0-9]{64}$/.test(o.sha256) &&
          (!count || Number.isInteger(o.slide_index)),
      );
      ids.add(o.id);
      ids.add(o.asset_id);
    }
    if (count) {
      batch.sort((a, b) => a.slide_index! - b.slide_index!);
      check(batch.every((o, i) => o.slide_index === i + 1));
    }
    rows = batch;
    return rows;
  }
  async function prepare() {
    await refresh();
    check(!rows.length);
    return request(path + "/jobs", {
      method: "POST",
      headers: { "Idempotency-Key": key },
      body: JSON.stringify({
        operation: "render",
        format,
        revision_id: revision,
        approval_id: approval,
        ...(count ? { aspect_ratio: "1:1", template_id: "minimal" } : {}),
      }),
    });
  }
  async function current(row: Output) {
    const previousApproval = approval;
    const latest = (await refresh()).find((o) => o.id === row.id);
    check(previousApproval === approval);
    check(
      latest &&
        latest.asset_id === row.asset_id &&
        latest.sha256 === row.sha256 &&
        latest.consent_id === row.consent_id &&
        latest.slide_index === row.slide_index,
    );
    return latest;
  }
  async function consent(row: Output) {
    const o = await current(row);
    await request("/revisions/" + revision + "/approve-export", {
      method: "POST",
      body: JSON.stringify({
        output_id: o.id,
        asset_ids: [o.asset_id],
        sha256: o.sha256,
        confirm: !o.consent_id,
        consent_id: o.consent_id,
      }),
    });
    return refresh();
  }
  async function download(row: Output) {
    const o = await current(row);
    check(uuid(o.consent_id));
    const blob = await request(
      "/assets/" + o.asset_id + "/download?revision_id=" + revision,
      {},
      true,
    );
    check(
      blob instanceof Blob &&
        blob.size === o.size_bytes &&
        blob.type.split(";")[0] === (count ? "image/png" : "text/plain"),
    );
    const bytes = await blob.arrayBuffer();
    const digest = await crypto.subtle.digest("SHA-256", bytes);
    check(
      Array.from(new Uint8Array(digest), (x) =>
        x.toString(16).padStart(2, "0"),
      ).join("") === o.sha256,
    );
    if (count) {
      const view = new DataView(bytes);
      check(
        view.getUint32(0) === 0x89504e47 &&
          view.getUint32(4) === 0x0d0a1a0a &&
          view.getUint32(16) === 1080 &&
          view.getUint32(20) === 1080,
      );
    } else new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    signal.throwIfAborted();
    return {
      blob,
      name: count
        ? "slide-" + String(o.slide_index).padStart(2, "0") + ".png"
        : "unmute.txt",
    };
  }
  return { refresh, prepare, consent, download };
}
