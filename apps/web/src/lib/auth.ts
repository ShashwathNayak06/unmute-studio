import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { api, ApiError } from "./api";
let client: SupabaseClient | undefined;
export function supabase() {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL,
    key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
  if (!url || !key) return null;
  return (client ??= createClient(url, key));
}
export async function privateApi<T>(path: string, options?: RequestInit) {
  const token = (await supabase()?.auth.getSession())?.data.session
    ?.access_token;
  if (!token) throw new ApiError(401);
  return api<T>(path, options, token);
}
