import type { Failure } from "@/types/platform";
const base = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly detail?: Failure["error"],
  ) {
    super(detail?.message ?? "Service unavailable");
  }
}
export async function api<T>(
  path: string,
  options: RequestInit = {},
  token?: string,
  binary = false,
): Promise<T> {
  const headers = new Headers(options.headers);
  if (token) headers.set("Authorization", "Bearer " + token);
  if (typeof options.body === "string")
    headers.set("Content-Type", "application/json");
  const response = await fetch(base + path, {
    ...options,
    headers,
    cache: "no-store",
    redirect: "error",
    signal: options.signal ?? AbortSignal.timeout(8000),
  });
  if (!response.ok)
    throw new ApiError(
      response.status,
      (await response.json().catch(() => null))?.error,
    );
  if (binary) return (await response.blob()) as T;
  return response.status === 204 ? (undefined as T) : response.json();
}
